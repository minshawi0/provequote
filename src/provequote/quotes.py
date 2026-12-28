"""Find a quote in a text, word for word. Only typography may differ: case, spacing, curly quotes, dashes."""

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher

MIN_CHARS = 12  # a shorter quote proves nothing: "the" is on every page
_SAME = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", "−": "-", "‑": "-", "‐": "-",
                       **{c: f"^{i}" for i, c in enumerate("⁰¹²³⁴⁵⁶⁷⁸⁹")}})
_INVISIBLE = dict.fromkeys(map(ord, "\u00ad\u200b\u200c\u200d\u200e\u200f\u2060\ufeff"))


@dataclass
class QuoteMatch:
    found: bool
    context: str = ""  # the text around the quote, so that a person can see how it was meant
    nearest: str = ""  # when it was not found: the most similar sentence
    problem: str = ""


def tidy(text: str) -> str:
    text = unicodedata.normalize("NFKC", text.translate(_SAME)).translate(_SAME).translate(_INVISIBLE)
    return re.sub(r"\s+", " ", text).strip()


def _find(quote: str, text: str) -> int:
    """Position of the quote as whole words, or -1 ("is safe for all" is not in "this safe for all")."""
    left = r"(?<!\w)" if quote[0].isalnum() else ""
    right = r"(?!\w|[.,]\d)" if quote[-1].isalnum() else ""  # "costs 1" is not in "costs 1.5"
    found = re.search(left + re.escape(quote) + right, text, re.IGNORECASE)
    return found.start() if found else -1


def find_quote(quote: str, text: str, around: int = 160) -> QuoteMatch:
    quote, text = tidy(quote).strip(' "'), tidy(text)
    if len(quote) < MIN_CHARS:
        return QuoteMatch(False, problem=f"the quote is too short to prove anything (under {MIN_CHARS} characters)")
    at = _find(quote, text)
    if at >= 0:
        start, end = max(0, at - around), min(len(text), at + len(quote) + around)
        return QuoteMatch(True, context=("..." if start else "") + text[start:end] + ("..." if end < len(text) else ""))
    return QuoteMatch(False, nearest=_nearest(quote, text), problem="the quote is not on the page")


def _nearest(quote: str, text: str) -> str:
    words = set(re.findall(r"\w+", quote.lower()))
    sentences = [s[:600] for s in re.split(r"(?<=[.!?]) ", text)]
    shared = sorted(sentences, key=lambda s: -len(words & set(re.findall(r"\w+", s.lower()))))[:20]
    scored = [(SequenceMatcher(None, quote.lower(), s.lower(), autojunk=False).ratio(), s) for s in shared]
    score, best = max(scored, default=(0, ""))
    return best if score >= 0.5 else ""
