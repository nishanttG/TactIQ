"""Router LLM: question -> QueryPlan."""

from tactiq.llm.providers import structured
from tactiq.pipeline.prompts import ROUTER_SYSTEM
from tactiq.pipeline.schemas import QueryPlan, ScreenSpec
from tactiq.pipeline.state import State


def run(state: State) -> State:
    plan = structured(
        "router", QueryPlan, [("system", ROUTER_SYSTEM), ("human", state["question"])]
    )
    plan = apply_hints(plan, state)
    if plan.intent == "unsupported":
        reason = plan.unsupported_reason or "That question is outside what this assistant covers."
        return {"plan": plan, "refusal": reason}
    return {"plan": plan}


def apply_hints(plan: QueryPlan, state: State) -> QueryPlan:
    """Code-detected roles and 'replacement' wording override the router's reading."""
    if plan.intent == "unsupported":
        return plan
    screen = plan.screen or ScreenSpec()
    roles = state.get("hint_roles") or []
    target = screen.similar_to or (plan.players[0] if plan.players else None)
    target = target or state.get("hint_similar_name")
    if state.get("hint_similar") and target and plan.intent in ("screen", "scout_report"):
        plan = plan.model_copy(update={"intent": "screen", "players": [target]})
        screen = screen.model_copy(update={"similar_to": target})
    if plan.intent == "screen":
        if roles and not screen.similar_to:
            screen = screen.model_copy(update={"roles": roles, "position_group": None})
        plan = plan.model_copy(update={"screen": screen})
    return plan
