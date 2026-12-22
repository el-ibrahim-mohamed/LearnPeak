import html
import logging
from datetime import datetime

import streamlit as st

from services.ar.errors import (
    ARServiceError,
    GeminiError,
    GitHubHostingError,
    SketchfabAuthError,
    SketchfabDownloadError,
    SketchfabError,
)
from services.ar.service import ARHistory, ARService
from services.i18n import get_lang, t

logger = logging.getLogger(__name__)

# Set page config
st.set_page_config(
    page_title=t("ar.page_title"),
    page_icon="static/mountain_logo.png",
    layout="centered",
    initial_sidebar_state="auto",
)

# Detecting if user device supports AR
if "device_supports_ar" not in st.session_state:
    device_type = st.session_state.get("user_device_type", "mobile")
    st.session_state["device_supports_ar"] = False if device_type == "pc" else True

if "ar_sidebar_update_key" not in st.session_state:
    st.session_state["ar_sidebar_update_key"] = 0

# ---------------------------------------------------------
# STEPS CONFIG
# ---------------------------------------------------------
STEP_INPUT = "input"
STEP_CHOOSE = "choose_model"
STEP_VIEW = "view"

# ---------------------------------------------------------
# Helper Functions
# ---------------------------------------------------------


def reset_ar():
    for ss_name in [
        "id",
        "ar_model_id",
        "ar_topic",
        "found_models",
        "selected_model",
        "sketchfab_embed_html",
        "ai_description",
        "model_viewer_html",
    ]:
        if ss_name in st.session_state:
            del st.session_state[ss_name]

    st.session_state["generated_ar"] = False
    st.session_state["choose_to_view_from"] = "choose"


# Service error -> translation key (most specific first)
ERROR_KEYS = [
    (SketchfabAuthError, "auth"),
    (SketchfabDownloadError, "download"),
    (GitHubHostingError, "hosting"),
    (GeminiError, "ai"),
    (SketchfabError, "search"),
]


def show_ar_error(error: Exception):
    """Log the service error and show the student a translated message."""
    logger.error("[AR] %s", error, exc_info=error)
    key = next((k for cls, k in ERROR_KEYS if isinstance(error, cls)), "generic")
    st.error(t(f"ar.errors.{key}"))


def format_created(timestamp) -> str:
    """Localized "Month day, year at h:mm AM/PM" (month names come from the locale)."""
    dt = datetime.fromtimestamp(timestamp)
    return t(
        "ar.history.date",
        day=dt.day,
        month=t(f"ar.history.months.{dt.month}"),
        year=dt.year,
        time=f"{dt.hour % 12 or 12}:{dt.minute:02d}",
        period=t("ar.history.pm" if dt.hour >= 12 else "ar.history.am"),
    )


def navigate_to(step: str):
    st.session_state["ar_step"] = step
    st.rerun()


def render_thumbnail_frame(thumb_url: str, alt_text: str):
    """Render thumbnails inside a consistent 16:9 framed box so columns stay aligned."""
    if not thumb_url:
        return
    safe_url = html.escape(thumb_url, quote=True)
    safe_alt = html.escape(alt_text or "3D model", quote=True)
    st.html(f"""
        <div style="
            width: 100%;
            aspect-ratio: 16 / 9;
            overflow: hidden;
            border-radius: 10px;
            border: 1px solid rgba(128, 128, 128, 0.25);
            background: rgba(128, 128, 128, 0.08);
        ">
            <img
                src="{safe_url}"
                alt="{safe_alt}"
                style="width: 100%; height: 100%; object-fit: cover; display: block;"
            />
        </div>
        """)


def open_saved_model(model: dict):
    """Load a saved AR history entry into session state and navigate to view."""
    sketchfab_uid = model.get("sketchfab_uid", "")
    if not sketchfab_uid and "embed" in model.get("sketchfab_embed_html", ""):
        try:
            sketchfab_uid = (
                model["sketchfab_embed_html"].split("/models/")[1].split("/embed")[0]
            )
        except IndexError:
            sketchfab_uid = ""

    st.session_state["selected_model"] = {
        "uid": sketchfab_uid,
        "name": model["topic"],
        "description": model.get("ai_description", ""),
        "thumbnails": {
            "images": [
                {"url": model.get("thumbnail_url", "")},
                {"url": model.get("thumbnail_url", "")},
            ]
        },
    }
    st.session_state["generated_ar"] = True
    st.session_state["ar_topic"] = model["topic"]
    st.session_state["ar_model_id"] = model["id"]
    st.session_state["sketchfab_embed_html"] = model["sketchfab_embed_html"]
    st.session_state["ai_description"] = model.get("ai_description", "")
    st.session_state["model_viewer_html"] = model.get("model_viewer_html")
    st.session_state["choose_to_view_from"] = "history"
    navigate_to(STEP_VIEW)


def close_popover(key: str):
    st.session_state[key] = False


def invalidate_ar_history_cache():
    st.session_state["ar_history_items"] = None
    st.session_state["ar_sidebar_update_key"] = (
        st.session_state.get("ar_sidebar_update_key", 0) + 1
    )


@st.cache_resource
def get_ar_services(sketchfab_key, gh_username, gh_token, gh_repo):
    client = st.session_state["client"]
    return (
        ARService(sketchfab_key, gh_username, gh_token, gh_repo, client),
        ARHistory(st.session_state["root_ref"]),
    )


# Initializing AR Services
github_secrets = st.secrets["github"]
ar_service, ar_history = get_ar_services(
    sketchfab_key=st.secrets["SKETCHFAB_API_KEY"],
    gh_username=github_secrets["USERNAME"],
    gh_token=github_secrets["ACCESS_TOKEN"],
    gh_repo=github_secrets["REPO"],
)


@st.dialog(t("chat.sidebar.rename_dialog_title"))
def rename_ar_model(model_id: str, current_title: str, counter: int):
    with st.form(
        key=f"rename_ar_form_{model_id}_{counter}",
        border=False,
        clear_on_submit=False,
    ):
        new_title = st.text_input(
            t("chat.sidebar.rename_label"),
            value=current_title,
            icon="✏️",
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
        cleaned_title = new_title.strip()
        if not cleaned_title:
            st.warning(t("chat.sidebar.empty_name_warning"))
            return

        if cleaned_title != current_title and st.session_state.get("user"):
            ar_history.update_topic(
                st.session_state["user"]["uid"], model_id, cleaned_title
            )
            if st.session_state.get("ar_model_id") == model_id:
                st.session_state["ar_topic"] = cleaned_title
            invalidate_ar_history_cache()

        st.rerun()


@st.fragment
def render_sidebar_ar_history():
    user = st.session_state.get("user")
    if not user:
        st.info(t("chat.sidebar.sign_in_to_save"))
        return

    if st.session_state.get("ar_history_items") is None:
        st.session_state["ar_history_items"] = ar_history.get_saved_ar_data(user["uid"])

    ar_data = st.session_state.get("ar_history_items") or []
    ar_data = sorted(ar_data, key=lambda x: x.get("created_at", 0), reverse=True)

    if not ar_data:
        st.info(t("ar.history.empty"))
        return

    counter = st.session_state.get("ar_sidebar_update_key", 0)
    for model in ar_data:
        model_id = model["id"]
        model_topic = model.get("topic") or t("ar.choose.default_model_name")

        with st.container(
            border=False,
            horizontal=True,
            vertical_alignment="center",
            wrap=False,
            gap="xsmall",
        ):
            if st.button(
                model_topic,
                key=f"ar_hist_{model_id}_{counter}",
                use_container_width=True,
                wrap=False,
            ):
                open_saved_model(model)

            popover_key = f"ar_popover_{model_id}_{counter}"
            with st.popover(":material/more_vert:", key=popover_key, width=40):
                if st.button(
                    t("chat.sidebar.rename_btn"),
                    key=f"rename_ar_btn_{model_id}_{counter}",
                    icon=":material/edit:",
                    use_container_width=True,
                    on_click=close_popover,
                    args=(popover_key,),
                ):
                    rename_ar_model(model_id, model_topic, counter)

                if st.button(
                    t("chat.sidebar.delete_btn"),
                    key=f"del_ar_{model_id}_{counter}",
                    icon=":material/delete:",
                    use_container_width=True,
                    on_click=close_popover,
                    args=(popover_key,),
                ):
                    ar_history.delete_ar_experience(user["uid"], model_id)
                    invalidate_ar_history_cache()
                    if st.session_state.get("ar_model_id") == model_id:
                        reset_ar()
                        st.session_state["ar_step"] = STEP_INPUT
                    st.rerun()


with st.sidebar:
    st.title(t("ar.sidebar_title"), anchor=False, icon="🥽")

    if st.button(
        t("ar.new_model_btn"),
        key="ar_new_model_btn",
        type="primary",
        icon=":material/edit_square:",
        use_container_width=True,
    ):
        reset_ar()
        navigate_to(STEP_INPUT)

    st.caption(t("ar.history.title"))

    ar_history_placeholder = st.empty()
    with ar_history_placeholder.container():
        render_sidebar_ar_history()


# ---------------------------------------------------------
# STEP 0: INPUT
# ---------------------------------------------------------


def input_and_history():
    st.title(
        t("ar.title"),
        anchor=False,
        help=t("ar.title_help"),
    )
    "---"

    with st.form("learn_with_ar", border=False):
        topic = st.text_input(t("ar.topic"))

        if (
            st.form_submit_button(
                t("ar.search_button"),
                type="primary",
                icon="🔍",
                use_container_width=True,
            )
            and topic.strip()
        ):
            display_topic = topic.strip().title()
            contact_email = st.secrets.get("MYMEMORY_EMAIL", "")

            try:
                with st.spinner(t("ar.searching"), show_time=True):
                    models = ar_service.search_models(
                        display_topic, contact_email=contact_email
                    )
            except ARServiceError as e:
                show_ar_error(e)
            else:
                if models:
                    st.session_state["ar_topic"] = display_topic
                    st.session_state["found_models"] = models
                    st.session_state["selected_model"] = None
                    navigate_to(STEP_CHOOSE)
                else:
                    st.error(t("ar.no_models"))


# ---------------------------------------------------------
# STEP 1: CHOOSE MODEL
# ---------------------------------------------------------


def choose_model():
    st.title(t("ar.choose.title"), text_alignment="center", anchor=False)
    " "
    st.write(t("ar.choose.select_for", topic=st.session_state["ar_topic"]))

    models = st.session_state["found_models"]

    for i in range(0, len(models), 2):
        row_models = models[i : i + 2]
        cols = st.columns(2, vertical_alignment="top")

        for idx, model in enumerate(row_models):
            with cols[idx]:
                images = model.get("thumbnails", {}).get("images", [])
                thumb_url = (
                    images[1]["url"]
                    if len(images) > 1
                    else (images[0]["url"] if images else "")
                )
                model_name = model.get("name") or t("ar.choose.default_model_name")

                if thumb_url:
                    render_thumbnail_frame(thumb_url, model_name)

                st.markdown(f"**{model_name}**")

                if st.button(
                    t("ar.choose.select"),
                    key=f"select_model_{model['uid']}",
                    use_container_width=True,
                    type="secondary",
                ):
                    st.session_state["selected_model"] = model
                    st.session_state["sketchfab_embed_html"] = (
                        ar_service.sketchfab_embed_html(
                            model["uid"], title=t("ar.viewer.embed_title")
                        )
                    )
                    st.session_state["generated_ar"] = True
                    st.session_state["choose_to_view_from"] = "choose"
                    navigate_to(STEP_VIEW)


# ---------------------------------------------------------
# STEP 2: DISPLAY MODEL - AI DESCRIPTION - SHOW IN AR
# ---------------------------------------------------------


def view_model():
    st.header(
        t("ar.view.title", topic=f":blue[{st.session_state['ar_topic']}]"),
        anchor=False,
        text_alignment="center",
    )

    st.iframe(st.session_state["sketchfab_embed_html"])
    "---"

    if st.session_state.get("ai_description"):
        desc = st.session_state["ai_description"]
        direction = ar_service.detect_text_direction(desc, fallback_lang=get_lang())
        align = "right" if direction == "rtl" else "left"
        safe_desc = html.escape(desc).replace("\n", "<br>")
        st.markdown(
            f'<div dir="{direction}" style="text-align: {align}; line-height: 1.6;">{safe_desc}</div>',
            unsafe_allow_html=True,
        )
        "---"

    if st.session_state.get("model_viewer_html"):
        st.iframe(st.session_state["model_viewer_html"])
        "---"

    col_ai, col_ar = st.columns(2)

    with col_ai:
        if st.button(
            t("ar.view.generate_description"),
            type="primary",
            use_container_width=True,
            disabled=bool(st.session_state.get("ai_description")),
        ):
            try:
                with st.spinner(t("ar.view.generating"), show_time=True):
                    description = ar_service.generate_ai_description(
                        st.session_state["ar_topic"],
                        st.session_state["selected_model"],
                        lang=get_lang(),
                    )
            except ARServiceError as e:
                show_ar_error(e)
            else:
                st.session_state["ai_description"] = description

                if st.session_state.get("user") and st.session_state.get("ar_model_id"):
                    ar_history.update_ar_experience(
                        st.session_state["user"]["uid"],
                        st.session_state["ar_model_id"],
                        {"ai_description": description},
                    )
                    invalidate_ar_history_cache()

                st.rerun()

    with col_ar:
        if not st.session_state.get("model_viewer_html"):
            ar_disabled = not st.session_state.get("device_supports_ar")
            help_text = t("ar.view.ar_unsupported") if ar_disabled else None

            if st.button(
                t("ar.view.prepare_ar"),
                use_container_width=True,
                disabled=ar_disabled,
                help=help_text,
            ):
                model_uid = st.session_state["selected_model"]["uid"]
                try:
                    with st.spinner(t("ar.view.preparing"), show_time=True):
                        model_bytes = ar_service.download_model(model_uid)
                        hosted_url = ar_service.host_model_on_github(
                            st.session_state["ar_topic"], model_bytes
                        )
                        model_viewer_html = ar_service.model_viewer_html(
                            hosted_url,
                            ar_button_label=t("ar.viewer.ar_button"),
                            alt_text=t("ar.viewer.alt"),
                        )
                except ARServiceError as e:
                    show_ar_error(e)
                else:
                    st.session_state["model_viewer_html"] = model_viewer_html

                    if st.session_state.get("user") and st.session_state.get(
                        "ar_model_id"
                    ):
                        ar_history.update_ar_experience(
                            st.session_state["user"]["uid"],
                            st.session_state["ar_model_id"],
                            {"model_viewer_html": model_viewer_html},
                        )
                        invalidate_ar_history_cache()

                    st.rerun()

    # Save initial entry logic for authenticated users
    if (
        not st.session_state.get("ar_model_id")
        and st.session_state.get("ar_topic")
        and st.session_state.get("sketchfab_embed_html")
    ):
        if not st.session_state.get("user") and not st.session_state.get(
            "ar_sign_in_offer"
        ):
            st.session_state["ar_sign_in_offer"] = True

            @st.dialog(t("ar.dialog.title"))
            def sign_in_offer():
                st.info(t("ar.dialog.sign_in_prompt"))
                col1, col2 = st.columns(2)

                if col1.button(
                    t("ar.dialog.sign_in"), icon="🔐", use_container_width=True
                ):
                    st.session_state["page_before_auth"] = "ar"
                    st.switch_page("pages/auth/signin.py")

                if col2.button(
                    t("ar.dialog.create_account"),
                    type="primary",
                    icon="📝",
                    use_container_width=True,
                ):
                    st.session_state["page_before_auth"] = "ar"
                    st.switch_page("pages/auth/signup.py")

            sign_in_offer()

        elif st.session_state.get("user"):
            selected_model = st.session_state.get("selected_model", {})
            images = selected_model.get("thumbnails", {}).get("images", [])
            thumb_url = (
                images[1]["url"]
                if len(images) > 1
                else (images[0]["url"] if images else "")
            )

            with st.spinner(t("ar.view.saving"), show_time=True):
                model_id = ar_history.save_ar_experience(
                    user_uid=st.session_state["user"]["uid"],
                    topic=st.session_state["ar_topic"],
                    sketchfab_embed_html=st.session_state["sketchfab_embed_html"],
                    sketchfab_uid=selected_model.get("uid", ""),
                    thumbnail_url=thumb_url,
                    ai_description=st.session_state.get("ai_description", ""),
                    model_viewer_html=st.session_state.get("model_viewer_html", None),
                )
                st.session_state["ar_model_id"] = model_id
                invalidate_ar_history_cache()
                with ar_history_placeholder.container():
                    render_sidebar_ar_history()


# ---------------------------------------------------------
# PAGE ROUTER
# ---------------------------------------------------------

step = st.session_state.get("ar_step", STEP_INPUT)

if step == STEP_INPUT:
    input_and_history()

elif step == STEP_CHOOSE:
    choose_model()

elif step == STEP_VIEW:
    view_model()
