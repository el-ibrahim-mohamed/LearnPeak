import streamlit as st
from services.i18n import t, get_lang, is_rtl

# Form links per language (data, not UI text). Arabic falls back to the
# current form until an Arabic version of the Google Form exists.
FEEDBACK_FORMS = {
    "en": {
        # Short link for opening in a new browser tab
        "direct": "https://forms.gle/CfEb726jby58a9Wf7",
        # ?embedded=true version for the iframe
        "embed": "https://docs.google.com/forms/d/e/1FAIpQLScu_qrbrBWB9mu6zW68_rh4PdRBFtYPuo78dY_5rVZhAEGPkg/viewform?embedded=true",
    },
    # "ar": {"direct": "...", "embed": "..."},  # TODO: Arabic form
}


def get_feedback_form() -> dict:
    return FEEDBACK_FORMS.get(get_lang(), FEEDBACK_FORMS["en"])


def render_feedback_page():
    form = get_feedback_form()

    st.title(t("feedback.title"))
    st.caption(t("feedback.intro"))

    # 3 Compact Focus Cards
    col1, col2, col3 = st.columns(3)
    with col1:
        st.info(t("feedback.cards.bugs"))
    with col2:
        st.info(
            t(
                "feedback.cards.ai_quality",
                ask_book=t("features.ask_your_book"),
                quiz_gen=t("features.quiz_generation"),
                learn_ar=t("features.learn_with_ar"),
            )
        )
    with col3:
        st.info(t("feedback.cards.ideas"))

    st.divider()

    # Action bar with direct external link option
    cta_col, note_col = st.columns([1, 2], vertical_alignment="center")
    with cta_col:
        st.link_button(
            t("feedback.open_form"),
            url=form["direct"],
            type="primary",
            # Directional icons are mirrored in RTL (arrow points up-left)
            icon=":material/north_west:" if is_rtl() else ":material/arrow_outward:",
            icon_position="right",
            use_container_width=True,
        )
    with note_col:
        st.caption(t("feedback.inline_note"))

    # Embedded Google Form inside the page
    st.iframe(
        src=form["embed"],
        height=850,
    )


if __name__ == "__main__":
    render_feedback_page()
