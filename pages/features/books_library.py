import json
import math
from pathlib import Path
from urllib.parse import quote_plus

import streamlit as st

from config import ALL_GRADES, ALL_PUBLISHERS, ALL_SUBJECTS, ALL_CATEGORIES
from services.i18n import t

DATA_FILE = Path("data/books_library.json")
DISPLAY_BOOK_PAGE = "pages/features/display_book.py"
BOOKS_PER_PAGE = 12
CARDS_PER_ROW = 3
FILTER_KEYS = ("grade", "subject", "category", "publisher")

st.set_page_config(
    page_title=t("books_library.page_title"),
    page_icon="📚",
    layout="wide",
)

CARD_STYLES = """
<style>
.lp-card-anchor {
    display: none;
}
div[data-testid="stVerticalBlockBorderWrapper"]:has(.lp-card-anchor) {
    background: linear-gradient(
        180deg,
        rgba(99, 102, 241, 0.06) 0%,
        rgba(128, 128, 128, 0.03) 100%
    );
    border: 1px solid rgba(128, 128, 128, 0.24) !important;
    border-radius: 16px !important;
    padding: 1.15rem 1.2rem 1.05rem 1.2rem !important;
    transition: transform 0.16s ease, border-color 0.16s ease, box-shadow 0.16s ease;
    height: 100%;
}
div[data-testid="stVerticalBlockBorderWrapper"]:has(.lp-card-anchor):hover {
    transform: translateY(-3px);
    border-color: rgba(99, 102, 241, 0.65) !important;
    box-shadow: 0 10px 24px -10px rgba(79, 70, 229, 0.28);
}
.lp-card-title {
    font-size: 1.12rem;
    font-weight: 700;
    line-height: 1.35;
    margin: 0.15rem 0 0.35rem 0;
}
.lp-card-meta {
    font-size: 0.86rem;
    opacity: 0.78;
    margin-bottom: 0.75rem;
}
.lp-badges {
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem;
    margin-bottom: 0.9rem;
}
.lp-badge-cat {
    display: inline-block;
    font-size: 0.74rem;
    font-weight: 600;
    padding: 0.2rem 0.6rem;
    border-radius: 999px;
    background: rgba(99, 102, 241, 0.14);
    color: #4f46e5;
    border: 1px solid rgba(99, 102, 241, 0.28);
}
.lp-badge-src {
    display: inline-block;
    font-size: 0.74rem;
    font-weight: 600;
    padding: 0.2rem 0.6rem;
    border-radius: 999px;
    background: rgba(16, 185, 129, 0.13);
    color: #059669;
    border: 1px solid rgba(16, 185, 129, 0.28);
}
@media (prefers-color-scheme: dark) {
    .lp-badge-cat {
        background: rgba(129, 140, 248, 0.16);
        color: #a5b4fc;
        border-color: rgba(129, 140, 248, 0.32);
    }
    .lp-badge-src {
        background: rgba(52, 211, 153, 0.14);
        color: #6ee7b7;
        border-color: rgba(52, 211, 153, 0.3);
    }
}
</style>
"""


@st.cache_data(show_spinner=False)
def load_books(path_str: str = str(DATA_FILE)) -> list[dict]:
    file_path = Path(path_str)
    if not file_path.exists():
        return []
    data = json.loads(file_path.read_text(encoding="utf-8"))
    return data if isinstance(data, list) else []


def get_book_slug(book: dict, index: int) -> str:
    return str(
        book.get("drive_file_id")
        or book.get("pdf_url")
        or book.get("archive_url")
        or book.get("telegram_url")
        or book.get("article_url")
        or f"book_{index}"
    )


def _translate_library_field(
    field_prefix: str, key: str, label_map: dict[str, str]
) -> str:
    i18n_key = f"books_library.items.{field_prefix}.{key}"
    translated = t(i18n_key)
    if translated != i18n_key:
        return translated
    return label_map.get(key, key)


def _get_label(field_prefix: str, key: str, label_map: dict[str, str]) -> str:
    if key == "all":
        return t("books_library.filters.all")
    return _translate_library_field(field_prefix, key, label_map)


def _format_category_pill(category_key: str) -> str:
    singular_key = f"books_library.category_singular.{category_key}"
    singular_val = t(singular_key)
    if singular_val != singular_key:
        return singular_val
    label = _get_label("category", category_key, ALL_CATEGORIES)
    cleaned = label.replace("Books", "Book")
    return cleaned or label


def _set_query_param_for_key(
    key: str, value_key: str, field_prefix: str, label_map: dict[str, str]
) -> None:
    if not value_key or value_key == "all":
        if key in st.query_params:
            del st.query_params[key]
    else:
        desired_label = _get_label(field_prefix, value_key, label_map)
        if st.query_params.get(key) != desired_label:
            st.query_params[key] = desired_label


def _reset_filters() -> None:
    for key in FILTER_KEYS:
        st.session_state[key] = "all"
        if key in st.query_params:
            del st.query_params[key]
    st.session_state.pop("saved_library_filters", None)
    st.session_state.pop("saved_library_page", None)
    st.session_state["library_page"] = 1


def _get_source_type(book: dict) -> str:
    if book.get("drive_file_id"):
        return t("books_library.sources.google_drive")
    if book.get("pdf_url"):
        return t("books_library.sources.direct_pdf")
    if book.get("archive_url"):
        return t("books_library.sources.archive_org")
    if book.get("telegram_url"):
        return t("books_library.sources.telegram")
    return t("books_library.sources.unavailable")


def _resolve_key_from_param(
    raw_param: object,
    options: list[str],
    field_prefix: str,
    label_map: dict[str, str],
) -> str | None:
    if isinstance(raw_param, (list, tuple)):
        raw_text = str(raw_param[0]) if raw_param else ""
    elif raw_param is not None:
        raw_text = str(raw_param)
    else:
        raw_text = ""

    cleaned = " ".join(raw_text.replace("+", " ").split()).strip()
    if not cleaned:
        return None
    if cleaned.casefold() in {"all", t("books_library.filters.all").casefold()}:
        return "all" if "all" in options else None
    if cleaned in options:
        return cleaned

    target = cleaned.casefold()
    for opt in options:
        if opt == "all":
            continue
        if (
            _get_label(field_prefix, opt, label_map).casefold() == target
            or label_map.get(opt, opt).casefold() == target
            or opt.casefold() == target
        ):
            return opt
    return None


def _on_filter_change(key: str, field_prefix: str, label_map: dict[str, str]) -> None:
    selected_key = st.session_state.get(key, "all")
    _set_query_param_for_key(key, selected_key, field_prefix, label_map)
    st.session_state["library_page"] = 1


def _sync_filters_and_query_params(
    filter_specs: list[tuple[str, str, list[str], dict[str, str]]],
) -> None:
    has_url_filter_params = any(
        key in st.query_params and str(st.query_params.get(key) or "").strip()
        for key, _, _, _ in filter_specs
    )
    saved_filters = st.session_state.get("saved_library_filters")

    if not has_url_filter_params and isinstance(saved_filters, dict):
        for key, field_prefix, options, label_map in filter_specs:
            saved_val = saved_filters.get(key, "all")
            valid_val = (
                saved_val
                if saved_val in options
                else (options[0] if options else "all")
            )
            st.session_state[key] = valid_val
            _set_query_param_for_key(key, valid_val, field_prefix, label_map)

        saved_page = st.session_state.get("saved_library_page")
        if isinstance(saved_page, int) and saved_page >= 1:
            st.session_state["library_page"] = saved_page

        st.session_state.pop("saved_library_filters", None)
        st.session_state.pop("saved_library_page", None)
        return

    for key, field_prefix, options, label_map in filter_specs:
        default_val = options[0] if options else "all"
        if key in st.query_params:
            resolved = _resolve_key_from_param(
                st.query_params.get(key), options, field_prefix, label_map
            )
            if resolved is not None:
                st.session_state[key] = resolved
            elif st.session_state.get(key) not in options:
                st.session_state[key] = default_val
                _set_query_param_for_key(key, default_val, field_prefix, label_map)
        else:
            current_val = st.session_state.get(key)
            if current_val not in options:
                st.session_state[key] = default_val
            else:
                _set_query_param_for_key(key, current_val, field_prefix, label_map)


def render_filters(books: list[dict]) -> dict[str, str]:
    grade_options = ["all"] + [
        k for k in ALL_GRADES if any(b.get("grade") == k for b in books)
    ]
    subject_options = ["all"] + [
        k for k in ALL_SUBJECTS if any(b.get("subject") == k for b in books)
    ]
    category_options = ["all"] + [
        k for k in ALL_CATEGORIES if any(b.get("category") == k for b in books)
    ]
    publisher_options = ["all"] + [
        k for k in ALL_PUBLISHERS if any(b.get("publisher") == k for b in books)
    ]

    filter_specs = [
        ("grade", "grade", grade_options, ALL_GRADES),
        ("subject", "subject", subject_options, ALL_SUBJECTS),
        ("category", "category", category_options, ALL_CATEGORIES),
        ("publisher", "publisher", publisher_options, ALL_PUBLISHERS),
    ]
    _sync_filters_and_query_params(filter_specs)

    col_grade, col_subject, col_category, col_publisher = st.columns(4)

    with col_grade:
        selected_grade = st.selectbox(
            t("books_library.filters.grade"),
            options=grade_options,
            format_func=lambda k: _get_label("grade", k, ALL_GRADES),
            key="grade",
            on_change=_on_filter_change,
            args=("grade", "grade", ALL_GRADES),
        )

    with col_subject:
        selected_subject = st.selectbox(
            t("books_library.filters.subject"),
            options=subject_options,
            format_func=lambda k: _get_label("subject", k, ALL_SUBJECTS),
            key="subject",
            on_change=_on_filter_change,
            args=("subject", "subject", ALL_SUBJECTS),
        )

    with col_category:
        selected_category = st.selectbox(
            t("books_library.filters.category"),
            options=category_options,
            format_func=lambda k: _get_label("category", k, ALL_CATEGORIES),
            key="category",
            on_change=_on_filter_change,
            args=("category", "category", ALL_CATEGORIES),
        )

    with col_publisher:
        selected_publisher = st.selectbox(
            t("books_library.filters.publisher"),
            options=publisher_options,
            format_func=lambda k: _get_label("publisher", k, ALL_PUBLISHERS),
            key="publisher",
            on_change=_on_filter_change,
            args=("publisher", "publisher", ALL_PUBLISHERS),
        )

    return {
        "grade": selected_grade,
        "subject": selected_subject,
        "category": selected_category,
        "publisher": selected_publisher,
    }


def open_book_page(
    book_slug: str,
    active_filters: dict[str, str],
    current_page: int,
) -> None:
    st.session_state["selected_book_slug"] = book_slug
    st.session_state["saved_library_filters"] = dict(active_filters)
    st.session_state["saved_library_page"] = int(current_page)
    st.switch_page(DISPLAY_BOOK_PAGE)


def render_book_cards(
    books: list[dict],
    page: int,
    active_filters: dict[str, str],
) -> None:
    st.markdown(CARD_STYLES, unsafe_allow_html=True)

    start = (page - 1) * BOOKS_PER_PAGE
    page_books = books[start : start + BOOKS_PER_PAGE]

    for row_start in range(0, len(page_books), CARDS_PER_ROW):
        cols = st.columns(CARDS_PER_ROW)
        for col, book in zip(cols, page_books[row_start : row_start + CARDS_PER_ROW]):
            subject_name = _get_label("subject", book.get("subject", ""), ALL_SUBJECTS)
            grade_name = _get_label("grade", book.get("grade", ""), ALL_GRADES)
            publisher_name = _get_label(
                "publisher", book.get("publisher", ""), ALL_PUBLISHERS
            )
            category_pill = _format_category_pill(book.get("category", ""))
            source_name = _get_source_type(book)

            with col:
                with st.container(border=True):
                    st.markdown(
                        f"""
                        <span class="lp-card-anchor"></span>
                        <div class="lp-card-title">{subject_name}</div>
                        <div class="lp-card-meta">{grade_name} • {publisher_name}</div>
                        <div class="lp-badges">
                            <span class="lp-badge-cat">{category_pill}</span>
                            <span class="lp-badge-src">{source_name}</span>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    if st.button(
                        t("books_library.card.open_book_btn"),
                        key=f"open_{quote_plus(book['_slug'])}_{start}",
                        use_container_width=True,
                        type="primary",
                    ):
                        open_book_page(book["_slug"], active_filters, page)


def render_pagination(total_items: int) -> int:
    total_pages = max(1, math.ceil(total_items / BOOKS_PER_PAGE))
    current_page = max(
        1, min(int(st.session_state.get("library_page", 1)), total_pages)
    )
    st.session_state["library_page"] = current_page

    prev_col, info_col, next_col = st.columns([1, 2, 1])

    with prev_col:
        if st.button(
            t("books_library.pagination.previous"),
            disabled=(current_page <= 1),
            use_container_width=True,
        ):
            st.session_state["library_page"] = current_page - 1
            st.rerun()

    with info_col:
        st.markdown(
            f"<div style='text-align: center; padding-top: 6px;'>"
            f"{t('books_library.pagination.page_of', current=current_page, total=total_pages)}"
            f"</div>",
            unsafe_allow_html=True,
        )

    with next_col:
        if st.button(
            t("books_library.pagination.next"),
            disabled=(current_page >= total_pages),
            use_container_width=True,
        ):
            st.session_state["library_page"] = current_page + 1
            st.rerun()

    return current_page


def main() -> None:
    st.title(t("books_library.title"))
    st.caption(t("books_library.caption"))

    raw_books = load_books()
    if not raw_books:
        st.warning(t("books_library.no_data_file"))
        return

    books = [{"_slug": get_book_slug(b, i), **b} for i, b in enumerate(raw_books)]
    filters = render_filters(books)
    st.button(
        t("books_library.filters.reset_btn"),
        key="reset_filters_btn",
        on_click=_reset_filters,
    )

    if st.session_state.get("last_library_filters") != filters:
        st.session_state["last_library_filters"] = filters
        st.session_state["library_page"] = 1

    filtered_books = [
        b
        for b in books
        if (filters["grade"] == "all" or b.get("grade") == filters["grade"])
        and (filters["subject"] == "all" or b.get("subject") == filters["subject"])
        and (filters["category"] == "all" or b.get("category") == filters["category"])
        and (
            filters["publisher"] == "all" or b.get("publisher") == filters["publisher"]
        )
    ]

    st.divider()
    count_key = (
        "books_library.count_singular"
        if len(filtered_books) == 1
        else "books_library.count_plural"
    )
    st.caption(t(count_key, count=len(filtered_books)))

    if not filtered_books:
        st.info(t("books_library.no_matches"))
        return

    total_pages = max(1, math.ceil(len(filtered_books) / BOOKS_PER_PAGE))
    current_page = max(
        1,
        min(int(st.session_state.get("library_page", 1)), total_pages),
    )
    render_book_cards(filtered_books, current_page, filters)

    st.divider()
    render_pagination(len(filtered_books))


if __name__ == "__main__":
    main()
