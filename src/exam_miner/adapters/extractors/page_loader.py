from pathlib import Path
import pymupdf

class PageImageLoader:
    def load_pages(self, path: Path, dpi: int = 150) -> list[bytes]:
        if not path.exists():
            raise FileNotFoundError(path)
        suffix = path.suffix.lower()
        if suffix in {".jpg", ".jpeg", ".png"}:
            return [path.read_bytes()]
        elif suffix == ".pdf":
            with pymupdf.open(path) as doc:
                pdf = []
                for page in doc:
                    pngbytes = page.get_pixmap(dpi=dpi).tobytes("png")
                    pdf.append(pngbytes)
            return pdf
        raise ValueError(f"Unsupported file format: {suffix}")