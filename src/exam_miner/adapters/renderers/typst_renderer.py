import datetime
from pathlib import Path
import re
import typst

from exam_miner.core.config import SubjectConfig
from exam_miner.core.models import Classification, ExamFile, Problem

_TERM_RANK = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "maj": 5, "jun": 6,
    "jul": 7, "avg": 8, "sep": 9, "okt": 10, "nov": 11, "dec": 12,
    "k1": 13, "k2": 14, "k": 15,
}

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

    @staticmethod
    def _sort_key(item: tuple[Problem, Classification, ExamFile]) -> tuple[int, int, int, int]:
        prob, _, exam = item
        term = (exam.term or "").strip().lower()

        if term in ("k", "k1", "k2"):
            rank, sub_num = _TERM_RANK[term], 0
        else:
            match = re.match(r"([a-z]+?)(\d+)?$", term)
            base = match.group(1)[:3] if match else ""
            rank = _TERM_RANK.get(base, 0)
            sub_num = int(match.group(2)) if match and match.group(2) else 0
        return (-(exam.year or 0), -rank, -sub_num, -prob.number)

    @classmethod
    def _format_body(cls, text: str) -> str:
        parts = text.split("```")
        out: list[str] = []
        for i, part in enumerate(parts):
            if i % 2 == 0:
                out.append(cls._format_prose_with_tables(part))
            else:
                out.append(f"\n```{part}```\n")
        return "".join(out)

    @classmethod
    def _format_inline(cls, text: str) -> str:
        pattern = re.compile(r"`([^`]+)`(?:\{([a-zA-Z0-9_+-]+)\})?")
        out: list[str] = []
        last_end = 0

        for match in pattern.finditer(text):
            out.append(cls._escape_typst(text[last_end : match.start()]))

            code = match.group(1).replace("\\", "\\\\").replace('"', '\"')
            lang = match.group(2)
            if lang:
                out.append(f'#raw(lang: "{lang}", "{code}")')
            else:
                out.append(f'#raw("{code}")')

            last_end = match.end()

        out.append(cls._escape_typst(text[last_end:]))
        return "".join(out)

    @classmethod
    def _format_prose_with_tables(cls, text: str) -> str:
        table_lines: list[str] = []
        out: list[str] = []

        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("|") and stripped.endswith("|") and len(stripped) > 2:
                table_lines.append(stripped)
            else:
                if table_lines:
                    out.append(cls._render_markdown_table(table_lines))
                    table_lines.clear()
                if stripped:
                    out.append(f"{cls._format_inline(line)} \\")
                else:
                    out.append("")

        if table_lines:
            out.append(cls._render_markdown_table(table_lines))

        return "\n".join(out)

    @classmethod
    def _render_markdown_table(cls, lines: list[str]) -> str:
        rows: list[list[str]] = []
        for line in lines:
            cells = [c.strip() for c in line.strip("|").split("|")]
            if all(set(c) <= {"-", ":", " "} for c in cells):
                continue
            rows.append(cells)

        if not rows:
            return ""

        num_cols = max(len(r) for r in rows)
        formatted_cells: list[str] = []
        for row in rows:
            padded = row + [""] * (num_cols - len(row))
            for cell in padded:
                formatted_cells.append(f"[{cls._format_inline(cell)}]")

        cells_str = ", ".join(formatted_cells)
        return f"\n#table(\n columns: {num_cols}, \n {cells_str},\n)\n"

    @classmethod
    def _build_typst_source(cls, subject: SubjectConfig, items: list[tuple[Problem, Classification, ExamFile]]) -> str:
        grouped: dict[tuple[str, str], list[tuple[Problem, Classification, ExamFile]]] = {}
        for prob, clf, exam in items:
            grouped.setdefault((clf.area_id, clf.subarea_id), []).append((prob, clf, exam))

        preamble = f"""
            #set page(
                paper: "a4",
                margin: (top: 2.5cm, bottom: 2cm, x: 2cm),
                numbering: "1",
                header: context {{
                    let page_num = here().page()
                    let on_page = query(heading.where(level: 2)).filter(h => h.location().page() == page_num)
                    let before = query(selector(heading.where(level: 2)).before(here()))

                    let current_sub = if on_page.len() > 0 {{
                        on_page.first()
                    }} else if before.len() > 0 {{
                        before.last()
                    }} else {{
                        return
                    }}

                    set text(size: 8.5pt, fill: luma(50))
                    upper(current_sub.body)
                    v(-6pt)
                    line(length: 100%, stroke: 0.4pt + luma(100))
                }},
            )
            #set text(font: "New Computer Modern", size: 10.5pt)
            #set par(justify: true)
            #show raw: set text(font: "New Computer Modern Mono", size: 9pt)
            #show raw.where(block: true): set block(fill: luma(245), inset: 8pt, radius: 4pt, width: 100%)
            #show raw.where(block: false): box.with(fill: luma(240), inset: (x: 3pt, y: 0pt), outset: (y: 3pt), radius: 2pt,)

            #align(center)[
                #text(size: 20pt, weight: "bold")[{cls._escape_typst(subject.name)}] \
                #v(6pt)
                #text(size: 11pt)[{cls._escape_typst(subject.subtitle)}] \
                #v(10pt)
                #text(size: 11pt)[{cls._escape_typst(subject.authors)}] \
                #v(6pt)
                #text(size: 11pt)[{cls._escape_typst(subject.date)}]
            ]
            #v(16pt)

            #show heading.where(level: 3): set text(size: 11pt, weight: "bold")
            #show outline.entry.where(level: 1): strong
            #show outline.entry.where(level: 2): strong

            #outline(title: "Sadržaj", depth: 3, indent: 1.2em)
            #pagebreak()

            #show heading.where(level: 1): it => {{
                pagebreak(weak: true)
                it
            }}
            #show heading.where(level: 3): it => box(text(size: 11pt, weight: "bold", it.body))
        """.strip()

        lines: list[str] = [preamble]

        for area in subject.hierarchy:
            if not any(grouped.get((area.id, s.id)) for s in area.subareas):
                continue

            lines.append(f"= {cls._escape_typst(area.name)}")

            first_subarea = True
            for sub in area.subareas:
                sub_items = grouped.get((area.id, sub.id), [])
                if not sub_items:
                    continue
                sub_items.sort(key=cls._sort_key)

                if not first_subarea:
                    lines.append("#pagebreak(weak: true)")
                first_subarea = False
            
                lines.append(f"== {cls._escape_typst(sub.name)}")

                for prob, clf, exam in sub_items:
                    toc_title = f"{exam.year or ''} {exam.term or ''} - Zadatak {prob.number}".strip()

                    meta_parts: list[str] = []
                    if prob.part:
                        meta_parts.append(f"({prob.part})")
                    if prob.points:
                        meta_parts.append(f"[{prob.points:g}p]")
                    meta = " ".join(meta_parts)

                    heading_part = f"#heading(level: 3)[{cls._escape_typst(toc_title)}]"
                    if meta:
                        title_line = f'#block(above: 14pt, below: 6pt, sticky: true)[{heading_part} #text(size: 11pt, weight: "bold")[{cls._escape_typst(meta)}]]'
                    else:
                        title_line = f"#block(above: 14pt, below: 6pt, sticky: true)[{heading_part}]"

                    body = cls._format_body(prob.text)
                    lines.append(f"{title_line}\n\n{body}\n#v(10pt)")

        return "\n\n".join(lines)    
    