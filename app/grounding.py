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
FILLER = set("yes sure hello thank thanks customer also however".split())


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+|\n+", text.strip()) if s]


def unsupported_sentence(answer: str, passages: list[str]) -> str | None:
    """Return the first sentence the passages do not back up, or None."""
    source = [s for p in passages for s in sentences(p)]
    for sentence in sentences(answer):
        words = set(tokens(sentence)) - FILLER
        if not words:
            continue
        best = max(source, key=lambda s: len(words & set(tokens(s))), default="")
        if len(words & set(tokens(best))) / len(words) < MIN_SUPPORT:
            return sentence
        if bool(NEGATION.search(sentence)) != bool(NEGATION.search(best)):
            return sentence
    return None
