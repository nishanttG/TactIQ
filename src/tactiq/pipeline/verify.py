"""Check a writer draft before rendering (ADR 009, docs/design/03-query-pipeline.md §3)."""

import re

from tactiq.pipeline.render import REF
from tactiq.pipeline.schemas import WriterOutput

# Numbers the writer may write itself: season labels ("2024-25"), formations ("4-3-3") and the
# "per 90" in metric names.
ALLOWED = re.compile(r"\b(?:19|20)\d{2}-\d{2}\b|\b\d(?:-\d){2,3}\b|\bper 90\b", re.IGNORECASE)
DIGIT = re.compile(r"\d")
# Counts and shares written as words ("three league goals", "two-thirds of minutes"): these are
# numbers too and must come from fact references.
NUMBER_WORDS = re.compile(
    r"\b(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|"
    r"fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|a dozen|dozens of)\s+"
    r"(?:league\s+|more\s+|fewer\s+)?(?:goals?|assists?|clean sheets?|saves?|cards?|starts?|"
    r"appearances?|matches|games|shots?|penalt(?:y|ies)|minutes|interceptions?|tackles?)\b"
    r"|\b(?:half|a third|two[- ]thirds|a quarter|three[- ]quarters)\s+of\b|\btwice as\b",
    re.IGNORECASE,
)
CITE = re.compile(r"\[(e\d+)\]")
SENTENCE = re.compile(r"(?<=[.!?])\s+")


def problems_in(text: str, fact_ids: set[str], evidence_ids: set[str] | None = None) -> list[str]:
    found = [f"unknown fact {{f:{fid}}}" for fid in REF.findall(text) if fid not in fact_ids]
    found += [
        f"unknown evidence [{eid}]"
        for eid in CITE.findall(text)
        if eid not in (evidence_ids or set())
    ]
    bare = ALLOWED.sub("", CITE.sub("", REF.sub("", text)))
    if DIGIT.search(bare):
        found.append(f"number written without a fact reference in: {text!r}")
    elif NUMBER_WORDS.search(bare):
        found.append(f"number written in words instead of a fact reference in: {text!r}")
    return found


def check(
    draft: WriterOutput, fact_ids: set[str], evidence_ids: set[str] | None = None
) -> list[str]:
    texts = [draft.headline, draft.summary, *draft.strengths, *draft.concerns]
    found = [p for text in texts for p in problems_in(text, fact_ids, evidence_ids)]
    if draft.playing_style:
        found += problems_in(draft.playing_style, fact_ids, evidence_ids)
        found += [
            f"playing_style sentence without an [eN] citation: {s!r}"
            for s in SENTENCE.split(draft.playing_style)
            if s.strip() and not CITE.search(s)
        ]
    if not draft.headline.strip():
        found.append("the headline is empty")
    if not draft.summary.strip():
        found.append("the summary is empty")
    return found


def drop_bad_sentences(
    draft: WriterOutput, fact_ids: set[str], evidence_ids: set[str] | None = None
) -> tuple[WriterOutput, int]:
    """Remove sentences and bullets that still fail. Returns the cleaned draft and how many went."""
    dropped = 0

    def clean(text: str, need_cite: bool = False) -> str:
        nonlocal dropped
        kept = []
        for sentence in SENTENCE.split(text):
            if not sentence.strip():
                continue
            bad = problems_in(sentence, fact_ids, evidence_ids)
            if bad or (need_cite and not CITE.search(sentence)):
                dropped += 1
            else:
                kept.append(sentence)
        return " ".join(kept)

    def clean_list(items: list[str]) -> list[str]:
        nonlocal dropped
        out = [i for i in items if not problems_in(i, fact_ids, evidence_ids)]
        dropped += len(items) - len(out)
        return out

    cleaned = WriterOutput(
        headline=clean(draft.headline),
        summary=clean(draft.summary),
        strengths=clean_list(draft.strengths),
        concerns=clean_list(draft.concerns),
        playing_style=clean(draft.playing_style, need_cite=True),
    )
    return cleaned, dropped
