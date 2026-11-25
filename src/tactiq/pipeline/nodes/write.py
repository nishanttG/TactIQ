"""Writer LLM: narrative around fact references (ADR 009)."""

from tactiq.llm.providers import structured
from tactiq.pipeline.prompts import WRITER_SYSTEM, writer_user
from tactiq.pipeline.render import fact_list_for_prompt
from tactiq.pipeline.schemas import WriterOutput
from tactiq.pipeline.state import State


def run(state: State) -> State:
    user = writer_user(
        state["question"],
        state["plan"].intent,
        fact_list_for_prompt(state["facts"]),
        state.get("coverage_note"),
        state.get("position_group"),
        state.get("errors"),
        state.get("passages"),
    )
    draft = structured("writer", WriterOutput, [("system", WRITER_SYSTEM), ("human", user)])
    return {"draft": draft, "attempts": state.get("attempts", 0) + 1}
