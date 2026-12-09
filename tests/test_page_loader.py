from pathlib import Path
import pymupdf
import pytest

from exam_miner.adapters.extractors.page_loader import PageImageLoader

def test_load_pages(tmp_path: Path) -> None:
    doc = pymupdf.open()
    doc.new_page()
    doc.new_page()
    pdf_path = tmp_path / "sample.pdf"
    doc.save(pdf_path)
    doc.close()

    loader = PageImageLoader()
    pages = loader.load_pages(pdf_path)

    assert len(pages) == 2
    assert all(p.startswith(b"\x89PNG") for p in pages)

def test_load_image(tmp_path: Path) -> None:
    img_path = tmp_path / "exam.jpg"
    img_path.write_bytes(b"\xff\xd8\xff fake jpg")

    loader = PageImageLoader()
    pages = loader.load_pages(img_path)

    assert pages == [b"\xff\xd8\xff fake jpg"]

def test_unsupported_format(tmp_path: Path) -> None:
    txt_path = tmp_path / "notes.txt"
    txt_path.write_text("hello")

    loader = PageImageLoader()
    with pytest.raises(ValueError):
        loader.load_pages(txt_path)

def test_file_not_found(tmp_path: Path) -> None:
    path = tmp_path / "random.pdf"

    loader = PageImageLoader()
    with pytest.raises(FileNotFoundError):
        loader.load_pages(path)