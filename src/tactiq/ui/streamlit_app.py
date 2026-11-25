"""Streamlit UI. Talks to the API only (docs/design/05-api-ui.md); renders a Report by intent.

Run with `make ui` (expects the API at TACTIQ_API_URL, default http://localhost:8000).
"""

import os
from typing import Any

import httpx
import pandas as pd
import streamlit as st

API_URL = os.environ.get("TACTIQ_API_URL", "http://localhost:8000").rstrip("/")
TIMEOUT = httpx.Timeout(120.0, connect=5.0)  # free-tier LLMs can take ~60 s on a cold question

INTENT_LABEL = {
    "scout_report": "Scout report",
    "comparison": "Comparison",
    "screen": "Player search",
    "unsupported": "Not supported",
}


@st.cache_data(ttl=300, show_spinner=False)
def examples() -> list[str]:
    try:
        data: list[str] = httpx.get(f"{API_URL}/examples", timeout=5).json()
        return data
    except httpx.HTTPError:
        return []


def ask(question: str) -> tuple[dict[str, Any] | None, str | None]:
    """Returns (report, error message)."""
    try:
        r = httpx.post(
            f"{API_URL}/ask",
            json={"question": question, "session_id": st.session_state.get("sid")},
            timeout=TIMEOUT,
        )
    except httpx.TimeoutException:
        return None, "The answer took too long. The free LLM tier may be busy; try again."
    except httpx.HTTPError as exc:
        return None, f"Cannot reach the API at {API_URL} ({type(exc).__name__})."
    if r.status_code != 200:
        detail = r.json().get("detail") if "json" in r.headers.get("content-type", "") else r.text
        rid = r.headers.get("x-request-id", "")
        return None, f"{detail} (request {rid})"
    report: dict[str, Any] = r.json()
    return report, None


def show_report(rep: dict[str, Any]) -> None:
    if rep.get("refusal"):
        st.warning(rep["refusal"])
        return
    st.caption(INTENT_LABEL.get(rep["intent"], rep["intent"]))
    st.subheader(rep["headline"])
    st.write(rep["summary"])

    if rep["strengths"] or rep["concerns"]:
        left, right = st.columns(2)
        with left:
            if rep["strengths"]:
                st.markdown("**Strengths**")
                st.markdown("\n".join(f"- {s}" for s in rep["strengths"]))
        with right:
            if rep["concerns"]:
                st.markdown("**Concerns**")
                st.markdown("\n".join(f"- {c}" for c in rep["concerns"]))

    if rep["playing_style"]:
        st.markdown("**Playing style**")
        st.write(rep["playing_style"])
        with st.expander(f"Evidence ({len(rep['evidence'])} passages)"):
            for e in rep["evidence"]:
                title = e.get("title") or e["url"]
                dated = f" · {e['date']}" if e.get("date") else ""
                st.markdown(f"**[{e['id']}] [{title}]({e['url']})**{dated}")
                st.caption(e["excerpt"])

    if rep["table"]:
        st.dataframe(pd.DataFrame(rep["table"]), hide_index=True, width="stretch")

    notes = [f"**Note:** {w}" for w in rep["warnings"]]
    if rep.get("coverage_note"):
        notes.append(f"**Not covered:** {rep['coverage_note']}")
    if rep.get("method_note"):
        notes.append(f"**Method:** {rep['method_note']}")
    for n in notes:
        st.caption(n)
    st.caption(
        f"Sources: {'; '.join(rep['sources'])}. Data as of {rep.get('data_as_of') or 'n/a'}. "
        "Every number is computed from the data, not written by the model."
    )


def main() -> None:
    st.set_page_config(page_title="TactIQ", page_icon="⚽", layout="wide")
    st.session_state.setdefault("history", [])
    st.session_state.setdefault("sid", os.urandom(6).hex())

    st.title("TactIQ")
    st.caption(
        "Football scouting assistant · top 5 European leagues, 2020-21 to 2025-26 · "
        "scout reports, comparisons and player searches"
    )

    with st.sidebar:
        st.markdown("**Try a question**")
        for q in examples():
            if st.button(q, width="stretch"):
                st.session_state["pending"] = q
        st.divider()
        st.caption(
            "Numbers come from FBref and Transfermarkt data; the model only writes the "
            "prose around them. Playing-style claims cite the articles shown."
        )

    question = st.chat_input("Ask about a player, a comparison or a search…")
    question = question or st.session_state.pop("pending", None)

    for past_q, past_rep in st.session_state["history"]:
        with st.chat_message("user"):
            st.write(past_q)
        with st.chat_message("assistant"):
            show_report(past_rep)

    if question:
        with st.chat_message("user"):
            st.write(question)
        with st.chat_message("assistant"):
            with st.spinner("Reading the data…"):
                rep, err = ask(question)
            if err:
                st.error(err)
            elif rep is not None:
                show_report(rep)
                st.session_state["history"].append((question, rep))


main()
