import streamlit as st
import streamlit.components.v1 as components

# Short link for opening in a new browser tab
DIRECT_FORM_URL = "https://forms.gle/CfEb726jby58a9Wf7"

# Replace ?usp=header with ?embedded=true for the iframe
EMBED_FORM_URL = "https://docs.google.com/forms/d/e/1FAIpQLScu_qrbrBWB9mu6zW68_rh4PdRBFtYPuo78dY_5rVZhAEGPkg/viewform?embedded=true"

def render_feedback_page():
    st.title("Help Shape LearnPeak")
    st.caption(
        "Got 2 minutes? Share your thoughts on the tools you've tried—your feedback goes straight into upcoming updates."
    )

    # 3 Compact Focus Cards
    col1, col2, col3 = st.columns(3)
    with col1:
        st.info("**Bug Reports**\n\nSpotted an error or broken layout? Let us know so we can fix it fast.")
    with col2:
        st.info("**AI & Quiz Quality**\n\nTell us how well Ask Your Book, Quiz Generation, and AR worked for you.")
    with col3:
        st.info("**Feature Ideas**\n\nMissing a subject or tool? Suggest what you want built next.")

    st.divider()

    # Action bar with direct external link option
    cta_col, note_col = st.columns([1, 2], vertical_alignment="center")
    with cta_col:
        st.link_button(
            "Open Form in New Tab",
            url=DIRECT_FORM_URL,
            type="primary",
            icon=":material/arrow_outward:",
            icon_position="right",
            use_container_width=True,
        )
    with note_col:
        st.caption("Prefer filling it out right here? Complete the form directly below without leaving LearnPeak.")

    # Embedded Google Form inside the page
    st.iframe(
        src=EMBED_FORM_URL,
        height=850,
    )


if __name__ == "__main__":
    render_feedback_page()