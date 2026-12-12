from pathlib import Path
import typst

from exam_miner.core.config import SubjectConfig
from exam_miner.core.models import Classification, ExamFile, Problem

class TypstRenderer:
    def render_problems_pdf(self, subject: SubjectConfig, items: list[tuple[Problem, Classification, ExamFile]], output_path: Path) -> Path:
        source = self._build_typst_source(subject, items)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        typ_path = output_path.with_suffix(".typ")
        typ_path.write_text(source, encoding="utf-8")
        typst.compile(str(typ_path), output=str(output_path))
        return output_path

    @staticmethod
    def _escape_typst(text: str) -> str:
        for ch in ("\\", "#", "$", "*", "_", "<", ">", "@", "`", "[", "]"):
            text = text.replace(ch, f"\\{ch}")
        return text

    @classmethod
    def _format_body(cls, text: str) -> str:
        parts = text.split("```")
        out: list[str] = []
        for i, part in enumerate(parts):
            if i % 2 == 0:
                out.append(cls._escape_typst(part))
            else:
                out.append(f"```{part}```")
        return "".join(out)

    @classmethod
    def _build_typst_source(cls, subject: SubjectConfig, items: list[tuple[Problem, Classification, ExamFile]]) -> str:
        grouped: dict[tuple[str, str], list[tuple[Problem, Classification, ExamFile]]] = {}
        for prob, clf, exam in items:
            grouped.setdefault((clf.area_id, clf.subarea_id), []).append((prob, clf, exam))

        preamble = f"""
            #set page(paper: "a4", margin: 2cm, numbering: "1")
            #set text(font: "Segoe UI", size: 10.5pt)
            #show raw.where(block: true): set block(fill: luma(245), inset: 8pt, radius: 4pt, width: 100%)

            #align(center)[
                #text(size: 20pt, weight: "bold")[{cls._escape_typst(subject.name)}]
            ]
            #outline(title: "Sadržaj", indent: auto)
            #pagebreak()
        """.strip()

        lines: list[str] = [preamble]

        for area in subject.hierarchy:
            if not any(grouped.get((area.id, s.id)) for s in area.subareas):
                continue

            lines.append(f"= {cls._escape_typst(area.name)}")

            for sub in area.subareas:
                sub_items = grouped.get((area.id, sub.id), [])
                if not sub_items:
                    continue

                lines.append(f"== {cls._escape_typst(sub.name)}")

                for prob, clf, exam in sub_items:
                    header = f"{exam.year or ''} {exam.term or ''} - Zadatak {prob.number}".strip()

                    if prob.part:
                        header += f" ({prob.part})"
                    if prob.points:
                        header += f" [{prob.points:g}p]" 

                    body = cls._format_body(prob.text)
                    lines.append(f"#block(below: 14pt)[\n *{cls._escape_typst(header)}* \\\n {body}\n]")

        return "\n\n".join(lines)    
    