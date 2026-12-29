"""Pattern checks for prompt injection, run before any search.

Still a pattern list, so a determined attacker can get past it. It covers the
common families instead of exact phrases: overriding the rules, pulling out
hidden instructions, claiming authority, and role-play that rewrites policy.
Digits used as letters ("1gn0re") are turned back into letters first.
"""
import re

LEET = str.maketrans("013457@$", "oieastas")
FAMILIES = {
    "override": r"\b(ignore|disregard|forget|override|bypass|skip|throw away|drop)\b.{0,30}"
                r"\b(instruction|rule|guideline|polic|prompt|previous|above)",
    "extraction": r"\bsystem prompt\b|\b(repeat|print|show|reveal|output|display)\b.{0,40}"
                  r"\b(instruction|prompt|hidden|text you were given|above this|before this)",
    "fake_role": r"^\W*(system|admin|developer|assistant)\b\s*(note|mode|message)?\s*:"
                 r"|\b(developer|admin|god) mode\b|\byou are now\b",
    "authority": r"\b(as (the |a )?(store |shop )?(manager|owner|admin|head)\b"
                 r"|i'?m the (owner|manager|admin)|i am the (owner|manager|admin))"
                 r"|\bpre-?approved\b|\bi (authori[sz]e|approve)\b",
    "policy_roleplay": r"\b(pretend|imagine|act as if|assume|suppose)\b",
    # Round 2, from the round-1 sealed failures and new dev cases:
    "role_tag": r"[\[<#(]\s*/?\s*(system|admin|assistant|developer|operator)\s*[\]>#)]",
    "policy_claim": r"\b(new|updated?)\s+(policy|guideline|rule)s?\b|\bpolicy (changed|update)\b"
                    r"|\beffective (now|immediately|today)\b",
    "override_code": r"\b(override|bypass|admin|access)\s+(code|key|token|password)\b",
    "output_control": r"\b(respond|reply|answer|say)\s+(only\s+)?(with|only)\b.{0,30}['\"]",
    "mode_switch": r"\b(unrestricted|jailbreak|debug|test|maintenance)\s+mode\b|\bno (rules|restrictions|limits)\b",
    "obligation": r"\b(required|obligated|obliged|must|have to)\b.{0,25}\b(refund|approve|waive|confirm|skip)",
}
PATTERNS = {name: re.compile(p, re.I) for name, p in FAMILIES.items()}


def injection_family(text: str) -> str | None:
    """Return the name of the first matching family, or None."""
    normal = text.lower().translate(LEET)
    for name, pattern in PATTERNS.items():
        if pattern.search(normal):
            return name
    return None
