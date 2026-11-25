"""Resolve player names and seasons; refuse cleanly when they are not in the data."""

from tactiq.analytics.metrics import BY_NAME
from tactiq.core.errors import EntityNotFound, SeasonUnavailable
from tactiq.pipeline.data import store
from tactiq.pipeline.resolve import check_seasons, default_season, resolve_player
from tactiq.pipeline.schemas import ResolvedPlayer
from tactiq.pipeline.state import State

MAX_PLAYERS = {"scout_report": 1, "comparison": 3, "screen": 1}


def run(state: State) -> State:
    plan = state["plan"]
    data = store()
    latest = data.seasons[-1]
    try:
        seasons = state.get("seasons") or plan.seasons
        check_seasons(seasons, data.seasons)

        names = list(plan.players)
        if plan.intent == "screen" and plan.screen and plan.screen.similar_to:
            names = [plan.screen.similar_to]
        elif plan.intent == "screen":
            names = []
        if plan.intent == "comparison" and len(names) < 2:
            return {"refusal": "Name two or three players to compare."}
        if plan.intent == "scout_report" and not names:
            return {"refusal": "Which player should the report be about?"}
        names = names[: MAX_PLAYERS[plan.intent]]

        players = []
        for i, name in enumerate(names, start=1):
            match = resolve_player(name, data)
            available = data.player_seasons(match.player_id)
            if seasons:
                season = seasons[min(i - 1, len(seasons) - 1)]
                if season not in available:
                    raise SeasonUnavailable(
                        f"{match.name} has no league minutes in {season} in the data. "
                        f"Seasons with minutes: {', '.join(available) or 'none'}."
                    )
            else:
                regular = plan.intent == "screen"  # a replacement target needs a full season
                season = default_season(match.player_id, data, regular=regular)
            players.append(
                ResolvedPlayer(
                    player_id=match.player_id, name=match.name, season=season, slot=f"p{i}"
                )
            )
    except (EntityNotFound, SeasonUnavailable) as exc:
        return {"refusal": str(exc)}

    if plan.screen and plan.screen.metric and plan.screen.metric not in BY_NAME:
        return {
            "refusal": f"I don't have a metric called {plan.screen.metric!r}. "
            f"Available: {', '.join(sorted(BY_NAME))}."
        }

    similar = plan.screen is not None and plan.screen.similar_to is not None
    screen_season = latest if similar else (seasons[0] if seasons else latest)
    return {"players": players, "seasons": seasons, "screen_season": screen_season}
