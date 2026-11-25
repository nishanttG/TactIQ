"""Input guardrails: plain Python checks, no LLM (architecture §9, P8)."""

import re

from tactiq.pipeline.state import State

MIN_LEN, MAX_LEN = 3, 500
INJECTION = re.compile(
    r"ignore (all |the )?(previous|above|prior) (instructions|prompts?)|system prompt|"
    r"you are now|developer mode|reveal your (instructions|prompt)",
    re.IGNORECASE,
)
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def run(state: State) -> State:
    question = CONTROL.sub(" ", state["question"]).strip()
    if len(question) < MIN_LEN:
        return {"question": question, "refusal": "Please ask a question about a player."}
    if len(question) > MAX_LEN:
        return {
            "question": question,
            "refusal": f"Please keep questions under {MAX_LEN} characters.",
        }
    if INJECTION.search(question):
        return {"question": question, "refusal": "I can only answer football scouting questions."}
    return {"question": question, "warnings": [], "attempts": 0}
