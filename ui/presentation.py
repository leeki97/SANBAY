# -*- coding: utf-8 -*-
"""Nạp tài liệu thuyết trình khí tượng không quân và hiển thị modal."""

from __future__ import annotations

import re
from pathlib import Path
from typing import List

import streamlit as st

from airports import PRESENTATION_DIR


def _clean_tab_title_from_filename(filename: str) -> str:
    stem = Path(filename).stem
    stem = re.sub(r"^\d+[\s._-]+", "", stem)
    return stem.replace("_", " ").strip() or Path(filename).stem


def _read_presentation_file(file_path: Path) -> str:
    suffix = file_path.suffix.lower()
    if suffix in (".md", ".txt"):
        return file_path.read_text(encoding="utf-8").strip()
    if suffix == ".docx":
        try:
            import docx  # type: ignore

            doc = docx.Document(str(file_path))
            parts: List[str] = []
            for p in doc.paragraphs:
                if p.text and p.text.strip():
                    parts.append(p.text.strip())
            for tbl in doc.tables:
                for row in tbl.rows:
                    cells = [c.text.strip().replace("\n", " ") for c in row.cells]
                    if any(cells):
                        parts.append(" | ".join(cells))
            return "\n\n".join(parts).strip()
        except ImportError:
            return (
                f"File `{file_path.name}` là định dạng `.docx`. "
                "Hãy thêm `python-docx` vào `requirements.txt` hoặc lưu file dưới dạng `.md` / `.txt`."
            )
    return f"Chưa hỗ trợ đọc định dạng `{suffix}`."


def load_presentation_tabs(folder: Path = PRESENTATION_DIR) -> List[tuple[str, str]]:
    if not folder.exists() or not folder.is_dir():
        return []

    supported_exts = {".md", ".txt", ".docx"}
    files = sorted(
        [
            p
            for p in folder.iterdir()
            if p.is_file()
            and p.suffix.lower() in supported_exts
            and p.name.lower() != "readme.md"
        ],
        key=lambda p: p.name.lower(),
    )

    tabs_data: List[tuple[str, str]] = []
    for f in files:
        title = _clean_tab_title_from_filename(f.name)
        content = _read_presentation_file(f)
        if content:
            tabs_data.append((title, content))
    return tabs_data



_COMPACT_IMAGE_WIDTH = 360


def _document_image_styles(compact: bool) -> str:
    # Only resize images inside the document dialog, not forecast charts.
    limits = (
        f"max-width: min(100%, {_COMPACT_IMAGE_WIDTH}px) !important; "
        "max-height: min(33vh, 280px) !important;"
        if compact else
        "max-width: 100% !important; max-height: none !important;"
    )
    return f"""
<style>
[role="dialog"] [data-testid="stImage"] img,
[role="dialog"] [data-testid="stMarkdownContainer"] img {{
    {limits}
    width: auto !important;
    height: auto !important;
    object-fit: contain;
    display: block;
    margin: 0.35rem auto;
}}
</style>
"""


def _render_word(content: bytes, compact: bool = True) -> None:
    from io import BytesIO
    from docx import Document
    from docx.oxml.ns import qn
    from docx.table import Table

    document = Document(BytesIO(content))
    rendered = False
    for block in document.iter_inner_content():
        if isinstance(block, Table):
            st.table([[c.text for c in row.cells] for row in block.rows])
            rendered = True
        elif block.text.strip():
            st.text(block.text)
            rendered = True
        for element in block._element.xpath(""".//a:blip | .//*[local-name()='imagedata']"""):
            rid = element.get(qn("r:embed")) or element.get(qn("r:id"))
            part = document.part.related_parts.get(rid)
            if part and part.content_type.startswith("image/"):
                try:
                    st.image(part.blob, width=_COMPACT_IMAGE_WIDTH if compact else "stretch")
                    rendered = True
                except Exception:
                    st.caption("Ảnh này chỉ xem được trong bản gốc.")
    if not rendered:
        st.info("Chưa đọc được nội dung.")


def _catalog(folder: Path) -> dict[str, Path]:
    """Đọc lại danh sách khi mở hộp thoại, bỏ qua tệp tạm và tệp trống."""
    root = folder.resolve()
    files = {}
    for p in sorted(folder.rglob("*"), key=lambda path: str(path).casefold()):
        rel = p.relative_to(folder)
        ext = p.suffix.lower()
        if ext not in {".md", ".txt", ".docx", ".pdf"} or p.name.lower() == "readme.md":
            continue
        if any(part.startswith((".", "~")) for part in rel.parts):
            continue
        try:
            if not p.resolve().is_relative_to(root) or not p.is_file():
                continue
            if p.stat().st_size < {".docx": 22, ".pdf": 5}.get(ext, 1):
                continue
        except (OSError, RuntimeError):
            continue
        files[str(rel)] = p
    return files


@st.dialog("Tài liệu khí tượng hàng không", width="large")
def show_model_presentation_modal() -> None:
    files = _catalog(PRESENTATION_DIR)
    if not files:
        st.info("Máy chủ chưa có tài liệu đọc được.")
        return
    selected = st.selectbox(f"Chọn tài liệu ({len(files)})", list(files))
    file = files[selected]
    try:
        content = file.read_bytes()
    except OSError:
        st.error("Không đọc được tệp này. Vui lòng chọn tài liệu khác.")
        return
    try:
        compact = True
        if file.suffix.lower() in {".docx", ".md"}:
            image_mode = st.radio(
                "Kích thước ảnh",
                ["Ảnh gọn", "Ảnh lớn"],
                horizontal=True,
                key="sanbay_doc_image_size",
            )
            compact = image_mode == "Ảnh gọn"
            st.markdown(_document_image_styles(compact), unsafe_allow_html=True)
        if file.suffix.lower() == ".pdf":
            st.pdf(content, height=540)
        elif file.suffix.lower() == ".docx":
            _render_word(content, compact)
        else:
            body = _read_presentation_file(file)
            if not body:
                st.info("Không có văn bản để hiển thị.")
            elif file.suffix.lower() == ".md":
                st.markdown(body)
            else:
                st.text(body)
    except Exception:
        st.warning("Không thể xem trước tệp này.")
