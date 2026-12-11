import streamlit as st
import base64
from services.i18n import t

# Set page config
st.set_page_config(
    page_title=t("about.page_title"),
    page_icon="static/mountain_logo.png",
    layout="centered",
    initial_sidebar_state="auto",
)


# ---------------------------------------------------------
# HEADER
# ---------------------------------------------------------

st.title(t("about.title"), anchor=False, text_alignment="center")
" "

st.markdown(t("about.intro"))

"---"


# ---------------------------------------------------------
# WHY LEARNPEAK
# ---------------------------------------------------------

st.header(t("about.why.title"), anchor=False)

st.markdown(t("about.why.body"))

"---"


# ---------------------------------------------------------
# FEATURES
# ---------------------------------------------------------

st.header(t("about.features.title"), anchor=False)

col1, col2 = st.columns(2)
col1.success(
    t("about.features.ask_book"),
    icon="📚",
    title=t("features.ask_your_book"),
)
col2.info(
    t("about.features.learn_ar"),
    icon="🥽",
    title=t("features.learn_with_ar"),
)

col1, col2 = st.columns(2)
col1.info(
    t("about.features.quiz_generation"),
    icon="📝",
    title=t("features.quiz_generation"),
)
col2.success(
    t("about.features.study_strategies"),
    icon="🧠",
    title=t("features.study_strategies"),
)

"---"


# ---------------------------------------------------------
# OUR APPROACH
# ---------------------------------------------------------

st.header(t("about.approach.title"), anchor=False)

st.markdown(t("about.approach.body"))

"---"


# ---------------------------------------------------------
# FOUNDER
# ---------------------------------------------------------

# Founder image b64
image_path = "static/founder.jpeg"

with open(image_path, "rb") as image_file:
    image_base64 = base64.b64encode(image_file.read()).decode()

# Founder information (name is a proper noun, kept as-is in both languages)
name = "Ibrahim Mohamed"
role = t("about.founder.role")

description = t("about.founder.description")
built_by = t("about.founder.built_by")

linkedin_url = "https://www.linkedin.com/in/ibrahim-mo-dev/"
github_url = "https://github.com/el-ibrahim-mohamed/"

# Founder UI
st.html(
    f"""
    <style>
        .founder-container {{
            display: flex;
            align-items: center;
            gap: 64px;
            width: 100%;
            margin-top: 10px;
        }}

        .founder-image {{
            width: 290px;
            height: 290px;
            min-width: 290px;
            border-radius: 50%;
            object-fit: cover;
            border: 7px solid #7A2945;
            box-sizing: border-box;
            box-shadow: 0 8px 22px rgba(0, 0, 0, 0.12);
        }}

        .founder-content {{
            flex: 1;
            min-width: 0;
        }}

        .founder-label {{
            font-size: 15px;
            font-weight: 700;
            letter-spacing: 1.5px;
            text-transform: uppercase;
            margin-bottom: 8px;
            opacity: 0.65;
        }}

        .founder-name {{
            font-size: 38px;
            font-weight: 700;
            line-height: 1.15;
            margin: 0;
            color: #123456;
        }}

        .founder-role {{
            font-size: 22px;
            font-weight: 500;
            margin-top: 7px;
            margin-bottom: 25px;
            color: #B96F7F;
        }}

        .founder-description {{
            font-size: 19px;
            line-height: 1.65;
            margin: 0 0 24px 0;
            color: inherit;
        }}

        .founder-links {{
            display: flex;
            gap: 20px;
            align-items: center;
        }}

        .founder-link {{
            text-decoration: none !important;
            font-size: 16px;
            font-weight: 600;
            transition: opacity 0.2s ease;
        }}

        .founder-link:hover {{
            opacity: 0.65;
        }}

        @media (max-width: 700px) {{
            .founder-container {{
                flex-direction: column;
                gap: 28px;
                text-align: center;
            }}

            .founder-image {{
                width: 230px;
                height: 230px;
                min-width: 230px;
            }}

            .founder-name {{
                font-size: 30px;
            }}

            .founder-role {{
                font-size: 19px;
            }}

            .founder-description {{
                font-size: 17px;
            }}

            .founder-links {{
                justify-content: center;
            }}
        }}
    </style>

    <div class="founder-container">

        <img
            class="founder-image"
            src="data:image/jpeg;base64,{image_base64}"
        >

        <div class="founder-content">

            <div class="founder-label">
                {built_by}
            </div>

            <h2 class="founder-name">
                {name}
            </h2>

            <div class="founder-role">
                {role}
            </div>

            <p class="founder-description">
                {description}
            </p>

            <div class="founder-links">
                <a
                    class="founder-link"
                    href="{linkedin_url}"
                    target="_blank"
                    style="color: #0A66C2;"
                >
                    ↗ LinkedIn
                </a>

                <a
                    class="founder-link"
                    href="{github_url}"
                    target="_blank"
                >
                    ↗ GitHub
                </a>
            </div>

        </div>

    </div>
    """,
)

"---"

# ---------------------------------------------------------
# VISION
# ---------------------------------------------------------

st.header(t("about.vision.title"), anchor=False)

st.markdown(t("about.vision.body"))

"---"

# ---------------------------------------------------------
# LINKS & RESOURCES
# ---------------------------------------------------------

st.header(t("about.links.title"), anchor=False)
" "

st.markdown(t("about.links.body"))

"---"

st.markdown(
    t("about.footer"),
    unsafe_allow_html=True,
)
