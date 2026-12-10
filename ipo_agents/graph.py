"""Orchestration with LangGraph.

scout -> (one `evaluate` subgraph per IPO, in parallel) -> chair
evaluate: rhp -> [financials | valuation | offer | demand | red_flags] in parallel
          -> checker (proof check + gap filler) -> score
"""
import operator
from datetime import date
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from .brain import EXTRACTORS
from .extract import SectionResult, extract_section, fetch_rhp, fill_gaps
from .facts import FIELDS, LABELS, ExtractedFact, FactSheet
from .models import IPO, Evaluation, Finding
from .report import render
from .scoring import ALTERNATIVES, KEY_FIELDS, MIN_SCORE, explain, key_coverage, score
from .sources import open_on

PLURAL = lambda n, word: f"{n} {word}{'s' * (n != 1)}"


class EvaluateState(TypedDict, total=False):
    ipo: IPO
    today: date
    rhp: Any
    rhp_note: str | None
    results: Annotated[list[SectionResult], operator.add]
    sheet: FactSheet
    gaps_filled: int
    evaluations: Annotated[list[Evaluation], operator.add]


class EvaluateOutput(TypedDict):
    evaluations: list[Evaluation]


class State(TypedDict, total=False):
    today: date
    ipos: list[IPO]
    evaluations: Annotated[list[Evaluation], operator.add]
    report: str
    pick: str | None
    counter: str | None   # case against the pick
    case_for: str | None


def _as_finding(item) -> Finding:
    if isinstance(item, ExtractedFact):
        claim = f"{LABELS.get(item.field, item.field)}: {item.value:g} {item.unit}"
    else:
        claim = f"Red flag ({item.kind.replace('_', ' ')}): {item.detail}"
    return Finding(claim=claim, quote=item.quote, url=item.url, stance="neutral")


def _missing_words(sheet: FactSheet) -> list[str]:
    return [LABELS[name] for names in KEY_FIELDS.values() for name in names
            if name not in sheet.facts and ALTERNATIVES.get(name) not in sheet.facts]


def build_graph(load_ipos, search, brain, max_ipos: int = 8, on_event=None, official_search=None):
    """`on_event(dict)` is called as agents start and finish, for live progress.
    `official_search(query)` searches SEBI / NSE / BSE only; without it the RHP is skipped."""

    def emit(**event):
        if on_event:
            on_event(event)

    def rhp_node(state: EvaluateState):
        rhp, note = fetch_rhp(state["ipo"], official_search)
        return {"rhp": rhp, "rhp_note": note}

    def extractor(section: str):
        def node(state: EvaluateState):
            ipo = state["ipo"]
            emit(type="step", ipo=ipo.name, step=section, status="working")
            result = extract_section(section, ipo, state.get("rhp"), search, brain)
            if result.error:
                emit(type="step", ipo=ipo.name, step=section, status="failed", detail=result.error)
            else:
                found = len(result.facts) + len(result.flags)
                where = {"rhp": "the RHP", "web": "web pages", "none": "no sources"}[result.origin]
                emit(type="step", ipo=ipo.name, step=section, status="done",
                     detail=f"{PLURAL(found, 'item')} from {where}")
            return {"results": [result]}
        return node

    def checker(state: EvaluateState):
        ipo = state["ipo"]
        emit(type="step", ipo=ipo.name, step="checker", status="working")

        def on_round(number, sections):
            emit(type="step", ipo=ipo.name, step="checker", status="working",
                 detail=f"gap search {number}: {', '.join(sections)}")

        first = sorted(state["results"], key=lambda r: r.section)
        sheet, results, filled = fill_gaps(ipo, first, search, brain, on_round=on_round)
        have, total = key_coverage(sheet)
        emit(type="step", ipo=ipo.name, step="checker", status="done",
             detail=f"{PLURAL(len(sheet.facts), 'fact')} proven, {len(sheet.dropped)} dropped, "
                    f"{have}/{total} key facts")
        return {"sheet": sheet, "gaps_filled": filled, "results": results[len(first):]}

    def scorer(state: EvaluateState):
        ipo, sheet = state["ipo"], state["sheet"]
        scored = score(ipo, sheet, state["today"])
        have, total = key_coverage(sheet)
        dropped: dict[str, list[Finding]] = {}
        for item in sheet.dropped:
            part = FIELDS[item.field][0] if isinstance(item, ExtractedFact) and item.field in FIELDS else "red_flags"
            dropped.setdefault(part, []).append(_as_finding(item))
        results = state["results"]
        evaluation = Evaluation(
            ipo=ipo, score=scored.score, parts=scored.parts,
            verified=explain(sheet, scored.signals),
            rejected=len(sheet.dropped), dropped=dropped,
            errors=[f"{r.section}: {r.error}" for r in results if r.error],
            eligible=not scored.blocked_by and scored.confidence != "low",
            confidence=scored.confidence, stage=scored.stage,
            key_facts=f"{have} of {total} key facts proven",
            missing=_missing_words(sheet),
            conflicts=[LABELS[name] for name in sheet.conflicts],
            rhp_url=state["rhp"].url if state.get("rhp") else None,
            rhp_note=state.get("rhp_note"),
            gaps_filled=state.get("gaps_filled", 0),
            origins={r.section: r.origin for r in results if r.origin != "gap"},
        )
        detail = f"{scored.score}/100, {scored.confidence} confidence"
        if scored.blocked_by:
            detail += ", red flag"
        emit(type="step", ipo=ipo.name, step="score", status="done", detail=detail)
        return {"evaluations": [evaluation]}

    sub = StateGraph(EvaluateState, output_schema=EvaluateOutput)
    sub.add_node("rhp", rhp_node)
    sub.add_edge(START, "rhp")
    for section in EXTRACTORS:
        sub.add_node(section, extractor(section))
        sub.add_edge("rhp", section)
    sub.add_node("checker", checker)
    sub.add_edge(list(EXTRACTORS), "checker")  # wait for all five
    sub.add_node("score", scorer)
    sub.add_edge("checker", "score")
    sub.add_edge("score", END)

    def scout(state: State):
        day = state.get("today") or date.today()
        ipos = sorted(open_on(load_ipos(), day), key=lambda i: i.close_date)[:max_ipos]
        emit(type="scout", ipos=[i.name for i in ipos])
        return {"today": day, "ipos": ipos}

    def dispatch(state: State):
        return [Send("evaluate", {"ipo": ipo, "today": state["today"]})
                for ipo in state["ipos"]] or "chair"

    def chair(state: State):
        ranked = sorted(state.get("evaluations", []), key=lambda e: (-e.score, e.ipo.name))
        pick = next((e for e in ranked if e.eligible and e.score >= MIN_SCORE), None)
        case_for = counter = None
        if pick:
            emit(type="chair", status="working")
            try:
                debate = brain.debate(pick)
                case_for, counter = debate.case_for, debate.case_against
            except Exception as exc:
                counter = f"The case for and against is unavailable ({type(exc).__name__})."
        emit(type="chair", status="done")
        return {
            "report": render(state["today"], ranked, pick, counter, case_for),
            "pick": pick.ipo.name if pick else None,
            "counter": counter,
            "case_for": case_for,
        }

    main = StateGraph(State)
    main.add_node("scout", scout)
    main.add_node("evaluate", sub.compile())
    main.add_node("chair", chair)
    main.add_edge(START, "scout")
    main.add_conditional_edges("scout", dispatch, ["evaluate", "chair"])
    main.add_edge("evaluate", "chair")
    main.add_edge("chair", END)
    return main.compile()

