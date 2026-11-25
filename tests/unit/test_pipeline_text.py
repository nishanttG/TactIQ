import pytest

from tactiq.core.errors import SeasonUnavailable
from tactiq.pipeline.nodes.plan import apply_hints
from tactiq.pipeline.nodes.pre_parse import roles_in, similar_name
from tactiq.pipeline.render import euros, ordinal, rating, render_fact, render_text
from tactiq.pipeline.resolve import seasons_in
from tactiq.pipeline.schemas import Fact, QueryPlan, ScreenSpec, WriterOutput
from tactiq.pipeline.verify import check, drop_bad_sentences, problems_in

FACTS = {
    "p1.goals_p90": Fact(id="p1.goals_p90", label="Goals per 90", value=0.5, unit="per90"),
    "p1.goals_p90.pct": Fact(
        id="p1.goals_p90.pct",
        label="pct",
        value=91.4,
        unit="percentile",
        pool="strikers",
        higher_is_better=True,
    ),
    "p1.fouls_p90.pct": Fact(
        id="p1.fouls_p90.pct",
        label="pct",
        value=9.0,
        unit="percentile",
        pool="strikers",
        higher_is_better=False,
    ),
    "p1.value": Fact(id="p1.value", label="Value", value=45_000_000, unit="eur"),
}


@pytest.mark.parametrize(
    ("n", "s"), [(1, "1st"), (2, "2nd"), (3, "3rd"), (11, "11th"), (22, "22nd"), (100, "100th")]
)
def test_ordinal(n: int, s: str) -> None:
    assert ordinal(n) == s


@pytest.mark.parametrize(
    ("v", "s"), [(45_000_000, "€45M"), (7_500_000, "€7.5M"), (800_000, "€800K"), (5_000_000, "€5M")]
)
def test_euros(v: float, s: str) -> None:
    assert euros(v) == s


def test_render_text_and_doubled_units() -> None:
    text = "Scores {f:p1.goals_p90} per 90 ({f:p1.goals_p90.pct} percentile), worth {f:p1.value}."
    assert render_text(text, FACTS) == (
        "Scores 0.50 per 90 (91st percentile among strikers), worth €45M."
    )


def test_rating_is_direction_aware() -> None:
    assert rating(FACTS["p1.goals_p90.pct"]) == "strong"
    assert rating(FACTS["p1.fouls_p90.pct"]) == "strong"  # few fouls is good
    assert rating(FACTS["p1.value"]) is None


def test_render_missing_value() -> None:
    assert render_fact(Fact(id="x", label="x", value=float("nan"), unit="per90")) == "n/a"


@pytest.mark.parametrize(
    ("text", "ok"),
    [
        ("He scores often ({f:p1.goals_p90}).", True),
        ("Goals per 90 in 2024-25 in a 4-3-3.", True),
        ("He scored 22 goals.", False),
        ("He played 97.4% of minutes.", False),
        ("Unknown {f:p9.goals}.", False),
    ],
)
def test_verify(text: str, ok: bool) -> None:
    assert (not problems_in(text, set(FACTS))) is ok


def test_empty_headline_is_a_problem_and_bad_sentences_drop() -> None:
    draft = WriterOutput(
        headline="",
        summary="Good finisher. He scored 22 goals.",
        strengths=["Fast", "Scored 9 headers"],
        concerns=[],
    )
    assert "the headline is empty" in check(draft, set(FACTS))
    cleaned, dropped = drop_bad_sentences(draft, set(FACTS))
    assert cleaned.summary == "Good finisher."
    assert cleaned.strengths == ["Fast"]
    assert dropped == 2


def test_seasons_in() -> None:
    assert seasons_in("Salah 2024-25 vs 2023/24", "2025-26") == ["2024-25", "2023-24"]
    assert seasons_in("How was he last season?", "2025-26") == ["2025-26"]
    assert seasons_in("Haaland stats", "2025-26") == []
    with pytest.raises(SeasonUnavailable, match="2026-27"):
        seasons_in("How is he doing this season?", "2025-26")


def test_roles_and_similar_name() -> None:
    assert roles_in("U23 centre-backs and full-backs in Serie A") == ["CB", "FB"]
    assert roles_in("best strikers") == ["ST"]
    assert similar_name("Find a replacement for Rodri under 26") == "Rodri"
    assert similar_name("players similar to Virgil van Dijk") == "Virgil van Dijk"
    assert similar_name("who scored most goals") is None


def test_apply_hints_turns_replacement_into_similarity_screen() -> None:
    plan = QueryPlan(intent="screen", screen=ScreenSpec(position_group="MF", max_age=25))
    state = {"hint_similar": True, "hint_similar_name": "Rodri", "hint_roles": []}
    out = apply_hints(plan, state)  # type: ignore[arg-type]
    assert out.intent == "screen"
    assert out.screen is not None and out.screen.similar_to == "Rodri"
    assert out.players == ["Rodri"]


def test_apply_hints_sets_roles_for_plain_screens() -> None:
    plan = QueryPlan(intent="screen", screen=ScreenSpec(position_group="DF"))
    out = apply_hints(plan, {"hint_roles": ["CB"], "hint_similar": False})  # type: ignore[arg-type]
    assert out.screen is not None and out.screen.roles == ["CB"]
    assert out.screen.position_group is None


@pytest.mark.parametrize(
    ("text", "flagged"),
    [
        ("He scored three league goals and one assist.", True),
        ("He played half of the possible minutes.", True),
        ("One of the best centre-backs in the league.", False),
        ("A three-man midfield suits him.", False),
    ],
)
def test_number_words_are_numbers(text: str, flagged: bool) -> None:
    assert bool(problems_in(text, set())) is flagged
