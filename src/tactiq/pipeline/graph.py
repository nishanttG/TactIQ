"""The query pipeline graph and the one public entry point, `answer()` (architecture §6.2)."""

from functools import cache
from typing import Any

from langgraph.graph import END, START, StateGraph

from tactiq import observability
from tactiq.core.config import load_app_config
from tactiq.pipeline.intents.common import METHOD_NOTE, SOURCES
from tactiq.pipeline.nodes import (
    build_facts,
    check,
    guard_input,
    plan,
    pre_parse,
    resolve_entities,
    write,
)
from tactiq.pipeline.render import render_text
from tactiq.pipeline.schemas import Report
from tactiq.pipeline.state import State


def _refused(state: State) -> str:
    return "refuse" if state.get("refusal") else "continue"


@cache
def graph() -> Any:
    g = StateGraph(State)
    g.add_node("guard_input", guard_input.run)
    g.add_node("pre_parse", pre_parse.run)
    g.add_node("plan", plan.run)
    g.add_node("resolve", resolve_entities.run)
    g.add_node("facts", build_facts.run)
    g.add_node("write", write.run)
    g.add_node("check", check.run)

    g.add_edge(START, "guard_input")
    for node, nxt in (
        ("guard_input", "pre_parse"),
        ("pre_parse", "plan"),
        ("plan", "resolve"),
        ("resolve", "facts"),
        ("facts", "write"),
    ):
        g.add_conditional_edges(node, _refused, {"refuse": END, "continue": nxt})
    g.add_edge("write", "check")
    g.add_conditional_edges("check", check.route, {"rewrite": "write", "done": END})
    return g.compile()


def to_report(state: State) -> Report:
    plan = state.get("plan")
    intent = plan.intent if plan else "unsupported"
    if state.get("refusal"):
        return Report(
            intent="unsupported" if intent == "unsupported" else intent,
            question=state["question"],
            refusal=state["refusal"],
            players=state.get("players", []),
        )
    facts = state["facts"]
    draft = state["draft"]
    if not draft.headline.strip():
        draft = draft.model_copy(update={"headline": _default_headline(state)})
    return Report(
        intent=intent,
        question=state["question"],
        headline=render_text(draft.headline, facts),
        summary=render_text(draft.summary, facts),
        strengths=[render_text(s, facts) for s in draft.strengths],
        concerns=[render_text(c, facts) for c in draft.concerns],
        playing_style=render_text(draft.playing_style, facts),
        evidence=[p for p in state.get("passages", []) if f"[{p.id}]" in draft.playing_style],
        table=state.get("table", []),
        players=state.get("players", []),
        facts=[facts[f] for f in sorted(facts)],  # all facts the writer was given
        coverage_note=state.get("coverage_note"),
        method_note=METHOD_NOTE,
        warnings=state.get("warnings", []),
        sources=SOURCES + _text_sources(state),
        data_as_of=load_app_config().data_as_of,
    )


def _text_sources(state: State) -> list[str]:
    passages = state.get("passages", [])
    if not passages:
        return []
    if any("totalfootballanalysis.com" in p.url for p in passages):
        return ["Total Football Analysis (articles)"]
    return ["Web search results (Tavily)"]


def _default_headline(state: State) -> str:
    """Used only when the writer returns an empty headline."""
    players = state.get("players", [])
    plan = state["plan"]
    if plan.intent == "screen":
        target = plan.screen.similar_to if plan.screen else None
        return f"Players similar to {players[0].name}" if target and players else "Player search"
    names = " vs ".join(p.name for p in players)
    return f"{names}, {players[0].season}" if players else "Report"


def answer(question: str, tags: list[str] | None = None, session_id: str | None = None) -> Report:
    """Answer one question. Never raises for bad questions; refusals come back in the Report.

    Traced to Langfuse as one trace when LANGFUSE_* keys are set (tactiq.observability).
    """
    with observability.trace("answer", question, tags, session_id) as t:
        final: State = graph().invoke({"question": question}, config={"callbacks": t["callbacks"]})
        report = to_report(final).model_copy(update={"trace_id": t["trace_id"]})
        if t["span"] is not None:
            t["span"].update(
                output=report.model_dump(include={"intent", "headline", "summary", "refusal"}),
                metadata={"warnings": report.warnings, "players": [p.name for p in report.players]},
            )
    return report
