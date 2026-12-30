"""Questions the agent should send back for clarification instead of answering.

Added in round 2 after the round-1 sealed set showed the reranker answering
"How long does it take?" and "What is the warranty ... and how long do refunds take?"
from a single section. Word lists were built from the dev set and the round-1
failures only; see docs/FAILURES.md.
"""
import re

from .retrieval import STOP, tokens

# Words that say what kind of thing is asked about (time, money, permission) but not
# which policy. A question made only of these, plus stop words, has no topic.
GENERIC = set("""
it this that thing one cost costs price fee fees charge charged charges expensive free time limit day days week
deadline change changed changing done do work works working possible okay fine covered
""".split())
SPLIT = re.compile(r"\s*(?:,\s*and\s+|\band also\b|\band\b|;|,)\s*", re.I)


def vague(question: str) -> bool:
    """True when nothing in the question names a policy or product topic."""
    words = [w for w in re.findall(r"[a-z]{2,}", question.lower()) if w not in STOP]
    return all(w in GENERIC for w in words)


TOPIC_COVERAGE = 0.5  # chosen on the dev set
MIN_PART_WORDS = 1    # chosen on the dev set: content words a part needs to count as a topic


def topics(question: str, index, min_coverage: float | None = None) -> list[str]:
    """Distinct help sections that different parts of the question point to.

    Each part (split on "and", commas, semicolons) must match a section on keywords
    alone with at least TOPIC_COVERAGE of its words, so loose words don't count.
    """
    min_coverage = TOPIC_COVERAGE if min_coverage is None else min_coverage
    found = []
    for part in SPLIT.split(question):
        if len(tokens(part)) < MIN_PART_WORDS:
            continue
        hits = index.search(part, k=1, mode="keyword")
        if hits and index.coverage(part, hits[0][0]) >= min_coverage:
            heading = hits[0][0].heading
            if heading not in found:
                found.append(heading)
    return found
