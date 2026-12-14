# ==========================================
# APP CONFIG
# ==========================================

PAGES_MAPPING = {
    "settings": "pages/account/settings.py",
    "signout": "pages/account/signout.py",
    "signin": "pages/auth/signin.py",
    "signup": "pages/auth/signup.py",
    "ar": "pages/features/ar.py",
    "books_library": "pages/features/books_library.py",
    "display_book": "pages/features/display_book.py",
    "chat": "pages/features/chat.py",
    "chat_menu": "pages/features/chat_menu.py",
    "quizzes": "pages/features/quizzes.py",
    "study_strategies": "pages/features/study_strategies.py",
    "about": "pages/more/about.py",
    "added_books": "pages/more/added_books.py",
    "home": "pages/root/home.py",
    "welcome": "pages/root/welcome.py",
}

# ==========================================
# BOOKS METADATA
# ==========================================

COUNTRIES = {"Egypt": "egypt"}
COUNTRY_CODES = list(COUNTRIES.values())

EDUCATION = {"🏫 National": "national"}
EDUCATION_CODES = list(EDUCATION.values())

GRADES = {
    "🎨 Primary 1": "prim1",
    "🎨 Primary 2": "prim2",
    "🎨 Primary 3": "prim3",
    "🎒 Primary 4": "prim4",
    "🎒 Primary 5": "prim5",
    "🎒 Primary 6": "prim6",
    "📓 Preparatory 1": "prep1",
    "📓 Preparatory 2": "prep2",
    "📓 Preparatory 3": "prep3",
}
GRADE_CODES = list(GRADES.values())

SUBJECTS = {
    "📚 Arabic": "arabic",
    "📖 English": "english",
    "🔢 Math": "math",
    "🔬 Science": "science",
    "🌍 Social Studies": "social_studies",
}
SUBJECT_CODES = list(SUBJECTS.values())

GRADE_SUBJECTS = {
    "prim1": ["arabic", "english", "math"],
    "prim2": ["arabic", "english", "math"],
    "prim3": ["arabic", "english", "math"],
    "prim4": ["arabic", "english", "math", "science", "social_studies"],
    "prim5": ["arabic", "english", "math", "science", "social_studies"],
    "prim6": ["arabic", "english", "math", "science", "social_studies"],
    "prep1": ["arabic", "english", "math", "science", "social_studies"],
    "prep2": ["arabic", "english", "math", "science", "social_studies"],
    "prep3": ["arabic", "english", "math", "science", "social_studies"],
}

BOOK_PUBLISHERS = {
    "🏫 Ministry of Education": "moe",
    "📙 El-Moasser": "el-moasser",
    "📗 El-Emtihan": "el-emtihan",
    "📘 Al-Adwaa": "al-adwaa",
    "📕 Selah El-Telmeez": "selah-el-telmeez",
}
BOOK_PUBLISHER_CODES = list(BOOK_PUBLISHERS.values())

UNIT_OPTIONS = [1, 2, 3, 4]

LESSON_OPTIONS = [1, 2, 3, 4]

CATEGORIES = {
    "📙 External Book": "external_book",
    "📝 Assessment Book": "assessments_book",
}

ENGLISH_CATEGORIES = {
    "📙 External Book": "external_book",
    "📝 Assessment Book": "assessments_book",
    # "📚 AL": "al",
    # "📖 AL Story": "al_story",
}

DEFAULT_PUBLISHERS = {
    "prim1": {
        "arabic": "selah-el-telmeez",
        "english": "el-moasser",
        "math": "el-moasser",
    },
    "prim2": {
        "arabic": "al-adwaa",
        "english": "el-moasser",
        "math": "el-moasser",
    },
    "prim3": {
        "arabic": "al-adwaa",
        "english": "el-moasser",
        "math": "el-moasser",
    },
    "prim4": {
        "arabic": "el-emtihan",
        "english": "el-moasser",
        "math": "el-moasser",
        "science": "el-moasser",
        "social_studies": "selah-el-telmeez",
    },
    "prim5": {
        "arabic": "al-adwaa",
        "english": "el-moasser",
        "math": "el-moasser",
        "science": "el-moasser",
        "social_studies": "selah-el-telmeez",
    },
    "prim6": {
        "arabic": "al-adwaa",
        "english": "el-moasser",
        "math": "el-moasser",
        "science": "el-moasser",
        "social_studies": "selah-el-telmeez",
    },
    "prep1": {
        "arabic": "el-emtihan",
        "english": "el-moasser",
        "math": "el-moasser",
        "science": "el-moasser",
        "social_studies": "el-emtihan",
    },
    "prep2": {
        "arabic": "el-emtihan",
        "english": "el-moasser",
        "math": "el-moasser",
        "science": "el-moasser",
        "social_studies": "el-emtihan",
    },
    "prep3": {
        "arabic": "el-emtihan",
        "english": "el-moasser",
        "math": "el-moasser",
        "science": "el-moasser",
        "social_studies": "el-emtihan",
    },
}

# ==========================================
# RAG
# ==========================================

GEMINI_MODELS_CODES = {
    "flash-latest": "gemini-3.8-flash",
    "flash-lite-latest": "gemini-3.5-flash-lite",
    "3.8-flash": "gemini-3.8-flash",
    "3.6-flash": "gemini-3.6-flash",
    "3.5-flash-lite": "gemini-3.5-flash-lite",
    "3.1-flash-lite": "gemini-3.1-flash-lite",
    "2.5-flash": "gemini-2.5-flash",
    "2.5-flash-lite": "gemini-2.5-flash-lite",
}

GEMINI_FLASH_FIRST = [
    GEMINI_MODELS_CODES["3.8-flash"],
    GEMINI_MODELS_CODES["3.6-flash"],
    GEMINI_MODELS_CODES["3.5-flash-lite"],
    GEMINI_MODELS_CODES["3.1-flash-lite"],
]

GEMINI_LITE_FIRST = [
    GEMINI_MODELS_CODES["3.5-flash-lite"],
    GEMINI_MODELS_CODES["3.1-flash-lite"],
    GEMINI_MODELS_CODES["3.8-flash"],
    GEMINI_MODELS_CODES["3.6-flash"],
]

EMBEDDING_VECTOR_SIZE = 384

RAG_SCORE_THRESHOLD = 0.75

# ==========================================
# BOOKS LIBRARY CONFIG
# ==========================================

ALL_GRADES = {
    "prim1": "Primary 1",
    "prim2": "Primary 2",
    "prim3": "Primary 3",
    "prim4": "Primary 4",
    "prim5": "Primary 5",
    "prim6": "Primary 6",
    "prep1": "Preparatory 1",
    "prep2": "Preparatory 2",
    "prep3": "Preparatory 3",
}

ALL_SUBJECTS = {
    "arabic": "Arabic",
    "english": "English",
    "math_ar": "Maths (Arabic)",
    "math_en": "Math (English)",
    "olom": "Science (Arabic)",
    "science": "Science (English)",
    "social_studies": "Social Studies",
    "connect_plus": "Connect Plus",
    "hello_plus": "Hello Plus",
    "french": "French",
    "german": "German",
    "ict": "ICT",
    "religion": "Islamic Education",
}

ALL_PUBLISHERS = {
    "al_adwaa": "Al-Adwaa",
    "el_emtehan": "El-Emtehan",
    "el_moasser": "El-Moasser",
    "selah_el_telmeez": "Selah El-Telmeez",
    "gem": "Gem",
    "moe": "Ministry of Education (MOE)",
    "bit_by_bit": "Bit by Bit",
    "bravo": "Bravo",
    "el_abrar": "El-Abrar",
    "el_baher": "El-Baher",
    "el_faez": "El-Faez",
    "el_ostaz": "El-Ostaz",
    "el_shater": "El-Shater",
    "el_tasis_el_salim": "El-Tasis El-Salim",
    "global": "Global",
    "pony": "Pony",
    "qatr_elnada": "Qatr El-Nada",
    "sinbad": "Sinbad",
    "step_ahead": "Step Ahead",
}

ALL_CATEGORIES = {
    "assessments_book": "Assessment Books",
    "external_book": "External Books",
    "school_book": "School Books",
}

# ==========================================
# UTILITY FUNCTIONS
# ==========================================


def get_subject_codes_for_grade(grade_code: str) -> list[str]:
    """Returns subject codes allowed for a specific grade code."""
    return GRADE_SUBJECTS.get(grade_code, [])


def get_subjects_for_grade(grade_key: str) -> dict:
    """Returns a filtered dict of {display_name: subject_code} for a specific grade."""
    allowed_keys = GRADE_SUBJECTS.get(grade_key, [])
    return {display: code for display, code in SUBJECTS.items() if code in allowed_keys}


def get_key_by_value(d: dict, value):
    """Reverse lookup: returns the key corresponding to a given value in a dictionary."""
    return next((k for k, v in d.items() if v == value), None)
