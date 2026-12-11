import streamlit as st
from services.i18n import t

# Set page config
st.set_page_config(
    page_title=t("study_strategies.page_title"),
    page_icon="static/mountain_logo.png",
    layout="centered",
    initial_sidebar_state="auto",
)

# Hero Header
st.title(t("study_strategies.title"))
st.caption(t("study_strategies.caption"))

st.divider()

# Section 1: The Basics of Studying
st.header(t("study_strategies.basics.title"))
st.write(t("study_strategies.basics.intro"))

# Use columns for layout
col1, col2 = st.columns(2)

with col1:
    st.markdown(t("study_strategies.basics.rest_focus.title"), anchors=False)

    st.warning(
        t("study_strategies.basics.rest_focus.exhausted.body"),
        icon="😴",
        title=t("study_strategies.basics.rest_focus.exhausted.title"),
    )

    st.info(
        t("study_strategies.basics.rest_focus.posture.body"),
        icon="🏋️",
        title=t("study_strategies.basics.rest_focus.posture.title"),
    )

with col2:
    st.markdown(t("study_strategies.basics.environment.title"), anchors=False)

    st.error(
        t("study_strategies.basics.environment.phone.body"),
        icon="📵",
        title=t("study_strategies.basics.environment.phone.title"),
    )

    st.success(
        t("study_strategies.basics.environment.read_aloud.body"),
        icon="🗣️",
        title=t("study_strategies.basics.environment.read_aloud.title"),
    )

"---"

# Strategy 1: Spaced Repetition
st.header(t("study_strategies.spaced_repetition.title"))
st.write(t("study_strategies.spaced_repetition.intro"))

# Embedded Video
st.video("https://www.youtube.com/watch?v=cVf38y07cfk")

st.markdown(t("study_strategies.how_it_works"), anchors=False)

st.error(
    t("study_strategies.spaced_repetition.cramming.body"),
    icon="⚠️",
    title=t("study_strategies.spaced_repetition.cramming.title"),
)

st.info(
    t("study_strategies.spaced_repetition.forgetting_curve.body"),
    icon="🧠",
    title=t("study_strategies.spaced_repetition.forgetting_curve.title"),
)

st.markdown(t("study_strategies.how_to_do_it"), anchors=False)

st.success(
    t("study_strategies.spaced_repetition.schedule.body"),
    icon="📅",
    title=t("study_strategies.spaced_repetition.schedule.title"),
)

"---"
# Strategy 2: Active Recall
st.header(t("study_strategies.active_recall.title"))
st.write(t("study_strategies.active_recall.intro"))

# Embedded Video
st.video("https://www.youtube.com/watch?v=qv2RsTSoyHI")

st.markdown(t("study_strategies.how_it_works"), anchors=False)

st.error(
    t("study_strategies.active_recall.rereading_trap.body"),
    icon="⚠️",
    title=t("study_strategies.active_recall.rereading_trap.title"),
)

st.info(
    t("study_strategies.active_recall.testing_power.body"),
    icon="⚡",
    title=t("study_strategies.active_recall.testing_power.title"),
)

st.markdown(t("study_strategies.how_to_do_it"), anchors=False)

# 2-Column Grid for the 4 Actionable Methods
col1, col2 = st.columns(2, border=True)

with col1:
    st.subheader(t("study_strategies.active_recall.methods.flashcards.title"), anchor=False)
    st.write(t("study_strategies.active_recall.methods.flashcards.body"))

with col2:
    st.subheader(t("study_strategies.active_recall.methods.make_quiz.title"), anchor=False)
    st.write(t("study_strategies.active_recall.methods.make_quiz.body"))

col1, col2 = st.columns(2, border=True)

with col1:
    st.subheader(t("study_strategies.active_recall.methods.blank_page.title"), anchor=False)
    st.write(t("study_strategies.active_recall.methods.blank_page.body"))

with col2:
    st.subheader(t("study_strategies.active_recall.methods.teach_someone.title"), anchor=False)
    st.write(t("study_strategies.active_recall.methods.teach_someone.body"))

"---"