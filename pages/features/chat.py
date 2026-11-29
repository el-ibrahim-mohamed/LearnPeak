import streamlit as st
import re
from datetime import datetime
import unicodedata
from services.rag.chat_service import ChatService
from typing import Optional
from config import *

# Set page config
st.set_page_config(
    page_title="Ask Your Book - LearnPeak",
    page_icon="static/mountain_logo.png",
    layout="centered",
    initial_sidebar_state="auto",
)

user: dict = st.session_state.get("user", {})

# Loading the RAG system
st.sidebar.title("🧠 LearnPeak :blue[RAG] System")
with st.spinner("Loading LearnPeak RAG System...", show_time=True):
    with st.spinner("Importing services..."):
        from qdrant_client.models import (
            PayloadSchemaType,
            Filter,
            FieldCondition,
            MatchAny,
        )
        from services.rag.embedding_service import EmbeddingService
        from services.rag.qdrant_service import QdrantService
        from services.rag.rag_service import RagService

    # Initialize Services
    @st.cache_resource
    def init_qdrant_service(vector_size: int):
        qdrant_service = QdrantService(
            url=st.secrets["qdrant"]["URL"],
            api_key=st.secrets["qdrant"]["API_KEY"],
            vector_size=vector_size,
        )
        qdrant_service.ensure_collection_exists()

        for payload_key in [
            "id",
            "batch_id",
            "country",
            "education",
            "book_publisher",
            "grade",
            "subject",
            "category",
        ]:
            qdrant_service.create_payload_index(
                qdrant_service.collection_name,
                payload_key,
                field_schema=PayloadSchemaType.KEYWORD,
            )

        for payload_key in [
            "term",
            "unit_num",
            "lesson_num",
            "page_num",
        ]:
            qdrant_service.create_payload_index(
                qdrant_service.collection_name,
                payload_key,
                field_schema=PayloadSchemaType.INTEGER,
            )

        return qdrant_service

    qdrant_service = init_qdrant_service(EMBEDDING_VECTOR_SIZE)

    @st.cache_resource
    def init_rag_services():
        embedding_service = EmbeddingService()
        rag_service = RagService(
            qdrant_service=qdrant_service,
            embedding_service=embedding_service,
            gemini_client=st.session_state["client"],
            root_ref=st.session_state.get("root_ref"),
        )
        return rag_service

    rag_service = init_rag_services()


if user and user.get("uid"):
    chat_service = ChatService(st.session_state.get("root_ref"), user["uid"])

if "sidebar_update_key" not in st.session_state:
    st.session_state["sidebar_update_key"] = 0
if "messages_data" not in st.session_state:
    st.session_state["messages_data"] = []

# Initialize carried-over page context and turn counter
if "carried_over_pages" not in st.session_state:
    st.session_state["carried_over_pages"] = []
if "page_memory_turns_left" not in st.session_state:
    st.session_state["page_memory_turns_left"] = 0
if "carried_over_extracted_chunks" not in st.session_state:
    st.session_state["carried_over_extracted_chunks"] = []
if "carried_over_primary_chunks" not in st.session_state:
    st.session_state["carried_over_primary_chunks"] = []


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
    subject_label = st.session_state.get("filter_subject")
    subject = SUBJECTS.get(subject_label) if subject_label else None
    category = st.session_state.get("filter_category_code") or "external_book"

    # Resolve publisher code automatically
    publisher = None
    if subject and user and user.get("info", {}).get("preferred_book_publishers"):
        publisher = user["info"]["preferred_book_publishers"].get(subject)
    if not publisher and subject:
        publisher = DEFAULT_PUBLISHERS.get(subject, "el-moasser")

    return rag_service.get_textbook_page(
        page_num=page_num,
        grade=grade,
        subject=subject,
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


@st.dialog("Rename this chat")
def rename_chat(chat_id: str, current_title: str, counter: int):
    with st.form(
        key=f"rename_chat_form_{chat_id}_{counter}", border=False, clear_on_submit=False
    ):
        new_chat_title = st.text_input(
            "New chat name",
            value=current_title,
            icon="✍️",
            label_visibility="collapsed",
        )
        col_save, col_cancel = st.columns(2, wrap=False)
        submitted = col_save.form_submit_button(
            "Save", type="primary", use_container_width=True
        )
        cancelled = col_cancel.form_submit_button("Cancel", use_container_width=True)

    if cancelled:
        st.rerun()

    if submitted:
        cleaned_title = new_chat_title.strip()
        if not cleaned_title:
            st.warning("Chat name cannot be empty.")
            return

        if cleaned_title != current_title:
            chat_service.update_title(chat_id, cleaned_title)
            update_local_chat_title(chat_id, cleaned_title)
            get_cached_chats.clear()
            st.session_state["sidebar_update_key"] = (
                st.session_state.get("sidebar_update_key", 0) + 1
            )

        # Full rerun closes the @st.dialog and refreshes the sidebar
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

                        st.session_state["current_chat_id"] = chat["id"]
                        st.session_state["messages_data"] = db_chat_messages
                        st.session_state["scroll_to_bottom"] = True
                        st.rerun()

                    popover_key = f"chat_popover_{chat['id']}_{counter}"

                    with st.popover(":material/more_vert:", key=popover_key, width=40):
                        if st.button(
                            "Rename",
                            key=f"rename_chat_btn_{chat['id']}_{counter}",
                            icon=":material/edit:",
                            use_container_width=True,
                            on_click=close_popover,
                            args=(popover_key,),
                        ):
                            rename_chat(chat["id"], chat["title"], counter)

                        if st.button(
                            "Delete",
                            key=f"del_{chat['id']}_{counter}",
                            icon=":material/delete:",
                            use_container_width=True,
                            on_click=close_popover,
                            args=(popover_key,),
                        ):
                            chat_service.delete_chat(chat["id"])
                            clear_cached_chats()

                            st.session_state["sidebar_update_key"] = counter + 1
                            st.session_state["messages_data"] = []
                            st.session_state["current_chat_id"] = None
                            st.rerun()

        else:
            st.info("No chats found. Create your first one!")

    else:
        st.info("Sign in to save your chats.")


@st.dialog("Good to Know", icon=":material/info:")
def chat_system_info():
    st.markdown("""
        :red-badge[:material/smart_toy: AI Disclaimer]  
        LearnPeak uses AI and can make mistakes. Double-check important details.
        """)

    st.subheader("Small Limitations")
    st.caption("A quick heads-up on a few current limitations in Ask Your Book:")

    st.markdown("""
        :blue-badge[:material/image: Diagrams & Images]  
        Right now, I can only read the :blue[**text**] from your book—not pictures or diagrams. If you have a question about a diagram, **snap a photo** and upload it directly in the chat!

        :orange-badge[:material/auto_stories: Revision Pages]  
        Some end-of-unit revision pages aren't available in the digital book files yet, so I might not see those questions.

        :violet-badge[:material/target: Focused Questions]  
        I work best on **specific** lessons or topics. Asking me to cover the whole book at once (like a full-book quiz) isn't supported yet.
        """)

    st.subheader("Tips")
    st.markdown("""
            :green-badge[:material/grading: Grading Answers]  
            When uploading your answers to be graded, mention a page number or choose filters for **best results**.
            """)

    if st.button("Got it!", type="primary", use_container_width=True):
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
        print("[BOOK TOC FETCH ERROR]", e)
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
    - Units: 1..max_unit (or UNIT_OPTIONS fallback if TOC is missing/empty).
    - Lessons: lessons in the selected unit if a single unit is chosen,
      else 1..max_lesson across units (or LESSON_OPTIONS fallback).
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

    # If one unit is selected, show that unit's lessons (1..max lesson in that unit)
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

    # Otherwise, fallback to max lesson across all units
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

@st.dialog("Book Contents", icon=":material/menu_book:")
def book_contents():
    grade_code = st.session_state.get("filter_grade")
    subject_label = st.session_state.get("filter_subject")
    subj_code = (
        SUBJECTS.get(subject_label)
        if subject_label and subject_label in SUBJECTS
        else None
    )

    raw_grade_label = get_key_by_value(GRADES, grade_code) or (grade_code or "Grade")
    clean_grade_label = _strip_leading_emoji(raw_grade_label)
    clean_subj_label = _strip_leading_emoji(subject_label or "Subject")

    default_pub_code = (
        DEFAULT_PUBLISHERS.get(grade_code, {}).get(subj_code)
        if grade_code and subj_code
        else None
    )
    raw_pub_label = (
        get_key_by_value(BOOK_PUBLISHERS, default_pub_code) if default_pub_code else None
    )
    clean_pub_label = _strip_leading_emoji(raw_pub_label or default_pub_code or "")

    st.caption(
        "Reference structure based on LearnPeak's default external book "
        "for your selected grade and subject."
    )

    c1, c2 = st.columns(2)
    with c1:
        st.markdown(f":blue-badge[:material/school: {clean_grade_label}]")
    with c2:
        pub_text = f" · {clean_pub_label}" if clean_pub_label else ""
        st.markdown(f":violet-badge[:material/book: {clean_subj_label}{pub_text}]")

    toc_data = get_subject_toc(grade_code, subj_code)
    units = toc_data.get("units") if isinstance(toc_data, dict) else None

    if not isinstance(units, list) or not units:
        st.info("No book structure is available yet for this grade and subject.")
        if st.button("Close", type="primary", use_container_width=True):
            st.rerun()
        return

    sorted_units = sorted(
        [u for u in units if isinstance(u, dict) and u.get("unit_num") is not None],
        key=lambda u: int(u["unit_num"]),
    )

    for idx, unit in enumerate(sorted_units):
        u_num = int(unit["unit_num"])
        u_title = str(unit.get("title") or f"Unit {u_num}").strip()
        lessons = unit.get("lessons") if isinstance(unit.get("lessons"), list) else []

        with st.expander(f"Unit {u_num} — {u_title}", expanded=(idx == 0)):
            if not lessons:
                st.caption("No lessons listed under this unit.")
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
                    l_title = str(lesson.get("title") or f"Lesson {l_num}").strip()
                    st.markdown(f":green-badge[Lesson {l_num}] {l_title}")

    st.caption("Tip: Pick the Unit and Lesson numbers in the filter menu to narrow answers.")
    if st.button("Got it!", type="primary", use_container_width=True):
        st.rerun()    

with st.sidebar:
    # Hiding the shortcut text beside the button label
    st.markdown(
        """
        <style>
        /* Collapse the stElementContainer that holds this style tag */
        div[data-testid="stElementContainer"]:has(.st-key-new_chat_btn_style),
        div[data-testid="stElementContainer"]:has(style[data-lp-hide-kbd="new_chat_btn"]) {
            display: none;
        }

        /* Hide the shortcut badge only on the button with key="new_chat_btn" */
        .st-key-new_chat_btn button kbd {
            display: none;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    with st.container(border=False, horizontal=True, wrap=False, gap="xsmall"):
        if st.button(
            "Menu", icon=":material/format_list_bulleted:", use_container_width=True
        ):
            st.switch_page("pages/features/chat_menu.py")

        st.button(
            "",
            on_click=chat_system_info,
            icon=":material/info:",
        )

    if st.button(
        "New chat",
        key="new_chat_btn",
        help="Ctrl + Shift + O",
        type="primary",
        icon=":material/edit_square:",
        use_container_width=True,
        shortcut="Ctrl+Shift+O",
    ):
        st.session_state["messages_data"] = []
        st.session_state["current_chat_id"] = None
        st.rerun()

    st.caption("Your chats")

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


# Chat page logic
ERROR_MESSAGE = (
    "An error occurred while generating your response. "
    "Please try again later or reload the app."
)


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


def get_text_direction(text: str) -> str:
    rtl_count = 0
    ltr_count = 0

    for char in text:
        direction = unicodedata.bidirectional(char)
        if direction in ("R", "AL"):
            rtl_count += 1
        elif direction == "L":
            ltr_count += 1

    return "rtl" if rtl_count > ltr_count else "ltr"


def render_file_attachments(files_list: list[dict]):
    if not files_list:
        return

    icon_map = {"pdf": "📄", "image": "🖼️", "code": "💻", "document": "📝"}

    cols = st.columns(min(len(files_list), 4))
    for idx, file_data in enumerate(files_list):
        category = file_data.get("file_type_category", "document")
        icon = icon_map.get(category, "📎")
        file_name = file_data.get("file_name", "Attachment")

        display_name = file_name[:20] + "..." if len(file_name) > 23 else file_name

        with cols[idx % 4]:
            st.caption(f"{icon} **{display_name}**")


def render_user_prompt(msg: str):
    direction = get_text_direction(msg)
    text_alignment = "right" if direction == "rtl" else "left"
    with st.chat_message("user"):
        st.markdown(msg, text_alignment=text_alignment)


def render_ai_response(response: str):
    st.markdown(rf"{response}", anchors=False)


def render_messages(messages_data: list):
    for idx, msg in enumerate(messages_data):
        msg: dict

        if msg["role"] == "user":
            if msg.get("files"):
                render_file_attachments(msg["files"])

            render_user_prompt(msg["content"])
            st.space(1)

        if msg["role"] == "assistant":
            thoughts = (msg.get("thoughts") or "").strip()

            with st.status("Done", state="complete"):
                if thoughts:
                    st.markdown(thoughts)
                else:
                    st.info("No thinking was used here.")

            err_info = msg.get("error")
            if err_info:
                err_text = (
                    err_info.get("message")
                    if isinstance(err_info, dict)
                    else str(err_info)
                ) or ERROR_MESSAGE
                st.error(err_text)
            elif msg.get("is_error"):
                st.error(ERROR_MESSAGE)
            elif msg.get("content"):
                render_ai_response(msg["content"])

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


def normalize_arabic_digits(text: str) -> str:
    arabic_digits = "٠١٢٣٤٥٦٧٨٩"
    ascii_digits = "0123456789"
    translation_table = str.maketrans(arabic_digits, ascii_digits)
    return text.translate(translation_table)


def normalize_text(text: str) -> str:
    text = normalize_arabic_digits(text.lower())
    text = re.sub(r"[أإآ]", "ا", text)
    text = re.sub(r"ى", "ي", text)
    return text


def extract_requested_pages(query: str) -> list[int]:
    if not query:
        return []

    norm_query = normalize_text(query)
    found_pages = set()

    PREFIX = r"(?:\b(?:pages?|pgs?\.?|صفحة|الصفحة|صفحات|الصفحات)\b|\b(?:p|pg|ص)\b\.?|(?:\b(?:p|pg|ص)\.?)(?=\d))"

    range_pattern = (
        r"(?:من\s+)?"
        + PREFIX
        + r"\s*[:\.-]*\s*(\d+)\s*(?:-|to|through|الي|حتي|وحتي)\s*(?:"
        + PREFIX
        + r"\s*[:\.-]*\s*)?(\d+)"
    )
    for match in re.finditer(range_pattern, norm_query):
        start, end = int(match.group(1)), int(match.group(2))
        if 1 <= start <= 1000 and 1 <= end <= 1000:
            if start <= end and (end - start) <= 30:
                found_pages.update(range(start, end + 1))
            elif start > end and (start - end) <= 30:
                found_pages.update(range(end, start + 1))

    list_pattern = (
        PREFIX
        + r"\s*[:\.-]*\s*(\d+(?:\s*(?:[,،&]|and|و)\s*(?:"
        + PREFIX
        + r"\s*)?\d+)+)"
    )
    for match in re.finditer(list_pattern, norm_query):
        numbers = re.findall(r"\d+", match.group(1))
        for num in numbers:
            val = int(num)
            if 1 <= val <= 1000:
                found_pages.add(val)

    single_pattern = PREFIX + r"\s*[:\.-]*\s*(\d+)"
    for match in re.finditer(single_pattern, norm_query):
        val = int(match.group(1))
        if 1 <= val <= 1000:
            found_pages.add(val)

    sorted_pages = sorted(list(found_pages))
    return sorted_pages[:15]


@st.fragment
def render_filter_popover():
    with st.popover(
        "",
        icon="➕",
        help="Apply filters to get better results",
        key=FILTER_POPOVER_KEY,
        on_change="rerun"
    ):
        menu_choice = st.session_state.get("menu_choice", "all_grades")

        with st.container(border=False, horizontal=True, wrap=False, gap="xsmall"):
            grade_options = list(GRADES.keys())
            default_index = 0

            if (
                "filter_grade_select" in st.session_state
                and st.session_state["filter_grade_select"] in grade_options
            ):
                default_index = grade_options.index(
                    st.session_state["filter_grade_select"]
                )
            elif user and user.get("grade"):
                user_grade_label = get_key_by_value(GRADES, user["grade"])
                if user_grade_label in grade_options:
                    default_index = grade_options.index(user_grade_label)

            selected_grade_label = st.selectbox(
                "🎓 Grade",
                options=grade_options,
                index=default_index if grade_options else None,
                key="filter_grade_select",
            )

            grade_filter = (
                GRADES.get(selected_grade_label) if selected_grade_label else None
            )
            st.session_state["filter_grade"] = grade_filter

            if selected_grade_label:
                allowed_codes = set()
                g_code = GRADES.get(selected_grade_label)
                if g_code:
                    allowed_codes.update(GRADE_SUBJECTS.get(g_code, []))

                available_subjects_dict = {
                    k: v for k, v in SUBJECTS.items() if v in allowed_codes
                }
            else:
                available_subjects_dict = SUBJECTS

            subject_options = list(available_subjects_dict.keys())

            default_subject_index = 0
            if (
                "filter_subject_select" in st.session_state
                and st.session_state["filter_subject_select"] in subject_options
            ):
                default_subject_index = subject_options.index(
                    st.session_state["filter_subject_select"]
                )
            elif menu_choice != "all_grades":
                chosen_subject_label = get_key_by_value(SUBJECTS, menu_choice)
                if (
                    chosen_subject_label
                    and chosen_subject_label in available_subjects_dict
                ):
                    default_subject_index = subject_options.index(chosen_subject_label)

            selected_subject = st.selectbox(
                "📚 Subject",
                options=subject_options,
                index=default_subject_index if subject_options else None,
                key="filter_subject_select",
            )

            st.session_state["filter_subject"] = selected_subject

        subj_code = (
            SUBJECTS.get(selected_subject)
            if selected_subject and selected_subject in SUBJECTS
            else None
        )
        toc_data = get_subject_toc(grade_filter, subj_code)

        with st.container(
            border=False,
            horizontal=True,
            wrap=False,
            vertical_alignment="bottom",
            gap="xsmall",
        ):
            # Category
            cat_dict = CATEGORIES

            category_options = list(cat_dict.keys())

            selected_category_label = st.selectbox(
                "🏷️ Category",
                options=category_options,
                index=0,
                key="filter_category",
            )
            st.session_state["filter_category_code"] = cat_dict.get(
                selected_category_label
            )

            # Book Contents
            st.button(
                "",
                icon=":material/menu_book:",
                on_click=_open_book_contents_from_popover,
                help="View book contents (units & lessons)",
            )

        current_unit = st.session_state.get("filter_unit_raw")
        unit_options, lesson_options = get_unit_and_lesson_options(
            toc_data, [current_unit] if current_unit is not None else []
        )

        # Ensure current unit is valid for the new grade/subject
        if current_unit is not None and current_unit not in unit_options:
            current_unit = unit_options[0] if unit_options else None
            st.session_state["filter_unit_raw"] = current_unit

        current_lesson = st.session_state.get("filter_lesson_raw")
        if current_lesson is not None and current_lesson not in lesson_options:
            current_lesson = lesson_options[0] if lesson_options else None
            st.session_state["filter_lesson_raw"] = current_lesson

        with st.container(border=False, horizontal=True, wrap=False, gap="xsmall"):
            selected_unit = st.selectbox(
                "📌 Unit",
                options=unit_options,
                key="filter_unit_raw",
            )
            st.session_state["filter_unit"] = (
                [selected_unit] if selected_unit is not None else []
            )

            # Recompute lesson options using the freshly selected unit in this run
            _, lesson_options = get_unit_and_lesson_options(
                toc_data, [selected_unit] if selected_unit is not None else []
            )
            if (
                st.session_state.get("filter_lesson_raw") is not None
                and st.session_state["filter_lesson_raw"] not in lesson_options
            ):
                st.session_state["filter_lesson_raw"] = (
                    lesson_options[0] if lesson_options else None
                )

            selected_lesson = st.selectbox(
                "📝 Lesson",
                options=lesson_options,
                key="filter_lesson_raw",
            )
            st.session_state["filter_lesson"] = (
                [selected_lesson] if selected_lesson is not None else []
            )

    if st.session_state.pop("open_book_contents_dialog", False):
        book_contents()


with st.bottom:
    col1, col2 = st.columns([0.08, 0.92], vertical_alignment="center")
    with col1:
        render_filter_popover()

    with col2:
        user_input = st.chat_input(
            "Ask something...",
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
) -> Filter:
    filter_conditions = []

    grade_code = st.session_state.get("filter_grade")
    subject_label = st.session_state.get("filter_subject")
    category_code = st.session_state.get("filter_category_code")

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

    if subject_label and subject_label in SUBJECTS:
        subj_code = SUBJECTS[subject_label]
        filter_conditions.append(
            FieldCondition(key="subject", match=MatchAny(any=[subj_code]))
        )

        target_publisher = None
        if user and user.get("info", {}).get("preferred_book_publishers"):
            target_publisher = user["info"]["preferred_book_publishers"].get(subj_code)
        if not target_publisher:
            target_publisher = DEFAULT_PUBLISHERS.get(subj_code)

        if target_publisher:
            if category_code == "assessments_book":
                if strict_category:
                    filter_conditions.append(
                        FieldCondition(
                            key="book_publisher",
                            match=MatchAny(any=["moe"]),
                        )
                    )
                else:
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


def build_target_explanation_filter(
    extracted_chunks: list[dict],
    grade_code: str,
    subj_code: str,
    target_publisher: str,
) -> Optional[Filter]:
    """
    Parses fetched mentioned page chunks and builds a precise Qdrant Filter
    to retrieve their corresponding explanation pages, handling paired Arabic lists.
    """
    if not extracted_chunks:
        return None

    # Base conditions that must apply to all lookups (grade, subject, publisher, external explanation books)
    base_conditions = []
    if grade_code:
        base_conditions.append(
            FieldCondition(key="grade", match=MatchAny(any=[grade_code]))
        )
    if subj_code:
        base_conditions.append(
            FieldCondition(key="subject", match=MatchAny(any=[subj_code]))
        )
    if target_publisher:
        base_conditions.append(
            FieldCondition(key="book_publisher", match=MatchAny(any=[target_publisher]))
        )

    # We want explanation pages from the main external book for reference
    base_conditions.append(
        FieldCondition(key="category", match=MatchAny(any=["external_book"]))
    )
    base_conditions.append(
        FieldCondition(key="page_type", match=MatchAny(any=["explanation"]))
    )

    should_filters = []
    seen_pairs = set()

    for chunk in extracted_chunks:
        u_nums = chunk.get("unit_num")
        l_nums = chunk.get("lesson_num")

        if not u_nums:
            continue

        # Ensure they are lists for uniform processing
        if not isinstance(u_nums, list):
            u_nums = [u_nums]
        if l_nums is not None and not isinstance(l_nums, list):
            l_nums = [l_nums]

        # Case 1: Unit-level revision (No lessons)
        if l_nums is None:
            for u in u_nums:
                pair_key = (u, None)
                if pair_key not in seen_pairs:
                    seen_pairs.add(pair_key)
                    should_filters.append(
                        Filter(
                            must=base_conditions
                            + [FieldCondition(key="unit_num", match=MatchAny(any=[u]))]
                        )
                    )

        # Case 2: Standard or paired Arabic lists
        else:
            # Handle single unit broadcast (e.g. unit_num=[2], lesson_num=[1, 2])
            if len(u_nums) == 1 and len(l_nums) > 1:
                u_nums = u_nums * len(l_nums)

            # Zip aligned lists index-by-index
            for u, l in zip(u_nums, l_nums):
                pair_key = (u, l)
                if pair_key not in seen_pairs:
                    seen_pairs.add(pair_key)
                    should_filters.append(
                        Filter(
                            must=base_conditions
                            + [
                                FieldCondition(key="unit_num", match=MatchAny(any=[u])),
                                FieldCondition(
                                    key="lesson_num", match=MatchAny(any=[l])
                                ),
                            ]
                        )
                    )

    if not should_filters:
        return None

    return Filter(should=should_filters)


render_messages(st.session_state.get("messages_data", []))

if st.session_state.get("scroll_to_bottom"):
    scroll_to_bottom()
    st.session_state["scroll_to_bottom"] = False


if user_input:
    user_query = user_input.text
    uploaded_files = user_input.files

    files_metadata = []
    if uploaded_files:
        with st.spinner("Uploading files..."):
            files_metadata = rag_service.upload_and_register_files(uploaded_files)

    if user and not st.session_state.get("current_chat_id"):
        clear_cached_chats()
        st.session_state["current_chat_id"] = chat_service.create_chat()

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
        status_box = st.status("Thinking...", expanded=False)
        thought_ph = status_box.empty()

    accumulated_thoughts: list[str] = []

    def on_model_status(message: str):
        status_box.update(label=message, state="running")

    def on_thought(thought_chunk: str):
        accumulated_thoughts.append(thought_chunk)
        thoughts = "".join(accumulated_thoughts)
        if thoughts:
            thought_ph.markdown()
        else:
            st.info("No thinking was used here.")

    try:
        current_requested_pages = extract_requested_pages(user_query)
        has_new_requested_pages = bool(current_requested_pages)

        # --- Carry-Over Logic ---
        if has_new_requested_pages:
            st.session_state["carried_over_pages"] = current_requested_pages
            st.session_state["carried_over_extracted_chunks"] = []
            st.session_state["carried_over_primary_chunks"] = []
            st.session_state["page_memory_turns_left"] = 3

        requested_pages = st.session_state.get("carried_over_pages", [])
        prev_extracted_chunks = (
            []
            if has_new_requested_pages
            else st.session_state.get("carried_over_extracted_chunks", [])
        )
        prev_primary_chunks = (
            []
            if has_new_requested_pages
            else st.session_state.get("carried_over_primary_chunks", [])
        )

        should_clear_after_turn = False
        if st.session_state.get("page_memory_turns_left", 0) > 0:
            st.session_state["page_memory_turns_left"] -= 1
            if st.session_state["page_memory_turns_left"] == 0:
                should_clear_after_turn = True

        filter_grade_code = st.session_state.get("filter_grade")
        selected_subject_label = st.session_state.get("filter_subject")
        category_code = st.session_state.get("filter_category_code")
        subj_code = (
            SUBJECTS.get(selected_subject_label)
            if selected_subject_label and selected_subject_label in SUBJECTS
            else None
        )

        target_publisher = None
        if subj_code and user and user.get("info", {}).get("preferred_book_publishers"):
            target_publisher = user["info"]["preferred_book_publishers"].get(subj_code)
        if not target_publisher and subj_code:
            target_publisher = DEFAULT_PUBLISHERS.get(subj_code)

        extracted_page_chunks = []
        if requested_pages:
            if has_new_requested_pages:
                page_filters = []

                if filter_grade_code:
                    page_filters.append(
                        FieldCondition(
                            key="grade", match=MatchAny(any=[filter_grade_code])
                        )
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
                                    match=MatchAny(
                                        any=list(set(["moe", target_publisher]))
                                    ),
                                )
                            )
                        else:
                            page_filters.append(
                                FieldCondition(
                                    key="book_publisher",
                                    match=MatchAny(any=[target_publisher]),
                                )
                            )

                if category_code:
                    if category_code == "assessments_book":
                        page_filters.append(
                            FieldCondition(
                                key="category",
                                match=MatchAny(any=["assessments_book"]),
                            )
                        )
                    else:
                        page_filters.append(
                            FieldCondition(
                                key="category", match=MatchAny(any=[category_code])
                            )
                        )

                page_filters.append(
                    FieldCondition(
                        key="page_num", match=MatchAny(any=current_requested_pages)
                    )
                )

                page_filter = Filter(must=page_filters)
                extracted_page_chunks = rag_service.scroll(page_filter)
            else:
                extracted_page_chunks = [
                    c
                    for c in prev_extracted_chunks
                    if c.get("page_num") in requested_pages
                ]

        # --- ROUTING & RETRIEVAL STRATEGY ---
        primary_chunks = []
        manual_units = st.session_state.get("filter_unit") or []
        manual_lessons = st.session_state.get("filter_lesson") or []

        has_question_or_assessment_pages = any(
            chunk.get("page_type") == "questions"
            or chunk.get("category") == "assessments_book"
            for chunk in extracted_page_chunks
        )

        broad_semantic_filters = get_filters(include_unit_lesson=False)
        semantic_chunks = rag_service.search(
            user_query,
            limit=10,
            score_threshold=0.5,
            query_filter=broad_semantic_filters,
        )

        if requested_pages:
            if has_new_requested_pages:
                if has_question_or_assessment_pages:
                    explanation_filter = build_target_explanation_filter(
                        extracted_page_chunks,
                        grade_code=filter_grade_code,
                        subj_code=subj_code,
                        target_publisher=target_publisher,
                    )
                    explanation_chunks = (
                        rag_service.scroll(explanation_filter)
                        if explanation_filter
                        else []
                    )
                else:
                    auto_extracted_units = set()
                    auto_extracted_lessons = set()

                    for chunk in extracted_page_chunks:
                        u_num = chunk.get("unit_num")
                        l_num = chunk.get("lesson_num")

                        if u_num is not None:
                            if isinstance(u_num, (list, tuple)):
                                auto_extracted_units.update(u_num)
                            else:
                                auto_extracted_units.add(u_num)

                        if l_num is not None:
                            if isinstance(l_num, (list, tuple)):
                                auto_extracted_lessons.update(l_num)
                            else:
                                auto_extracted_lessons.add(l_num)

                    effective_units = (
                        manual_units if manual_units else list(auto_extracted_units)
                    )
                    effective_lessons = (
                        manual_lessons
                        if manual_lessons
                        else list(auto_extracted_lessons)
                    )

                    if effective_units or effective_lessons:
                        page_context_filters = get_filters(
                            unit_num_override=effective_units,
                            lesson_num_override=effective_lessons,
                        )
                        explanation_chunks = rag_service.scroll(page_context_filters)
                    else:
                        explanation_chunks = []

                primary_chunks = explanation_chunks + semantic_chunks
            else:
                primary_chunks = prev_primary_chunks + semantic_chunks
        else:
            user_selected_full_lesson = bool(manual_units) and bool(manual_lessons)
            search_filters = get_filters(
                unit_num_override=manual_units if manual_units else None,
                lesson_num_override=manual_lessons if manual_lessons else None,
            )

            if user_selected_full_lesson or manual_units:
                primary_chunks = rag_service.scroll(search_filters) + semantic_chunks
            else:
                recent_user_queries = [
                    msg.get("content", "").strip()
                    for msg in messages_data
                    if msg.get("role") == "user" and msg.get("content", "").strip()
                ][-2:]
                semantic_search_query = (
                    "\n".join(recent_user_queries)
                    if recent_user_queries
                    else user_query
                )

                primary_chunks = rag_service.search(
                    semantic_search_query,
                    limit=10,
                    score_threshold=0.5,
                    query_filter=search_filters,
                )

        mentioned_page_nums = {
            chunk.get("page_num")
            for chunk in extracted_page_chunks
            if chunk.get("page_num") is not None
        }
        if mentioned_page_nums:
            primary_chunks = [
                chunk
                for chunk in primary_chunks
                if chunk.get("page_num") not in mentioned_page_nums
            ]

        if should_clear_after_turn:
            st.session_state["carried_over_pages"] = []
            st.session_state["carried_over_extracted_chunks"] = []
            st.session_state["carried_over_primary_chunks"] = []
        else:
            st.session_state["carried_over_extracted_chunks"] = extracted_page_chunks
            st.session_state["carried_over_primary_chunks"] = primary_chunks

        sources_payload = {
            "extracted_page_chunks": extracted_page_chunks,
            "primary_chunks": primary_chunks,
            "priority_pages": requested_pages,
        }

        chat_history = messages_data[:-1]

        student_info = {}
        if user:
            student_info = {"name": user["full_name"], "grade": user["grade"]}

        active_filters = {
            "grade": st.session_state.get("filter_grade"),
            "subject": st.session_state.get("filter_subject"),
            "category": st.session_state.get("filter_category_code"),
            "unit": st.session_state.get("filter_unit"),
            "lesson": st.session_state.get("filter_lesson"),
        }

        extracted_chars = sum(
            len(str(c.get("chunk_text", ""))) for c in extracted_page_chunks
        )
        primary_chars = sum(len(str(c.get("chunk_text", ""))) for c in primary_chunks)
        total_context_chars = extracted_chars + primary_chars + len(user_query or "")

        page_was_mentioned = bool(requested_pages)

        if page_was_mentioned and total_context_chars > 15000:
            dynamic_models = GEMINI_FLASH_FIRST
        else:
            dynamic_models = GEMINI_LITE_FIRST

        is_first_prompt = len(chat_history) == 0

        if is_first_prompt:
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

            status_box.update(label="Done", state="complete")

            full_response: str = rf"{json_response['response']}"
            sanitized_response = rag_service.sanitize_latex(full_response)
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

                clear_cached_chats()
                st.session_state["sidebar_update_key"] += 1

                if is_creating_new_chat:
                    with chat_history_placeholder.container():
                        render_sidebar_chats()

        else:
            stream_container = st.empty()
            accumulated_chunks = []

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
                    yield chunk

            with stream_container:
                st.write_stream(stream_and_collect())

            status_box.update(label="Done", state="complete")

            raw_accumulated = rf"{''.join(accumulated_chunks)}"
            sanitized_response = rag_service.sanitize_latex(raw_accumulated)

            stream_container.markdown(sanitized_response)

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

        print(
            "[DEBUG POST-APPEND]",
            "len=",
            len(messages_data),
            "roles_and_lens=",
            [(m.get("role"), len(m.get("content") or "")) for m in messages_data],
        )

        with open("response.txt", "w", encoding="utf-8") as f:
            f.write(sanitized_response)

    except Exception as e:
        user_msg = getattr(e, "user_message", None) or ERROR_MESSAGE
        status_box.update(label="Could not complete response", state="error")
        messages_data.append(
            {
                "role": "assistant",
                "content": "",
                "error": {"message": user_msg},
            }
        )
        st.error(user_msg)
        import traceback

        print(traceback.format_exc())

    st.session_state["messages_data"] = messages_data

elif not st.session_state.get("messages_data"):
    st.header("How can I help you today?", text_alignment="center", anchor=False)
