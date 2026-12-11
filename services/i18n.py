"""
LearnPeak translation (i18n) helpers.

Usage in any page:
    from services.i18n import t
    st.title(t("feedback.title"))
    st.success(t("quiz.score", score=7, total=10))

Texts live in locales/<lang>.json as nested groups:
    {"feedback": {"title": "..."}}  ->  t("feedback.title")
"""

import functools
import json
import logging
from pathlib import Path

import streamlit as st

logger = logging.getLogger(__name__)

# ==========================================
# LANGUAGES CONFIG
# ==========================================

# "name" is written in the language itself (shown in the language selector).
LANGUAGES = {
    "ar": {"name": "العربية", "dir": "rtl"},
    "en": {"name": "English", "dir": "ltr"},
}

DEFAULT_LANG = "ar"  # Primary language (required by the competition)
FALLBACK_LANG = "en"  # Used when a key is missing in the current language

LANG_STATE_KEY = "app_lang"
PSEUDO_STATE_KEY = "i18n_pseudo"  # Debug mode: wraps every translated text in ⟦ ⟧

LOCALES_DIR = Path(__file__).resolve().parent.parent / "locales"


# ==========================================
# LOADING
# ==========================================


@st.cache_resource(show_spinner=False)
def _load_catalogs() -> dict:
    """Load every locales/<lang>.json once per server process."""
    catalogs = {}
    for code in LANGUAGES:
        path = LOCALES_DIR / f"{code}.json"
        try:
            catalogs[code] = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            logger.error("[i18n] Missing locale file: %s", path)
            catalogs[code] = {}
    return catalogs


def _lookup(catalog: dict, key: str) -> str | None:
    """Follow a dotted key ("feedback.cards.bugs") through nested dicts."""
    node = catalog
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node if isinstance(node, str) else None


class _SafeParams(dict):
    """Leaves unknown placeholders as-is ("{score}") instead of crashing."""

    def __missing__(self, name):
        return "{" + name + "}"


# ==========================================
# PUBLIC API
# ==========================================


def get_lang() -> str:
    """Current UI language code ("ar" / "en")."""
    lang = st.session_state.get(LANG_STATE_KEY, DEFAULT_LANG)
    return lang if lang in LANGUAGES else DEFAULT_LANG


def is_rtl(lang: str | None = None) -> bool:
    return LANGUAGES[lang or get_lang()]["dir"] == "rtl"


def t(key: str, **params) -> str:
    """
    Translate a key into the current language.

    Fallback chain: current language -> English -> the key itself.
    Params fill named placeholders: t("quiz.score", score=7) with
    "You got {score}" -> "You got 7". Text that itself needs translating
    is passed already translated: t("x", subject=t("subjects.math")).
    """
    catalogs = _load_catalogs()
    lang = get_lang()

    text = _lookup(catalogs.get(lang, {}), key)
    if text is None:
        text = _lookup(catalogs.get(FALLBACK_LANG, {}), key)
        logger.warning("[i18n] Missing '%s' in '%s'", key, lang)
    if text is None:
        logger.warning("[i18n] Unknown key '%s'", key)
        text = key

    if params:
        text = text.format_map(_SafeParams(params))

    if st.session_state.get(PSEUDO_STATE_KEY):
        text = f"⟦{text}⟧"

    return text


def init_language(user: dict | None = None) -> None:
    """
    Set app_lang once per session: default Arabic, overwritten by the
    logged-in user's saved preference.
    """
    if LANG_STATE_KEY not in st.session_state:
        st.session_state[LANG_STATE_KEY] = DEFAULT_LANG

    # Apply the user's saved language once, right after they are restored/logged in
    if user and not st.session_state.get("_user_lang_applied"):
        user_lang = user.get("language")
        if user_lang in LANGUAGES:
            st.session_state[LANG_STATE_KEY] = user_lang
        st.session_state["_user_lang_applied"] = True


# Text elements that accept `text_alignment`. In RTL their default becomes "right";
# an explicit text_alignment="left"/"center"/... passed by the page always wins.
_ALIGNABLE = ("title", "header", "subheader", "markdown", "caption", "text")
_PATCH_FLAG = "_learnpeak_rtl_alignment_patched"


def _install_rtl_default_alignment() -> None:
    """
    Make "right" the default text_alignment while the UI is RTL.

    Streamlit sends text-align: left for the default AND for an explicit "left",
    so CSS cannot tell them apart. Here we can: a call without text_alignment gets
    "right" in RTL, a call with text_alignment keeps exactly what the page asked for.
    Installed once per server process; is_rtl() is checked on every call, so it
    follows each session's own language.
    """
    if getattr(st, _PATCH_FLAG, False):
        return

    from streamlit.delta_generator import DeltaGenerator

    def with_rtl_default(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            if "text_alignment" not in kwargs and is_rtl():
                kwargs["text_alignment"] = "right"
            return func(*args, **kwargs)

        return wrapper

    for name in _ALIGNABLE:
        original = getattr(DeltaGenerator, name, None)
        if original is None:
            continue
        # `st.title` etc. are bound to the main DeltaGenerator when streamlit is
        # imported, so both the class and the module-level names are replaced.
        main_dg = getattr(st, name).__self__
        setattr(DeltaGenerator, name, with_rtl_default(original))
        setattr(st, name, getattr(main_dg, name))

    setattr(st, _PATCH_FLAG, True)


def apply_direction() -> None:
    """Inject RTL CSS and the RTL default text alignment (when the language is RTL)."""
    _install_rtl_default_alignment()

    if not is_rtl():
        return

    st.html(
        """
        <style>
        [data-testid="stAppViewContainer"] {
            direction: rtl;
        }

        /* Lists: Streamlit hardcodes text-align: left on them, so the bullet sat on
           the right while the text stayed on the left. Follow the container's
           alignment (right by default, or whatever text_alignment asked for). */
        [data-testid="stMarkdownContainer"] :is(ul, ol, li) {
            text-align: inherit;
        }
        /* Streamlit indents list items with a physical margin-left/padding-left
           (also what makes nested lists indent); mirror it so the marker has room
           on the right and nested lists indent from the right. */
        [data-testid="stMarkdownContainer"] li {
            margin-left: 0;
            margin-right: 1.15rem;
            padding-left: 0;
            padding-right: 0.3rem;
        }

        /* Header: Streamlit spaces the toolbar with physical margins that do not
           flip in RTL (buttons ended up 2px from the screen edge). Mirror them. */
        [data-testid="stToolbar"] div:has(> [data-testid="stToolbarActions"]) {
            margin-left: 16px;
            margin-right: auto;
        }
        [data-testid="stToolbar"] div:has(> [data-testid="stExpandSidebarButton"]) {
            margin-left: 0;
            margin-right: 16px;
        }
        [data-testid="stTopNav"] div:has(> [data-testid="stTopNavLinkContainer"]) {
            margin-right: 0;
            margin-left: 4px;
        }

        /* Code and math always stay left-to-right */
        code, pre, .katex {
            direction: ltr;
            unicode-bidi: isolate;
        }
        </style>
        """
    )
