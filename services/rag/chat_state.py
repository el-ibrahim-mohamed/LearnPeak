"""
One place for resetting chat-related session state.
"""

import streamlit as st

# Session keys that belong to the app itself, not to the signed-in person.
_APP_KEYS = {
    "app_loaded",
    "client",
    "cookies",
    "root_ref",
    "welcome_completed",
    "initial_redirect_done",
    "user_device_type",
}


def reset_page_memory() -> None:
    """Forget the textbook pages carried over from earlier turns."""
    st.session_state["carried_over_pages"] = []
    st.session_state["carried_over_sources_payload"] = {}
    st.session_state["carried_over_scope"] = None
    st.session_state["page_memory_turns_left"] = 0


def start_new_chat() -> None:
    st.session_state["messages_data"] = []
    st.session_state["current_chat_id"] = None
    st.session_state["chat_needs_title"] = False
    reset_page_memory()


def open_chat(chat_id: str, messages: list) -> None:
    st.session_state["current_chat_id"] = chat_id
    st.session_state["messages_data"] = messages
    # A chat with no successful answer yet still needs a title.
    st.session_state["chat_needs_title"] = not any(
        m.get("role") == "assistant" and not m.get("error") for m in messages
    )
    st.session_state["scroll_to_bottom"] = True
    reset_page_memory()


def clear_user_session() -> None:
    """Remove everything personal on sign out or account deletion."""
    for key in list(st.session_state.keys()):
        if key not in _APP_KEYS:
            st.session_state.pop(key, None)
