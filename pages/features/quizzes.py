import re
import streamlit as st
from firebase_admin.db import Reference
from services.quizzes.service import QuizzesService, QuizzesHistory
from config import *
from services.rag.embedding_service import EmbeddingService
from services.rag.qdrant_service import QdrantService
from services.rag.rag_service import RagService
from services.i18n import t

# Set page config
st.set_page_config(
    page_title=t("quizzes.page_title"),
    page_icon="static/mountain_logo.png",
    layout="centered",
    initial_sidebar_state="auto",
)

# Initializing DB Refrences
root_ref: Reference = st.session_state["root_ref"]
user = st.session_state.get("user", {})
users_ref = root_ref.child("users")


@st.cache_resource
def init_rag_service():
    embedding_service = EmbeddingService()

    qdrant_service = QdrantService(
        url=st.secrets["qdrant"]["URL"],
        api_key=st.secrets["qdrant"]["API_KEY"],
        vector_size=embedding_service.vector_size,
        collection_name="learnpeak_knowledge",
    )

    qdrant_service.ensure_collection_exists()

    return RagService(
        qdrant_service=qdrant_service,
        embedding_service=embedding_service,
        gemini_client=st.session_state["client"],
    )


rag_service = init_rag_service()


@st.cache_resource
def get_quiz_services():
    return (
        QuizzesService(st.session_state["client"], rag_service),
        QuizzesHistory(st.session_state["root_ref"]),
    )


quizzes_service, quizzes_history = get_quiz_services()

st.session_state["quizzes_service"] = quizzes_service

_ARABIC_CHAR_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")


def detect_question_lang(question_text: str | None) -> str:
    """Detect whether a question is Arabic ('ar') or English ('en')."""
    if question_text and _ARABIC_CHAR_RE.search(question_text):
        return "ar"
    return "en"


def get_tf_options(q_lang: str) -> list[str]:
    """Return True/False labels matching the detected question language."""
    return ["صح", "خطأ"] if q_lang == "ar" else ["True", "False"]


def render_question_header(prefix: str, question_text: str, source_page=None):
    """Render a question and optional source page in its own detected direction."""
    q_lang = detect_question_lang(question_text)
    q_dir = "rtl" if q_lang == "ar" else "ltr"
    q_align = "right" if q_lang == "ar" else "left"

    st.markdown(
        f'<div dir="{q_dir}" style="text-align: {q_align}; unicode-bidi: isolate; font-weight: 600;">'
        f"{prefix}{question_text}</div>",
        unsafe_allow_html=True,
    )
    if source_page:
        st.markdown(
            f'<div dir="{q_dir}" style="text-align: {q_align}; unicode-bidi: isolate; '
            f'font-size: 0.875rem; opacity: 0.78; margin-top: 0.15rem;">'
            f"{t('quizzes.book_page', page=source_page)}</div>",
            unsafe_allow_html=True,
        )


def apply_question_choices_direction(widget_key: str, q_lang: str):
    """Align question widget and choices to the right for Arabic and left for English."""
    q_dir = "rtl" if q_lang == "ar" else "ltr"
    q_align = "right" if q_lang == "ar" else "left"
    edge_align = "flex-end" if q_lang == "ar" else "flex-start"

    st.markdown(
        f"""
        <style>
        div[data-testid="stElementContainer"]:has(.st-key-{widget_key}),
        .st-key-{widget_key} {{
            direction: {q_dir} !important;
            width: 100% !important;
            align-self: stretch !important;
        }}
        .st-key-{widget_key} [data-testid="stRadio"],
        .st-key-{widget_key} [data-testid="stRadio"] > div,
        .st-key-{widget_key} [data-testid="stRadio"] > div[role="radiogroup"] {{
            direction: {q_dir} !important;
            width: 100% !important;
            max-width: 100% !important;
            display: flex !important;
            flex-direction: column !important;
            align-items: {edge_align} !important;
        }}
        .st-key-{widget_key} [data-testid="stRadio"] label {{
            direction: {q_dir} !important;
            width: fit-content !important;
            justify-content: {edge_align} !important;
            text-align: {q_align} !important;
            unicode-bidi: isolate !important;
        }}
        .st-key-{widget_key} [data-testid="stRadio"] label > div,
        .st-key-{widget_key} [data-testid="stRadio"] label p {{
            direction: {q_dir} !important;
            text-align: {q_align} !important;
            unicode-bidi: isolate !important;
        }}
        .st-key-{widget_key} input {{
            direction: {q_dir} !important;
            text-align: {q_align} !important;
            unicode-bidi: isolate !important;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def display_quiz(quiz_questions: dict):
    answers = []
    for i, question in enumerate(quiz_questions.values()):
        q_lang = detect_question_lang(question.get("question"))
        widget_key = f"question{i}"

        render_question_header(
            prefix=f"Q{i + 1}: ",
            question_text=question["question"],
            source_page=question.get("source_page"),
        )
        apply_question_choices_direction(widget_key, q_lang)

        if question["type"] == "mcq":
            user_answer = st.radio(
                t("quizzes.choices_label"),
                question["choices"],
                key=widget_key,
                index=None,
                label_visibility="collapsed",
            )
            answers.append(user_answer)

        if question["type"] == "true_or_false":
            user_answer = st.radio(
                t("quizzes.choices_label"),
                get_tf_options(q_lang),
                key=widget_key,
                index=None,
                label_visibility="collapsed",
            )
            answers.append(user_answer)

        if question["type"] == "fill_in_the_blank":
            user_answer = st.text_input(
                t("quizzes.choices_label"),
                key=widget_key,
                placeholder=t("quizzes.answer_placeholder"),
                label_visibility="collapsed",
            )
            answers.append(user_answer)

        "---"

    return answers


def display_graded_quiz(quiz_questions: dict, quiz_grading: dict):
    for i, q_id in enumerate(quiz_questions):
        question = quiz_questions[q_id]
        question_result = quiz_grading[q_id]
        q_lang = detect_question_lang(question.get("question"))
        widget_key = f"question{i}"

        grade_icon = "✅" if question_result is True else "❌"
        render_question_header(
            prefix=f"{grade_icon} Q{i + 1}: ",
            question_text=question["question"],
            source_page=question.get("source_page"),
        )
        apply_question_choices_direction(widget_key, q_lang)

        if question["type"] == "mcq":
            st.radio(
                t("quizzes.choices_label"),
                question["choices"],
                key=widget_key,
                index=None,
                label_visibility="collapsed",
                disabled=True,
            )

        if question["type"] == "true_or_false":
            st.radio(
                t("quizzes.choices_label"),
                get_tf_options(q_lang),
                key=widget_key,
                index=None,
                label_visibility="collapsed",
                disabled=True,
            )

        if question["type"] == "fill_in_the_blank":
            st.text_input(
                t("quizzes.choices_label"),
                key=widget_key,
                placeholder=t("quizzes.answer_placeholder"),
                label_visibility="collapsed",
                disabled=True,
            )

        if question_result is not True:
            st.info(t("quizzes.ai_overview", overview=question_result))

        "---"


def _strip_leading_emoji(label: str | None) -> str:
    if not label:
        return ""
    parts = label.strip().split(" ", 1)
    if len(parts) == 2 and any(ord(ch) > 127 for ch in parts[0]):
        return parts[1].strip()
    return label.strip()


def auto_quiz_title(
    mode: str, subject_code: str | None, units: list, lessons: list
):
    """e.g. "Math Quiz · Units 1, 2 · Lesson 3" (the student can rename it later)"""
    subject_label = _strip_leading_emoji(t(f"subjects.{subject_code}")) if subject_code else ""
    if subject_label:
        kind = t("quizzes.title_parts.quiz") if mode == "generate" else t("quizzes.title_parts.questions")
        parts = [f"{subject_label} {kind}"]
    else:
        parts = [
            t("quizzes.title_parts.custom_quiz")
            if mode == "generate"
            else t("quizzes.title_parts.custom_questions")
        ]

    if units:
        label = (
            t("quizzes.title_parts.unit_singular")
            if len(units) == 1
            else t("quizzes.title_parts.unit_plural")
        )
        parts.append(f"{label} {', '.join(str(u) for u in sorted(units))}")
    if lessons:
        label = (
            t("quizzes.title_parts.lesson_singular")
            if len(lessons) == 1
            else t("quizzes.title_parts.lesson_plural")
        )
        parts.append(f"{label} {', '.join(str(l) for l in sorted(lessons))}")

    return " · ".join(parts)


def reset_quiz_state():
    """Back to the quiz creation screen"""
    for key in list(st.session_state.keys()):
        if key.startswith("question"):
            del st.session_state[key]  # old answers of the previous quiz

    st.session_state["quiz_started"] = False
    st.session_state["quiz_submitted"] = False

    st.session_state["quiz_id"] = None
    st.session_state["quiz_info"] = None
    st.session_state["quiz_questions"] = None
    st.session_state["quiz_grading"] = None

    st.session_state["grading_id"] = None
    st.session_state["grading_saved"] = False


def open_quiz(quiz: dict):
    """Load a quiz from history to display it"""
    for key in list(st.session_state.keys()):
        if key.startswith("question"):
            del st.session_state[key]  # old answers of the previous quiz

    st.session_state["quiz_grading"] = None
    st.session_state["grading_id"] = None
    st.session_state["grading_saved"] = False
    st.session_state["quiz_info"] = quiz["quiz_info"]
    st.session_state["quiz_questions"] = quiz["quiz_questions"]
    st.session_state["quiz_id"] = quiz["id"]
    st.session_state["quiz_started"] = True
    st.session_state["quiz_submitted"] = False
    st.session_state["scroll_to_top"] = True
    st.rerun()


# Scrolling Logic
if st.session_state.get("scroll_to_top"):
    js = """
    <script>
        window.parent.document.querySelector('section.stMain').scrollTo({top: 0});
    </script>
    """
    st.html(js, unsafe_allow_javascript=True)
    st.session_state["scroll_to_top"] = False


# Quiz modes
QUIZ_MODE_KEYS = ("generate", "extract")


def quiz_mode_css(active_mode: str):
    """Same card look as the subject buttons in the chat menu."""
    keys = [f"quiz_mode_{mode}" for mode in QUIZ_MODE_KEYS]
    buttons = ", ".join(f".st-key-{key} button" for key in keys)
    hovered = ", ".join(f".st-key-{key} button:hover" for key in keys)
    texts = ", ".join(f".st-key-{key} button p" for key in keys)

    st.html(f"""
        <style>
        {buttons} {{
            height: auto;
            padding: 16px;
            border-radius: 12px;
            border: 1px solid rgba(128, 128, 128, 0.2);
            text-align: center;
            display: block;
            transition: all 0.3s ease-in-out;
            white-space: pre-wrap;
        }}

        {hovered} {{
            border-color: var(--primary-color);
            filter: brightness(0.95);
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.2);
            transform: translateY(-2px);
        }}

        {texts} {{
            font-size: 15px;
            margin: 0;
            line-height: 1.5;
        }}

        .st-key-quiz_mode_{active_mode} button {{
            border-color: var(--primary-color);
            box-shadow: 0 0 0 1px var(--primary-color);
            background: color-mix(in srgb, var(--primary-color) 10%, transparent);
        }}
        </style>
        """)


# Creating the Quiz
if not st.session_state.get("quiz_started"):
    st.title(t("quizzes.builder.title"), anchor=False)
    "---"

    # Mode
    mode = st.session_state.get("quiz_mode", "generate")
    quiz_mode_css(mode)

    with st.container(border=False, horizontal=True, wrap=False, gap="small"):
        for mode_key in QUIZ_MODE_KEYS:
            mode_label = t(f"quizzes.modes.{mode_key}_label")
            mode_hint = t(f"quizzes.modes.{mode_key}_hint")
            if st.button(
                f"**{mode_label}**\n\n:gray[{mode_hint}]",
                key=f"quiz_mode_{mode_key}",
                use_container_width=True,
            ):
                st.session_state["quiz_mode"] = mode_key
                st.rerun()
    " "

    # Textbook Sources
    st.write(t("quizzes.builder.textbook_sources"))

    with st.container(border=False, horizontal=True, wrap=False, gap="small"):
        user_grade_code = user.get("grade") if user else None
        grade_index = (
            GRADE_CODES.index(user_grade_code)
            if user_grade_code in GRADE_CODES
            else 0
        )

        selected_grade_code = st.selectbox(
            t("quizzes.builder.grade"),
            options=GRADE_CODES,
            index=grade_index,
            format_func=lambda code: t(f"grades.{code}"),
            key="quiz_grade_select",
            placeholder=t("quizzes.builder.grade_placeholder"),
        )

        # Dynamically load subjects based on selected grade
        available_subject_codes = (
            get_subject_codes_for_grade(selected_grade_code)
            if selected_grade_code
            else SUBJECT_CODES
        )

        selected_subject_code = st.selectbox(
            t("quizzes.builder.subject"),
            options=available_subject_codes,
            index=0 if available_subject_codes else None,
            format_func=lambda code: t(f"subjects.{code}"),
            key="quiz_subject_select",
            placeholder=t("quizzes.builder.subject_placeholder"),
        )

        selected_units = st.multiselect(
            t("quizzes.builder.units"),
            options=UNIT_OPTIONS,
            key="quiz_units_select",
            placeholder=t("quizzes.builder.units_placeholder"),
        )

        selected_lessons = st.multiselect(
            t("quizzes.builder.lessons"),
            options=LESSON_OPTIONS,
            key="quiz_lessons_select",
            placeholder=t("quizzes.builder.lessons_placeholder"),
        )

    # External Sources (only used to write new questions)
    text = ""
    audios, videos, files = [], [], []
    youtube_videos_urls, web_urls = [], []

    if mode == "generate":
        "---"
        with st.expander(t("quizzes.builder.external_sources")):
            tab1, tab2, tab3, tab4, tab5 = st.tabs(
                (
                    t("quizzes.builder.tabs.text"),
                    t("quizzes.builder.tabs.audio"),
                    t("quizzes.builder.tabs.video"),
                    t("quizzes.builder.tabs.files"),
                    t("quizzes.builder.tabs.website"),
                )
            )

            with tab1:
                text = st.text_area(
                    t("quizzes.builder.text_label"),
                    height=200,
                    key="quiz_external_text",
                )

            with tab2:
                audios = st.file_uploader(
                    t("quizzes.builder.audio_label"),
                    accept_multiple_files=True,
                    type=(
                        "aac",
                        "flac",
                        "mp3",
                        "m4a",
                        "mpeg",
                        "mpga",
                        "mp4",
                        "ogg",
                        "pcm",
                        "wav",
                        "webm",
                    ),
                    key="quiz_external_audio",
                )

            with tab3:
                videos = st.file_uploader(
                    t("quizzes.builder.videos_label"),
                    accept_multiple_files=True,
                    type=(
                        "flv",
                        "mov",
                        "mpeg",
                        "mpegs",
                        "mpg",
                        "mp4",
                        "webm",
                        "wmv",
                        "3gpp",
                        "avi",
                    ),
                    key="quiz_external_video",
                )
                "---"

                st.write(t("quizzes.builder.youtube_title"))
                col1, _, _ = st.columns(3)
                number = col1.number_input(
                    t("quizzes.builder.number_label"),
                    min_value=0,
                    value=1,
                    key="quiz_youtube_count",
                )
                " "

                for i in range(number):
                    i += 1
                    youtube_video = st.text_input(
                        t("quizzes.builder.youtube_item", index=i),
                        key=f"youtube_video_{i}",
                        placeholder=t("quizzes.builder.youtube_placeholder"),
                    )
                    if youtube_video:
                        youtube_videos_urls.append(youtube_video)

            with tab4:
                files = st.file_uploader(
                    t("quizzes.builder.files_label"),
                    accept_multiple_files=True,
                    type=("pdf", "docx", "pptx", "xlsx", "txt", "html", "md"),
                    key="quiz_external_files",
                )

            with tab5:
                st.write(t("quizzes.builder.websites_title"))
                col1, _, _ = st.columns(3)
                number = col1.number_input(
                    t("quizzes.builder.number_label"),
                    min_value=0,
                    value=1,
                    max_value=20,
                    key="quiz_website_count",
                )
                " "

                for i in range(number):
                    i += 1
                    web_url = st.text_input(
                        t("quizzes.builder.website_item", index=i),
                        key=f"web_url_{i}",
                        placeholder=t("quizzes.builder.website_placeholder"),
                    )
                    if web_url:
                        web_urls.append(web_url)

            " "
            st.info(t("quizzes.builder.multiple_sources_info"), icon="ℹ️")
    " "

    # Number of questions
    number_of_questions = st.number_input(
        t("quizzes.builder.num_questions"),
        min_value=1,
        value=5,
        max_value=100,
        key="quiz_num_questions",
        help=(
            t("quizzes.builder.num_questions_extract_help")
            if mode == "extract"
            else None
        ),
    )
    " "

    # Difficulty
    difficulty_options = ("Auto", "Very Easy", "Easy", "Medium", "Hard", "Very Hard")
    st.write(t("quizzes.builder.difficulty_label"))
    difficulty = st.select_slider(
        t("quizzes.builder.difficulty_aria"),
        options=difficulty_options,
        format_func=lambda d: t(f"quizzes.builder.difficulties.{d}"),
        key="quiz_difficulty_slider",
        label_visibility="collapsed",
    )

    # Custom instructions
    custom_inst = st.text_area(
        t("quizzes.builder.custom_instructions"),
        height=120,
        key="quiz_custom_instructions",
        placeholder=t("quizzes.builder.custom_instructions_placeholder"),
    )

    " "
    if st.button(
        t("quizzes.builder.generate_btn")
        if mode == "generate"
        else t("quizzes.builder.extract_btn"),
        type="primary",
        icon="✨" if mode == "generate" else "📄",
        use_container_width=True,
        key="quiz_submit_builder_btn",
    ):
        title = auto_quiz_title(
            mode, selected_subject_code, selected_units, selected_lessons
        )
        has_book = bool(selected_grade_code and selected_subject_code)
        quiz_questions = None

        if mode == "extract":
            # Questions pages of the student's preferred external book only
            with st.spinner(t("quizzes.builder.finding_pages"), show_time=True):
                question_pages = (
                    quizzes_service.get_question_pages(
                        user,
                        selected_grade_code,
                        selected_subject_code,
                        selected_units,
                        selected_lessons,
                    )
                    if has_book
                    else ""
                )

            if not question_pages:
                st.warning(t("quizzes.builder.no_question_pages"))
            else:
                with st.spinner(t("quizzes.builder.picking_questions"), show_time=True):
                    try:
                        quiz_questions = quizzes_service.extract_questions(
                            title=title,
                            number_of_questions=number_of_questions,
                            difficulty=difficulty,
                            question_pages=question_pages,
                            custom_instructions=custom_inst,
                        )
                    except RuntimeError as e:
                        st.error(t("quizzes.builder.extract_error", error=str(e)))

                if quiz_questions and len(quiz_questions) < number_of_questions:
                    st.toast(
                        t(
                            "quizzes.builder.fewer_questions_toast",
                            found=len(quiz_questions),
                            requested=number_of_questions,
                        ),
                        icon="ℹ️",
                    )

        else:
            audio_data = [
                {"bytes": audio.getvalue(), "name": audio.name} for audio in audios
            ]
            video_data = [
                {"bytes": video.getvalue(), "name": video.name} for video in videos
            ]
            file_data = [
                {"bytes": file.getvalue(), "name": file.name} for file in files
            ]
            has_external = bool(
                text.strip()
                or audio_data
                or video_data
                or file_data
                or youtube_videos_urls
                or web_urls
            )

            book_text = ""
            if has_book:
                with st.spinner(t("quizzes.builder.preparing_sources"), show_time=True):
                    book_text = quizzes_service.get_book_sources(
                        user,
                        selected_grade_code,
                        selected_subject_code,
                        selected_units,
                        selected_lessons,
                    )

            if has_book and not book_text:
                suffix = (
                    t("quizzes.builder.no_book_content_external")
                    if has_external
                    else t("quizzes.builder.no_book_content_add_source")
                )
                st.warning(t("quizzes.builder.no_book_content_base") + suffix)

            if book_text or has_external:
                with st.spinner(t("quizzes.builder.generating_quiz"), show_time=True):
                    try:
                        quiz_questions = quizzes_service.generate_quiz(
                            title=title,
                            number_of_questions=number_of_questions,
                            difficulty=difficulty,
                            book_text=book_text,
                            text=text,
                            audios=audio_data,
                            videos=video_data,
                            youtube_videos_urls=youtube_videos_urls,
                            files=file_data,
                            web_urls=web_urls,
                            custom_instructions=custom_inst,
                        )
                    except RuntimeError as e:
                        st.error(str(e))

        if quiz_questions:
            st.session_state["quiz_info"] = {
                "title": title,
                "number_of_questions": len(quiz_questions),
                "difficulty": difficulty,
                "mode": mode,
            }
            st.session_state["quiz_questions"] = quiz_questions
            st.session_state["quiz_started"] = True
            st.session_state["scroll_to_top"] = True
            st.rerun()

# Generated the Quiz
else:
    # Solving the Quiz
    if not st.session_state.get("quiz_submitted"):
        st.title(
            t("quizzes.active.quiz_title", title=st.session_state["quiz_info"]["title"])
        )
        "---"

        answers = display_quiz(st.session_state["quiz_questions"])

        if st.button(
            t("quizzes.active.end_quiz_btn"),
            icon="❌",
            use_container_width=True,
            key="end_quiz_btn",
        ):

            def end_quiz():
                st.session_state["quiz_started"] = False
                st.session_state["scroll_to_top"] = True
                st.rerun()

            if any(answers):

                @st.dialog(t("quizzes.active.end_quiz_dialog_title"))
                def end_quiz_dialog():
                    st.write(t("quizzes.active.end_quiz_confirm"))
                    st.info(t("quizzes.active.end_quiz_unsaved_info"))

                    col1, col2 = st.columns(2)
                    if col1.button(
                        t("quizzes.active.no_btn"),
                        type="primary",
                        use_container_width=True,
                        key="end_quiz_no_btn",
                    ):
                        st.rerun()

                    if col2.button(
                        t("quizzes.active.yes_btn"),
                        use_container_width=True,
                        key="end_quiz_yes_btn",
                    ):
                        end_quiz()

                end_quiz_dialog()

            else:
                end_quiz()

        if st.button(
            t("quizzes.active.submit_btn"),
            type="primary",
            icon="🚀",
            use_container_width=True,
            key="submit_quiz_btn",
        ):

            if not all(answers):

                @st.dialog(t("quizzes.active.uncompleted_title"))
                def missing_answers_dialog():
                    st.write(t("quizzes.active.submit_confirm"))
                    st.info(t("quizzes.active.empty_answers_info"))

                    col1, col2 = st.columns(2)
                    if col1.button(
                        t("quizzes.active.no_btn"),
                        type="primary",
                        use_container_width=True,
                        key="submit_uncompleted_no_btn",
                    ):
                        st.rerun()

                    if col2.button(
                        t("quizzes.active.yes_btn"),
                        use_container_width=True,
                        key="submit_uncompleted_yes_btn",
                    ):
                        quiz_grading = st.session_state.quizzes_service.grade_quiz(
                            st.session_state["quiz_questions"], answers
                        )
                        st.session_state["quiz_grading"] = quiz_grading
                        st.session_state["quiz_submitted"] = True
                        st.session_state["scroll_to_top"] = True
                        st.rerun()

                missing_answers_dialog()

            else:
                with st.spinner(t("quizzes.active.grading_spinner")):
                    quiz_grading = st.session_state.quizzes_service.grade_quiz(
                        st.session_state["quiz_questions"], answers
                    )

                st.session_state["quiz_grading"] = quiz_grading
                st.session_state["quiz_submitted"] = True
                st.session_state["scroll_to_top"] = True
                st.rerun()

        # Auto-save quiz if not already saved
        if (
            not st.session_state.get("quiz_id")
            and st.session_state["quiz_info"]
            and st.session_state["quiz_questions"]
        ):
            if not st.session_state.get("user") and not st.session_state.get(
                "quiz_sign_in_offer", False
            ):

                @st.dialog(t("quizzes.active.sign_in_dialog_title"))
                def sign_in_offer():
                    st.info(t("quizzes.active.sign_in_save_info"))

                    if st.button(
                        t("quizzes.active.sign_in_btn"),
                        type="primary",
                        icon="🔐",
                        use_container_width=True,
                        key="quiz_dialog_signin_btn",
                    ):
                        st.session_state["page_before_auth"] = "quizzes"
                        st.switch_page("pages/auth/signin.py")

                    if st.button(
                        t("quizzes.active.create_account_btn"),
                        type="primary",
                        icon="👤",
                        use_container_width=True,
                        key="quiz_dialog_signup_btn",
                    ):
                        st.session_state["page_before_auth"] = "quizzes"
                        st.switch_page("pages/auth/signup.py")

                sign_in_offer()
                st.session_state["quiz_sign_in_offer"] = True

            elif st.session_state.get("user"):
                st.session_state["quiz_id"] = quizzes_history.save_quiz(
                    st.session_state["user"]["uid"],
                    st.session_state["quiz_info"],
                    st.session_state["quiz_questions"],
                )
                st.session_state["quizzes_history"] = None  # refresh the sidebar

    # Submitted the Quiz - Display Grading
    else:
        st.title(
            t("quizzes.graded.title", title=st.session_state["quiz_info"]["title"])
        )
        "---"

        display_graded_quiz(
            st.session_state["quiz_questions"], st.session_state["quiz_grading"]
        )

        if (
            st.session_state.get("user")
            and st.session_state.get("quiz_id")
            and not st.session_state.get("grading_saved")
        ):
            grading_id = quizzes_history.save_quiz_grading(
                st.session_state["user"]["uid"],
                st.session_state["quiz_id"],
                st.session_state["quiz_grading"],
            )

            st.session_state["grading_id"] = grading_id
            st.session_state["grading_saved"] = True

        col1, col2 = st.columns(2)

        if col1.button(
            t("quizzes.graded.generate_new_btn"),
            type="primary",
            icon="📝",
            use_container_width=True,
            key="generate_new_quiz_btn",
        ):
            st.session_state["quiz_started"] = False
            st.session_state["quiz_submitted"] = False

            st.session_state["quiz_id"] = None
            st.session_state["quiz_info"] = None
            st.session_state["quiz_questions"] = None
            st.session_state["quiz_grading"] = None

            st.session_state["grading_id"] = None
            st.session_state["grading_saved"] = False

            st.session_state["scroll_to_top"] = True
            st.rerun()

        if col2.button(
            t("quizzes.graded.retake_btn"),
            icon="🔃",
            use_container_width=True,
            key="retake_quiz_btn",
        ):
            st.session_state["quiz_submitted"] = False
            st.session_state["quiz_grading"] = None

            st.session_state["grading_id"] = None
            st.session_state["grading_saved"] = False

            st.session_state["scroll_to_top"] = True
            st.rerun()


# --- Sidebar: Quizzes History ---
if "quizzes_sidebar_key" not in st.session_state:
    st.session_state["quizzes_sidebar_key"] = 0


def bump_sidebar():
    """New widget keys, so the popovers start closed after a change"""
    st.session_state["quizzes_sidebar_key"] += 1
    st.session_state["quizzes_history"] = None


def close_popover(key: str):
    st.session_state[key] = False


@st.dialog(t("quizzes.sidebar.rename_dialog_title"))
def rename_quiz_dialog(quiz_id: str, current_title: str, counter: int):
    with st.form(
        key=f"rename_quiz_form_{quiz_id}_{counter}", border=False, clear_on_submit=False
    ):
        new_title = st.text_input(
            t("quizzes.sidebar.rename_placeholder"),
            value=current_title,
            icon="✍️",
            label_visibility="collapsed",
        )
        col_save, col_cancel = st.columns(2, wrap=False)
        submitted = col_save.form_submit_button(
            t("quizzes.sidebar.save_btn"), type="primary", use_container_width=True
        )
        cancelled = col_cancel.form_submit_button(
            t("quizzes.sidebar.cancel_btn"), use_container_width=True
        )

    if cancelled:
        st.rerun()

    if submitted:
        cleaned_title = new_title.strip()
        if not cleaned_title:
            st.warning(t("quizzes.sidebar.empty_name_warning"))
            return

        if cleaned_title != current_title:
            quizzes_history.rename_quiz(
                st.session_state["user"]["uid"], quiz_id, cleaned_title
            )

            # Keep the quiz on screen in sync
            if st.session_state.get("quiz_id") == quiz_id and st.session_state.get(
                "quiz_info"
            ):
                st.session_state["quiz_info"]["title"] = cleaned_title

            bump_sidebar()

        # Full rerun closes the dialog and refreshes the sidebar
        st.rerun()


@st.fragment
def render_sidebar_quizzes():
    if not st.session_state.get("user"):
        st.info(t("quizzes.sidebar.sign_in_to_save"))
        return

    if st.session_state.get("quizzes_history") is None:
        st.session_state["quizzes_history"] = quizzes_history.get_saved_quizzes(
            st.session_state["user"]["uid"]
        )

    quizzes = st.session_state["quizzes_history"] or []

    if not quizzes:
        st.info(t("quizzes.sidebar.no_quizzes"))
        return

    counter = st.session_state["quizzes_sidebar_key"]

    for quiz in quizzes:
        quiz_title = quiz["quiz_info"]["title"]

        with st.container(
            border=False,
            horizontal=True,
            vertical_alignment="center",
            wrap=False,
            gap="xsmall",
        ):
            if st.button(
                quiz_title,
                key=f"quiz_{quiz['id']}_{counter}",
                use_container_width=True,
                wrap=False,
            ):
                open_quiz(quiz)

            popover_key = f"quiz_popover_{quiz['id']}_{counter}"

            with st.popover(":material/more_vert:", key=popover_key, width=40):
                if st.button(
                    t("quizzes.sidebar.rename_btn"),
                    key=f"rename_quiz_btn_{quiz['id']}_{counter}",
                    icon=":material/edit:",
                    use_container_width=True,
                    on_click=close_popover,
                    args=(popover_key,),
                ):
                    rename_quiz_dialog(quiz["id"], quiz_title, counter)

                if st.button(
                    t("quizzes.sidebar.delete_btn"),
                    key=f"delete_quiz_{quiz['id']}_{counter}",
                    icon=":material/delete:",
                    use_container_width=True,
                    on_click=close_popover,
                    args=(popover_key,),
                ):
                    quizzes_history.delete_quiz(
                        st.session_state["user"]["uid"], quiz["id"]
                    )

                    # Deleting the quiz that is open sends you back to creation
                    if st.session_state.get("quiz_id") == quiz["id"]:
                        reset_quiz_state()
                        st.session_state["scroll_to_top"] = True

                    bump_sidebar()
                    st.rerun()


with st.sidebar:
    st.title(t("quizzes.sidebar.title"))
    if st.button(
        t("quizzes.sidebar.new_quiz_btn"),
        type="primary",
        icon=":material/edit_square:",
        use_container_width=True,
        key="new_quiz_btn",
    ):
        reset_quiz_state()
        st.session_state["scroll_to_top"] = True
        st.rerun()

    st.caption(t("quizzes.sidebar.your_quizzes"))
    render_sidebar_quizzes()