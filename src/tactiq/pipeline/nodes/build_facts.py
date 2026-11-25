"""Run the intent handler to build the FactSet and the report table. No LLM."""

from tactiq.core.errors import EntityNotFound
from tactiq.pipeline.data import store
from tactiq.pipeline.intents import handlers
from tactiq.pipeline.schemas import ScreenSpec
from tactiq.pipeline.state import State


def run(state: State) -> State:
    plan = state["plan"]
    data = store()
    players = state.get("players", [])
    try:
        if plan.intent == "scout_report":
            evidence = handlers.scout_report(data, players)
        elif plan.intent == "comparison":
            evidence = handlers.comparison(data, players)
        else:
            evidence = handlers.screen(
                data, plan.screen or ScreenSpec(), state["screen_season"], players
            )
    except EntityNotFound as exc:
        return {"refusal": str(exc)}

    group = None
    if players:
        group = str(data.row(players[0].player_id, players[0].season)["position_group"])
    return {
        "facts": evidence.facts,
        "table": evidence.table,
        "coverage_note": evidence.coverage_note,
        "passages": evidence.passages,
        "position_group": group,
        "warnings": state.get("warnings", []) + evidence.warnings,
    }
