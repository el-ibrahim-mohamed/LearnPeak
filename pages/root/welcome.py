import time
import streamlit as st

st.title("⛰️ :color[Learn]{foreground='#ff4b4b'}:color[Peak]{foreground='#0bbbd3'}", text_alignment="center", anchor=False)
st.text(
    "AI-powered learning system built around your curriculum, with textbook chat, quizzes, AR, and science-backed study strategies to retain knowledge."
)

cookies = st.session_state["cookies"]

cards = {
    "card1": {
        "image_path": "static/welcome_main.webp",
        "title": "👋 Welcome to LearnPeak",
        "text": "Take a one-minute tour to discover your learning tools and see how LearnPeak can help you study smarter and reach your peak.",
    },
    "card2": {
        "image_path": "static/welcome_ai.webp",
        "title": "📖 Ask Your Book",
        "text": "Ask questions, simplify or summarize lessons, and get your answers graded—all from your curriculum books, with no uploads needed.",
    },
    "card3": {
        "image_path": "static/welcome_quiz.webp",
        "title": "📝 Quiz Generation",
        "text": "Let AI generate quizzes from specific lessons, or extract questions from your book for a more exam-like practice experience.",
    },
    "card4": {
        "image_path": "static/welcome_ar.webp",
        "title": "🥽 Learn with AR",
        "text": "Turn complex diagrams into interactive 3D models and explore them in augmented reality, right in your space.",
    },
    "card5": {
        "image_path": "static/welcome_study.webp",
        "title": "🧠 Study Strategies",
        "text": "Discover science-backed study strategies and learn how to apply them to remember more and make the most of your study time.",
    },
}

card_keys = list(cards.keys())
total_cards = len(card_keys)


@st.cache_data(show_spinner=False)
def load_images():
    return {key: open(card["image_path"], "rb").read() for key, card in cards.items()}


images = load_images()

if "card_index" not in st.session_state:
    st.session_state.card_index = 0

st.markdown(
    """
<style>
@keyframes welcomeFadeIn {
    from {
        opacity: 0.35;
        transform: translateY(6px);
    }
    to {
        opacity: 1;
        transform: translateY(0);
    }
}

.st-key-welcome-card-stage [data-testid="stImage"] img {
    min-height: 220px;
}

.welcome-card-anim {
    animation: welcomeFadeIn 220ms ease-out both;
}

@media (prefers-reduced-motion: reduce) {
    .welcome-card-anim {
        animation: none;
    }
}
</style>
""",
    unsafe_allow_html=True,
)


def go_prev():
    if st.session_state.card_index > 0:
        st.session_state.card_index -= 1


def go_next():
    if st.session_state.card_index < total_cards - 1:
        st.session_state.card_index += 1


@st.fragment
def render_onboarding_deck():
    current_idx = st.session_state.card_index
    current_card = cards[card_keys[current_idx]]
    is_last_card = current_idx == total_cards - 1

    # Stable container key prevents DOM unmount/remount collapse
    with st.container(border=True, key="welcome-card-stage", height="stretch"):
        st.markdown(
            f'<div class="welcome-card-anim" data-card="{current_idx}"></div>',
            unsafe_allow_html=True,
        )
        img = images.get(card_keys[current_idx])
        if img:
            st.image(img, width="stretch")

        st.subheader(current_card["title"])
        st.write(current_card["text"])

    st.space("xxsmall")

    user_device_type = st.session_state.get("user_device_type", "pc")
    explore_btn = None

    if user_device_type == "pc":
        col_left, col_mid, col_right = st.columns(
            [0.1, 0.8, 0.1],
            vertical_alignment="center",
        )

        with col_left:
            st.button(
                "←",
                key="prev_card",
                on_click=go_prev,
                disabled=(current_idx == 0),
                width="stretch",
            )

        with col_mid:
            if is_last_card:
                explore_btn = st.button(
                    "Explore LearnPeak",
                    key="explore_btn",
                    type="primary",
                    width="stretch",
                )
            else:
                st.progress(
                    (current_idx + 1) / total_cards,
                    text=f"Card {current_idx + 1} of {total_cards}",
                )

        with col_right:
            st.button(
                "→",
                key="next_card",
                on_click=go_next,
                disabled=is_last_card,
                width="stretch",
            )
    else:
        if is_last_card:
            explore_btn = st.button(
                "Explore LearnPeak",
                key="explore_btn",
                type="primary",
                width="stretch",
            )
        else:
            st.progress(
                (current_idx + 1) / total_cards,
                text=f"Card {current_idx + 1} of {total_cards}",
            )

        col_left, col_right = st.columns(
            2,
            vertical_alignment="center",
            wrap=False,
        )

        with col_left:
            st.button(
                "←",
                key="prev_card",
                on_click=go_prev,
                disabled=(current_idx == 0),
                width="stretch",
            )

        with col_right:
            st.button(
                "→",
                key="next_card",
                on_click=go_next,
                disabled=is_last_card,
                width="stretch",
            )

    welcome_ph = st.empty()

    if explore_btn:
        welcome_ph.success("Welcome to LearnPeak!", icon="🏔️")
        cookies["welcome_completed"] = "True"
        cookies.save()
        time.sleep(1.2)
        st.session_state["welcome_completed"] = True
        st.switch_page("pages/root/home.py")


render_onboarding_deck()
