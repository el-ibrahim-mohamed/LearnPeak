"""
Pure helpers for the chat pipeline (no Streamlit imports, easy to test).
"""

import re
import unicodedata
from typing import Callable, Optional

from config import DEFAULT_PUBLISHERS

# ---------------------------------------------------------
# Text normalization
# ---------------------------------------------------------

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
# Arabic diacritics and the tatweel (ـ)
_DIACRITICS = re.compile(r"[ـً-ٰٟ]")


def normalize_text(text: str) -> str:
    """Lowercases and unifies the common ways Arabic letters and digits are typed."""
    text = _DIACRITICS.sub("", text.lower().translate(_DIGITS))
    text = re.sub(r"[أإآ]", "ا", text)
    return text.replace("ى", "ي").replace("ة", "ه")


# ---------------------------------------------------------
# Page number detection (runs on normalized text)
# ---------------------------------------------------------

_NOT_IN_WORD = r"(?<![^\W\d_])(?<!\d)"
_NO_LETTER_AFTER = r"(?![^\W\d_])"

_ARABIC_PAGE = (
    r"(?:[وف]?(?:لل|ل|(?:[بك])?(?:ال)?))"  # attached: و ف ب ك ل ال لل
    r"(?:صفحتين|صفحتي|صفحات|صفحه)"
)
_PAGE_WORD = rf"(?:{_ARABIC_PAGE}|pages?|pgs?\.?)"
_PAGE_SHORT = r"(?:p|ص)\.?"

_PREFIX = (
    rf"{_NOT_IN_WORD}(?:{_PAGE_WORD}{_NO_LETTER_AFTER}"
    rf"(?:\s*(?:رقم|number|num\.?|no\.?))?"
    rf"|{_PAGE_SHORT}{_NO_LETTER_AFTER})"
)
# No "-" here, so algebra such as "ص - 3" is not read as a page.
_SEP = r"\s*[:\.#]?\s*"
_NUM = r"(\d{1,4})(?!\d)"

_RANGE_JOIN = (
    r"\s*(?:-|–|—|to\b|through\b|الي|وحتي|حتي|لحد"
    r"|(?=ل{1,2}صفح)"  # "لصفحه": the ل stays part of the page word
    r"|ل(?=\s*\d|\s+صفح|\s+الصفح|\s*ص\s*\d|\s+ص))\s*"
)
_LIST_JOIN = r"\s*(?:,|،|&|and\b|و)\s*"

_RANGE_RE = re.compile(
    rf"{_PREFIX}{_SEP}{_NUM}{_RANGE_JOIN}(?:(?:{_PREFIX}|ص\.?){_SEP})?{_NUM}"
)
_LIST_RE = re.compile(
    rf"{_PREFIX}{_SEP}\d{{1,4}}(?!\d)"
    rf"(?:{_LIST_JOIN}(?:{_PREFIX}{_SEP})?\d{{1,4}}(?!\d))+"
)
_SINGLE_RE = re.compile(rf"{_PREFIX}{_SEP}{_NUM}")


def extract_requested_pages(query: str) -> list[int]:
    """Returns the textbook page numbers mentioned in the message (max 15)."""
    if not query:
        return []

    text = normalize_text(query)
    pages: set[int] = set()

    def valid(n: int) -> bool:
        return 1 <= n <= 1000

    for match in _RANGE_RE.finditer(text):
        start, end = sorted((int(match.group(1)), int(match.group(2))))
        if valid(start) and valid(end) and end - start <= 30:
            pages.update(range(start, end + 1))

    for match in _LIST_RE.finditer(text):
        pages.update(n for n in map(int, re.findall(r"\d+", match.group(0))) if valid(n))

    for match in _SINGLE_RE.finditer(text):
        if valid(int(match.group(1))):
            pages.add(int(match.group(1)))

    return sorted(pages)[:15]


# ---------------------------------------------------------
# Follow-up questions
# ---------------------------------------------------------

# Words that point back at something said earlier.
_REFERENCE_WORDS = set(
    normalize_text(
        "it this that them these those again more another simpler further continue "
        "ده دي دا دول كده تاني تانيه كمان اكتر اكثر ابسط كمل اكمل هذا هذه ذلك تلك "
        "اشرحها اشرحه اشرحهالي اشرحهولي وضحها وضحه فسرها فسره"
    ).split()
)
# Words that carry no topic of their own.
_FILLER_WORDS = set(
    normalize_text(
        "why how what about and so then please can you could i me my a an the in of with "
        "dont don't understand explain give example examples simply words mean again ok "
        "طب طيب يعني ليه ازاي لماذا كيف ايه ما هو هي مثال امثله اشرح اشرحلي وضح وضحلي "
        "مش فاهم فاهمه لي من فضلك لو سمحت بس و في على عن بشكل بطريقه انا اديني هات"
    ).split()
)


def is_follow_up(message: str) -> bool:
    """True when the message only makes sense together with the previous one."""
    words = re.findall(r"[\w']+", normalize_text(message or ""))
    if not words:
        return True

    has_topic = any(
        w not in _FILLER_WORDS and w not in _REFERENCE_WORDS for w in words
    )
    if not has_topic:
        return True

    return len(words) <= 6 and any(w in _REFERENCE_WORDS for w in words)


def build_search_query(user_query: str, chat_history: list[dict]) -> str:
    """
    For follow-ups ("explain it again", "اشرح تاني"), searches with the latest
    question that had a real topic, plus the new message. No extra API calls.
    """
    query = (user_query or "").strip()
    if not is_follow_up(query):
        return query

    for msg in reversed(chat_history or []):
        if msg.get("role") != "user":
            continue
        previous = (msg.get("content") or "").strip()
        if previous and not is_follow_up(previous):
            return f"{previous}\n{query}".strip()

    return query


# ---------------------------------------------------------
# Publisher choice
# ---------------------------------------------------------


def pick_publisher(
    user: Optional[dict],
    grade: Optional[str],
    subject: Optional[str],
) -> Optional[str]:
    """
    The student's preferred publisher, else the grade's default publisher.
    Only a publisher that has ingested content is returned; None means
    "do not filter by publisher".
    """
    if not grade or not subject:
        return None

    candidates = []
    # Preferences are saved for the student's own grade only.
    if user and user.get("grade") == grade:
        return (user.get("preferred_book_publishers") or {}).get(subject)
    else:
        return (DEFAULT_PUBLISHERS.get(grade, {}).get(subject))


# ---------------------------------------------------------
# Text direction
# ---------------------------------------------------------


def get_text_direction(text: str) -> str:
    """'rtl' when the prose is mostly Arabic. Math and code are ignored."""
    prose = re.sub(r"```.*?```|`[^`]*`|\$\$.*?\$\$|\$[^$\n]*\$", " ", text or "", flags=re.S)

    rtl = ltr = 0
    for char in prose:
        direction = unicodedata.bidirectional(char)
        if direction in ("R", "AL"):
            rtl += 1
        elif direction == "L":
            ltr += 1

    return "rtl" if rtl > ltr else "ltr"
