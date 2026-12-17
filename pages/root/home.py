import streamlit as st
from services.i18n import t

st.set_page_config(
    # page_title=t("app.page_title"),
    page_title="LearnPeak | AI Tools Built for Your Curriculum",
    page_icon="static/mountain_logo.png",
    layout="centered",
    initial_sidebar_state="auto",
    menu_items={
        "Report a Bug": "mailto:learnpeak.eg@gmail.com?subject=LearnPeak%20Bug%20Report",
        "About": t("home.about_text"),
    },
)

st.markdown(
    f"""
    <meta
        name="description"
        content="{t("home.meta_description")}">
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------
# Home Page
# ---------------------------------------------------------

# --- 1. HERO SECTION ---
st.title("🏔️ :red[Learn]:blue[Peak]", text_alignment="center", anchor=False)
st.markdown(
    f"""
    <div style='font-size: 1.4rem; font-weight: 500;'>
        {t("home.tagline")}
    </div>
    """,
    unsafe_allow_html=True,
    text_alignment="center",
)
st.space(20)

# Centered Hero Button
_, col2, _ = st.columns([0.1, 0.8, 0.1])
with col2:
    hero_slot = st.empty()
    if hero_slot.button(
        t("home.start_button"), use_container_width=True, type="primary"
    ):
        # Remove it first, so a stale copy doesn't linger while the next page loads
        hero_slot.empty()
        st.switch_page("pages/features/chat_menu.py")

"---"

# --- 2. WHAT IS LEARNPEAK? ---
st.text(t("home.intro"))

# --- 3. FEATURES SECTION ---
st.subheader(t("home.features_title"))

col1, col2 = st.columns(2)

with col1.container(border=True):
    st.markdown(f"### 📚 {t('features.ask_your_book')}", anchors=False)
    st.write(t("home.cards.ask.desc"))

    " "
    if st.button(t("home.cards.ask.button"), use_container_width=True):
        st.switch_page("pages/features/chat_menu.py")

with col2.container(border=True):
    st.markdown(f"### 📝 {t('features.quiz_generation')}", anchors=False)
    st.write(t("home.cards.quiz.desc"))

    " "
    if st.button(t("home.cards.quiz.button"), use_container_width=True):
        st.switch_page("pages/features/quizzes.py")

" "
col1, col2 = st.columns(2)

with col1.container(border=True):
    st.markdown(f"### 🥽 {t('features.learn_with_ar')}", anchors=False)
    st.write(t("home.cards.ar.desc"))

    " "
    if st.button(t("home.cards.ar.button"), key="btn_ar", use_container_width=True):
        st.switch_page("pages/features/ar.py")

with col2.container(border=True):
    st.markdown(f"### 🎓 {t('features.study_strategies')}", anchors=False)
    st.write(t("home.cards.strategies.desc"))

    " "
    if st.button(
        t("home.cards.strategies.button"), key="btn_learn", use_container_width=True
    ):
        st.switch_page("pages/features/study_strategies.py")

"---"

# --- 4. WHY LEARNPEAK? ---
st.subheader(t("home.why.title"))

st.markdown(t("home.why.tailored"))
st.markdown(t("home.why.strategy"))
st.markdown(t("home.why.interactive"))

"---"

# --- 5. FOOTER ---
st.markdown("### :red[Learn]:blue[Peak]", text_alignment="center", anchors=False)
st.markdown(
    f"""
    <div style='font-size: 1rem; font-weight: 500;'>
        {t("home.footer")}
    </div>
    """,
    unsafe_allow_html=True,
    text_alignment="center",
)
