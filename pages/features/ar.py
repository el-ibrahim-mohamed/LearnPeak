import logging
import streamlit as st
from services.ar.service import ARService, ARHistory
from services.ar.errors import (
    ARServiceError,
    SketchfabAuthError,
    SketchfabDownloadError,
    SketchfabError,
    GitHubHostingError,
    GeminiError,
)
from services.i18n import t, get_lang
from datetime import datetime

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


def title_and_navigation_row(
    back_nav: str,
    title: str,
    disable_back_btn: bool = False,
):
    if st.session_state.get("user_device_type", "mobile") == "mobile":
        col1, col2 = st.columns(2)

        if col1.button(
            t("ar.nav.back"),
            icon="🔙",
            use_container_width=True,
            disabled=disable_back_btn,
        ):
            navigate_to(back_nav)

        if col2.button(t("ar.nav.reset"), icon="🔄", use_container_width=True):
            reset_ar()
            navigate_to(STEP_INPUT)

        st.title(title, text_alignment="center", anchor=False)

    else:
        col1, col2, col3 = st.columns([0.2, 0.7, 0.2], vertical_alignment="center")

        if col1.button(t("ar.nav.back"), icon="🔙", use_container_width=True, disabled=disable_back_btn):
            navigate_to(back_nav)

        col2.title(title, text_alignment="center", anchor=False)

        if col3.button(t("ar.nav.reset"), icon="🔄", use_container_width=True):
            reset_ar()
            navigate_to(STEP_INPUT)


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

# ---------------------------------------------------------
# STEP 0: INPUT AND HISTORY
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
            topic = topic.title()

            try:
                with st.spinner(t("ar.searching"), show_time=True):
                    models = ar_service.search_models(topic)
            except ARServiceError as e:
                show_ar_error(e)
            else:
                if models:
                    st.session_state["ar_topic"] = topic
                    st.session_state["found_models"] = models
                    st.session_state["selected_model"] = None
                    navigate_to(STEP_CHOOSE)
                else:
                    st.error(t("ar.no_models"))

    "---"

    with st.expander(t("ar.history.title")):
        ar_data = []
        if st.session_state.get("user"):
            ar_data = ar_history.get_saved_ar_data(st.session_state["user"]["uid"])

        if ar_data:
            streamlit_colors = ["red", "blue", "orange", "yellow", "green", "violet", "gray"]

            for i, model in enumerate(ar_data):
                # Pick the color dynamically based on the current loop index
                chosen_color = streamlit_colors[i % len(streamlit_colors)]

                col1, col2 = st.columns(2, vertical_alignment="top")
                with col1:
                    st.subheader(f":{chosen_color}[{model['topic']}]", anchor=False)

                    try:
                        st.caption(
                            t(
                                "ar.history.created",
                                date=format_created(model.get("created_at")),
                            )
                        )
                    except (TypeError, ValueError, OSError):
                        pass
                with col2:
                    if model.get("thumbnail_url"):
                        st.image(model["thumbnail_url"], width=200)

                # description = model.get("ai_description", "")
                # if description:
                #     minimized_description = (
                #         description[:150] + "..."
                #         if len(description) > 200
                #         else description
                #     )
                #     st.write(f"**{minimized_description}**")

                col1, col2, _ = st.columns([0.95, 1, 4])

                with col1:
                    if st.button(
                        t("ar.history.view"), key=f"view_model_{model['id']}", icon="👀"
                    ):
                        sketchfab_uid = model.get("sketchfab_uid", "")
                        if not sketchfab_uid and "embed" in model.get("sketchfab_embed_html", ""):
                            try:
                                sketchfab_uid = model["sketchfab_embed_html"].split("/models/")[1].split("/embed")[0]
                            except IndexError:
                                sketchfab_uid = ""

                        # Reconstruct selected_model structure so AR/AI buttons work seamlessly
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
                        st.session_state["sketchfab_embed_html"] = model[
                            "sketchfab_embed_html"
                        ]
                        st.session_state["ai_description"] = model.get(
                            "ai_description", ""
                        )
                        st.session_state["model_viewer_html"] = model.get(
                            "model_viewer_html"
                        )
                        st.session_state["choose_to_view_from"] = "history"
                        navigate_to(STEP_VIEW)

                with col2:
                    if st.button(t("ar.history.delete"), key=f"delete_{model['id']}"):
                        ar_history.delete_ar_experience(
                            st.session_state["user"]["uid"], model["id"]
                        )
                        st.success(t("ar.history.deleted", topic=model["topic"]))
                        st.rerun()

                if i != len(ar_data) - 1:
                    "---"
        else:
            st.info(t("ar.history.empty"))


# ---------------------------------------------------------
# STEP 1: CHOOSE MODEL
# ---------------------------------------------------------


def choose_model():
    title_and_navigation_row(STEP_INPUT, t("ar.choose.title"))
    " "
    st.write(t("ar.choose.select_for", topic=st.session_state["ar_topic"]))

    models = st.session_state["found_models"]

    # Render in explicit 2-column rows for clean layout across screen sizes
    for i in range(0, len(models), 2):
        row_models = models[i : i + 2]
        cols = st.columns(2)

        for idx, model in enumerate(row_models):
            with cols[idx]:
                images = model.get("thumbnails", {}).get("images", [])
                thumb_url = (
                    images[1]["url"]
                    if len(images) > 1
                    else (images[0]["url"] if images else "")
                )

                if thumb_url:
                    st.image(thumb_url, use_container_width=True)

                st.markdown(f"**{model.get('name') or t('ar.choose.default_model_name')}**")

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
    disable_btn = False
    if st.session_state.get("choose_to_view_from", "choose") == "history":
        disable_btn = True

    title_and_navigation_row(
        STEP_CHOOSE, t("ar.view.title"), disable_back_btn=disable_btn
    )
    st.subheader(
        f":blue[{st.session_state['ar_topic']}]", anchor=False, text_alignment="center"
    )

    st.iframe(st.session_state["sketchfab_embed_html"])
    "---"

    if st.session_state.get("ai_description"):
        st.markdown(st.session_state["ai_description"])
        "---"

    if st.session_state.get("model_viewer_html") and st.session_state.get(
        "device_supports_ar"
    ):
        st.html(st.session_state["model_viewer_html"])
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

                # Dynamically update existing history node if viewing a saved model
                if st.session_state.get("user") and st.session_state.get("ar_model_id"):
                    ar_history.update_ar_experience(
                        st.session_state["user"]["uid"],
                        st.session_state["ar_model_id"],
                        {"ai_description": description},
                    )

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

                    # Dynamically update existing history node if viewing a saved model
                    if st.session_state.get("user") and st.session_state.get("ar_model_id"):
                        ar_history.update_ar_experience(
                            st.session_state["user"]["uid"],
                            st.session_state["ar_model_id"],
                            {"model_viewer_html": model_viewer_html},
                        )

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

                if col1.button(t("ar.dialog.sign_in"), icon="🔐", use_container_width=True):
                    st.session_state["page_before_auth"] = "ar"
                    st.switch_page("pages/auth/signin.py")

                if col2.button(
                    t("ar.dialog.create_account"),
                    type="primary",
                    icon="👤",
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
                id = ar_history.save_ar_experience(
                    user_uid=st.session_state["user"]["uid"],
                    topic=st.session_state["ar_topic"],
                    sketchfab_embed_html=st.session_state["sketchfab_embed_html"],
                    sketchfab_uid=selected_model.get("uid", ""),
                    thumbnail_url=thumb_url,
                    ai_description=st.session_state.get("ai_description", ""),
                    model_viewer_html=st.session_state.get("model_viewer_html", None),
                )
                st.session_state["ar_model_id"] = id

    if st.button(
        t("ar.view.new_experience"),
        type="secondary",
        icon="✨",
        use_container_width=True,
    ):
        reset_ar()
        navigate_to(STEP_INPUT)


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
