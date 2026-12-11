"""Web API for the React app.

Locally: serve it on 127.0.0.1 only (see serve.py). On a server, set APP_PASSWORD (every /api
call must then send it in the X-App-Password header) and CORS_ORIGIN_REGEX (the website
origins allowed to call it, e.g. https://.*ipo-agents\\.amplify\\.app)."""
import hmac
import json
import os
import random
import threading
import time
import uuid
from datetime import date, datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .graph import build_graph
from .scoring import MIN_SCORE, WEIGHTS, WEIGHTS_NOTE
from .models import IPO
from .sources import load_url, open_on

DEFAULT_SOURCE = "https://ipowatch.in/ipo-grey-market-premium-latest-ipo-gmp/"
REPORTS = Path("reports")
WEB_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"
CACHE_SECONDS = 300  # read the GMP page at most once every 5 minutes

app = FastAPI(title="ipo-agents", docs_url=None, redoc_url=None)


@app.middleware("http")
async def require_password(request: Request, call_next):
    """With APP_PASSWORD set, every /api call needs it in X-App-Password. Unset (local use): open."""
    expected = os.environ.get("APP_PASSWORD", "")
    if expected and request.url.path.startswith("/api") and request.method != "OPTIONS":
        given = request.headers.get("x-app-password", "")
        if not hmac.compare_digest(given.encode(), expected.encode()):
            return JSONResponse({"detail": "Wrong or missing password."}, status_code=401)
    return await call_next(request)


# Added last, so it runs first: browsers' CORS pre-checks are answered before the password check,
# and the 401 above still carries CORS headers so the website can read it.
if os.environ.get("CORS_ORIGIN_REGEX"):
    app.add_middleware(CORSMiddleware, allow_origin_regex=os.environ["CORS_ORIGIN_REGEX"],
                       allow_methods=["GET", "POST"], allow_headers=["Content-Type", "X-App-Password"])

_lock = threading.Lock()
_runs: dict[str, dict] = {}
_page_cache: dict[str, tuple[float, list[IPO]]] = {}


def source_url() -> str:
    return os.environ.get("GMP_URL", DEFAULT_SOURCE)


def max_ipos() -> int:
    return int(os.environ.get("MAX_IPOS", "8"))


def fetch_live(day: date) -> list[IPO]:
    url = source_url()
    cached = _page_cache.get(url)
    if cached and time.time() - cached[0] < CACHE_SECONDS:
        return cached[1]
    ipos = load_url(url, day)
    _page_cache[url] = (time.time(), ipos)
    return ipos


def fetched_at() -> str | None:
    cached = _page_cache.get(source_url())
    return datetime.fromtimestamp(cached[0]).isoformat(timespec="seconds") if cached else None


def ipo_view(ipo: IPO, day: date) -> dict:
    data = ipo.model_dump(mode="json")
    data["gmp_pct"] = None if ipo.gmp is None else round(ipo.gmp / ipo.price * 100, 2)
    data["closes_today"] = ipo.close_date == day
    return data


def estimate(count: int, demo: bool = False) -> dict:
    """Worst case per IPO: 2 searches for the RHP, 5 extractors that may each search trusted
    sites and then the open web, and the gap filler (2 rounds of up to 3 searches and AI
    calls). Plus 1 AI call for the devil's advocate."""
    from .extract import GAP_ROUNDS, GAP_SECTIONS
    gaps = GAP_ROUNDS * GAP_SECTIONS
    searches = (0 if demo else 2) + 5 * 2 + gaps
    return {"searches_max": count * searches, "model_calls_max": count * (5 + gaps) + (1 if count else 0)}


@app.get("/api/config")
def config():
    return {
        "today": date.today().isoformat(),
        "source_url": source_url(),
        "has_search_key": bool(os.environ.get("TAVILY_API_KEY")),
        "has_model_key": bool(os.environ.get("OPENAI_API_KEY") or os.environ.get("AWS_BEARER_TOKEN_BEDROCK")),
        "max_ipos": max_ipos(),
        "weights": WEIGHTS,
        "weights_note": WEIGHTS_NOTE,
        "min_score": MIN_SCORE,
    }


@app.get("/api/ipos")
def ipos(demo: bool = False):
    day = date.today()
    if demo:
        from .demo import demo_ipos
        rows, source = demo_ipos(), None
    else:
        try:
            rows, source = fetch_live(day), source_url()
        except Exception as exc:
            raise HTTPException(502, f"Could not read the GMP page: {exc}") from exc
    active = sorted(open_on(rows, day), key=lambda i: i.close_date)
    shown = active[: max_ipos()]
    return {
        "today": day.isoformat(),
        "source_url": source,
        "fetched_at": datetime.now().isoformat(timespec="seconds") if demo else fetched_at(),
        "rows_read": len(rows),
        "active": [ipo_view(i, day) for i in shown],
        "skipped_over_limit": len(active) - len(shown),
        "estimate": estimate(len(shown), demo),
    }


class RunRequest(BaseModel):
    demo: bool = False


def _slow(fn, low=0.4, high=1.4):
    """Demo only: pause like a real search would, so progress is visible."""
    def wrapped(*args, **kwargs):
        time.sleep(random.uniform(low, high))
        return fn(*args, **kwargs)
    return wrapped


def _execute(run_id: str, demo: bool):
    run = _runs[run_id]

    def on_event(event: dict):
        with _lock:
            event["t"] = round(time.time() - run["started"], 2)
            run["events"].append(event)

    try:
        day = date.today()
        if demo:
            from .demo import DemoBrain, demo_ipos, demo_search
            brain = DemoBrain()
            brain.extract = _slow(brain.extract)
            load, search, official = demo_ipos, _slow(demo_search), None
        else:
            from .brain import LLMBrain
            from .search import TavilySearch
            load, search, brain = (lambda: fetch_live(day)), TavilySearch(), LLMBrain()
            official = search.official

        graph = build_graph(load, search, brain, max_ipos=max_ipos(), on_event=on_event,
                            official_search=official)
        state = graph.invoke({"today": day}, {"max_concurrency": 4})
        ranked = sorted(state.get("evaluations", []), key=lambda e: (-e.score, e.ipo.name))
        result = {
            "id": run_id,
            "date": day.isoformat(),
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "demo": demo,
            "source_url": None if demo else source_url(),
            "pick": state.get("pick"),
            "counter": state.get("counter"),
            "case_for": state.get("case_for"),
            "weights": WEIGHTS,
            "weights_note": WEIGHTS_NOTE,
            "min_score": MIN_SCORE,
            "evaluations": [
                {**e.model_dump(mode="json"), "ipo": ipo_view(e.ipo, day)} for e in ranked
            ],
            "report_md": state["report"],
        }
        REPORTS.mkdir(exist_ok=True)
        (REPORTS / f"{run_id}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
        (REPORTS / f"{run_id}.md").write_text(state["report"], encoding="utf-8")
        with _lock:
            run.update(status="done", result=result)
    except Exception as exc:
        with _lock:
            run.update(status="failed", error=f"{type(exc).__name__}: {exc}")


@app.post("/api/runs")
def start_run(request: RunRequest):
    with _lock:
        if any(r["status"] == "running" for r in _runs.values()):
            raise HTTPException(409, "A research run is already in progress.")
        stamp = datetime.now().strftime("%Y-%m-%d-%H%M%S")
        run_id = f"ipo-{stamp}{'-demo' if request.demo else ''}-{uuid.uuid4().hex[:4]}"
        _runs[run_id] = {"status": "running", "events": [], "started": time.time(),
                         "result": None, "error": None, "demo": request.demo}
    threading.Thread(target=_execute, args=(run_id, request.demo), daemon=True).start()
    return {"id": run_id}


@app.get("/api/runs/{run_id}")
def run_status(run_id: str, since: int = 0):
    run = _runs.get(run_id)
    if not run:
        raise HTTPException(404, "No such run.")
    with _lock:
        return {"id": run_id, "status": run["status"], "events": run["events"][since:],
                "next": len(run["events"]), "error": run["error"], "result": run["result"]}


@app.get("/api/reports")
def reports():
    if not REPORTS.exists():
        return []
    items = []
    for path in sorted(REPORTS.glob("ipo-*.json"), reverse=True):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        items.append({"id": data["id"], "date": data["date"], "created_at": data["created_at"],
                      "demo": data["demo"], "pick": data["pick"],
                      "ipos": [e["ipo"]["name"] for e in data["evaluations"]]})
    return items


@app.get("/api/reports/{report_id}")
def report(report_id: str):
    if "/" in report_id or "\\" in report_id or ".." in report_id:
        raise HTTPException(400, "Bad report id.")
    path = REPORTS / f"{report_id}.json"
    if not path.exists():
        raise HTTPException(404, "No such report.")
    return json.loads(path.read_text(encoding="utf-8"))


# The built React app (npm run build in web/). Missing during development, which is fine.
if WEB_DIST.exists():
    app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "No such API address.")
        file = (WEB_DIST / path).resolve()
        if path and file.is_file() and WEB_DIST in file.parents:
            return FileResponse(file)
        return FileResponse(WEB_DIST / "index.html")
