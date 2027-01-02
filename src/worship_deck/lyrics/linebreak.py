"""Phrase-aware re-breaking of transcribed lyric lines (#126).

The worship/고백 lyric banners are fixed-width autoshrink boxes and ``chunk()`` groups
lines 2-per-slide with no notion of fit, so over-long transcribed lines render small and
cramped. ``rebreak()`` runs inside ``transcribe()`` — after the gasazip lookup, before
results are persisted for review — splitting over-long lines at their spaces into even parts.
(It used to fill each part to the cap, which left the last word alone on a slide: "…당신은 정의의 /
아들", 2027-01-03.)
A local model used to pick musical-phrase boundaries here; it was dropped with the rest
of the Ollama path (#213) — an untimed model call on every assemble for a split the
operator can drag in review, and canonical gasazip lines rarely exceed the cap anyway. Repeated phrases/lines stay verbatim — the operator reads
slides against the sheet while labeling sections, and ``… X N`` marks read worse than the
repeat itself (2026-07-16 review).

Fit model (same glyph-advance model as keynote/build.py, #115): measured on master.key,
the worship (slide 8) and 고백 (slide 60) lyric banners are identical — on-canvas text
item 1763pt wide, base font 87pt — so one constant serves both. Full width holds
1763/(87*0.83) ≈ 24 Hangul chars, but full-width lines read congested (the 2026-06-07
deck's slide-8 defect line is exactly 24 chars; the template's own comfortable lines run
≤21), so the cap applies a 0.92 fill.
"""

from __future__ import annotations

import re

_LYRIC_BOX_W = 1763  # pt — lyric banner text-item width (master.key slides 8 and 60)
_LYRIC_FONT = 87  # pt — its base font
_CHAR_W_KO = 0.83  # avg Hangul glyph advance / font — matches keynote/build.py (#115)
_FILL = 0.92  # headroom below the geometric maximum; see module docstring
MAX_CHARS = int(_LYRIC_BOX_W * _FILL / (_LYRIC_FONT * _CHAR_W_KO))  # 22


# Costs of where a part ends, in squared characters (the unit of unevenness below).
_MID_PHRASE = 200  # on "…의/을/를", which belongs with the next word
_PHRASE_END = -100  # on a verb ending ("…하며", "…되리"), where a phrase usually closes
_PHRASE_END_RE = re.compile(r".(?:며|고|네|라|리|니|까지)$")
_NOT_VERBS = {"우리", "소리", "나라"}


def dangling(line: str) -> bool:
    """Does the line stop on a possessive ("당신은 정의의"), cut off from the word it modifies?"""
    last = line.split()[-1] if line.split() else ""
    return len(last) > 1 and last.endswith("의")


def _end_cost(part: str) -> int:
    last = part.split()[-1]
    if len(last) > 1 and last[-1] in "의을를":
        return _MID_PHRASE
    return _PHRASE_END if _PHRASE_END_RE.search(last) and last not in _NOT_VERBS else 0


def _split_at_space(line: str, max_chars: int) -> list[str]:
    """Split at spaces into the fewest parts that fit ``max_chars``, as even in length as possible.

    Lyric lines are mostly two balanced phrases, so the even split usually lands between them, and
    ``_end_cost`` nudges it off particles and onto verb endings. On
    a tie the earlier break wins ("영원한 생명 말씀 / 당신은 예수 그리스도 주"). A single overlong word
    stays whole and autoshrinks slightly.
    """
    words = line.split()
    # best[i]: ((number of parts, unevenness), parts) for words[i:]
    best: list[tuple[tuple[int, int], list[str]]] = [((0, 0), [])] * (len(words) + 1)
    for i in range(len(words) - 1, -1, -1):
        options = []
        for j in range(i + 1, len(words) + 1):
            part = " ".join(words[i:j])
            if len(part) > max_chars and j > i + 1:
                break
            (n, cost), rest = best[j]
            cost += len(part) ** 2 + (_end_cost(part) if rest else 0)
            options.append(((n + 1, cost), [part, *rest]))
        best[i] = min(options, key=lambda o: o[0])
    return best[0][1]


def rebreak(lines: list[str], *, max_chars: int = MAX_CHARS) -> list[str]:
    """Split over-long lyric lines so each fits the banner.

    Blank lines (stanza breaks, the ``chunk()`` convention) pass through untouched, as do
    lines already within ``max_chars``. Pure and I/O-free.
    """
    out: list[str] = []
    for line in lines:
        cleaned = line.strip()
        if len(cleaned) > max_chars:
            out.extend(_split_at_space(cleaned, max_chars))
        else:
            out.append(cleaned)
    return out
