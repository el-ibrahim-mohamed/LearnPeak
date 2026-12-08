import streamlit as st
import time
from services.rag.chat_state import clear_user_session

cookies = st.session_state.get("cookies")

def sign_out_user():
    """Clear the auth cookies and sign the user out."""
    auth_cookie_name = st.secrets["cookies"]["AUTH_NAME"]
    user_uid_cookie_name = st.secrets["cookies"]["USER_UID_NAME"]

    cookies[auth_cookie_name] = ""
    cookies[user_uid_cookie_name] = ""
    cookies.save()
    time.sleep(0.4)

    clear_user_session()
    if st.user.is_logged_in:
        st.logout()
    st.switch_page("pages/root/home.py")

sign_out_user()