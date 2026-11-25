"""Verify the draft; route to one rewrite, then drop what still fails."""

from tactiq.pipeline import verify
from tactiq.pipeline.state import State

MAX_ATTEMPTS = 2


def run(state: State) -> State:
    fact_ids = set(state["facts"])
    evidence_ids = {p.id for p in state.get("passages", [])}
    errors = verify.check(state["draft"], fact_ids, evidence_ids)
    if not errors or state.get("attempts", 0) < MAX_ATTEMPTS:
        return {"errors": errors}
    cleaned, dropped = verify.drop_bad_sentences(state["draft"], fact_ids, evidence_ids)
    warnings = [
        *state.get("warnings", []),
        f"{dropped} sentence(s) were removed because they stated numbers not backed by the data.",
    ]
    return {"draft": cleaned, "errors": [], "warnings": warnings}


def route(state: State) -> str:
    return "rewrite" if state.get("errors") else "done"
