import streamlit as st
import time
from services.account.settings import AccountSettingsService
from services.rag.chat_state import clear_user_session
from config import *
from services.i18n import t, get_lang, LANGUAGES

# ---------------------------------------------------------
# PAGE SETUP
# ---------------------------------------------------------

st.set_page_config(
    page_title=t("settings.page_title"),
    page_icon="static/mountain_logo.png",
    layout="centered",
    initial_sidebar_state="auto",
)

root_ref = st.session_state.get("root_ref")
cookies = st.session_state.get("cookies")
user: dict = st.session_state.get("user", {})

if not user:
    st.warning(t("settings.sign_in_required"))
    st.stop()

sender_email = st.secrets["smtp"]["SENDER_EMAIL"]
sender_app_password = st.secrets["smtp"]["SENDER_APP_PASSWORD"]
settings_service = AccountSettingsService(root_ref, sender_email, sender_app_password)

if "settings_email_step" not in st.session_state:
    st.session_state["settings_email_step"] = "idle"
if "settings_email_new" not in st.session_state:
    st.session_state["settings_email_new"] = user.get("email", "")
if "trigger_email_dialog" not in st.session_state:
    st.session_state["trigger_email_dialog"] = False


def _sync_profile_select_states():
    """Re-align selectbox session values with current user data on rerun/lang switch."""
    country_code = user.get("country", "")
    st.session_state["settings_country"] = (
        country_code if country_code in COUNTRY_CODES else COUNTRY_CODES[0]
    )

    education_code = user.get("education", "")
    st.session_state["settings_education"] = (
        education_code if education_code in EDUCATION_CODES else EDUCATION_CODES[0]
    )

    grade_code = user.get("grade", "")
    st.session_state["settings_grade"] = (
        grade_code if grade_code in GRADE_CODES else GRADE_CODES[0]
    )


if "settings_country" not in st.session_state or "settings_education" not in st.session_state or "settings_grade" not in st.session_state:
    _sync_profile_select_states()

# ---------------------------------------------------------
# HELPER FUNCTIONS
# ---------------------------------------------------------


def update_session_user(field: str, value):
    """Keep the active session user in sync with the database."""
    if "user" in st.session_state:
        st.session_state["user"][field] = value


def save_info_field(field: str, value: str):
    """Wrapper around the backend info updater."""
    result = settings_service.update_user_info(user["uid"], field, value)
    if result[0]:
        update_session_user(field, (value or "").strip())
    return result


def save_username_field(username: str):
    """Wrapper around the backend username updater."""
    result = settings_service.update_username(
        user["uid"], username, user.get("username", "")
    )
    if result[0]:
        update_session_user("username", (username or "").strip())
    return result


def on_language_change():
    new_lang = st.session_state["settings_language"]
    st.session_state["app_lang"] = new_lang  # applies instantly on this rerun
    _sync_profile_select_states()
    ok, message = save_info_field("language", new_lang)
    if ok:
        st.toast(t("settings.profile.language_saved"), icon="✅")
    else:
        st.warning(message)


def delete_user_account():
    """Delete the current user record and clear their cookies."""
    settings_service.delete_account(
        user["uid"],
        (user.get("username") or "").strip(),
        (user.get("email") or "").strip().lower(),
    )

    auth_cookie_name = st.secrets["cookies"]["AUTH_NAME"]
    user_uid_cookie_name = st.secrets["cookies"]["USER_UID_NAME"]

    cookies[auth_cookie_name] = ""
    cookies[user_uid_cookie_name] = ""
    cookies.save()

    clear_user_session()

    st.success(t("settings.account.deleted"))
    time.sleep(1.2)

    if st.user.is_logged_in:
        st.logout()
    st.switch_page("pages/root/home.py")


# ---------------------------------------------------------
# MASTER DIALOG (CONDITIONAL STEPS)
# ---------------------------------------------------------


@st.dialog(t("settings.email_dialog.title"))
def dialog_email_flow():
    """Single dialog managing all 3 steps based on settings_email_step."""
    step = st.session_state.get("settings_email_step", "verify_current_email")

    # STEP 1: Verify Current Email
    if step == "verify_current_email":
        st.write(
            t("settings.email_dialog.verify_current_prompt", email=user.get("email", ""))
        )
        st.caption(t("settings.email_dialog.verify_current_caption"))

        if st.session_state.get("settings_email_code_sent"):
            code = st.text_input(
                t("settings.email_dialog.code_label"),
                key="settings_dialog_current_code",
                max_chars=6,
                placeholder=t("settings.email_dialog.code_placeholder"),
            )

            # ---------------------------------------------------------
            # RESEND CODE (STATIC COOLDOWN)
            # ---------------------------------------------------------

            RESEND_COOLDOWN = 30

            if st.button(
                t("settings.email_dialog.resend"),
                type="tertiary",
                key="resend_current_email_code_btn",
            ):
                last_sent = st.session_state.get("last_resend_time", 0)
                elapsed = time.time() - last_sent

                if elapsed < RESEND_COOLDOWN:
                    remaining = int(RESEND_COOLDOWN - elapsed)
                    st.toast(
                        t("settings.email_dialog.cooldown_toast", seconds=remaining),
                        icon="⏳",
                    )
                else:
                    st.session_state["last_resend_time"] = time.time()
                    ok, message = settings_service.send_current_email_verification(
                        user["uid"], user.get("email", "")
                    )
                    if ok:
                        st.toast(t("settings.email_dialog.resent_toast"), icon="📩")
                    else:
                        st.error(message)

            error_ph = st.empty()

            col1, col2 = st.columns(2)
            with col1:
                if st.button(
                    t("settings.email_dialog.verify_code_btn"),
                    use_container_width=True,
                    type="primary",
                    key="verify_current_code_btn",
                ):
                    ok, message = settings_service.verify_current_email(
                        user["uid"], code
                    )
                    if ok:
                        st.session_state["settings_email_step"] = "enter_new_email"
                        st.session_state["settings_email_current_verified"] = True
                        st.session_state["trigger_email_dialog"] = True
                        st.rerun()
                    else:
                        error_ph.error(message)
            with col2:
                if st.button(
                    t("settings.email_dialog.cancel_btn"),
                    use_container_width=True,
                    key="cancel_email_flow_btn",
                ):
                    st.session_state["settings_email_step"] = "idle"
                    st.session_state["settings_email_code_sent"] = False
                    st.rerun()

        else:
            if st.button(
                t("settings.email_dialog.send_code_btn"),
                use_container_width=True,
                type="primary",
                key="send_current_email_code_btn",
            ):
                ok, message = settings_service.send_current_email_verification(
                    user["uid"], user.get("email", "")
                )
                if ok:
                    st.session_state["settings_email_code_sent"] = True
                    st.session_state["last_resend_time"] = time.time()
                    st.session_state["trigger_email_dialog"] = True
                    st.success(t("settings.email_dialog.code_sent_success"))
                    st.rerun()
                else:
                    st.error(message)

    # STEP 2: Enter New Email
    elif step == "enter_new_email":
        st.write(t("settings.email_dialog.enter_new_prompt"))
        current_email = user.get("email", "")
        new_email = st.text_input(
            t("settings.email_dialog.new_email_label"),
            value=st.session_state.get("settings_email_new", ""),
            key="settings_dialog_new_email",
            placeholder=current_email,
        )
        st.session_state["settings_email_new"] = new_email
        error_ph = st.empty()

        col1, col2 = st.columns(2)
        with col1:
            if st.button(
                t("settings.email_dialog.send_code_btn"),
                use_container_width=True,
                type="primary",
                key="send_new_email_code_btn",
            ):
                if not new_email.strip():
                    error_ph.error(t("settings.email_dialog.empty_new_email"))
                elif new_email.strip().lower() == current_email.lower():
                    error_ph.error(t("settings.email_dialog.same_email"))
                else:
                    ok, message = settings_service.send_new_email_verification(
                        user["uid"], current_email, new_email
                    )
                    if ok:
                        st.session_state["last_resend_time"] = time.time()
                        st.session_state["settings_email_step"] = "verify_new_email"
                        st.session_state["settings_email_new"] = (
                            new_email.strip().lower()
                        )
                        st.session_state["trigger_email_dialog"] = True
                        st.rerun()
                    else:
                        error_ph.error(message)
        with col2:
            if st.button(
                t("settings.email_dialog.back_btn"),
                use_container_width=True,
                key="back_to_current_email_btn",
            ):
                st.session_state["settings_email_step"] = "verify_current_email"
                st.session_state["settings_email_code_sent"] = True
                st.session_state["trigger_email_dialog"] = True
                st.rerun()

    # STEP 3: Verify New Email
    elif step == "verify_new_email":
        current_email = user.get("email", "")
        new_email = st.session_state.get("settings_email_new", current_email)
        st.write(t("settings.email_dialog.verify_new_prompt", email=new_email))
        st.caption(t("settings.email_dialog.verify_new_caption"))

        code = st.text_input(
            t("settings.email_dialog.code_label"),
            key="settings_dialog_new_code",
            placeholder=t("settings.email_dialog.code_placeholder"),
        )

        # ---------------------------------------------------------
        # RESEND CODE (STATIC COOLDOWN)
        # ---------------------------------------------------------

        RESEND_COOLDOWN = 30

        if st.button(
            t("settings.email_dialog.resend"),
            type="tertiary",
            key="resend_new_email_code_btn",
        ):
            last_sent = st.session_state.get("last_resend_time", 0)
            elapsed = time.time() - last_sent

            if elapsed < RESEND_COOLDOWN:
                remaining = int(RESEND_COOLDOWN - elapsed)
                st.toast(
                    t("settings.email_dialog.cooldown_toast", seconds=remaining),
                    icon="⏳",
                )
            else:
                st.session_state["last_resend_time"] = time.time()
                ok, message = settings_service.send_new_email_verification(
                    user["uid"], current_email, new_email
                )
                if ok:
                    st.toast(t("settings.email_dialog.resent_toast"), icon="📩")
                else:
                    st.error(message)

        status_ph = st.empty()

        col1, col2 = st.columns(2)
        with col1:
            if st.button(
                t("settings.email_dialog.verify_and_save_btn"),
                use_container_width=True,
                type="primary",
                key="verify_and_save_new_email_btn",
            ):
                if not code.strip():
                    status_ph.error(t("settings.email_dialog.empty_code"))
                else:
                    ok, message = settings_service.verify_new_email(user["uid"], code)
                    if not ok:
                        status_ph.error(message)
                    else:
                        new_email_val = st.session_state.get(
                            "settings_email_new", user.get("email", "")
                        )
                        ok, message = settings_service.complete_email_change(
                            user["uid"], user.get("email", ""), new_email_val
                        )
                        if ok:
                            update_session_user("email", new_email_val.strip().lower())
                            st.session_state["settings_email_step"] = "idle"
                            st.session_state["settings_email_code_sent"] = False
                            st.session_state["settings_email_current_verified"] = False

                            status_ph.success(t("settings.email_dialog.email_updated"))
                            time.sleep(1)
                            st.rerun()
                        else:
                            status_ph.error(message)
        with col2:
            if st.button(
                t("settings.email_dialog.back_btn"),
                use_container_width=True,
                key="back_to_new_email_btn",
            ):
                st.session_state["settings_email_step"] = "enter_new_email"
                st.session_state["trigger_email_dialog"] = True
                st.rerun()


# ---------------------------------------------------------
# SETTINGS UI
# ---------------------------------------------------------

st.title(t("settings.title"), anchor=False)
st.caption(t("settings.caption"))

info_tab, account_tab = st.tabs(
    [t("settings.tabs.info"), t("settings.tabs.account")]
)

with info_tab:
    # --- PROFILE INFO SECTION ---
    st.subheader(t("settings.profile.title"), icon="📋")

    with st.container(border=True):
        current_country_code = user.get("country", "")
        country_index = (
            COUNTRY_CODES.index(current_country_code)
            if current_country_code in COUNTRY_CODES
            else 0
        )
        selected_country_code = st.selectbox(
            t("settings.profile.country"),
            options=COUNTRY_CODES,
            index=country_index,
            format_func=lambda code: t(f"countries.{code}"),
            key="settings_country",
            placeholder=t("settings.profile.country_placeholder"),
        )
        if current_country_code and selected_country_code != current_country_code:
            ok, message = save_info_field("country", selected_country_code)
            if ok:
                st.toast(t("settings.profile.country_saved"), icon="✅")
            else:
                st.warning(message)

        current_education_code = user.get("education", "")
        education_index = (
            EDUCATION_CODES.index(current_education_code)
            if current_education_code in EDUCATION_CODES
            else 0
        )
        selected_education_code = st.selectbox(
            t("settings.profile.education"),
            options=EDUCATION_CODES,
            index=education_index,
            format_func=lambda code: t(f"education.{code}"),
            key="settings_education",
            placeholder=t("settings.profile.education_placeholder"),
        )
        if current_education_code and selected_education_code != current_education_code:
            ok, message = save_info_field("education", selected_education_code)
            if ok:
                st.toast(t("settings.profile.education_saved"), icon="✅")
            else:
                st.warning(message)

        current_grade_code = user.get("grade", "")
        grade_index = (
            GRADE_CODES.index(current_grade_code)
            if current_grade_code in GRADE_CODES
            else 0
        )
        selected_grade_code = st.selectbox(
            t("settings.profile.grade"),
            options=GRADE_CODES,
            index=grade_index,
            format_func=lambda code: t(f"grades.{code}"),
            key="settings_grade",
            placeholder=t("settings.profile.grade_placeholder"),
        )
        if current_grade_code and selected_grade_code != current_grade_code:
            ok, message = save_info_field("grade", selected_grade_code)
            if ok:
                st.toast(t("settings.profile.grade_saved"), icon="✅")
            else:
                st.warning(message)

        language_codes = list(LANGUAGES.keys())
        st.selectbox(
            t("settings.profile.language"),
            options=language_codes,
            index=language_codes.index(get_lang()),
            format_func=lambda code: LANGUAGES[code]["name"],  # العربية / English
            key="settings_language",
            on_change=on_language_change,
        )

    # --- PREFERRED PUBLISHERS SECTION ---

    user_grade = user.get("grade") or GRADE_CODES[0]
    current_user_pubs = user.get("preferred_book_publishers", {})

    # Fetch available publishers for user's grade
    with st.spinner(t("settings.publishers.loading")):
        available_pubs_node = (
            root_ref.child("available_publishers").child(user_grade).get() or {}
        )

    all_subjects = get_subject_codes_for_grade(user_grade)

    st.markdown(t("settings.publishers.title"))

    # Styled container for the section
    with st.container(border=True):
        st.caption(t("settings.publishers.caption"))

        updated_publishers = {}

        # 2-column or 1-column layout inside container
        cols = st.columns(2)

        for idx, subject in enumerate(all_subjects):
            col = cols[idx % 2]

            # Filter available publisher codes for this grade/subject
            raw_available_codes = available_pubs_node.get(subject, [])
            available_pub_codes = [
                code for code in raw_available_codes if code in BOOK_PUBLISHER_CODES
            ]

            current_code = current_user_pubs.get(subject, "")
            default_index = (
                available_pub_codes.index(current_code)
                if current_code in available_pub_codes
                else 0
            )

            with col:
                subject_display_name = t(f"subjects.{subject}")

                if available_pub_codes:
                    selected_pub_code = st.selectbox(
                        label=subject_display_name,
                        options=available_pub_codes,
                        index=default_index,
                        format_func=lambda code: t(f"publishers.{code}"),
                        key=f"pub_select_{subject}",
                    )
                    updated_publishers[subject] = selected_pub_code
                else:
                    st.text_input(
                        label=subject_display_name,
                        value=t("settings.publishers.none_available"),
                        disabled=True,
                        key=f"pub_disabled_{subject}",
                    )

        " "
        if st.button(
            t("settings.publishers.save"),
            type="primary",
            use_container_width=True,
            key="save_preferred_publishers_btn",
        ):
            root_ref.child(
                f"users/{user['uid']}/info/preferred_book_publishers"
            ).update(updated_publishers)
            update_session_user(
                "preferred_book_publishers",
                {**current_user_pubs, **updated_publishers},
            )
            st.toast(t("settings.publishers.saved"), icon="✅")

        "---"
        st.caption(t("settings.publishers.missing_caption"))
        if st.button(
            t("settings.publishers.request_book"),
            key="request_missing_book_btn",
        ):
            st.switch_page("pages/more/added_books.py")

with account_tab:
    st.subheader(t("settings.account.title"), icon="⚙️")

    with st.container(border=True):
        st.write(t("settings.account.intro"))

        col1, col2 = st.columns([0.7, 0.3], vertical_alignment="bottom")

        col1.text_input(
            t("settings.account.email"),
            value=user.get("email", ""),
            disabled=True,
            key="settings_email_display",
        )

        if col2.button(
            t("settings.account.change_email"),
            use_container_width=True,
            key="open_change_email_btn",
        ):
            st.session_state["settings_email_step"] = "verify_current_email"
            st.session_state["settings_email_code_sent"] = False
            st.session_state["trigger_email_dialog"] = True
            st.rerun()

        # One-shot trigger check
        if st.session_state.get("trigger_email_dialog"):
            st.session_state["trigger_email_dialog"] = False  # Instantly consume flag
            dialog_email_flow()

        " "

        username = st.text_input(
            t("settings.account.username"),
            value=user.get("username", ""),
            key="settings_username",
        )

        if username != (user.get("username") or ""):
            ok, message = save_username_field(username)
            if ok:
                st.toast(t("settings.account.username_saved"), icon="✅")
            else:
                st.warning(message)
                st.session_state["settings_username"] = user.get("username") or ""

    st.subheader(t("settings.danger.title"))

    with st.container(border=True):
        st.warning(t("settings.danger.warning"))

        if st.button(
            t("settings.danger.delete_btn"),
            use_container_width=True,
            type="primary",
            key="delete_account_btn",
        ):
            if st.session_state.get("confirm_delete_account"):
                delete_user_account()
            else:
                st.session_state["confirm_delete_account"] = True
                st.warning(t("settings.danger.confirm_warning"))

        if st.session_state.get("confirm_delete_account"):
            st.caption(t("settings.danger.cannot_undo"))