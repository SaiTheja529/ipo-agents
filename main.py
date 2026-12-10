import argparse
import os
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

from ipo_agents.graph import build_graph
from ipo_agents.sources import load_csv, load_url


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(description="Multi-agent IPO research")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo", action="store_true", help="offline run with invented data")
    source.add_argument("--csv", help="CSV file of IPOs")
    source.add_argument("--url", help="GMP page whose terms allow automated reading")
    source.add_argument("--backtest", metavar="HISTORY_CSV",
                        help="test the score on past IPOs (see data/history_template.csv)")
    parser.add_argument("--save", action="store_true",
                        help="with --backtest: save the fitted weights to data/weights.json")
    parser.add_argument("--parts", help="with --backtest: test only these parts, e.g. demand "
                                        "or demand,financials")
    source.add_argument("--build-history", action="store_true",
                        help="build data/history.csv from seed tables (see README)")
    parser.add_argument("--seed", action="append", default=[], metavar="FILE",
                        help="with --build-history: a CSV or tab-separated table of past IPOs (repeatable)")
    parser.add_argument("--map", action="append", default=[], metavar="'Column=field'",
                        help="with --build-history: name a column the importer did not recognise")
    parser.add_argument("--years", default="2018-", help="with --build-history: e.g. 2018- or 2020-2025")
    parser.add_argument("--no-nse", action="store_true",
                        help="with --build-history: do not cross-check listing prices with NSE")
    parser.add_argument("--out", default="data/history.csv", help="with --build-history: output file")
    parser.add_argument("--force", action="store_true", help="with --build-history: overwrite --out")
    source.add_argument("--rhp-facts", metavar="HISTORY_CSV",
                        help="add financials, valuation, offer and red flags from past RHPs (costs AI calls)")
    parser.add_argument("--limit", type=int, help="with --rhp-facts: process at most this many IPOs")
    parser.add_argument("--yes", action="store_true", help="with --rhp-facts: do not ask before spending")
    parser.add_argument("--date", type=date.fromisoformat, default=date.today())
    args = parser.parse_args()

    if args.backtest:
        parts = [p.strip() for p in args.parts.split(",")] if args.parts else None
        return backtest(args.backtest, args.save, parts)
    if args.build_history:
        return build_history(args)
    if args.rhp_facts:
        return rhp_facts(args)

    if args.demo:
        from ipo_agents.demo import DemoBrain, demo_ipos, demo_search
        load, search, brain, official = demo_ipos, demo_search, DemoBrain(), None
    else:
        from ipo_agents.brain import LLMBrain
        from ipo_agents.search import TavilySearch
        load = (lambda: load_csv(args.csv)) if args.csv else (lambda: load_url(args.url, args.date))
        search, brain = TavilySearch(), LLMBrain()
        official = search.official

    graph = build_graph(load, search, brain, max_ipos=int(os.environ.get("MAX_IPOS", "8")),
                        official_search=official)
    report = graph.invoke({"today": args.date}, {"max_concurrency": 4})["report"]

    path = Path("reports") / f"ipo-{args.date}{'-demo' if args.demo else ''}.md"
    path.parent.mkdir(exist_ok=True)
    path.write_text(report, encoding="utf-8")
    print(report)
    print(f"\nSaved to {path}")


def build_history(args):
    from ipo_agents.history import NSEPrices, build, import_seeds, parse_years, render, write_history

    if not args.seed:
        raise SystemExit("Give at least one --seed file (a CSV or tab-separated table of past IPOs).")
    out = Path(args.out)
    if out.exists() and not args.force:
        raise SystemExit(f"{out} already exists. Add --force to overwrite it.")
    extra = {}
    for item in args.map:
        theirs, _, ours = item.rpartition("=")
        if not theirs or not ours:
            raise SystemExit(f"--map needs 'Their Column=our_field', got {item!r}")
        extra[theirs.strip()] = ours.strip()
    imported = import_seeds(args.seed, extra)
    nse = None if args.no_nse else NSEPrices(Path("data/nse_cache"))
    rows, report = build(imported, parse_years(args.years), nse)
    write_history(rows, out)
    text = render(imported, report, out)
    report_path = Path("reports") / f"history-build-{date.today()}.md"
    report_path.parent.mkdir(exist_ok=True)
    report_path.write_text(text, encoding="utf-8")
    print(text)
    print(f"\nSaved to {out} and {report_path}")


def rhp_facts(args):
    from ipo_agents.rhp_history import (CALLS_PER_IPO, PROOF_COLUMNS, SEBIIndex, apply, cached_result,
                                        coverage, process, read_history, save_result, spot_check, write_rows)
    from ipo_agents.history import HISTORY_COLUMNS

    path, cache = Path(args.rhp_facts), Path("data/rhp_cache")
    rows = read_history(path)
    pending = [r for r in rows if cached_result(r, cache) is None]
    todo = pending[: args.limit] if args.limit is not None else pending
    print(f"{len(rows)} IPOs in {path}; {len(rows) - len(pending)} already done (cached). "
          f"To process now: {len(todo)}.")
    if todo:
        print(f"Cost: up to {len(todo) * CALLS_PER_IPO} AI calls ({CALLS_PER_IPO} per IPO, about 14,000 "
              "characters of RHP text each). No web searches. RHPs are downloaded from SEBI for free.")
        if not args.yes and input("Go ahead? [y/N] ").strip().lower() not in ("y", "yes"):
            raise SystemExit("Stopped; nothing was spent.")
        from ipo_agents.brain import LLMBrain
        brain = LLMBrain()
        years = [date.fromisoformat(r["listing_date"]).year for r in todo]
        index = SEBIIndex(cache, min(years) - 1)
        for number, row in enumerate(todo, 1):
            try:
                result = process(row, index, brain, cache)
            except Exception as exc:  # one bad RHP must not stop the batch; it is retried next time
                print(f"[{number}/{len(todo)}] {row['name']}: failed ({type(exc).__name__}: {exc})")
                continue
            save_result(row, result, cache)
            print(f"[{number}/{len(todo)}] {row['name']}: {result.status}, {len(result.facts)} facts")

    proofs = []
    for row in rows:
        result = cached_result(row, cache)
        if result:
            proofs += apply(row, result)
    write_rows(path, rows, HISTORY_COLUMNS)
    proof_path = path.with_name(path.stem + "_proof.csv")
    write_rows(proof_path, proofs, PROOF_COLUMNS)
    report = (f"# RHP facts, {date.today():%d %b %Y}\n\n{coverage(rows)}\n\n"
              f"Proof for every value: `{proof_path}`. Web search was not used.\n")
    Path("reports").mkdir(exist_ok=True)
    (Path("reports") / f"rhp-facts-{date.today()}.md").write_text(report, encoding="utf-8")
    (Path("reports") / f"history-spotcheck-{date.today()}.md").write_text(spot_check(rows, proofs), encoding="utf-8")
    print(report)
    print(f"Updated {path} and {proof_path}. Spot-check sheet: reports/history-spotcheck-{date.today()}.md")


def backtest(path: str, save: bool, parts=None):
    from ipo_agents.backtest import render, run_backtest, save_weights
    from ipo_agents.scoring import WEIGHTS_FILE

    result = run_backtest(path, parts)
    report = render(result, path)
    out = Path("reports") / f"backtest-{date.today()}.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text(report, encoding="utf-8")
    print(report)
    print(f"\nSaved to {out}")
    if save:
        save_weights(result, WEIGHTS_FILE)
        print(f"Fitted weights saved to {WEIGHTS_FILE}; live runs will use them.")
    elif result.fitted:
        print("Weights NOT saved. Add --save to use the fitted weights in live runs.")


if __name__ == "__main__":
    main()
