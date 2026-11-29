import json
from pathlib import Path
import re
from urllib.parse import unquote, urlencode, urlparse

import streamlit as st
import streamlit.components.v1 as components

from config import ALL_GRADES, ALL_PUBLISHERS, ALL_SUBJECTS, ALL_CATEGORIES

DATA_FILE = Path("data/books_library.json")
BOOKS_LIBRARY_PAGE = "pages/features/books_library.py"
SHARE_BASE_URL = "https://learnpeak.streamlit.app/books_library"

st.set_page_config(
    page_title="Book Viewer — LearnPeak",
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


def _extract_archive_identifier(archive_url: str) -> str | None:
    raw = str(archive_url or "").strip()
    if not raw:
        return None

    # Allow passing a bare identifier directly if no scheme/slash is present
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

    for param_name, field_name, label_map in (
        ("grade", "grade", ALL_GRADES),
        ("subject", "subject", ALL_SUBJECTS),
        ("category", "category", ALL_CATEGORIES),
        ("publisher", "publisher", ALL_PUBLISHERS),
    ):
        raw_val = str(book.get(field_name) or "").strip()
        if raw_val:
            params[param_name] = label_map.get(raw_val, raw_val)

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
        if st.button("← Back to Library", use_container_width=True):
            st.switch_page(BOOKS_LIBRARY_PAGE)

    book_slug = _resolve_book_slug()
    if not book_slug:
        st.warning("No book was selected. Please pick a book from the library.")
        return

    books = load_books()
    book = find_book_by_slug(books, book_slug)
    if not book:
        st.error("Book not found. It may have been moved or removed.")
        return

    grade_name = ALL_GRADES.get(book.get("grade", ""), book.get("grade", ""))
    subject_name = ALL_SUBJECTS.get(book.get("subject", ""), book.get("subject", ""))
    publisher_name = ALL_PUBLISHERS.get(
        book.get("publisher", ""), book.get("publisher", "")
    )
    category_name = ALL_CATEGORIES.get(
        book.get("category", ""), book.get("category", "")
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
        st.subheader("Google Drive")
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
        st.link_button("Open in Google Drive", view_url)
    elif pdf_url:
        st.info("Direct PDF file available below.")
        st.link_button("Open / Download PDF", pdf_url, type="primary")
    elif archive_url:
        st.subheader("Archive.org")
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
            st.info("Embed preview unavailable for this Archive link — use the button below.")
        st.link_button("Download from Archive.org", str(archive_url), type="primary")
    elif telegram_url:
        st.info("Google Drive and Archive unavailable — Telegram fallback link.")
        st.link_button("Download from Telegram", str(telegram_url), type="primary")
    else:
        st.warning("No preview or download link is available for this book.")

    share_url = _build_library_share_url(book)
    st.divider()
    st.caption("Share filtered Books Library link for this book:")
    st.code(share_url, language=None)
    st.link_button("Open Filtered Library Link", share_url)


if __name__ == "__main__":
    main()