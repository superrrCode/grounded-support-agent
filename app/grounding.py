"""Checks a model-written answer against the passages it was given.

This is a word-level check, not proof of truth. Each sentence of the answer must
be mostly made of words from one sentence of the passages, and must agree with
that sentence about "not". It will reject some good paraphrases (those go to a
human, which is the safe direction) and can still miss subtle errors.
"""
import re

from .retrieval import tokens

MIN_SUPPORT = 0.6
NEGATION = re.compile(r"\b(not|no|never|cannot|without)\b|n't\b", re.I)
FILLER = set("yes sure hello thank thanks customer also however therefore indeed typically approximately".split())
# Phrases that point at the sources rather than claim anything about the policy.
# Added after the sealed-set LLM run (see docs/FAILURES.md): they made correct answers fail.
SOURCE_TALK = re.compile(
    r"\b(according to|as (stated|mentioned) in|based on|per)\s+(the\s+)?(information|passage|document|policy|"
    r"source|context|text)s?(\s+(provided|given|above))?(\s+in\s+the\s+\w+\s+passage)?"
    r"|\b(the|this)\s+(first|second)?\s*(passage|document)\s+(in\s+\S+\s+)?(states|says|mentions)( that)?:?"
    r"|\bin the (first|second) passage\b|\b\w+\.md\b(\s+document)?", re.I)


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])[\"']?\s+|\n+", text.strip()) if s]


def unsupported_sentence(answer: str, passages: list[str], question: str = "") -> str | None:
    """Return the first sentence the passages do not back up, or None.

    Numbers the customer gave in the question may be repeated ("for a 7000 rupee
    order"). Other question words get no free pass: echoing "VIP users get free
    shipping" from an injected question is exactly what this check must catch.
    """
    source = [s for p in passages for s in sentences(p)]
    asked = set(re.findall(r"\d+", question))
    for sentence in sentences(answer):
        words = set(tokens(SOURCE_TALK.sub(" ", sentence))) - FILLER
        if not words - asked:
            continue
        best = max(source, key=lambda s: len(words & set(tokens(s))), default="")
        if len(words & (set(tokens(best)) | asked)) / len(words) < MIN_SUPPORT:
            return sentence
        if bool(NEGATION.search(sentence)) != bool(NEGATION.search(best)):
            return sentence
    return None
