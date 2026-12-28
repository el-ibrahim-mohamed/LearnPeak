import streamlit as st
import re
from datetime import datetime
from itertools import count
from services.rag.chat_service import ChatService
from services.rag.chat_state import open_chat, reset_page_memory, start_new_chat
from services.rag.helpers import (
    build_search_query,
    extract_requested_pages,
    get_text_direction,
    pick_publisher,
)
from typing import Optional
from config import *
from services.cache_funcs import *
from services.i18n import t

# Set page config
st.set_page_config(
    page_title=t("chat.page_title"),
    page_icon="static/mountain_logo.png",
    layout="centered",
    initial_sidebar_state="auto",
)

user: dict = st.session_state.get("user", {})

# Loading the RAG system
st.sidebar.title(t("chat.rag.sidebar_title"))
with st.spinner(t("chat.rag.loading_system"), show_time=True):
    # with st.spinner(t("chat.rag.importing_services")):
    from qdrant_client.models import (
        Filter,
        FieldCondition,
        MatchAny,
    )

    # Initialize Services
    rag_service = get_rag_service(with_embeddings=True)


def extract_questions_from_page(page_text: str) -> list[str]:
    """
    Extracts individual questions from a questions-page OCR text cleanly and deterministically.
    """
    if not page_text or not page_text.strip():
        return []

    text = page_text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    text = re.sub(r"\r\n?", "\n", text)

    text = re.sub(r"(?<!^)\s+(#{1,6}\s+)", r"\n\1", text)

    text = re.sub(r"\\ti\s*\n\s*mes", r"\\times", text)
    text = re.sub(r"\{\s*\n\s*\}", "{}", text)
    text = re.sub(r"([A-Za-z0-9+\-=])\s*\n\s*\}", r"\1}", text)
    text = re.sub(r"\]\s*\n\s*\^", r"]^", text)

    heading_start_re = re.compile(r"^\s*#{1,6}\s+")
    question_start_re = re.compile(
        r"^\s*(?:[-*]\s+)?(?:"
        r"(?:q|question|س|سؤال)\s*\d+\s*[:\.\)\-]?\s*|"
        r"\(\s*\d{1,3}\s*\)\s*|"
        r"\d{1,3}[\.\-:)]\s+"
        r")"
    )
    option_line_re = re.compile(
        r"^\s*(?:" r"[\(\[]?[a-dA-Dأ-د][\)\.\:]\s+|" r"\([^)]*\s+-\s+[^)]*\)" r")"
    )
    inline_subitem_re = re.compile(r"(?:^|\s*\|\s*|\s+)(\d{1,2})\s+(?=\$\$)")
    paren_item_re = re.compile(r"(?:^|(?<=\s))(?:[-*]\s*)?\(\s*\d{1,3}\s*\)")
    table_row_re = re.compile(r"^\s*\|.*\|\s*$")
    table_sep_re = re.compile(r"^\s*\|[\s:\-_|]+\|\s*$")

    raw_lines = [line.strip() for line in text.split("\n")]
    lines: list[str] = []
    for line in raw_lines:
        if (
            lines
            and table_row_re.match(line)
            and not table_sep_re.match(line)
            and lines[-1]
            and not table_row_re.match(lines[-1])
            and not table_sep_re.match(lines[-1])
            and re.search(r"(?:\.{2,}|…+|\|)\s*$", lines[-1])
        ):
            lines[-1] = f"{lines[-1]} {line}".strip()
        else:
            lines.append(line)

    questions: list[str] = []
    current_parts: list[str] = []
    in_options = False

    def has_open_math() -> bool:
        joined = " ".join(current_parts)
        return joined.count("$$") % 2 == 1

    def flush_current():
        nonlocal current_parts, in_options
        if not current_parts:
            in_options = False
            return
        merged = " ".join(part for part in current_parts if part).strip()
        merged = re.sub(r"\s{2,}", " ", merged)
        merged = re.sub(r"\${3,}", "$$", merged)
        current_parts = []
        in_options = False
        if merged:
            questions.append(merged)

    for line in lines:
        if not line:
            if current_parts and not in_options and not has_open_math():
                prev_joined = " ".join(current_parts)
                if re.search(r"(?:[?؟]|\(\s*\)|_{2,}|\.{3,}|…+)\s*$", prev_joined):
                    flush_current()
            continue

        if table_row_re.match(line):
            flush_current()
            if table_sep_re.match(line):
                continue
            cells = [c.strip() for c in line.strip("|").split("|")]
            non_empty_cells = [c for c in cells if c]
            if non_empty_cells:
                questions.append(" | ".join(non_empty_cells))
            continue

        if has_open_math():
            current_parts.append(line)
            continue

        if heading_start_re.match(line):
            flush_current()
            current_parts = [line]
            continue

        if "|" in line and "$$" in line:
            flush_current()
            for part in line.split("|"):
                part = part.strip()
                if part:
                    questions.append(re.sub(r"\${3,}", "$$", part))
            continue

        paren_matches = list(paren_item_re.finditer(line))
        if len(paren_matches) > 1:
            flush_current()
            for idx, m in enumerate(paren_matches):
                start = m.start()
                end = (
                    paren_matches[idx + 1].start()
                    if idx + 1 < len(paren_matches)
                    else len(line)
                )
                item_str = line[start:end].strip()
                if item_str:
                    questions.append(item_str)
            continue

        if "$$" in line and re.search(r"(?:^|\s)\d{1,2}\s+\$\$", line):
            flush_current()
            split_math = inline_subitem_re.sub(r"\n\1 $$", line)
            for part in split_math.split("\n"):
                part = part.strip()
                if part:
                    questions.append(re.sub(r"\${3,}", "$$", part))
            continue

        if option_line_re.match(line):
            in_options = True
            current_parts.append(line)
            continue

        if question_start_re.match(line):
            flush_current()
            current_parts = [line]
            continue

        if in_options or re.match(r"^\([^)]+\)$", line):
            current_parts.append(line)
            continue

        if current_parts:
            prev_joined = " ".join(current_parts)
            if (
                re.search(r"(?:[?؟]|_{3,}|\.{3,}|…+)\s*$", prev_joined)
                and len(line) >= 8
            ):
                flush_current()
                current_parts = [line]
                continue

        current_parts.append(line)

    flush_current()

    seen = set()
    unique_questions: list[str] = []
    for q in questions:
        key = re.sub(r"\W+", "", q.lower())
        if key and key not in seen:
            seen.add(key)
            unique_questions.append(q)

    return unique_questions


if user and user.get("uid"):
    chat_service = ChatService(st.session_state.get("root_ref"), user["uid"])


class GuestChatLogger:
    """Logs guest conversations under the `guest_chats` node in Firebase Realtime DB."""

    def __init__(self, root_ref):
        self.root_ref = root_ref

    @property
    def _guest_chats_ref(self):
        if self.root_ref is None:
            return None
        return self.root_ref.child("guest_chats")

    def create_chat(
        self, filters: Optional[dict] = None, language: Optional[str] = None
    ) -> Optional[str]:
        ref = self._guest_chats_ref
        if ref is None:
            return None
        try:
            now = datetime.now().isoformat()
            new_ref = ref.push(
                {
                    "title": "Guest Chat",
                    "created_at": now,
                    "updated_at": now,
                    "language": language,
                    "filters": filters or {},
                }
            )
            return new_ref.key
        except Exception as e:
            print(f"[GuestChatLogger] Failed to create guest chat: {e}")
            return None

    def save_message(
        self,
        chat_id: str,
        user_prompt: str,
        user_timestamp: str,
        ai_response: str,
        user_files: Optional[list] = None,
        thoughts: Optional[str] = None,
        error: Optional[dict] = None,
        filters: Optional[dict] = None,
        title: Optional[str] = None,
    ) -> None:
        ref = self._guest_chats_ref
        if ref is None or not chat_id:
            return
        try:
            chat_ref = ref.child(chat_id)
            messages_ref = chat_ref.child("messages")
            now = datetime.now().isoformat()

            user_msg = {
                "role": "user",
                "content": user_prompt,
                "timestamp": user_timestamp,
            }
            if user_files:
                user_msg["files"] = user_files
            messages_ref.push(user_msg)

            ai_msg = {
                "role": "assistant",
                "content": ai_response,
                "timestamp": now,
            }
            if thoughts:
                ai_msg["thoughts"] = thoughts
            if error:
                ai_msg["error"] = error
            messages_ref.push(ai_msg)

            meta_updates = {"updated_at": now}
            if filters is not None:
                meta_updates["filters"] = filters
            if title:
                meta_updates["title"] = title
            chat_ref.update(meta_updates)
        except Exception as e:
            print(f"[GuestChatLogger] Failed to save guest message: {e}")


guest_chat_logger = GuestChatLogger(st.session_state.get("root_ref"))


if "sidebar_update_key" not in st.session_state:
    st.session_state["sidebar_update_key"] = 0
if "messages_data" not in st.session_state:
    st.session_state["messages_data"] = []

if "carried_over_pages" not in st.session_state:
    reset_page_memory()


def get_target_publisher(grade: str, subject: str) -> Optional[str]:
    return pick_publisher(user, grade, subject)


def get_textbook_page(page_num: int):
    """
    Call this function whenever the user explicitly or implicitly mentions a textbook page
    number (e.g., 'page 15', 'what's on page 40', 'solve page 12') and that page content
    is not present in the currently loaded textbook sources or mentioned pages. This will
    fetch the missing page dynamically from the database using active filters.
    """
    print(f"GEMINI CALLED PAGE {page_num}")
    active_pages = st.session_state.get("carried_over_pages", [])

    grade = st.session_state.get("filter_grade")
    subject_code = st.session_state.get("filter_subject_code")
    category = st.session_state.get("filter_category_code") or "external_book"

    publisher = (
        "moe"
        if category == "assessments_book"
        else get_target_publisher(grade, subject_code)
    )

    return rag_service.get_textbook_page(
        page_num=page_num,
        grade=grade,
        subject=subject_code,
        category=category,
        book_publisher=publisher,
        active_pages=active_pages,
    )


# --- Sidebar Chats Functions ---
@st.cache_data(ttl=3600, show_spinner=False)
def get_cached_chats(user_uid: str):
    return chat_service.get_chats(user_uid)


def clear_cached_chats():
    get_cached_chats.clear()
    st.session_state["chats"] = None


def update_local_chat_title(chat_id: str, new_title: str):
    chats = st.session_state.get("chats")
    if isinstance(chats, list):
        for item in chats:
            if item.get("id") == chat_id:
                item["title"] = new_title
                break


@st.dialog(t("chat.sidebar.rename_dialog_title"))
def rename_chat(chat_id: str, current_title: str, counter: int):
    with st.form(
        key=f"rename_chat_form_{chat_id}_{counter}", border=False, clear_on_submit=False
    ):
        new_chat_title = st.text_input(
            t("chat.sidebar.rename_label"),
            value=current_title,
            icon="✍️",
            label_visibility="collapsed",
        )
        col_save, col_cancel = st.columns(2, wrap=False)
        submitted = col_save.form_submit_button(
            t("chat.sidebar.save_btn"), type="primary", use_container_width=True
        )
        cancelled = col_cancel.form_submit_button(
            t("chat.sidebar.cancel_btn"), use_container_width=True
        )

    if cancelled:
        st.rerun()

    if submitted:
        cleaned_title = new_chat_title.strip()
        if not cleaned_title:
            st.warning(t("chat.sidebar.empty_name_warning"))
            return

        if cleaned_title != current_title:
            chat_service.update_title(chat_id, cleaned_title)
            update_local_chat_title(chat_id, cleaned_title)
            get_cached_chats.clear()
            st.session_state["sidebar_update_key"] = (
                st.session_state.get("sidebar_update_key", 0) + 1
            )

        st.rerun()


def close_popover(key: str):
    st.session_state[key] = False


@st.fragment
def render_sidebar_chats():
    if user:
        if st.session_state.get("chats") is None:
            st.session_state["chats"] = get_cached_chats(user["uid"])

        chats = st.session_state.get("chats") or []

        if chats:
            counter = st.session_state.get("sidebar_update_key", 0)
            for chat in chats:
                with st.container(
                    border=False,
                    horizontal=True,
                    vertical_alignment="center",
                    wrap=False,
                    gap="xsmall",
                ):
                    if st.button(
                        chat["title"],
                        key=f"chat_{chat['id']}_{counter}",
                        use_container_width=True,
                        wrap=False,
                    ):
                        db_chat_messages = chat_service.get_chat_messages(chat["id"])

                        open_chat(chat["id"], db_chat_messages)
                        st.rerun()

                    popover_key = f"chat_popover_{chat['id']}_{counter}"

                    with st.popover(":material/more_vert:", key=popover_key, width=40):
                        if st.button(
                            t("chat.sidebar.rename_btn"),
                            key=f"rename_chat_btn_{chat['id']}_{counter}",
                            icon=":material/edit:",
                            use_container_width=True,
                            on_click=close_popover,
                            args=(popover_key,),
                        ):
                            rename_chat(chat["id"], chat["title"], counter)

                        if st.button(
                            t("chat.sidebar.delete_btn"),
                            key=f"del_{chat['id']}_{counter}",
                            icon=":material/delete:",
                            use_container_width=True,
                            on_click=close_popover,
                            args=(popover_key,),
                        ):
                            chat_service.delete_chat(chat["id"])
                            clear_cached_chats()

                            st.session_state["sidebar_update_key"] = counter + 1
                            if chat["id"] == st.session_state.get("current_chat_id"):
                                start_new_chat()
                            st.rerun()

        else:
            st.info(t("chat.sidebar.no_chats"))

    else:
        st.info(t("chat.sidebar.sign_in_to_save"))


@st.dialog(t("chat.info_dialog.title"), icon=":material/info:")
def chat_system_info():
    st.markdown(t("chat.info_dialog.disclaimer"))

    st.subheader(t("chat.info_dialog.limitations_title"))
    st.caption(t("chat.info_dialog.limitations_caption"))

    st.markdown(t("chat.info_dialog.limitations_body"))

    st.subheader(t("chat.info_dialog.tips_title"))
    st.markdown(t("chat.info_dialog.tips_body"))

    if st.button(
        t("chat.info_dialog.got_it_btn"), type="primary", use_container_width=True
    ):
        st.rerun()


# --- Book TOC Functions ---
@st.cache_data(ttl=3600, show_spinner=False)
def get_all_book_tocs() -> dict:
    """Fetches and caches the entire `book_tocs` node from Firebase Realtime DB."""
    root_ref = st.session_state.get("root_ref")
    if root_ref is None:
        return {}
    try:
        data = root_ref.child("book_tocs").get()
        return data if isinstance(data, dict) else {}
    except Exception as e:
        return {}


def get_subject_toc(grade_code: str, subject_code: str) -> dict:
    """Returns the TOC dict for a specific (grade_code, subject_code) from cached `book_tocs`."""
    if not grade_code or not subject_code:
        return None
    all_tocs = get_all_book_tocs()
    grade_tocs = all_tocs.get(grade_code)
    if not isinstance(grade_tocs, dict):
        return None
    subj_toc = grade_tocs.get(subject_code)
    return subj_toc if isinstance(subj_toc, dict) else None


def get_unit_and_lesson_options(
    toc_data: Optional[dict], selected_units: list
) -> tuple[list[int], list[int]]:
    """
    Returns (unit_options, lesson_options).
    """
    units = toc_data.get("units") if isinstance(toc_data, dict) else None
    if not isinstance(units, list) or not units:
        return list(UNIT_OPTIONS), list(LESSON_OPTIONS)

    normalized_units: list[dict] = []
    for u in units:
        if isinstance(u, dict) and u.get("unit_num") is not None:
            normalized_units.append(u)

    if not normalized_units:
        return list(UNIT_OPTIONS), list(LESSON_OPTIONS)

    max_unit = max(int(u["unit_num"]) for u in normalized_units)
    unit_options = list(range(1, max_unit + 1))

    valid_selected_units = [int(u) for u in (selected_units or []) if str(u).isdigit()]
    if len(valid_selected_units) == 1:
        target_u = valid_selected_units[0]
        matched_unit = next(
            (u for u in normalized_units if int(u["unit_num"]) == target_u), None
        )
        if (
            matched_unit
            and isinstance(matched_unit.get("lessons"), list)
            and matched_unit["lessons"]
        ):
            lesson_nums = [
                int(l["lesson_num"])
                for l in matched_unit["lessons"]
                if isinstance(l, dict) and l.get("lesson_num") is not None
            ]
            if lesson_nums:
                return unit_options, list(range(1, max(lesson_nums) + 1))

    all_lesson_nums = []
    for u in normalized_units:
        for l in u.get("lessons") or []:
            if isinstance(l, dict) and l.get("lesson_num") is not None:
                all_lesson_nums.append(int(l["lesson_num"]))

    if all_lesson_nums:
        return unit_options, list(range(1, max(all_lesson_nums) + 1))

    return unit_options, list(LESSON_OPTIONS)


FILTER_POPOVER_KEY = "filter_popover"


def _strip_leading_emoji(label: str) -> str:
    """Removes a leading emoji/symbol prefix from a display label."""
    if not label:
        return ""
    return re.sub(r"^[^\w\u0600-\u06FF]+\s*", "", label).strip()


def _open_book_contents_from_popover():
    """Closes the filter popover and schedules the Book Contents dialog."""
    st.session_state[FILTER_POPOVER_KEY] = False
    st.session_state["open_book_contents_dialog"] = True
    st.rerun("fragment")


@st.dialog(t("chat.book_contents.title"), icon=":material/menu_book:")
def book_contents():
    grade_code = st.session_state.get("filter_grade")
    subj_code = st.session_state.get("filter_subject_code")

    raw_grade_label = (
        t(f"grades.{grade_code}")
        if grade_code in GRADE_CODES
        else (grade_code or t("chat.book_contents.default_grade"))
    )
    raw_subj_label = (
        t(f"subjects.{subj_code}")
        if subj_code in SUBJECT_CODES
        else (subj_code or t("chat.book_contents.default_subject"))
    )
    clean_grade_label = _strip_leading_emoji(raw_grade_label)
    clean_subj_label = _strip_leading_emoji(raw_subj_label)

    default_pub_code = (
        DEFAULT_PUBLISHERS.get(grade_code, {}).get(subj_code)
        if grade_code and subj_code
        else None
    )
    raw_pub_label = (
        t(f"publishers.{default_pub_code}")
        if default_pub_code in BOOK_PUBLISHER_CODES
        else default_pub_code
    )
    clean_pub_label = _strip_leading_emoji(raw_pub_label or "")

    st.caption(t("chat.book_contents.caption"))

    c1, c2 = st.columns(2)
    with c1:
        st.markdown(f":blue-badge[:material/school: {clean_grade_label}]")
    with c2:
        pub_text = f" · {clean_pub_label}" if clean_pub_label else ""
        st.markdown(f":violet-badge[:material/book: {clean_subj_label}{pub_text}]")

    toc_data = get_subject_toc(grade_code, subj_code)
    units = toc_data.get("units") if isinstance(toc_data, dict) else None

    if not isinstance(units, list) or not units:
        st.info(t("chat.book_contents.no_structure"))
        if st.button(
            t("chat.book_contents.close_btn"), type="primary", use_container_width=True
        ):
            st.rerun()
        return

    sorted_units = sorted(
        [u for u in units if isinstance(u, dict) and u.get("unit_num") is not None],
        key=lambda u: int(u["unit_num"]),
    )

    for idx, unit in enumerate(sorted_units):
        u_num = int(unit["unit_num"])
        u_title = str(
            unit.get("title") or t("chat.book_contents.unit_fallback", num=u_num)
        ).strip()
        lessons = unit.get("lessons") if isinstance(unit.get("lessons"), list) else []

        with st.expander(
            t("chat.book_contents.unit_heading", num=u_num, title=u_title),
            expanded=(idx == 0),
        ):
            if not lessons:
                st.caption(t("chat.book_contents.no_lessons"))
            else:
                sorted_lessons = sorted(
                    [
                        l
                        for l in lessons
                        if isinstance(l, dict) and l.get("lesson_num") is not None
                    ],
                    key=lambda l: int(l["lesson_num"]),
                )
                for lesson in sorted_lessons:
                    l_num = int(lesson["lesson_num"])
                    l_title = str(
                        lesson.get("title")
                        or t("chat.book_contents.lesson_fallback", num=l_num)
                    ).strip()
                    st.markdown(
                        f":green-badge[{t('chat.book_contents.lesson_badge', num=l_num)}] {l_title}"
                    )

    st.caption(t("chat.book_contents.tip"))
    if st.button(
        t("chat.info_dialog.got_it_btn"), type="primary", use_container_width=True
    ):
        st.rerun()


with st.sidebar:
    # Hide Shortcut Text in Button
    st.markdown(
        """
        <style>
        div[data-testid="stElementContainer"]:has(.st-key-new_chat_btn_style),
        div[data-testid="stElementContainer"]:has(style[data-lp-hide-kbd="new_chat_btn"]) {
            display: none;
        }

        .st-key-new_chat_btn button kbd {
            display: none;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    with st.container(border=False, horizontal=True, wrap=False, gap="xsmall"):
        if st.button(
            t("chat.sidebar.menu_btn"),
            icon=":material/format_list_bulleted:",
            use_container_width=True,
        ):
            st.switch_page("pages/features/chat_menu.py")

        st.button(
            "",
            on_click=chat_system_info,
            icon=":material/info:",
        )

    if st.button(
        t("chat.sidebar.new_chat_btn"),
        key="new_chat_btn",
        help="Ctrl + Shift + O",
        type="primary",
        icon=":material/edit_square:",
        use_container_width=True,
        shortcut="Ctrl+Shift+O",
    ):
        start_new_chat()
        st.rerun()

    st.caption(t("chat.sidebar.your_chats"))

    current_chat_input = st.session_state.get("main_chat_input")
    is_creating_new_chat = bool(current_chat_input) and not st.session_state.get(
        "current_chat_id"
    )

    chat_history_placeholder = st.empty()
    if is_creating_new_chat:
        with chat_history_placeholder.container():
            render_sidebar_chats()
    else:
        render_sidebar_chats()


# --- Chat UI Functions ---
def right_align_user_avatar():
    st.html("""
        <style>
            .stChatMessage:has([data-testid="stChatMessageAvatarUser"]) {
                display: flex;
                flex-direction: row-reverse;
                align-items: end;
            }
        </style>
        """)


right_align_user_avatar()


def add_direction_styles():
    st.html("""
        <style>
            [class*="st-key-lp_rtl_"] [data-testid="stMarkdownContainer"] {
                direction: rtl;
                text-align: right;
            }
            [class*="st-key-lp_rtl_"] :is(p, li, h1, h2, h3, h4, h5, h6, th, td) {
                text-align: start;
            }
            [class*="st-key-lp_rtl_"] li {
                margin-left: 0;
                margin-right: 1.2em;
                padding-left: 0;
                padding-right: 0.6em;
            }
            [class*="st-key-lp_rtl_"] blockquote {
                border-left: none;
                border-right: 3px solid rgba(128, 128, 128, 0.4);
                padding-left: 0;
                padding-right: 1em;
            }
            [class*="st-key-lp_rtl_"] :is(pre, code, .katex) {
                direction: ltr;
                unicode-bidi: isolate;
            }

            [class*="st-key-lp_ltr_"] [data-testid="stMarkdownContainer"] {
                direction: ltr;
                text-align: left;
            }
            [class*="st-key-lp_ltr_"] :is(p, li, h1, h2, h3, h4, h5, h6, th, td) {
                text-align: start;
            }
            [class*="st-key-lp_ltr_"] li {
                margin-right: 0;
                margin-left: 1.2em;
                padding-right: 0;
                padding-left: 0.6em;
            }
            [class*="st-key-lp_ltr_"] blockquote {
                border-right: none;
                border-left: 3px solid rgba(128, 128, 128, 0.4);
                padding-right: 0;
                padding-left: 1em;
            }
            [class*="st-key-lp_ltr_"] :is(pre, code, .katex) {
                direction: ltr;
                unicode-bidi: isolate;
            }

            [data-testid="stChatInput"] textarea {
                unicode-bidi: plaintext;
                text-align: start;
            }
        </style>
        """)


add_direction_styles()
_direction_keys = count()


def direction_container(text: str = "", *, direction: Optional[str] = None):
    """A container that lays out its content in the text's (or explicit) direction."""
    resolved_dir = (
        direction if direction in ("ltr", "rtl") else get_text_direction(text)
    )
    return st.container(key=f"lp_{resolved_dir}_{next(_direction_keys)}")


def render_file_attachments(files_list: list[dict]):
    if not files_list:
        return

    icon_map = {"pdf": "📄", "image": "🖼️", "code": "💻", "document": "📝"}
    default_name = t("chat.attachments.default_name")

    cols = st.columns(min(len(files_list), 4))
    for idx, file_data in enumerate(files_list):
        category = file_data.get("file_type_category", "document")
        icon = icon_map.get(category, "📎")
        file_name = file_data.get("file_name", default_name)

        display_name = file_name[:20] + "..." if len(file_name) > 23 else file_name

        with cols[idx % 4]:
            st.caption(f"{icon} **{display_name}**")


def render_user_prompt(msg: str):
    direction = get_text_direction(msg)
    text_alignment = "right" if direction == "rtl" else "left"
    with st.chat_message("user"):
        with direction_container(msg):
            st.markdown(msg, text_alignment=text_alignment)


def render_ai_response(response: str):
    direction = get_text_direction(response)
    text_alignment = "right" if direction == "rtl" else "left"
    with direction_container(response, direction=direction):
        st.markdown(rf"{response}", text_alignment=text_alignment, anchors=False)


def render_messages(messages_data: list):
    fallback_error = t("chat.errors.generic")

    for idx, msg in enumerate(messages_data):
        msg: dict

        if msg["role"] == "user":
            if msg.get("files"):
                render_file_attachments(msg["files"])

            render_user_prompt(msg["content"])
            st.space(1)

        if msg["role"] == "assistant":
            thoughts = (msg.get("thoughts") or "").strip()

            failed = bool(msg.get("error") or msg.get("is_error"))

            with st.status(
                t("chat.status.failed") if failed else t("chat.status.done"),
                state="error" if failed else "complete",
            ):
                if thoughts:
                    st.markdown(thoughts)
                elif not failed:
                    st.info(t("chat.status.no_thinking"))

            if msg.get("content"):
                render_ai_response(msg["content"])

            err_info = msg.get("error")
            if err_info:
                err_text = (
                    err_info.get("message")
                    if isinstance(err_info, dict)
                    else str(err_info)
                ) or fallback_error
                st.error(err_text)
            elif msg.get("is_error"):
                st.error(fallback_error)

            st.space(15)


def scroll_to_bottom():
    st.html(
        f"""
        <script>
        const main = window.parent.document.querySelector(
            'section[data-testid="stMain"]'
        );

        if (main) {{
            main.scrollTo({{
                top: main.scrollHeight,
            }});
        }}
        </script>
        """,
        unsafe_allow_javascript=True,
    )


@st.fragment
def render_filter_popover(scope_label):
    with st.popover(
        "",
        icon="➕",
        help=t("chat.filters.popover_help"),
        key=FILTER_POPOVER_KEY,
        on_change="rerun",
    ):
        menu_choice = st.session_state.get("menu_choice", "all_grades")

        with st.container(border=False, horizontal=True, wrap=False, gap="xsmall"):
            if (
                "filter_grade_select" in st.session_state
                and st.session_state["filter_grade_select"] not in GRADE_CODES
            ):
                mapped_grade = GRADES.get(st.session_state["filter_grade_select"])
                if mapped_grade in GRADE_CODES:
                    st.session_state["filter_grade_select"] = mapped_grade
                else:
                    del st.session_state["filter_grade_select"]

            default_grade_index = 0
            if (
                "filter_grade_select" in st.session_state
                and st.session_state["filter_grade_select"] in GRADE_CODES
            ):
                default_grade_index = GRADE_CODES.index(
                    st.session_state["filter_grade_select"]
                )
            elif user and user.get("grade") in GRADE_CODES:
                default_grade_index = GRADE_CODES.index(user["grade"])

            selected_grade_code = st.selectbox(
                t("chat.filters.grade_label"),
                options=GRADE_CODES,
                index=default_grade_index if GRADE_CODES else None,
                format_func=lambda code: t(f"grades.{code}"),
                key="filter_grade_select",
            )

            st.session_state["filter_grade"] = selected_grade_code

            if selected_grade_code:
                subject_options = get_subject_codes_for_grade(selected_grade_code)
            else:
                subject_options = SUBJECT_CODES

            if (
                "filter_subject_select" in st.session_state
                and st.session_state["filter_subject_select"] not in subject_options
            ):
                mapped_subj = SUBJECTS.get(st.session_state["filter_subject_select"])
                if mapped_subj in subject_options:
                    st.session_state["filter_subject_select"] = mapped_subj
                else:
                    del st.session_state["filter_subject_select"]

            default_subject_index = 0
            if (
                "filter_subject_select" in st.session_state
                and st.session_state["filter_subject_select"] in subject_options
            ):
                default_subject_index = subject_options.index(
                    st.session_state["filter_subject_select"]
                )
            elif menu_choice != "all_grades" and menu_choice in subject_options:
                default_subject_index = subject_options.index(menu_choice)

            selected_subject_code = st.selectbox(
                t("chat.filters.subject_label"),
                options=subject_options,
                index=default_subject_index if subject_options else None,
                format_func=lambda code: t(f"subjects.{code}"),
                key="filter_subject_select",
            )

            st.session_state["filter_subject_code"] = selected_subject_code
            st.session_state["filter_subject"] = selected_subject_code

        toc_data = get_subject_toc(selected_grade_code, selected_subject_code)

        with st.container(
            border=False,
            horizontal=True,
            wrap=False,
            vertical_alignment="bottom",
            gap="xsmall",
        ):
            category_options = list(CATEGORIES.values())

            selected_category_code = st.selectbox(
                t("chat.filters.category_label"),
                options=category_options,
                index=0,
                format_func=lambda code: t(f"categories.{code}"),
                key="filter_category",
            )
            st.session_state["filter_category_code"] = selected_category_code

            st.button(
                "",
                icon=":material/menu_book:",
                on_click=_open_book_contents_from_popover,
                help=t("chat.filters.book_contents_help"),
            )

        unit_options, lesson_options = get_unit_and_lesson_options(toc_data, [])
        unit_choices = ["all"] + [u for u in unit_options if u != "all"]

        current_unit = st.session_state.get("filter_unit_raw", "all")
        if current_unit not in unit_choices:
            current_unit = "all"
            st.session_state["filter_unit_raw"] = "all"

        with st.container(border=False, horizontal=True, wrap=False, gap="xsmall"):
            selected_unit = st.selectbox(
                t("chat.filters.unit_label"),
                options=unit_choices,
                format_func=lambda u: (
                    t("chat.filters.all_option") if u == "all" else str(u)
                ),
                key="filter_unit_raw",
            )
            st.session_state["filter_unit"] = (
                [] if selected_unit == "all" else [int(selected_unit)]
            )

            active_units = [selected_unit] if selected_unit != "all" else []
            _, lesson_options = get_unit_and_lesson_options(toc_data, active_units)
            lesson_choices = ["all"] + [l for l in lesson_options if l != "all"]

            if st.session_state.get("filter_lesson_raw", "all") not in lesson_choices:
                st.session_state["filter_lesson_raw"] = "all"

            selected_lesson = st.selectbox(
                t("chat.filters.lesson_label"),
                options=lesson_choices,
                format_func=lambda l: (
                    t("chat.filters.all_option") if l == "all" else str(l)
                ),
                key="filter_lesson_raw",
            )
            st.session_state["filter_lesson"] = (
                [] if selected_lesson == "all" else [int(selected_lesson)]
            )

    scope = []
    if selected_grade_code:
        scope.append(t(f"grades.{selected_grade_code}"))
    if selected_subject_code:
        scope.append(t(f"subjects.{selected_subject_code}"))
    if st.session_state.get("filter_category_code") == "assessments_book":
        scope.append(t("categories.assessments_book"))
    if selected_unit != "all":
        scope.append(t("chat.filters.unit_scope", num=selected_unit))
    if selected_lesson != "all":
        scope.append(t("chat.filters.lesson_scope", num=selected_lesson))
    scope_label.caption(" · ".join(str(item) for item in scope if item))

    if st.session_state.pop("open_book_contents_dialog", False):
        book_contents()


with st.bottom:
    scope_label = st.empty()
    col1, col2 = st.columns([0.08, 0.92], vertical_alignment="center")
    with col1:
        render_filter_popover(scope_label)

    with col2:
        user_input = st.chat_input(
            t("chat.input.placeholder"),
            key="main_chat_input",
            max_upload_size=45,
            accept_file="multiple",
            file_type=[
                "pdf",
                "png",
                "jpg",
                "jpeg",
                "webp",
                "txt",
                "md",
                "csv",
                "json",
                "docx",
                "pptx",
                "xlsx",
            ],
            submit_mode="disable",
        )


# --- RAG Logic Functions ---
def get_filters(
    include_unit_lesson: bool = True,
    strict_category: bool = False,
    unit_num_override: list = None,
    lesson_num_override: list = None,
    category_override: str = None,
) -> Filter:
    filter_conditions = []

    grade_code = st.session_state.get("filter_grade")
    subj_code = st.session_state.get("filter_subject_code")
    category_code = (
        category_override
        if category_override is not None
        else st.session_state.get("filter_category_code")
    )

    unit_num = (
        unit_num_override
        if unit_num_override is not None
        else st.session_state.get("filter_unit")
    )
    lesson_num = (
        lesson_num_override
        if lesson_num_override is not None
        else st.session_state.get("filter_lesson")
    )

    if grade_code:
        filter_conditions.append(
            FieldCondition(key="grade", match=MatchAny(any=[grade_code]))
        )

    if subj_code:
        filter_conditions.append(
            FieldCondition(key="subject", match=MatchAny(any=[subj_code]))
        )

        target_publisher = get_target_publisher(grade_code, subj_code)

        if strict_category and category_code == "assessments_book":
            filter_conditions.append(
                FieldCondition(key="book_publisher", match=MatchAny(any=["moe"]))
            )
        elif target_publisher:
            if category_code == "assessments_book":
                filter_conditions.append(
                    FieldCondition(
                        key="book_publisher",
                        match=MatchAny(any=list(set(["moe", target_publisher]))),
                    )
                )
            else:
                filter_conditions.append(
                    FieldCondition(
                        key="book_publisher", match=MatchAny(any=[target_publisher])
                    )
                )

    if category_code:
        if category_code == "assessments_book":
            if strict_category:
                filter_conditions.append(
                    FieldCondition(
                        key="category", match=MatchAny(any=["assessments_book"])
                    )
                )
            else:
                filter_conditions.append(
                    FieldCondition(
                        key="category",
                        match=MatchAny(any=["assessments_book", "external_book"]),
                    )
                )
        else:
            filter_conditions.append(
                FieldCondition(key="category", match=MatchAny(any=[category_code]))
            )

    if include_unit_lesson:
        if unit_num:
            filter_conditions.append(
                FieldCondition(key="unit_num", match=MatchAny(any=unit_num))
            )
        if lesson_num:
            filter_conditions.append(
                FieldCondition(key="lesson_num", match=MatchAny(any=lesson_num))
            )

    return Filter(must=filter_conditions)


def _extract_unit_lesson_sets(chunks: list[dict]) -> tuple[list[int], list[int]]:
    units: set[int] = set()
    lessons: set[int] = set()

    for chunk in chunks or []:
        u_num = chunk.get("unit_num")
        l_num = chunk.get("lesson_num")

        if u_num is not None:
            for u in (u_num if isinstance(u_num, (list, tuple)) else [u_num]):
                if u is not None:
                    units.add(int(u))

        if l_num is not None:
            for l in (l_num if isinstance(l_num, (list, tuple)) else [l_num]):
                if l is not None:
                    lessons.add(int(l))

    return sorted(units), sorted(lessons)


def build_qpage_answers_filter(
    question_page_chunks: list[dict],
    grade_code: Optional[str],
    subj_code: Optional[str],
    target_publisher: Optional[str] = None,
) -> Optional[Filter]:
    """
    Builds a Qdrant Filter restricted to `external_book` with `page_type == "explanation"`
    using the question page's `unit_num` and optional `lesson_num` (plus grade/subject).
    """
    page_units, page_lessons = _extract_unit_lesson_sets(question_page_chunks)
    if not page_units:
        return None

    conditions = [
        FieldCondition(key="category", match=MatchAny(any=["external_book"])),
        FieldCondition(key="page_type", match=MatchAny(any=["explanation"])),
    ]
    if grade_code:
        conditions.append(FieldCondition(key="grade", match=MatchAny(any=[grade_code])))
    if subj_code:
        conditions.append(
            FieldCondition(key="subject", match=MatchAny(any=[subj_code]))
        )

    if target_publisher:
        conditions.append(
            FieldCondition(key="book_publisher", match=MatchAny(any=[target_publisher]))
        )

    conditions.append(FieldCondition(key="unit_num", match=MatchAny(any=page_units)))
    if page_lessons:
        conditions.append(
            FieldCondition(key="lesson_num", match=MatchAny(any=page_lessons))
        )

    return Filter(must=conditions)


def process_single_page(
    page_num: int,
    user_query: str,
    filter_grade_code: Optional[str],
    subj_code: Optional[str],
    target_publisher: Optional[str],
    category_code: Optional[str],
) -> dict:
    """
    Runs the full retrieval pipeline for a single mentioned page.
    """
    page_filters = []
    if filter_grade_code:
        page_filters.append(
            FieldCondition(key="grade", match=MatchAny(any=[filter_grade_code]))
        )
    if subj_code:
        page_filters.append(
            FieldCondition(key="subject", match=MatchAny(any=[subj_code]))
        )
        if target_publisher:
            if category_code == "assessments_book":
                page_filters.append(
                    FieldCondition(
                        key="book_publisher",
                        match=MatchAny(any=list(set(["moe", target_publisher]))),
                    )
                )
            else:
                page_filters.append(
                    FieldCondition(
                        key="book_publisher", match=MatchAny(any=[target_publisher])
                    )
                )
    if category_code:
        page_filters.append(
            FieldCondition(key="category", match=MatchAny(any=[category_code]))
        )

    page_filters.append(FieldCondition(key="page_num", match=MatchAny(any=[page_num])))

    mentioned_page_chunks = rag_service.scroll(Filter(must=page_filters))
    is_questions_page = any(
        chunk.get("page_type") == "questions"
        or chunk.get("category") == "assessments_book"
        for chunk in mentioned_page_chunks
    )

    if is_questions_page:
        sorted_q_chunks = sorted(
            mentioned_page_chunks, key=lambda c: c.get("chunk_order") or 0
        )
        page_text_for_q = "\n".join(
            str(c.get("chunk_text", "")) for c in sorted_q_chunks
        )
        extracted_questions = extract_questions_from_page(page_text_for_q)

        q_search_filter = build_qpage_answers_filter(
            mentioned_page_chunks,
            grade_code=filter_grade_code,
            subj_code=subj_code,
            target_publisher=target_publisher,
        )

        pages_answers_chunks = rag_service.search_questions_batch(
            questions=extracted_questions,
            query_filter=q_search_filter,
            limit_per_question=3,
        )

        related_chunks = rag_service.search(
            user_query,
            limit=6,
            score_threshold=RAG_SCORE_THRESHOLD,
            query_filter=get_filters(include_unit_lesson=False),
        )

        return {
            "page_mode": "questions",
            "mentioned_pages_chunks": mentioned_page_chunks,
            "pages_answers_chunks": pages_answers_chunks,
            "related_chunks": related_chunks,
            "external_book_source_chunks": [],
        }

    if category_code == "assessments_book":
        ext_filter = get_filters(
            include_unit_lesson=False,
            category_override="external_book",
        )
        external_book_source_chunks = rag_service.search(
            user_query,
            limit=8,
            score_threshold=RAG_SCORE_THRESHOLD,
            query_filter=ext_filter,
        )
        return {
            "page_mode": "explanation",
            "mentioned_pages_chunks": mentioned_page_chunks,
            "pages_answers_chunks": [],
            "related_chunks": [],
            "external_book_source_chunks": external_book_source_chunks,
        }

    related_chunks = rag_service.search(
        user_query,
        limit=8,
        score_threshold=RAG_SCORE_THRESHOLD,
        query_filter=get_filters(include_unit_lesson=False),
    )
    return {
        "page_mode": "explanation",
        "mentioned_pages_chunks": mentioned_page_chunks,
        "pages_answers_chunks": [],
        "related_chunks": related_chunks,
        "external_book_source_chunks": [],
    }


def collect_pages_payload(
    page_nums: list[int],
    user_query: str,
    filter_grade_code: Optional[str],
    subj_code: Optional[str],
    target_publisher: Optional[str],
    category_code: Optional[str],
) -> dict:
    """
    Runs `process_single_page` for each mentioned page in a loop and collects
    all source lists into a single `sources_payload`.
    """
    collected_mentioned: list[dict] = []
    collected_answers: list[dict] = []
    collected_related: list[dict] = []
    collected_ext: list[dict] = []
    modes: list[str] = []

    for page_num in page_nums:
        single_payload = process_single_page(
            page_num=page_num,
            user_query=user_query,
            filter_grade_code=filter_grade_code,
            subj_code=subj_code,
            target_publisher=target_publisher,
            category_code=category_code,
        )
        modes.append(single_payload.get("page_mode", "explanation"))
        collected_mentioned.extend(single_payload.get("mentioned_pages_chunks") or [])
        collected_answers.extend(single_payload.get("pages_answers_chunks") or [])
        collected_related.extend(single_payload.get("related_chunks") or [])
        collected_ext.extend(single_payload.get("external_book_source_chunks") or [])

    if "questions" in modes:
        final_mode = "questions"
    elif "explanation" in modes:
        final_mode = "explanation"
    else:
        final_mode = "none"

    return {
        "page_mode": final_mode,
        "mentioned_pages_chunks": rag_service.deduplicate_chunks(collected_mentioned),
        "pages_answers_chunks": rag_service.deduplicate_chunks(collected_answers),
        "related_chunks": rag_service.deduplicate_chunks(collected_related),
        "external_book_source_chunks": rag_service.deduplicate_chunks(collected_ext),
    }


render_messages(st.session_state.get("messages_data", []))

if st.session_state.get("scroll_to_bottom"):
    scroll_to_bottom()
    st.session_state["scroll_to_bottom"] = False


if user_input:
    user_query = user_input.text
    uploaded_files = user_input.files

    files_metadata = []
    if uploaded_files:
        with st.spinner(t("chat.uploading_files")):
            files_metadata = rag_service.upload_and_register_files(uploaded_files)

        uploaded_names = {info["file_name"] for info in files_metadata}
        failed_names = [f.name for f in uploaded_files if f.name not in uploaded_names]
        if failed_names:
            st.warning(t("chat.could_not_read", files=", ".join(failed_names)))

    if user and not st.session_state.get("current_chat_id"):
        clear_cached_chats()
        st.session_state["current_chat_id"] = chat_service.create_chat()
        st.session_state["chat_needs_title"] = True
    elif not user and not st.session_state.get("current_chat_id"):
        initial_filters = {
            "grade": st.session_state.get("filter_grade"),
            "subject": st.session_state.get("filter_subject_code"),
            "category": st.session_state.get("filter_category_code"),
            "unit": st.session_state.get("filter_unit"),
            "lesson": st.session_state.get("filter_lesson"),
        }
        st.session_state["current_chat_id"] = guest_chat_logger.create_chat(
            filters=initial_filters,
            language=st.session_state.get("app_lang"),
        )

    messages_data: list = st.session_state.get("messages_data", [])

    user_msg_dict = {
        "role": "user",
        "content": user_query,
        "files": files_metadata if files_metadata else None,
    }
    messages_data.append(user_msg_dict)

    user_timestamp = datetime.now().isoformat()

    if files_metadata:
        render_file_attachments(files_metadata)

    render_user_prompt(user_query)
    scroll_to_bottom()

    status_ph = st.empty()

    with status_ph:
        status_box = st.status(t("chat.status.thinking"), expanded=False)
        thought_ph = status_box.empty()

    accumulated_thoughts: list[str] = []
    accumulated_chunks: list[str] = []

    def on_model_status(message: str):
        status_box.update(label=message, state="running")

    def on_thought(thought_chunk: str):
        accumulated_thoughts.append(thought_chunk)
        thoughts = "".join(accumulated_thoughts)
        if thoughts:
            thought_ph.markdown(thoughts)
        else:
            st.info(t("chat.status.no_thinking"))

    try:
        search_query = build_search_query(user_query, messages_data[:-1])

        current_scope = (
            st.session_state.get("filter_grade"),
            st.session_state.get("filter_subject_code"),
            st.session_state.get("filter_category_code"),
        )
        if st.session_state.get("carried_over_scope") not in (None, current_scope):
            reset_page_memory()

        current_requested_pages = extract_requested_pages(user_query)
        has_new_requested_pages = bool(current_requested_pages)

        if has_new_requested_pages:
            st.session_state["carried_over_pages"] = current_requested_pages
            st.session_state["carried_over_sources_payload"] = {}
            st.session_state["carried_over_scope"] = current_scope
            st.session_state["page_memory_turns_left"] = 3

        requested_pages = st.session_state.get("carried_over_pages", [])
        prev_payload = (
            {}
            if has_new_requested_pages
            else (st.session_state.get("carried_over_sources_payload") or {})
        )

        should_clear_after_turn = False
        if st.session_state.get("page_memory_turns_left", 0) > 0:
            st.session_state["page_memory_turns_left"] -= 1
            if st.session_state["page_memory_turns_left"] == 0:
                should_clear_after_turn = True

        filter_grade_code = st.session_state.get("filter_grade")
        category_code = st.session_state.get("filter_category_code")
        subj_code = st.session_state.get("filter_subject_code")

        target_publisher = get_target_publisher(filter_grade_code, subj_code)

        manual_units = st.session_state.get("filter_unit") or []
        manual_lessons = st.session_state.get("filter_lesson") or []

        if requested_pages:
            if has_new_requested_pages:
                sources_payload = collect_pages_payload(
                    page_nums=current_requested_pages,
                    user_query=search_query,
                    filter_grade_code=filter_grade_code,
                    subj_code=subj_code,
                    target_publisher=target_publisher,
                    category_code=category_code,
                )
            else:
                carried_mode = prev_payload.get("page_mode", "explanation")
                refreshed_related = rag_service.search(
                    search_query,
                    limit=6,
                    score_threshold=RAG_SCORE_THRESHOLD,
                    query_filter=get_filters(include_unit_lesson=False),
                )
                sources_payload = {
                    **prev_payload,
                    "page_mode": carried_mode,
                    "related_chunks": refreshed_related,
                }
        else:
            search_filters = get_filters(
                unit_num_override=manual_units if manual_units else None,
                lesson_num_override=manual_lessons if manual_lessons else None,
            )
            related_chunks = rag_service.search(
                search_query,
                limit=10,
                score_threshold=RAG_SCORE_THRESHOLD,
                query_filter=search_filters,
            )
            sources_payload = {
                "page_mode": "none",
                "mentioned_pages_chunks": [],
                "pages_answers_chunks": [],
                "related_chunks": related_chunks,
                "external_book_source_chunks": [],
            }

        if should_clear_after_turn:
            st.session_state["carried_over_pages"] = []
            st.session_state["carried_over_sources_payload"] = {}
        elif requested_pages:
            st.session_state["carried_over_sources_payload"] = sources_payload

        chat_history = messages_data[:-1]

        student_info = {}
        if user:
            student_info = {"name": user["full_name"], "grade": user["grade"]}

        active_filters = {
            "grade": st.session_state.get("filter_grade"),
            "subject": st.session_state.get("filter_subject_code"),
            "category": st.session_state.get("filter_category_code"),
            "unit": st.session_state.get("filter_unit"),
            "lesson": st.session_state.get("filter_lesson"),
        }

        all_active_chunks = (
            (sources_payload.get("mentioned_pages_chunks") or [])
            + (sources_payload.get("pages_answers_chunks") or [])
            + (sources_payload.get("related_chunks") or [])
            + (sources_payload.get("external_book_source_chunks") or [])
        )
        total_context_chars = sum(
            len(str(c.get("chunk_text", ""))) for c in all_active_chunks
        ) + len(user_query or "")

        page_was_mentioned = bool(requested_pages)

        if page_was_mentioned and total_context_chars > 15000:
            dynamic_models = GEMINI_FLASH_FIRST
        else:
            dynamic_models = GEMINI_LITE_FIRST

        needs_title = bool(user) and st.session_state.get("chat_needs_title", False)

        if needs_title:
            json_response = rag_service.generate_response(
                user_query,
                sources_payload,
                files_metadata,
                chat_history,
                student_info,
                active_filters,
                tools=[get_textbook_page],
                models=dynamic_models,
                on_status=on_model_status,
                on_thought=on_thought,
            )

            full_response: str = rf"{json_response['response']}"
            sanitized_response = rag_service.sanitize_latex(full_response)
            sanitized_response = sanitized_response.replace("\n", "  \n")

            status_box.update(
                label=t("chat.status.done"), state="complete", expanded=None
            )
            render_ai_response(sanitized_response)

            assistant_msg_dict = {
                "role": "assistant",
                "content": sanitized_response,
                "thoughts": "".join(accumulated_thoughts),
                "error": None,
            }
            messages_data.append(assistant_msg_dict)

            if user and st.session_state.get("current_chat_id"):
                chat_service.save_message_and_title(
                    chat_id=st.session_state["current_chat_id"],
                    user_prompt=user_query,
                    user_timestamp=user_timestamp,
                    ai_response=sanitized_response,
                    title=json_response["suggested_chat_title"],
                    user_files=files_metadata if files_metadata else None,
                    thoughts="".join(accumulated_thoughts),
                )
                st.session_state["chat_needs_title"] = False

                clear_cached_chats()
                st.session_state["sidebar_update_key"] += 1

                if is_creating_new_chat:
                    with chat_history_placeholder.container():
                        render_sidebar_chats()

        else:
            stream_container = st.empty()
            stream_inner_ph = stream_container.empty()
            stream_state = {
                "dir": get_text_direction(user_query),
                "ph": None,
            }

            def _mount_stream_box(dir_code: str):
                box = stream_inner_ph.container()
                with box:
                    with direction_container(direction=dir_code):
                        stream_state["ph"] = st.empty()

            _mount_stream_box(stream_state["dir"])

            def stream_and_collect():
                for chunk in rag_service.generate_response_stream(
                    user_query,
                    sources_payload,
                    files_metadata,
                    chat_history,
                    student_info,
                    active_filters,
                    tools=[get_textbook_page],
                    models=dynamic_models,
                    on_status=on_model_status,
                    on_thought=on_thought,
                ):
                    accumulated_chunks.append(chunk)
                    joined = "".join(accumulated_chunks)

                    if len(re.sub(r"[^A-Za-z\u0600-\u06FF]", "", joined)) >= 4:
                        detected_dir = get_text_direction(joined)
                        if detected_dir != stream_state["dir"]:
                            stream_state["dir"] = detected_dir
                            _mount_stream_box(detected_dir)

                    ph = stream_state["ph"]
                    if ph is not None:
                        ph.markdown(
                            rf"{joined}",
                            text_alignment="right" if stream_state["dir"] == "rtl" else "left",
                            anchors=False,
                        )
                    yield chunk

            with stream_container:
                list(stream_and_collect())

            raw_accumulated = rf"{''.join(accumulated_chunks)}"
            if not raw_accumulated.strip():
                raise RuntimeError(t("chat.errors.empty_response"))

            status_box.update(
                label=t("chat.status.done"), state="complete", expanded=None
            )

            sanitized_response = rag_service.sanitize_latex(raw_accumulated)
            sanitized_response = sanitized_response.replace("\n", "  \n")

            with stream_container:
                render_ai_response(sanitized_response)

            assistant_msg_dict = {
                "role": "assistant",
                "content": sanitized_response,
                "thoughts": "".join(accumulated_thoughts),
                "error": None,
            }
            messages_data.append(assistant_msg_dict)

            if user and st.session_state.get("current_chat_id"):
                chat_service.save_message(
                    chat_id=st.session_state["current_chat_id"],
                    user_prompt=user_query,
                    user_timestamp=user_timestamp,
                    ai_response=sanitized_response,
                    user_files=files_metadata if files_metadata else None,
                    thoughts="".join(accumulated_thoughts),
                )
            elif not user and st.session_state.get("current_chat_id"):
                guest_chat_logger.save_message(
                    chat_id=st.session_state["current_chat_id"],
                    user_prompt=user_query,
                    user_timestamp=user_timestamp,
                    ai_response=sanitized_response,
                    user_files=files_metadata if files_metadata else None,
                    thoughts="".join(accumulated_thoughts),
                    filters=active_filters,
                    title=(user_query or "").strip()[:60] or "Guest Chat",
                )

        with open("response.txt", "w", encoding="utf-8") as f:
            f.write(sanitized_response)

    except Exception as e:
        import traceback

        print(traceback.format_exc())

        if messages_data[-1] is not user_msg_dict:
            st.warning(t("chat.errors.unsaved_warning"))
        else:
            error = {
                "message": getattr(e, "user_message", None) or t("chat.errors.generic")
            }
            partial_response = rag_service.sanitize_latex(
                "".join(accumulated_chunks)
            ).replace("\n", "  \n")
            thoughts = "".join(accumulated_thoughts)

            status_box.update(label=t("chat.status.failed"), state="error")
            messages_data.append(
                {
                    "role": "assistant",
                    "content": partial_response,
                    "thoughts": thoughts,
                    "error": error,
                }
            )
            st.error(error["message"])

            if getattr(e, "bad_request", False):
                user_msg_dict["files"] = None

            if user and st.session_state.get("current_chat_id"):
                try:
                    chat_service.save_message(
                        chat_id=st.session_state["current_chat_id"],
                        user_prompt=user_query,
                        user_timestamp=user_timestamp,
                        ai_response=partial_response,
                        user_files=user_msg_dict.get("files"),
                        thoughts=thoughts,
                        error=error,
                    )
                    if is_creating_new_chat:
                        clear_cached_chats()
                        st.session_state["sidebar_update_key"] += 1
                        with chat_history_placeholder.container():
                            render_sidebar_chats()
                except Exception:
                    print(traceback.format_exc())
            elif not user and st.session_state.get("current_chat_id"):
                try:
                    guest_chat_logger.save_message(
                        chat_id=st.session_state["current_chat_id"],
                        user_prompt=user_query,
                        user_timestamp=user_timestamp,
                        ai_response=partial_response,
                        user_files=user_msg_dict.get("files"),
                        thoughts=thoughts,
                        error=error,
                        title=(user_query or "").strip()[:60] or "Guest Chat",
                    )
                except Exception:
                    print(traceback.format_exc())

    st.session_state["messages_data"] = messages_data

elif not st.session_state.get("messages_data"):
    st.header(t("chat.welcome_header"), text_alignment="center", anchor=False)
