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


@st.cache_data(show_spinner=False)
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
        /* Prevent horizontal scrollbar while the right-docked sidebar slides out */
        [data-testid="stAppViewContainer"] {
            display: flex;
            flex-direction: row-reverse;
        }

        /* Keep the sidebar box in LTR so Streamlit's layout math stays steady,
           and slide it outward to the right when collapsing */
        [data-testid="stSidebar"] {
            flex: 0 0 auto;
            transition:
                transform 0.28s cubic-bezier(0.22, 1, 0.36, 1),
                width 0.28s cubic-bezier(0.22, 1, 0.36, 1),
                min-width 0.28s cubic-bezier(0.22, 1, 0.36, 1),
                opacity 0.2s ease;
        }

        [data-testid="stSidebar"][aria-expanded="true"] {
            transform: translateX(0);
            opacity: 1;
        }

        [data-testid="stSidebar"][aria-expanded="false"],
        [data-testid="stSidebar"][data-collapsed="true"] {
            min-width: 0 !important;
            width: 0 !important;
            transform: translateX(100%);
            opacity: 0;
            overflow: hidden !important;
            pointer-events: none;
        }

        /* Apply RTL to main content, dialogs, and text inside the sidebar */
        [data-testid="stMainBlockContainer"],
        [data-testid="stDialog"],
        [data-testid="stSidebarContent"],
        [data-testid="stTopNavPopover"] {
            direction: rtl;
        }

        /* Prevent inner sidebar content from wrapping 1 character wide during animation */


        /* Move resize handle to the inner (left) edge of the right-docked sidebar */
        /* Move the resize handle wrapper to the inner (left) edge of the sidebar */
        [data-testid="stSidebar"] div:has(> [data-testid="stSidebarResizeHandle"]) {
            left: -6px !important;
            right: auto !important;
        }

        [data-testid="stSidebar"] [data-testid="stSidebarResizeHandle"] {
            left: 0;
            right: auto;
}

        /* Inside the open sidebar (docked on the right), flip collapse arrows */
        [data-testid="stSidebarCollapseButton"] [data-testid="stIconMaterial"] {
            display: inline-block;
            transform: scaleX(-1);
        }

        /* Top header / navigation bar: mirror native outer & inner spacing */
        [data-testid="stTopNav"] {
            padding-inline: 1rem;
            padding-block: 0.2rem;
            margin-block: -0.2rem;
        }

        [data-testid="stMainMenu"] {
            margin-left: 1rem;
        }

        [data-testid="stHeader"] [data-testid="stToolbar"] {
            direction: rtl;
            width: 100%;
            box-sizing: border-box;
        }

        /* Trim wrapper spacing around the expand button so it sits naturally next to nav */
        button[data-testid="stExpandSidebarButton"] {
            margin-right: 0.125rem;
            margin-left: 0.125rem;
        }

        div:has(> button[data-testid="stExpandSidebarButton"]) {
            margin-left: 0;
            margin-right: 1rem;
        }

        /* Keep toolbar controls (Deploy, actions, MainMenu) LTR and pushed to the left */
        [data-testid="stHeader"] [data-testid="stToolbar"] > div > :last-child {
            margin-inline-start: auto;
        }

        [data-testid="stToolbarActions"],
        [data-testid="stAppDeployButton"],
        [data-testid="stMainMenu"],
        [data-testid="stButtonGroup"] {
            direction: ltr !important;
        }

        /* Reopen button (stExpandSidebarButton): on the right, pointing inward (<<) */
        [data-testid="stExpandSidebarButton"] [data-testid="stIconMaterial"] {
            display: inline-block;
            transform: scaleX(-1);
        }

        /* Lists: follow container alignment and indent from the right */
        [data-testid="stMarkdownContainer"] :is(ul, ol, li) {
            text-align: inherit;
        }
        [data-testid="stMarkdownContainer"] li {
            margin-left: 0;
            margin-right: 1.15rem;
            padding-left: 0;
            padding-right: 0.3rem;
        }
        </style>

        <script>
        (function () {
            const doc = window.parent.document;
            if (doc.__learnpeakResizeFixInstalled) return;
            doc.__learnpeakResizeFixInstalled = true;

            let active = null;

            doc.addEventListener("pointerdown", (e) => {
                const handle = e.target.closest('[data-testid="stSidebarResizeHandle"]');
                if (!handle) return;

                const sidebar = doc.querySelector('[data-testid="stSidebar"]');
                if (!sidebar) return;

                const rect = sidebar.getBoundingClientRect();
                active = {
                    sidebar,
                    startX: e.clientX,
                    startWidth: rect.width,
                    minW: 200,
                    maxW: Math.min(600, window.parent.innerWidth * 0.6),
                };

                doc.body.style.cursor = "col-resize";
                doc.body.style.userSelect = "none";
                e.preventDefault();
                e.stopPropagation();
            }, true);

            doc.addEventListener("pointermove", (e) => {
                if (!active) return;

                // Reversed delta: dragging LEFT (dx < 0) grows the right-docked sidebar
                const dx = e.clientX - active.startX;
                const nextWidth = Math.max(
                    active.minW,
                    Math.min(active.maxW, active.startWidth - dx)
                );

                active.sidebar.style.setProperty("width", `${nextWidth}px`, "important");
                active.sidebar.style.setProperty("flex-basis", `${nextWidth}px`, "important");
                e.preventDefault();
            }, true);

            const stopResize = () => {
                if (!active) return;
                active = null;
                doc.body.style.cursor = "";
                doc.body.style.userSelect = "";
            };

            doc.addEventListener("pointerup", stopResize, true);
            doc.addEventListener("pointercancel", stopResize, true);
        })();
        </script>
        """,
        unsafe_allow_javascript=True,
    )
