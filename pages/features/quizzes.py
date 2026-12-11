import streamlit as st
from firebase_admin.db import Reference
import re
import time
from services.quizzes.service import QuizzesService, QuizzesHistory
from config import *
from services.rag.embedding_service import EmbeddingService
from services.rag.qdrant_service import QdrantService
from services.rag.rag_service import RagService

# Set page config
st.set_page_config(
    page_title="Quiz Generation - LearnPeak",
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


def display_quiz(quiz_questions: dict):
    answers = []
    for i, question in enumerate(quiz_questions.values()):
        st.write(f"**Q{i+1}: {question["question"]}**")
        if question.get("source_page"):
            st.caption(f"📖 Book page {question['source_page']}")

        if question["type"] == "mcq":
            user_answer = st.radio(
                "Choices:",
                question["choices"],
                key=f"question{i}",
                index=None,
                label_visibility="collapsed",
            )
            answers.append(user_answer)

        if question["type"] == "true_or_false":
            user_answer = st.radio(
                "Choices:",
                ["True", "False"],
                key=f"question{i}",
                index=None,
                label_visibility="collapsed",
            )
            answers.append(user_answer)

        if question["type"] == "fill_in_the_blank":
            user_answer = st.text_input(
                "Choices:",
                key=f"question{i}",
                placeholder="Your Answer",
                label_visibility="collapsed",
            )
            answers.append(user_answer)

        "---"

    return answers


def display_graded_quiz(quiz_questions: dict, quiz_grading: dict):
    for i, id in enumerate(quiz_questions):
        question_result = quiz_grading[id]

        grade_icon = "✅" if question_result == True else "❌"
        st.write(f"**{grade_icon} Q{i+1}: {quiz_questions[id]["question"]}**")
        if quiz_questions[id].get("source_page"):
            st.caption(f"📖 Book page {quiz_questions[id]['source_page']}")

        if quiz_questions[id]["type"] == "mcq":
            st.radio(
                "Choices:",
                quiz_questions[id]["choices"],
                key=f"question{i}",
                index=None,
                label_visibility="collapsed",
                disabled=True,
            )

        if quiz_questions[id]["type"] == "true_or_false":
            st.radio(
                "Choices:",
                ["True", "False"],
                key=f"question{i}",
                index=None,
                label_visibility="collapsed",
                disabled=True,
            )

        if quiz_questions[id]["type"] == "fill_in_the_blank":
            st.text_input(
                "Choices:",
                key=f"question{i}",
                placeholder="Your Answer",
                label_visibility="collapsed",
                disabled=True,
            )

        if question_result != True:
            st.info(f"**AI Overview**: {question_result}")

        "---"


def auto_quiz_title(mode: str, subject_label: str | None, units: list, lessons: list):
    """e.g. "Math Quiz · Units 1, 2 · Lesson 3" (the student can rename it later)"""
    kind = "Quiz" if mode == "generate" else "Questions"
    subject = re.sub(r"^[^\w]+", "", subject_label or "").strip()

    parts = [f"{subject} {kind}" if subject else f"Custom {kind}"]
    if units:
        label = "Unit" if len(units) == 1 else "Units"
        parts.append(f"{label} {', '.join(str(u) for u in sorted(units))}")
    if lessons:
        label = "Lesson" if len(lessons) == 1 else "Lessons"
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
    # , behavior: 'smooth'
    st.html(js, unsafe_allow_javascript=True)
    st.session_state["scroll_to_top"] = False


# Quiz modes
QUIZ_MODES = {
    "generate": ("✨ Generate Quiz", "New questions written by AI"),
    "extract": ("📄 Extract Questions", "Real questions from your book"),
}


def quiz_mode_css(active_mode: str):
    """Same card look as the subject buttons in the chat menu."""
    keys = [f"quiz_mode_{mode}" for mode in QUIZ_MODES]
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
    st.title("📝 Quiz Generation", anchor=False)
    "---"

    # Mode
    mode = st.session_state.get("quiz_mode", "generate")
    quiz_mode_css(mode)

    with st.container(border=False, horizontal=True, wrap=False, gap="small"):
        for mode_key, (mode_label, mode_hint) in QUIZ_MODES.items():
            if st.button(
                f"**{mode_label}**\n\n:gray[{mode_hint}]",
                key=f"quiz_mode_{mode_key}",
                use_container_width=True,
            ):
                st.session_state["quiz_mode"] = mode_key
                st.rerun()
    " "

    # Textbook Sources
    st.write("📚 **Textbook Sources**")

    with st.container(border=False, horizontal=True, wrap=False, gap="small"):
        grade_options = list(GRADES.keys())
        user_grade_label = get_key_by_value(GRADES, user.get("grade")) if user else None
        grade_index = (
            grade_options.index(user_grade_label)
            if user_grade_label in grade_options
            else 0
        )

        selected_grade = st.selectbox(
            "Grade", grade_options, index=grade_index, placeholder="Choose your grade"
        )

        # Dynamically load subjects based on selected grade
        selected_grade_code = GRADES.get(selected_grade) if selected_grade else None
        available_subjects_dict = (
            get_subjects_for_grade(selected_grade_code)
            if selected_grade_code
            else SUBJECTS
        )
        subject_options = list(available_subjects_dict.keys())

        selected_subject = st.selectbox(
            "Subject",
            subject_options,
            index=0 if subject_options else None,
            placeholder="Choose a subject",
        )

        selected_units = st.multiselect("Units", UNIT_OPTIONS, placeholder="All")

        selected_lessons = st.multiselect("Lessons", LESSON_OPTIONS, placeholder="All")

    # External Sources (only used to write new questions)
    text = ""
    audios, videos, files = [], [], []
    youtube_videos_urls, web_urls = [], []

    if mode == "generate":
        "---"
        with st.expander("🔗 **External Sources**"):
            tab1, tab2, tab3, tab4, tab5 = st.tabs(
                ("📝 Text", "🎧 Audio", "🎥 Video", "📕 Files", "🌐 Website")
            )

            with tab1:
                text = st.text_area("**Text**", height=200)

            with tab2:
                audios = st.file_uploader(
                    "**Audio**",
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
                )

            with tab3:
                videos = st.file_uploader(
                    "**Videos**",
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
                )
                "---"

                st.write("**YouTube Videos**")
                col1, _, _ = st.columns(3)
                number = col1.number_input("Number", min_value=0, value=1)
                " "

                for i in range(number):
                    i += 1
                    youtube_video = st.text_input(
                        f"YouTube Video {i}",
                        key=f"youtube_video_{i}",
                        placeholder="Video URL",
                    )
                    if youtube_video:
                        youtube_videos_urls.append(youtube_video)

            with tab4:
                files = st.file_uploader(
                    "**Files**",
                    accept_multiple_files=True,
                    type=("pdf", "docx", "pptx", "xlsx", "txt", "html", "md"),
                )

            with tab5:
                st.write("**Websites**")
                col1, _, _ = st.columns(3)
                number = col1.number_input("Number", min_value=0, value=1, max_value=20)
                " "

                for i in range(number):
                    i += 1
                    web_url = st.text_input(
                        f"Website {i}", key=f"web_url_{i}", placeholder="Website URL"
                    )
                    if web_url:
                        web_urls.append(web_url)

            " "
            st.info("You can provide more than one source.", icon="ℹ️")
    " "

    # Number of questions
    number_of_questions = st.number_input(
        "**Number of Questions :red[*]**",
        min_value=1,
        value=5,
        max_value=100,
        help=(
            "The maximum. You get fewer if your book has fewer suitable questions."
            if mode == "extract"
            else None
        ),
    )
    " "

    # Difficulty
    st.write("**Difficulty :red[*]**")
    difficulty = st.select_slider(
        "**Difficulty**",
        options=("Auto", "Very Easy", "Easy", "Medium", "Hard", "Very Hard"),
        label_visibility="collapsed",
    )

    # Custom instructions
    custom_inst = st.text_area(
        "**Custom instructions**",
        height=120,
        placeholder="e.g. Limit the quiz to this part",
    )

    " "
    if st.button(
        "Generate Quiz" if mode == "generate" else "Extract Questions",
        type="primary",
        icon="✨" if mode == "generate" else "📄",
        use_container_width=True,
    ):
        title = auto_quiz_title(
            mode, selected_subject, selected_units, selected_lessons
        )
        selected_grade_value = GRADES[selected_grade] if selected_grade else None
        selected_subject_value = (
            SUBJECTS[selected_subject] if selected_subject else None
        )
        has_book = bool(selected_grade_value and selected_subject_value)
        quiz_questions = None

        if mode == "extract":
            # Questions pages of the student's preferred external book only
            with st.spinner("Finding the questions pages...", show_time=True):
                question_pages = (
                    quizzes_service.get_question_pages(
                        user,
                        selected_grade_value,
                        selected_subject_value,
                        selected_units,
                        selected_lessons,
                    )
                    if has_book
                    else ""
                )

            if not question_pages:
                st.warning(
                    "No questions pages were found in your book for the selected "
                    "units and lessons. Try different ones."
                )
            else:
                with st.spinner("Picking questions from your book...", show_time=True):
                    try:
                        quiz_questions = quizzes_service.extract_questions(
                            title=title,
                            number_of_questions=number_of_questions,
                            difficulty=difficulty,
                            question_pages=question_pages,
                            custom_instructions=custom_inst,
                        )
                    except RuntimeError as e:
                        st.error(f"{e} Try other units or lessons.")

                if quiz_questions and len(quiz_questions) < number_of_questions:
                    st.toast(
                        f"Found {len(quiz_questions)} suitable questions "
                        f"(you asked for {number_of_questions}).",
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
                with st.spinner("Preparing your sources...", show_time=True):
                    book_text = quizzes_service.get_book_sources(
                        user,
                        selected_grade_value,
                        selected_subject_value,
                        selected_units,
                        selected_lessons,
                    )

            if has_book and not book_text:
                st.warning(
                    "No textbook content was found for the selected filters."
                    + (
                        " Using your external sources only."
                        if has_external
                        else " Add an external source or change the filters."
                    )
                )

            if book_text or has_external:
                with st.spinner("Generating your Quiz...", show_time=True):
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
        st.title(f"📃 Quiz - :blue[{st.session_state["quiz_info"]["title"]}]")
        "---"

        answers = display_quiz(st.session_state["quiz_questions"])

        if st.button("End Quiz", icon="❌", use_container_width=True):

            def end_quiz():
                st.session_state["quiz_started"] = False
                st.session_state["scroll_to_top"] = True
                st.rerun()

            if any(answers):

                @st.dialog("End Quiz")
                def end_quiz_dialog():
                    st.write("**Are you sure you want to end this quiz?**")
                    st.info("Your answers will not be saved!")

                    col1, col2 = st.columns(2)
                    if col1.button("No", type="primary", use_container_width=True):
                        st.rerun()

                    if col2.button("Yes", use_container_width=True):
                        end_quiz()

                end_quiz_dialog()

            else:
                end_quiz()

        if st.button("Submit", type="primary", icon="🚀", use_container_width=True):

            if not all(answers):

                @st.dialog("Uncompleted Answers")
                def missing_answers_dialog():
                    st.write("**Are you sure you want to submit the quiz?**")
                    st.info("Some answer fields are empty")

                    col1, col2 = st.columns(2)
                    if col1.button("No", type="primary", use_container_width=True):
                        st.rerun()

                    if col2.button("Yes", use_container_width=True):
                        quiz_grading = st.session_state.quizzes_service.grade_quiz(
                            st.session_state["quiz_questions"], answers
                        )
                        st.session_state["quiz_grading"] = quiz_grading
                        st.session_state["quiz_submitted"] = True
                        st.session_state["scroll_to_top"] = True
                        st.rerun()

                missing_answers_dialog()

            else:
                with st.spinner("Grading your Quiz..."):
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

                @st.dialog("Get Started")
                def sign_in_offer():
                    st.info("Sign In to start saving your history!")

                    if st.button(
                        "Sign In", type="primary", icon="🔐", use_container_width=True
                    ):
                        st.session_state["page_before_auth"] = "quizzes"
                        st.switch_page("pages/auth/signin.py")

                    if st.button(
                        "Create Account",
                        type="primary",
                        icon="👤",
                        use_container_width=True,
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
        st.title(f"💯 Quiz Grading - {st.session_state["quiz_info"]["title"]}")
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
            "Generate A New Quiz", type="primary", icon="📝", use_container_width=True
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

        if col2.button("Retake The Quiz", icon="🔃", use_container_width=True):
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


@st.dialog("Rename this quiz")
def rename_quiz_dialog(quiz_id: str, current_title: str, counter: int):
    with st.form(
        key=f"rename_quiz_form_{quiz_id}_{counter}", border=False, clear_on_submit=False
    ):
        new_title = st.text_input(
            "New quiz name",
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
        cleaned_title = new_title.strip()
        if not cleaned_title:
            st.warning("Quiz name cannot be empty.")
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
        st.info("Sign in to save your quizzes.")
        return

    if st.session_state.get("quizzes_history") is None:
        st.session_state["quizzes_history"] = quizzes_history.get_saved_quizzes(
            st.session_state["user"]["uid"]
        )

    quizzes = st.session_state["quizzes_history"] or []

    if not quizzes:
        st.info("No quizzes found. Create your first one!")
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
                    "Rename",
                    key=f"rename_quiz_btn_{quiz['id']}_{counter}",
                    icon=":material/edit:",
                    use_container_width=True,
                    on_click=close_popover,
                    args=(popover_key,),
                ):
                    rename_quiz_dialog(quiz["id"], quiz_title, counter)

                if st.button(
                    "Delete",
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
    st.title("📝 Quizzes")
    if st.button(
        "New quiz",
        type="primary",
        icon=":material/edit_square:",
        use_container_width=True,
        key="new_quiz_btn",
    ):
        reset_quiz_state()
        st.session_state["scroll_to_top"] = True
        st.rerun()

    st.caption("Your quizzes")
    render_sidebar_quizzes()
