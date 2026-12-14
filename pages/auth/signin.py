import streamlit as st
import uuid
import time
from datetime import datetime
from typing import Literal
from services.account.auth import Login, ForgotPassword
from services.i18n import t

# Set page config
st.set_page_config(
    page_title=t("signin.page_title"),
    page_icon="static/mountain_logo.png",
    layout="centered",
    initial_sidebar_state="auto",
)

# ---------------------------------------------------------
# INITIALIZE BACKEND
# ---------------------------------------------------------

sender_email = st.secrets["smtp"]["SENDER_EMAIL"]
sender_app_password = st.secrets["smtp"]["SENDER_APP_PASSWORD"]

login = Login(st.session_state["root_ref"], sender_email, sender_app_password)

forgot_password = ForgotPassword(
    st.session_state["root_ref"],
    sender_email,
    sender_app_password,
)
cookies = st.session_state["cookies"]

# ---------------------------------------------------------
# CONSTANTS & STEP CONFIGURATION
# ---------------------------------------------------------

STEP_METHOD = "method"
STEP_EMAIL = "email"
STEP_VERIFY = "verification"
STEP_SUCCESS = "success"

VALID_STEPS = [
    STEP_METHOD,
    STEP_EMAIL,
    STEP_VERIFY,
    STEP_SUCCESS,
]

# ---------------------------------------------------------
# SESSION STATES INITIALIZATION
# ---------------------------------------------------------

if "login_step" not in st.session_state:
    st.session_state["login_step"] = STEP_METHOD

# ---------------------------------------------------------
# HELPER FUNCTIONS
# ---------------------------------------------------------


def reset_signup():
    """Reset all login session states"""
    st.session_state["login_step"] = STEP_METHOD
    st.session_state["signup_username"] = ""
    st.session_state["signup_info"] = {}
    st.session_state["signup_user_uid"] = None
    st.query_params.clear()


def navigate_to(step: str):
    st.session_state["login_step"] = step
    st.rerun()


def subtitle_markdown(subtitle: str, align: str = "center"):
    st.markdown(
        f"""
        <h6 style='color: #2563EB; text-align: {align};'>
            {subtitle}
        </h6>
        """,
        unsafe_allow_html=True,
    )


def header_and_navigation_row(
    back_nav: str, title: str, subtitle: str, disable_back_btn: bool = False
):
    back_label = t("signin.nav.back")
    reset_label = t("signin.nav.reset")

    if st.session_state.get("user_device_type", "mobile") == "mobile":
        col1, col2 = st.columns(2, wrap=False)

        if col1.button(
            back_label, icon="🔙", use_container_width=True, disabled=disable_back_btn
        ):
            if back_nav == STEP_METHOD:
                reset_signup()
                st.rerun()
            else:
                navigate_to(back_nav)

        if col2.button(reset_label, icon="🔄", use_container_width=True):
            reset_signup()
            st.rerun()

        st.title(title, text_alignment="center", anchor=False)

    else:
        col1, col2, col3 = st.columns([1, 5, 1], vertical_alignment="bottom")

        if col1.button(back_label, icon="🔙"):
            if back_nav == STEP_METHOD:
                reset_signup()
                st.rerun()
            else:
                navigate_to(back_nav)

        col2.title(title, text_alignment="center", anchor=False)

        if col3.button(reset_label, icon="🔄"):
            reset_signup()
            st.rerun()

    subtitle_markdown(subtitle)

    " "


def reset_forgot_password():
    """Reset forgot password state"""
    st.session_state["forgot_pwd_step"] = None
    st.session_state["forgot_pwd_username"] = None
    st.session_state["forgot_pwd_email"] = None
    st.session_state["forgot_pwd_otp"] = None


def methods_icons_css(icon_url: str, button_key: Literal["google_btn", "email_btn"]):
    size = "24px"
    left_padding = "15px"
    if button_key == "email_btn":
        size = "28px"
        left_padding = "13px"

    st.html(f"""
        <style>
        div.st-key-{button_key} button {{
            padding-top: 8px !important;
            padding-bottom: 8px !important;
            transition: background-color 0.1s;
        }}

        div.st-key-{button_key} button p {{
            font-size: 16px !important;
            font-weight: 600 !important;
        }}

        div.st-key-{button_key} button::before {{
            content: "";
            position: absolute;
            left: {left_padding};
            top: 50%;
            transform: translateY(-50%);
            width: {size};
            height: {size};
            background-image: url('{icon_url}');
            background-repeat: no-repeat;
            background-size: contain;
        }}
        </style>
        """)


# Hide the header anchor links via CSS
st.markdown(
    """
    <style>
    h6 a {
        display: none !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------
# STEP 0 — CHOOSE LOGIN METHOD
# ---------------------------------------------------------


def choose_method():
    st.title(t("signin.method.title"), anchor=False)
    " "

    email_key = "email_btn"
    google_key = "google_btn"

    methods_icons_css(
        icon_url=(
            "data:image/svg+xml;base64,"
            "PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciICB2aWV3Qm94PSIwIDAgNDg"
            "gNDgiIHdpZHRoPSI0OHB4IiBoZWlnaHQ9IjQ4cHgiPjxwYXRoIGZpbGw9IiMxZTg4ZTUiIGQ9Ik"
            "0zNCw0MkgxNGMtNC40MTEsMC04LTMuNTg5LTgtOFYxNGMwLTQuNDExLDMuNTg5LTgsOC04aDIwY"
            "zQuNDExLDAsOCwzLjU4OSw4LDh2MjAgQzQyLDM4LjQxMSwzOC40MTEsNDIsMzQsNDJ6Ii8+PHBh"
            "dGggZmlsbD0iI2ZmZiIgZD0iTTM1LjkyNiwxNy40ODhMMjkuNDE0LDI0bDYuNTExLDYuNTExQzM"
            "1Ljk2OSwzMC4zNDcsMzYsMzAuMTc4LDM2LDMwVjE4IEMzNiwxNy44MjIsMzUuOTY5LDE3LjY1My"
            "wzNS45MjYsMTcuNDg4eiBNMjYuNjg4LDIzLjg5OWw3LjgyNC03LjgyNUMzNC4zNDcsMTYuMDMxL"
            "DM0LjE3OCwxNiwzNCwxNkgxNCBjLTAuMTc4LDAtMC4zNDcsMC4wMzEtMC41MTIsMC4wNzRsNy44"
            "MjQsNy44MjVDMjIuNzk1LDI1LjM4LDI1LjIwNSwyNS4zOCwyNi42ODgsMjMuODk5eiBNMjQsMjc"
            "uMDA5IGMtMS40NCwwLTIuODczLTAuNTQyLTMuOTktMS42MDVsLTYuNTIyLDYuNTIyQzEzLjY1My"
            "wzMS45NjksMTMuODIyLDMyLDE0LDMyaDIwYzAuMTc4LDAsMC4zNDctMC4wMzEsMC41MTItMC4wN"
            "zRsLTYuNTIyLTYuNTIyIEMyNi44NzMsMjYuNDY3LDI1LjQ0LDI3LjAwOSwyNCwyNy4wMDl6IE0x"
            "Mi4wNzQsMTcuNDg4QzEyLjAzMSwxNy42NTMsMTIsMTcuODIyLDEyLDE4djEyYzAsMC4xNzgsMC4"
            "wMzEsMC4zNDcsMC4wNzQsMC41MTIgTDE4LjU4NiwyNEwxMi4wNzQsMTcuNDg4eiIvPjwvc3ZnPg"
            "=="
        ),
        button_key=email_key,
    )
    methods_icons_css(
        icon_url="https://fonts.gstatic.com/s/i/productlogos/googleg/v6/24px.svg",
        button_key=google_key,
    )

    if st.button(
        t("signin.method.continue_email"),
        key=email_key,
        use_container_width=True,
    ):
        navigate_to(STEP_EMAIL)

    if st.button(
        t("signin.method.continue_google"), key=google_key, use_container_width=True
    ):
        cookies["google_auth_clicked_at"] = datetime.now().isoformat()
        cookies.save()
        time.sleep(0.4)

        st.login()

    " "
    if st.button(
        t("signin.method.no_account_signup"),
        type="tertiary",
        use_container_width=True,
    ):
        st.switch_page("pages/auth/signup.py")


# ---------------------------------------------------------
# STEP 1 — EMAIL
# ---------------------------------------------------------


def enter_email():
    header_and_navigation_row(
        STEP_METHOD,
        t("signin.email.title"),
        t("signin.email.subtitle"),
    )

    with st.form("signup_email_form", border=False):
        email = st.text_input(
            t("signin.email.label"),
            placeholder=t("signin.email.placeholder"),
            label_visibility="collapsed",
            icon="📧",
            type="email",
        )
        error_ph = st.empty()

        submitted = st.form_submit_button(
            t("signin.common.continue_btn"),
            type="primary",
            use_container_width=True,
        )

    if submitted:
        email = email.strip().lower()

        if not email:
            st.error(t("signin.email.required"))
            st.stop()

        validation = login.email_matches(email)

        if not validation:
            error_ph.error(t("signin.email.not_registered"))
            st.session_state["show_signup_offer"] = True

        else:
            st.session_state["login_user_uid"] = validation

            with error_ph.spinner(t("signin.email.sending_code")):
                login.send_otp(email)

            st.session_state["last_resend_time"] = time.time()
            st.session_state["login_email"] = email
            navigate_to(STEP_VERIFY)

    if st.session_state.get("show_signup_offer", False):
        st.html("""
            <style>
            .st-key-signup_offer_btn {
                display: flex !important;
                justify-content: center !important;
                width: 100% !important;
            }

            .st-key-signup_offer_btn div[data-testid="stMarkdownContainer"] p {
                font-size: 16px !important;
            }
            </style>
        """)

        if st.button(
            t("signin.email.signup_offer"),
            key="signup_offer_btn",
            type="tertiary",
        ):
            st.session_state["show_signup_offer"] = False
            st.switch_page("pages/auth/signup.py")


# ---------------------------------------------------------
# STEP 2 — EMAIL VERIFICATION
# ---------------------------------------------------------


def verify_email():
    email: str = st.session_state["login_email"]

    header_and_navigation_row(
        STEP_EMAIL,
        t("signin.verify.title"),
        t("signin.verify.subtitle", email=email),
    )

    with st.form("email_verification_form", border=False):
        otp = st.text_input(
            t("signin.verify.code_label"),
            placeholder=t("signin.verify.code_placeholder"),
            label_visibility="collapsed",
            icon="🔐",
            max_chars=6,
        )

        status_ph = st.empty()

        submitted = st.form_submit_button(
            t("signin.common.continue_btn"),
            type="primary",
            use_container_width=True,
        )

    if submitted:
        otp = otp.strip()

        if not otp:
            status_ph.error(t("signin.verify.code_required"))
            return

        validation = login.validate_otp(email, otp)

        if validation is not True:
            status_ph.error(t("signin.common.error_prefix", message=validation))
            return

        status_ph.success(t("signin.verify.success"))

        auth_cookie_name = st.secrets["cookies"]["AUTH_NAME"]
        user_uid_cookie_name = st.secrets["cookies"]["USER_UID_NAME"]

        cookies[auth_cookie_name] = str(uuid.uuid4())
        cookies[user_uid_cookie_name] = st.session_state["login_user_uid"]
        cookies.save()

        time.sleep(1)

        st.switch_page("pages/root/home.py")

    # ---------------------------------------------------------
    # RESEND CODE (STATIC COOLDOWN)
    # ---------------------------------------------------------

    RESEND_COOLDOWN = 30

    if st.button(t("signin.verify.resend_btn"), type="tertiary"):
        last_sent = st.session_state.get("last_resend_time", 0)
        elapsed = time.time() - last_sent

        if elapsed < RESEND_COOLDOWN:
            remaining = int(RESEND_COOLDOWN - elapsed)
            st.toast(
                t("signin.verify.cooldown_toast", seconds=remaining),
                icon="⏳",
            )
        else:
            login.send_otp(email)
            st.session_state["last_resend_time"] = time.time()
            st.toast(t("signin.verify.resent_toast"), icon="📩")


# ---------------------------------------------------------
# FORGOT PASSWORD PAGES FUNCTIONS
# ---------------------------------------------------------


def forgot_pwd_email():
    st.title(t("signin.forgot.email_title"), anchor=False)
    " "

    id = st.text_input(
        t("signin.forgot.id_label"),
        placeholder=t("signin.forgot.id_placeholder"),
        label_visibility="collapsed",
        icon="📧",
    )

    status_ph = st.empty()
    " "

    col1, col2 = st.columns(2, wrap=False)
    with col1:
        if st.button(
            t("signin.forgot.send_code_btn"), type="primary", use_container_width=True
        ):
            if not id.strip():
                status_ph.error(t("signin.forgot.id_required"))
            else:
                user_uid, username, user_email = forgot_password.find_user_by_id(
                    id.strip()
                )

                status_ph.info(t("signin.forgot.generic_sent"))

                if user_uid and user_email:
                    forgot_password.send_reset_otp(user_uid, username, user_email)
                    st.session_state["forgot_pwd_user_uid"] = user_uid
                    st.session_state["forgot_pwd_email"] = user_email
                    time.sleep(0.5)

                st.session_state["forgot_pwd_step"] = "otp"
                st.rerun()

    with col2:
        if st.button(
            t("signin.forgot.back_to_signin"),
            type="tertiary",
            use_container_width=True,
        ):
            reset_forgot_password()
            st.rerun()


def forgot_pwd_otp():
    st.title(t("signin.forgot.otp_title"), anchor=False)
    " "

    st.markdown(t("signin.forgot.otp_prompt"))
    " "

    otp = st.text_input(
        t("signin.forgot.otp_label"),
        placeholder=t("signin.forgot.otp_placeholder"),
        label_visibility="collapsed",
        icon="🔐",
        max_chars=6,
    )

    status_ph = st.empty()
    " "

    col1, col2 = st.columns(2, wrap=False)
    with col1:
        if st.button(
            t("signin.forgot.verify_code_btn"), type="primary", use_container_width=True
        ):
            if not otp or len(otp) != 6:
                status_ph.error(t("signin.forgot.otp_invalid_length"))
            else:
                if st.session_state.get("forgot_pwd_username"):
                    validation = forgot_password.validate_reset_otp(
                        st.session_state.get("forgot_pwd_user_uid"), otp
                    )

                    if validation is True:
                        st.session_state["forgot_pwd_otp"] = otp
                        st.session_state["forgot_pwd_step"] = "reset"
                        time.sleep(0.5)
                        st.rerun()
                    else:
                        status_ph.error(
                            t("signin.common.error_prefix", message=validation)
                        )
                else:
                    status_ph.error(t("signin.forgot.otp_invalid"))

    with col2:
        if st.button(
            t("signin.forgot.back_btn"),
            type="tertiary",
            use_container_width=True,
        ):
            st.session_state["forgot_pwd_step"] = "email"
            st.rerun()


def forgot_pwd_reset_pwd():
    st.title(t("signin.forgot.reset_title"), anchor=False)
    " "

    new_password = st.text_input(
        t("signin.forgot.new_password_label"),
        type="password",
        placeholder=t("signin.forgot.new_password_placeholder"),
        label_visibility="collapsed",
        icon="🔏",
    )

    password_confirm = st.text_input(
        t("signin.forgot.confirm_password_label"),
        type="password",
        placeholder=t("signin.forgot.confirm_password_placeholder"),
        label_visibility="collapsed",
        icon="🔏",
    )

    status_ph = st.empty()
    " "

    if st.button(
        t("signin.forgot.reset_password_btn"), type="primary", use_container_width=True
    ):
        validation = forgot_password.validate_password(new_password)
        if validation is not True:
            status_ph.error(t("signin.common.error_prefix", message=validation))
        elif new_password != password_confirm:
            status_ph.error(t("signin.forgot.password_mismatch"))
        else:
            if forgot_password.reset_password_with_otp(
                st.session_state.get("forgot_pwd_user_uid", ""),
                st.session_state.get("forgot_pwd_otp"),
                new_password,
            ):
                status_ph.success(t("signin.forgot.reset_success"))

                time.sleep(2)
                reset_forgot_password()
                st.rerun()
            else:
                status_ph.error(t("signin.forgot.reset_failed"))

    " "
    if st.button(t("signin.forgot.back_btn"), use_container_width=True):
        reset_forgot_password()
        st.rerun()


# ---------------------------------------------------------
# PAGE ROUTER
# ---------------------------------------------------------

step = st.session_state["login_step"]

if step == STEP_METHOD:
    choose_method()

elif step == STEP_EMAIL:
    enter_email()

elif step == STEP_VERIFY:
    verify_email()