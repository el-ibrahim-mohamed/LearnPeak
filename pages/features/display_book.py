import streamlit as st
import json
from pathlib import Path
import re
from urllib.parse import unquote, urlencode, urlparse
import streamlit.components.v1 as components
from config import ALL_GRADES, ALL_PUBLISHERS, ALL_SUBJECTS, ALL_CATEGORIES
from services.i18n import t

DATA_FILE = Path("data/books_library.json")
BOOKS_LIBRARY_PAGE = "pages/features/books_library.py"
SHARE_BASE_URL = "https://learnpeak.streamlit.app/books_library"

st.set_page_config(
    page_title=t("display_book.page_title"),
    page_icon="📖",
    layout="wide",
)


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


def _translate_book_field(field_prefix: str, key: str, label_map: dict[str, str]) -> str:
    i18n_key = f"books_library.items.{field_prefix}.{key}"
    translated = t(i18n_key)
    if translated != i18n_key:
        return translated
    return label_map.get(key, key)


def _extract_archive_identifier(archive_url: str) -> str | None:
    raw = str(archive_url or "").strip()
    if not raw:
        return None

    if "/" not in raw and "." not in raw:
        return raw if re.fullmatch(r"[A-Za-z0-9._:-]+", raw) else None

    parsed = urlparse(raw)
    if "archive.org" not in parsed.netloc.lower():
        return None

    parts = [p for p in parsed.path.split("/") if p]
    if len(parts) >= 2 and parts[0].lower() in {"details", "embed", "download", "stream"}:
        identifier = unquote(parts[1]).strip()
        return identifier or None

    return None


def _resolve_book_slug() -> str:
    session_slug = st.session_state.get("selected_book_slug", None)
    if session_slug:
        return str(session_slug).strip()

    raw_param = st.query_params.get("book", "")
    if isinstance(raw_param, (list, tuple)):
        return str(raw_param[0]).strip() if raw_param else ""
    return str(raw_param or "").strip()


def find_book_by_slug(books: list[dict], slug: str) -> dict | None:
    target = unquote(slug).strip()
    if not target:
        return None

    for idx, book in enumerate(books):
        if get_book_slug(book, idx) == target:
            return book

    for book in books:
        if target in {
            str(book.get("drive_file_id") or "").strip(),
            str(book.get("pdf_url") or "").strip(),
            str(book.get("archive_url") or "").strip(),
            str(book.get("telegram_url") or "").strip(),
        }:
            return book

    return None


def _build_library_share_url(book: dict) -> str:
    params: dict[str, str] = {}

    for param_name, field_name, field_prefix, label_map in (
        ("grade", "grade", "grade", ALL_GRADES),
        ("subject", "subject", "subject", ALL_SUBJECTS),
        ("category", "category", "category", ALL_CATEGORIES),
        ("publisher", "publisher", "publisher", ALL_PUBLISHERS),
    ):
        raw_val = str(book.get(field_name) or "").strip()
        if raw_val:
            params[param_name] = _translate_book_field(field_prefix, raw_val, label_map)

    for k, v in st.query_params.items():
        if k == "book" or k in params:
            continue
        val = v[0] if isinstance(v, (list, tuple)) and v else v
        if val:
            params[k] = str(val)

    if not params:
        return SHARE_BASE_URL
    return f"{SHARE_BASE_URL}?{urlencode(params)}"


def main() -> None:
    top_left, top_right = st.columns([1, 5])
    with top_left:
        if st.button(t("display_book.back_to_library"), use_container_width=True):
            st.switch_page(BOOKS_LIBRARY_PAGE)

    book_slug = _resolve_book_slug()
    if not book_slug:
        st.warning(t("display_book.no_book_selected"))
        return

    books = load_books()
    book = find_book_by_slug(books, book_slug)
    if not book:
        st.error(t("display_book.book_not_found"))
        return

    grade_key = book.get("grade", "")
    subject_key = book.get("subject", "")
    publisher_key = book.get("publisher", "")
    category_key = book.get("category", "")

    grade_name = _translate_book_field("grade", grade_key, ALL_GRADES)
    subject_name = _translate_book_field("subject", subject_key, ALL_SUBJECTS)
    publisher_name = _translate_book_field("publisher", publisher_key, ALL_PUBLISHERS)

    singular_cat_key = f"books_library.category_singular.{category_key}"
    singular_cat_val = t(singular_cat_key)
    if singular_cat_val != singular_cat_key:
        category_name = singular_cat_val
    else:
        category_name = _translate_book_field(
            "category", category_key, ALL_CATEGORIES
        ).replace("Books", "Book")

    with top_right:
        st.subheader(f"{subject_name} — {grade_name}")
        st.caption(f"{publisher_name}  •  {category_name}")

    st.divider()

    drive_id = book.get("drive_file_id")
    pdf_url = book.get("pdf_url")
    archive_url = book.get("archive_url")
    telegram_url = book.get("telegram_url")

    if drive_id:
        st.subheader(t("display_book.sources.google_drive"))
        preview_url = f"https://drive.google.com/file/d/{drive_id}/preview"
        view_url = f"https://drive.google.com/file/d/{drive_id}/view"
        components.html(
            f"""
            <iframe
                src="{preview_url}"
                width="100%"
                height="720"
                style="border: 1px solid rgba(128, 128, 128, 0.25); border-radius: 12px;"
                allow="autoplay"
            ></iframe>
            """,
            height=740,
        )
        st.link_button(t("display_book.actions.open_drive"), view_url)
    elif pdf_url:
        st.info(t("display_book.sources.direct_pdf_info"))
        st.link_button(
            t("display_book.actions.open_pdf"), pdf_url, type="primary"
        )
    elif archive_url:
        st.subheader(t("display_book.sources.archive_org"))
        archive_id = _extract_archive_identifier(str(archive_url))
        if archive_id:
            embed_url = f"https://archive.org/embed/{archive_id}"
            components.html(
                f"""
                <iframe
                    src="{embed_url}"
                    width="100%"
                    height="720"
                    style="border: 1px solid rgba(128, 128, 128, 0.25); border-radius: 12px;"
                    allowfullscreen
                ></iframe>
                """,
                height=740,
            )
        else:
            st.info(t("display_book.sources.archive_no_embed"))
        st.link_button(
            t("display_book.actions.download_archive"),
            str(archive_url),
            type="primary",
        )
    elif telegram_url:
        st.info(t("display_book.sources.telegram_info"))
        st.link_button(
            t("display_book.actions.download_telegram"),
            str(telegram_url),
            type="primary",
        )
    else:
        st.warning(t("display_book.sources.no_link"))

    share_url = _build_library_share_url(book)
    st.divider()
    st.caption(t("display_book.share.caption"))
    st.code(share_url, language=None)
    st.link_button(t("display_book.share.open_filtered_link"), share_url)


if __name__ == "__main__":
    main()