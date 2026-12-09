from pathlib import Path
from typing import Protocol

class DocumentExtractor(Protocol):
    def load_pages(self, path: Path) -> list[bytes]: ...