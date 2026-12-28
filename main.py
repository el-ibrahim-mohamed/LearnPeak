import streamlit as st
from streamlit_cookies_manager import EncryptedCookieManager
from google import genai
import firebase_admin
from firebase_admin import credentials, db
from datetime import datetime
from urllib.parse import urlparse
import uuid, re, time
from services.account.auth import Login
from config import PAGES_MAPPING
from services.i18n import t, init_language, apply_direction, get_lang, LANGUAGES

# --- Configuration ---
st.set_page_config(
    # page_title=t("app.page_title"),
    page_title="LearnPeak | AI Tools Built for Your Curriculum",
    page_icon="static/mountain_logo.png",
    initial_sidebar_state="collapsed"
)

# Get the requested url
current_url = st.context.url

# --- Constants ---
WELCOME_COOKIE_NAME = "welcome_completed"
LANGUAGE_COOKIE_NAME = "preferred_lang"
DEFAULT_LANGUAGE = "ar" if "ar" in LANGUAGES else next(iter(LANGUAGES))


def _normalize_lang(lang: str | None) -> str | None:
    if isinstance(lang, str) and lang in LANGUAGES:
        return lang
    return None


def sync_language_persistence(
    root_ref,
    cookies: EncryptedCookieManager,
) -> str:
    """Resolve language (DB if logged in, cookie if logged out, else default) and sync with session state."""
    user = st.session_state.get("user")
    is_logged_in = bool(user and user.get("uid"))

    db_lang = None
    if is_logged_in:
        uid = user["uid"]
        # Prefer cached user dict if already loaded, otherwise check RTDB
        db_lang = _normalize_lang(user.get("language"))
        if db_lang is None and root_ref is not None:
            fetched = root_ref.child(f"users/{uid}/info/language").get()
            db_lang = _normalize_lang(fetched)

    cookie_lang = _normalize_lang(cookies.get(LANGUAGE_COOKIE_NAME))
    session_lang = _normalize_lang(st.session_state.get("app_lang"))

    if is_logged_in:
        resolved_lang = db_lang or session_lang or cookie_lang or DEFAULT_LANGUAGE
        if st.session_state.get("app_lang") != resolved_lang:
            st.session_state["app_lang"] = resolved_lang
        if user.get("language") != resolved_lang:
            user["language"] = resolved_lang
            if root_ref is not None:
                root_ref.child(f"users/{user['uid']}/info/language").set(resolved_lang)
        if cookie_lang != resolved_lang:
            cookies[LANGUAGE_COOKIE_NAME] = resolved_lang
            cookies.save()
    else:
        resolved_lang = cookie_lang or session_lang or DEFAULT_LANGUAGE
        if st.session_state.get("app_lang") != resolved_lang:
            st.session_state["app_lang"] = resolved_lang
        if cookie_lang != resolved_lang:
            cookies[LANGUAGE_COOKIE_NAME] = resolved_lang
            cookies.save()

    return resolved_lang


def get_requested_page_from_url(url: str | None) -> str | None:
    """Extract a matching page key from the URL path segments."""
    if not url:
        return None

    parsed_path = urlparse(url).path
    segments = [seg.strip() for seg in parsed_path.split("/") if seg.strip()]

    # Check from the most specific/last path segment backwards
    for segment in reversed(segments):
        clean_segment = segment.split("?")[0].split("#")[0]
        if clean_segment in PAGES_MAPPING:
            return clean_segment

    return None


def preserve_query_params_before_switch() -> None:
    """Save current URL query parameters before calling st.switch_page."""
    current_params = {k: v for k, v in st.query_params.items()}
    if current_params:
        st.session_state["preserved_query_params"] = current_params


def restore_query_params_after_switch() -> None:
    """Restore saved query parameters after a page switch rerun."""
    saved_params = st.session_state.pop("preserved_query_params", None)
    if saved_params:
        for key, value in saved_params.items():
            st.query_params[key] = value


def handle_google_auth_redirect():
    if (
        not st.session_state.get("user")
        and st.user.is_logged_in
        and not st.session_state.get("take_signup_info", False)
    ):
        login = Login(st.session_state["root_ref"])
        cookies = st.session_state["cookies"]

        # Check auth state (if logged in)
        user_uid = login.email_matches(st.user["email"])

        # If logged in, save cookies, and user ss (prevents running while signing up)
        if user_uid and not st.session_state.get("signup_user_uid"):
            # Save cookies
            auth_cookie_name = st.secrets["cookies"]["AUTH_NAME"]
            user_uid_cookie_name = st.secrets["cookies"]["USER_UID_NAME"]

            cookies[auth_cookie_name] = str(uuid.uuid4())
            cookies[user_uid_cookie_name] = user_uid
            cookies["google_auth_clicked_at"] = "no_redirect"

            cookies.save()
            time.sleep(0.2)

            st.logout()
            st.stop()

        else:
            redirect_to_signup = True

            # Detect if the user had skipped/abandoned the info form
            # So don't redirect to it anymore AND logout
            google_auth_clicked_at = cookies.get("google_auth_clicked_at")
            if google_auth_clicked_at:
                if google_auth_clicked_at == "no_redirect":
                    redirect_to_signup = False

                else:
                    time_difference = datetime.now() - datetime.fromisoformat(
                        google_auth_clicked_at
                    )
                    seconds_passed = time_difference.total_seconds()
                    if seconds_passed > 500:  # 5 minutes
                        redirect_to_signup = False

            if redirect_to_signup:
                st.session_state["take_signup_info"] = True

                cookies["google_auth_clicked_at"] = "no_redirect"
                cookies.save()

                signup_email = st.user.get("email")
                st.session_state["signup_email"] = signup_email
                st.session_state["email_verified"] = True

                signup_username_placeholder = signup_email.split("@")[0]
                signup_username_placeholder = re.sub(
                    r"[^\w]", "", signup_username_placeholder
                )
                st.session_state["signup_username_placeholder"] = (
                    signup_username_placeholder
                )

                st.session_state["signup_name_placeholder"] = st.user.get("name", "")

                st.session_state["redirect_to_signup"] = True


def get_user_device_type():
    # --- Run time-consuming code after app load ---
    from streamlit_js_eval import streamlit_js_eval
    from user_agents import parse

    # CSS to hide the blank space
    st.markdown(
        """
        <style>
        div[class*="st-key-user_agent"] {
            display: none !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    if "user_device_type" not in st.session_state:
        user_agent = streamlit_js_eval(
            js_expressions="window.navigator.userAgent",
            key="user_agent",
        )

        if user_agent:
            ua = parse(user_agent)

            if ua.is_mobile:
                st.session_state["user_device_type"] = "mobile"

            elif ua.is_tablet:
                st.session_state["user_device_type"] = "tablet"

            elif ua.is_pc:
                st.session_state["user_device_type"] = "pc"


def load_app():
    # --- Setting up Firebase RTDB ---
    start = time.time()
    if "root_ref" not in st.session_state:

        @st.cache_resource(show_spinner=False)
        def get_db_root():
            service_account_key_dict = dict(st.secrets["firebase_service_account"])

            if not firebase_admin._apps:
                cred = credentials.Certificate(service_account_key_dict)

                firebase_admin.initialize_app(
                    credential=cred,
                    options={
                        "databaseURL": "https://learn-peak-88a91-default-rtdb.europe-west1.firebasedatabase.app",
                        "databaseAuthVariableOverride": {
                            "uid": st.secrets["firebase"]["UID"]
                        },
                    },
                )

            return db.reference("/")

        st.session_state["root_ref"] = get_db_root()
        print(f"RTDB: {time.time() - start}")

    root_ref = st.session_state["root_ref"]
    # --- Checking for auth cookies ---
    if "cookies" not in st.session_state:
        cookies = EncryptedCookieManager(
            password=st.secrets["cookies"]["PASSWORD"],
            prefix="learnpeak/",
        )

        if not cookies.ready():
            st.stop()

        st.session_state["cookies"] = cookies

    cookies: EncryptedCookieManager = st.session_state["cookies"]

    # --- Restore authenticated user ---
    if not st.session_state.get("user") and cookies.get(
        st.secrets["cookies"]["AUTH_NAME"]
    ):
        user_uid = cookies.get(st.secrets["cookies"]["USER_UID_NAME"])

        if user_uid:
            user_info = root_ref.child(f"users/{user_uid}/info").get()

            if user_info:
                st.session_state["user"] = {
                    **user_info,
                    "uid": user_uid,
                }

    # --- Language: DB if logged in, cookie if logged out, else default ---
    init_language(st.session_state.get("user"))
    sync_language_persistence(root_ref, cookies)
    apply_direction()

    # --- Restore welcome completion state ---
    if "welcome_completed" not in st.session_state:
        st.session_state["welcome_completed"] = (
            cookies.get(WELCOME_COOKIE_NAME) == "True"
        )
        # DEBUG: Cancel welcome page temprarily
        st.session_state["welcome_completed"] = True

    welcome_completed = st.session_state["welcome_completed"]

    # --- Process Google OAuth before navigation ---
    handle_google_auth_redirect()

    # --- Determine whether OAuth just completed ---
    oauth_just_completed = st.session_state.pop(
        "oauth_just_completed",
        False,
    )

    # If OAuth just completed, Home takes precedence
    # over the user's saved starting-page preference.
    force_home = bool(oauth_just_completed)

    # --- Load user's preferred starting page ---
    if "starting_page" not in st.session_state:
        preferred_page = "home"
        if st.session_state.get("user"):
            user_pref = st.session_state["user"].get("starting_page")
            if user_pref in PAGES_MAPPING and not force_home:
                preferred_page = user_pref
        st.session_state["starting_page"] = preferred_page
    elif force_home:
        st.session_state["starting_page"] = "home"

    # --- Defining the app's pages with st.Page ---

    # Home
    home = st.Page(
        "pages/root/home.py",
        title=t("nav.home"),
        icon="🏠",
        default=True,
    )

    # Account
    signin = st.Page(
        "pages/auth/signin.py",
        title=t("nav.signin"),
        icon="🔐",
    )

    signup = st.Page(
        "pages/auth/signup.py",
        title=t("nav.signup"),
        icon="🚀",
    )

    # Welcome Walkthrough
    welcome = st.Page(
        "pages/root/welcome.py",
        title=t("nav.welcome"),
        icon="👋",
        visibility="hidden",
    )

    # Features
    chat_menu = st.Page(
        "pages/features/chat_menu.py",
        title=t("features.ask_your_book"),
        icon="📖",
    )

    chat = st.Page(
        "pages/features/chat.py",
        title=t("features.ask_your_book"),
        icon="📖",
        visibility="hidden",
    )

    ar = st.Page(
        "pages/features/ar.py",
        title=t("features.learn_with_ar"),
        icon="🥽",
    )

    quizzes = st.Page(
        "pages/features/quizzes.py",
        title=t("features.quiz_generation"),
        icon="📝",
    )

    study_strategies = st.Page(
        "pages/features/study_strategies.py",
        title=t("features.study_strategies"),
        icon="🧠",
    )

    books_library = st.Page(
        "pages/features/books_library.py",
        title=t("nav.books_library"),
        icon="📚",
    )

    display_book = st.Page(
        "pages/features/display_book.py",
        title=t("nav.display_book"),
        icon="",
        visibility="hidden",
    )

    # Account
    settings = st.Page(
        "pages/account/settings.py",
        title=t("nav.settings"),
        icon="⚙️",
    )

    signout = st.Page(
        "pages/account/signout.py",
        title=t("nav.signout"),
        icon=":material/logout:",
    )

    # More
    about = st.Page(
        "pages/more/about.py",
        title=t("nav.about"),
        icon="ℹ️",
    )

    feedback = st.Page(
        "pages/more/feedback.py",
        title=t("nav.feedback"),
        icon="💬",
    )

    added_books = st.Page(
        "pages/more/added_books.py",
        title=t("nav.added_books"),
        icon="📚",
    )

    # --- Running the pages ---
    pages = {
        "": [home, welcome],
    }

    if st.session_state.get("user"):
        pages[t("nav.sections.account")] = [settings, signout]
    else:
        pages[t("nav.sections.get_started")] = [signin, signup]

    pages.update(
        {
            t("nav.sections.features"): [
                chat_menu,
                chat,
                ar,
                quizzes,
                books_library,
                display_book,
            ],
            t("nav.sections.learn"): [study_strategies],
            t("nav.sections.more"): [about, feedback, added_books],
        }
    )

    # Hide navigation during the welcome walkthrough.
    navigation_position = "hidden" if not welcome_completed else "top"

    pg = st.navigation(
        pages,
        position=navigation_position,
        expanded=2,
    )

    # --- Sharing session states ---
    if "client" not in st.session_state:
        start = time.time()

        @st.cache_resource(show_spinner=False)
        def get_gemini_client():
            return genai.Client(api_key=st.secrets["GEMINI_API_KEY"])

        st.session_state["client"] = get_gemini_client()
        print(f"GEMINI: {time.time() - start}")

    # Language Selector in Sidebar
    def on_language_change():
        new_lang = _normalize_lang(st.session_state.get("app_language_input"))
        if not new_lang:
            return

        st.session_state["app_lang"] = new_lang
        
        if cookies is not None:
            cookies[LANGUAGE_COOKIE_NAME] = new_lang
            cookies.save()

        user = st.session_state.get("user")
        if user and user.get("uid"):
            user["language"] = new_lang
            active_root = st.session_state.get("root_ref")
            if active_root is not None:
                active_root.child(f"users/{user['uid']}/info/language").set(new_lang)

    with st.sidebar:
        language_codes = list(LANGUAGES.keys())
        current_lang = _normalize_lang(get_lang()) or DEFAULT_LANGUAGE
        st.session_state["app_language_input"] = current_lang
        st.segmented_control(
            t("settings.profile.language"),
            options=language_codes,
            default=current_lang,
            format_func=lambda code: LANGUAGES[code]["name"],  # العربية / English
            key="app_language_input",
            on_change=on_language_change,
            label_visibility="collapsed",
            persist_state="session",
        )
    return pg


if "app_loaded" not in st.session_state:
    with st.spinner(t("app.loading")):
        pg = load_app()
    st.session_state["app_loaded"] = True

    if not st.session_state.get("welcome_completed"):
        get_user_device_type()
        if pg.url_path != "welcome":
            st.switch_page("pages/root/welcome.py")

    # An explicit page in the URL overwrites the user's preferred starting page.
    explicit_page = get_requested_page_from_url(current_url)
    preferred_starting_page = st.session_state.get("starting_page", "home")
    target_page = explicit_page if explicit_page else preferred_starting_page

    if (
        not st.session_state.get("initial_redirect_done")
        and st.session_state.get("welcome_completed")
        and target_page in PAGES_MAPPING
    ):
        target_path = PAGES_MAPPING[target_page]
        st.session_state["initial_redirect_done"] = True
        if pg.url_path != target_page:
            preserve_query_params_before_switch()
            st.switch_page(target_path)

    pg.run()
    restore_query_params_after_switch()

else:
    pg = load_app()
    restore_query_params_after_switch()

    # --- Run time-consuming code after app load ---
    get_user_device_type()

    pg.run()

if st.session_state.get("redirect_to_signup"):
    st.session_state["redirect_to_signup"] = None
    st.switch_page("pages/auth/signup.py")