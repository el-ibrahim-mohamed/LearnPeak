import streamlit as st
from services.rag.chat_service import ChatService
from services.rag.chat_state import open_chat, start_new_chat
from config import *
from services.i18n import t
import time

# Set page config
st.set_page_config(
    page_title=t("chat_menu.page_title"),
    page_icon="static/mountain_logo.png",
    layout="centered",
    initial_sidebar_state="auto",
)

user: dict = st.session_state.get("user", {})

# Loading the RAG system
st.sidebar.title(t("chat_menu.rag.sidebar_title"))
with st.spinner(t("chat_menu.rag.loading_system"), show_time=True):
    with st.spinner(t("chat_menu.rag.importing_services")):
        from qdrant_client.models import PayloadSchemaType
        from services.rag.embedding_service import EmbeddingService
        from services.rag.qdrant_service import QdrantService
        from services.rag.rag_service import RagService

    # Initialize Services
    start = time.time()

    @st.cache_resource
    def init_qdrant_service(vector_size: int):
        qdrant_service = QdrantService(
            url=st.secrets["qdrant"]["URL"],
            api_key=st.secrets["qdrant"]["API_KEY"],
            vector_size=vector_size,
        )
        return qdrant_service

    qdrant_service = init_qdrant_service(EMBEDDING_VECTOR_SIZE)
    print(f"QDRANT: {time.time() - start}")

    start = time.time()

    @st.cache_resource
    def init_rag_services():
        start2 = time.time()
        embedding_service = EmbeddingService()
        print(f"EMBEDDING: {time.time() - start2}")

        rag_service = RagService(
            qdrant_service=qdrant_service,
            embedding_service=embedding_service,
            gemini_client=st.session_state["client"],
            root_ref=st.session_state.get("root_ref"),
        )
        return rag_service

    rag_service = init_rag_services()

    print(f"RAG: {time.time() - start}")


if user and user.get("uid"):
    chat_service = ChatService(st.session_state.get("root_ref"), user["uid"])

if "sidebar_update_key" not in st.session_state:
    st.session_state["sidebar_update_key"] = 0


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


@st.dialog(t("chat_menu.rename_dialog.title"))
def rename_chat(chat_id: str, current_title: str, counter: int):
    with st.form(
        key=f"rename_chat_form_{chat_id}_{counter}", border=False, clear_on_submit=False
    ):
        new_chat_title = st.text_input(
            t("chat_menu.rename_dialog.placeholder"),
            value=current_title,
            icon="✍️",
            label_visibility="collapsed",
        )
        col_save, col_cancel = st.columns(2, wrap=False)
        submitted = col_save.form_submit_button(
            t("chat_menu.rename_dialog.save"), type="primary", use_container_width=True
        )
        cancelled = col_cancel.form_submit_button(
            t("chat_menu.rename_dialog.cancel"), use_container_width=True
        )

    if cancelled:
        st.rerun()

    if submitted:
        cleaned_title = new_chat_title.strip()
        if not cleaned_title:
            st.warning(t("chat_menu.rename_dialog.empty_warning"))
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

                        open_chat(chat["id"], db_chat_messages)
                        st.switch_page("pages/features/chat.py")

                    popover_key = f"chat_popover_{chat['id']}_{counter}"

                    with st.popover(":material/more_vert:", key=popover_key, width=40):
                        if st.button(
                            t("quizzes.sidebar.rename_btn"),
                            key=f"rename_chat_btn_{chat['id']}_{counter}",
                            icon=":material/edit:",
                            use_container_width=True,
                            on_click=close_popover,
                            args=(popover_key,),
                        ):
                            rename_chat(chat["id"], chat["title"], counter)

                        if st.button(
                            t("quizzes.sidebar.delete_btn"),
                            key=f"del_{chat['id']}_{counter}",
                            icon=":material/delete:",
                            use_container_width=True,
                            on_click=close_popover,
                            args=(popover_key,),
                        ):
                            chat_service.delete_chat(chat["id"])
                            clear_cached_chats()

                            st.session_state["sidebar_update_key"] = counter + 1
                            # Keep the open chat unless it is the one deleted
                            if chat["id"] == st.session_state.get("current_chat_id"):
                                start_new_chat()
                            st.rerun()

        else:
            st.info(t("chat_menu.sidebar.no_chats_found"))

    else:
        st.info(t("chat_menu.sidebar.sign_in_to_save"))


@st.dialog(t("chat_menu.info_dialog.title"), icon=":material/info:")
def chat_system_info():
    st.markdown(t("chat_menu.info_dialog.disclaimer"))

    st.subheader(t("chat_menu.info_dialog.limitations_title"))
    st.caption(t("chat_menu.info_dialog.limitations_caption"))

    st.markdown(t("chat_menu.info_dialog.limitations_body"))

    st.subheader(t("chat_menu.info_dialog.tips_title"))
    st.markdown(t("chat_menu.info_dialog.tips_body"))

    if st.button(
        t("chat_menu.info_dialog.got_it"),
        type="primary",
        use_container_width=True,
        key="chat_info_got_it_btn",
    ):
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
        st.button(
            t("chat_menu.sidebar.menu_btn"),
            icon=":material/format_list_bulleted:",
            use_container_width=True,
            key="chat_menu_sidebar_btn",
        )

        st.button(
            "",
            on_click=chat_system_info,
            icon=":material/info:",
            key="chat_menu_info_btn",
        )

    if st.button(
        t("chat_menu.sidebar.new_chat_btn"),
        key="new_chat_btn",
        help=t("chat_menu.sidebar.new_chat_help"),
        type="primary",
        icon=":material/edit_square:",
        use_container_width=True,
        shortcut="Ctrl+Shift+O",
    ):
        start_new_chat()
        st.switch_page("pages/features/chat.py")

    st.caption(t("chat_menu.sidebar.your_chats"))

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


# Menu page content
st.title(t("chat_menu.title"), anchor=False)

st.markdown(
    f"""
    <div style="
        background: linear-gradient(135deg, rgba(66, 133, 244, 0.08) 0%, rgba(155, 114, 203, 0.08) 100%);
        border: 1px solid rgba(128, 128, 128, 0.2);
        border-radius: 12px;
        padding: 14px 18px;
        margin-top: 10px;
        margin-bottom: 20px;
        display: flex;
        align-items: center;
        gap: 12px;
    ">
        <span style="font-size: 22px;">✨</span>
        <div style="line-height: 1.4;">
            <span style="font-weight: 600; font-size: 15px; color: var(--text-color);">{t("chat_menu.banner_title")}</span><br/>
            <span style="font-size: 13px; opacity: 0.85; color: var(--text-color);">
                {t("chat_menu.banner_subtitle")}
            </span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

"---"


def button_container_html(btn_key):
    st.html(f"""
        <style>
        .st-key-{btn_key} button {{
            height: auto;
            padding: 20px;
            border-radius: 12px;
            border: 1px solid rgba(128, 128, 128, 0.2); 
            text-align: center;
            display: block;
            transition: all 0.3s ease-in-out;
            white-space: pre-wrap;
        }}

        .st-key-{btn_key} button:hover {{
            border-color: var(--primary-color);
            filter: brightness(0.95);
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.2);
            transform: translateY(-2px);
        }}

        .st-key-{btn_key} button p {{
            font-size: 15px;
            margin: 0;
            line-height: 1.5;
        }}
        </style>
        """)


def render_subject_grid(grade_code: str, grade_label: str, key_prefix: str):
    subject_codes = get_subject_codes_for_grade(grade_code)

    for i in range(0, len(subject_codes), 2):
        col1, col2 = st.columns(2)

        subj_code = subject_codes[i]
        subject_label = t(f"subjects.{subj_code}")
        btn_key = f"{key_prefix}_{subj_code}"

        with col1:
            button_container_html(btn_key)
            if st.button(subject_label, use_container_width=True, key=btn_key):
                st.session_state["menu_choice"] = subj_code
                st.session_state["filter_grade"] = grade_code
                st.session_state["filter_grade_select"] = grade_label
                st.session_state["filter_subject_select"] = subject_label
                start_new_chat()
                st.switch_page("pages/features/chat.py")

        if i + 1 < len(subject_codes):
            next_subj_code = subject_codes[i + 1]
            next_subject_label = t(f"subjects.{next_subj_code}")
            next_btn_key = f"{key_prefix}_{next_subj_code}"

            with col2:
                button_container_html(next_btn_key)
                if st.button(
                    next_subject_label, use_container_width=True, key=next_btn_key
                ):
                    st.session_state["menu_choice"] = next_subj_code
                    st.session_state["filter_grade"] = grade_code
                    st.session_state["filter_grade_select"] = grade_label
                    st.session_state["filter_subject_select"] = next_subject_label
                    start_new_chat()
                    st.switch_page("pages/features/chat.py")


if user:
    user_grade_code = user.get("grade") or "prim4"
    user_grade_long = (
        t(f"grades.{user_grade_code}")
        if user_grade_code in GRADE_CODES
        else t("grades.your_grade")
    )

    st.subheader(user_grade_long, anchor=False)
    render_subject_grid(user_grade_code, user_grade_long, "subject")
else:
    # Guest view: show all grades sorted from prep3 to prim1, with subject buttons under each
    grade_order = [
        "prep3",
        "prep2",
        "prep1",
        "prim6",
        "prim5",
        "prim4",
        "prim3",
        "prim2",
        "prim1",
    ]

    for g_code in grade_order:
        if g_code not in GRADE_CODES:
            continue
        g_label = t(f"grades.{g_code}")

        st.subheader(g_label, anchor=False)
        render_subject_grid(g_code, g_label, f"guest_subject_{g_code}")
        " "

    "---"
    st.space()
    st.info(t("chat_menu.guest.sign_in_prompt"))
    col1, col2 = st.columns(2)
    with col1:
        if st.button(
            t("chat_menu.guest.sign_in"),
            icon="🔐",
            use_container_width=True,
            key="guest_signin_btn",
        ):
            st.switch_page("pages/auth/signin.py")
    with col2:
        if st.button(
            t("chat_menu.guest.create_account"),
            type="primary",
            icon="👤",
            use_container_width=True,
            key="guest_signup_btn",
        ):
            st.switch_page("pages/auth/signup.py")