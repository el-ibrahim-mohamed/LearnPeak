"""
LearnPeak translation (i18n) helpers.

Usage in any page:
    from services.i18n import t
    st.title(t("feedback.title"))
    st.success(t("quiz.score", score=7, total=10))

Texts live in locales/<lang>.json as nested groups:
    {"feedback": {"title": "..."}}  ->  t("feedback.title")
"""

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


def apply_direction() -> None:
    """Inject RTL CSS when the current language is right-to-left."""
    if not is_rtl():
        return

    st.html(
        """
        <style>
        [data-testid="stAppViewContainer"] {
            direction: rtl;
        }
        [data-testid="stMarkdownContainer"],
        [data-testid="stCaptionContainer"],
        [data-testid="stHeading"] {
            text-align: right;
        }
        /* Code and math always stay left-to-right */
        code, pre, .katex {
            direction: ltr;
            unicode-bidi: isolate;
        }
        </style>
        """
    )
