import streamlit as st

# Set page config
about_text = """**LearnPeak** is an AI-powered learning platform built around students' school curricula and textbooks.

Instead of providing generic AI answers, LearnPeak is designed to understand the educational material students are actually expected to study. It combines AI-powered textbook conversations, quiz generation, summarization, interactive learning experiences, and science-backed study strategies to help students understand, practice, and retain their curriculum.

### What LearnPeak offers

- **Ask Your Book** — Ask questions about your textbook and get answers grounded in its content.
- **AI Quizzes** — Generate quizzes from curriculum material for active practice and revision.
- **Learn with AR** — Explore educational concepts through interactive 3D experiences.
- **Science-backed Study Strategies** — Learn and apply techniques such as spaced repetition and active recall.

LearnPeak's goal is to make studying more effective by combining **students' actual curriculum, artificial intelligence, and proven learning methods** in one platform.

Built with 💙 for students by a student.
"""

st.set_page_config(
    page_title="LearnPeak | AI Tools Built for Your Curriculum",
    page_icon="static/mountain_logo.png",
    layout="centered",
    initial_sidebar_state="auto",
    menu_items={
        "Report a Bug": "mailto:learnpeak.eg@gmail.com?subject=LearnPeak%20Bug%20Report",
        "About": about_text,
    },
)

st.markdown(
    """
    <meta
        name="description"
        content="AI-powered learning system built around your curriculum, with textbook chat, quizzes, AR, and science-backed study strategies like spaced repetition for lasting knowledge.">
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------
# Home Page
# ---------------------------------------------------------

# --- 1. HERO SECTION ---
st.title("🏔️ :red[Learn]:blue[Peak]", text_alignment="center", anchor=False)
st.markdown(
    """
    <div style='font-size: 1.4rem; font-weight: 500;'>
        AI that understands your curriculum.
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
        "🚀 Start with Ask Your Book", use_container_width=True, type="primary"
    ):
        # Remove it first, so a stale copy doesn't linger while the next page loads
        hero_slot.empty()
        st.switch_page("pages/features/chat_menu.py")

"---"

# --- 2. WHAT IS LEARNPEAK? ---
st.text(
    "AI-powered learning system built around your curriculum, with textbook chat, quizzes, AR, "
    "and science-backed study strategies to retain knowledge."
)

# --- 3. FEATURES SECTION ---
st.subheader("Features")

col1, col2 = st.columns(2)

with col1.container(border=True):
    st.markdown("### 📚 Ask Your Book", anchors=False)
    st.write("Chat with your textbooks for instant, curriculum-based answers.")

    " "
    if st.button("Ask your book", use_container_width=True):
        st.switch_page("pages/features/chat_menu.py")

with col2.container(border=True):
    st.markdown("### 📝 Quiz Generation", anchors=False)
    st.write("Turn lessons into custom practice quizzes in seconds.")

    " "
    if st.button("Generate Quiz", use_container_width=True):
        st.switch_page("pages/features/quizzes.py")

" "
col1, col2 = st.columns(2)

with col1.container(border=True):
    st.markdown("### 🥽 Learn with AR", anchors=False)
    st.write("Explore complex topics using interactive 3D models.")

    " "
    if st.button("Launch AR", key="btn_ar", use_container_width=True):
        st.switch_page("pages/features/ar.py")

with col2.container(border=True):
    st.markdown("### 🎓 Study Strategies", anchors=False)
    st.write("Learn science-backed methods to study smarter not harder.")

    " "
    if st.button("Learn Study Strategies", key="btn_learn", use_container_width=True):
        st.switch_page("pages/features/study_strategies.py")

"---"

# --- 4. WHY LEARNPEAK? ---
st.subheader("Why LearnPeak?")

st.markdown(
    "- 🎯 **Tailored to Your Textbooks:** LearnPeak syncs directly with your actual curriculum, "
    "so you focus strictly on what’s on your exam—not generic learning content."
)
st.markdown(
    "- 🧠 **Study with Strategy:** Master proven learning techniques and let LearnPeak "
    "automatically structure your study sessions to put them into practice."
)
st.markdown(
    "- ⚡ **Interactive & Active Learning:** Test your knowledge with instant AI-generated "
    "quizzes and bring complex concepts to life with immersive AR."
)

"---"

# --- 5. FOOTER ---
st.markdown("### :red[Learn]:blue[Peak]", text_alignment="center", anchors=False)
st.markdown(
    """
    <div style='font-size: 1rem; font-weight: 500;'>
        Master your curriculum with AI-powered study tools built directly around your textbooks.
    </div>
    """,
    unsafe_allow_html=True,
    text_alignment="center",
)
