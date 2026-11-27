"""REPORTER: turns report markdown into a professional multi-page PDF.

Cover page, contents page, real tables (not courier dumps), section pages,
running header/footer with page numbers. Returns (pdf_bytes, page_count).
fpdf2 core fonts are latin-1, so unicode is mapped to safe equivalents.
"""
import re
import tempfile
import os
from fpdf import FPDF
from fpdf.enums import XPos, YPos

from charts import parse_chart_block, render_chart

NAVY = (27, 42, 74)
GOLD = (176, 141, 60)
GREY = (90, 96, 108)
LIGHT = (238, 240, 243)
DARK = (30, 32, 38)


def _safe(text: str) -> str:
    repl = {
        "\u2014": "-", "\u2013": "-", "\u2018": "'", "\u2019": "'",
        "\u201c": '"', "\u201d": '"', "\u2022": "-", "\u2026": "...",
        "\u00a0": " ", "\u20ac": "EUR ", "\u2713": "v", "\u00d7": "x",
        "\u2192": "->", "\u2265": ">=", "\u2264": "<=", "\u2248": "~",
    }
    for k, v in repl.items():
        text = text.replace(k, v)
    return text.encode("latin-1", errors="replace").decode("latin-1")


def _segments(line: str):
    """Split a line into (text, bold) segments on **bold** markers."""
    parts = re.split(r"(\*\*.*?\*\*)", line)
    out = []
    for p in parts:
        if not p:
            continue
        if p.startswith("**") and p.endswith("**") and len(p) > 4:
            out.append((p[2:-2], True))
        else:
            out.append((re.sub(r"\*(.+?)\*", r"\1", p), False))
    return out or [("", False)]


class ReportPDF(FPDF):
    def __init__(self, short_title: str):
        super().__init__(format="A4")
        self.short_title = _safe(short_title)[:70]
        self.set_auto_page_break(auto=True, margin=18)
        self.section_pages = {}  # heading -> first page number
        self._seen_sections = set()

    def header(self):
        if self.page_no() <= 1:
            return
        self.set_font("Helvetica", "", 8)
        self.set_text_color(*GREY)
        self.cell(0, 6, self.short_title, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_draw_color(*GOLD)
        self.set_line_width(0.6)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(4)

    def footer(self):
        if self.page_no() <= 1:
            return
        self.set_y(-14)
        self.set_font("Helvetica", "", 8)
        self.set_text_color(*GREY)
        self.cell(0, 6, f"Page {self.page_no()} of {{nb}}  |  Estimates - verify key figures before acting",
                  align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    # --- rich paragraph: mixed bold, wrapping, optional bullet indent ---
    def rich_para(self, text: str, size: int = 11, indent: float = 0.0,
                  space_after: float = 3.0, color=DARK):
        # Inline **bold** markers are stripped for layout reliability;
        # headings and table headers carry the emphasis in this report.
        clean = re.sub(r"\*\*(.*?)\*\*", r"\1", _safe(text))
        clean = re.sub(r"\*(.+?)\*", r"\1", clean)
        if indent:
            self.set_x(self.l_margin + indent)
        self.set_font("Helvetica", "", size)
        self.set_text_color(*color)
        avail = self.w - self.r_margin - self.get_x()
        self.multi_cell(avail, 6, clean, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(space_after)

    def heading(self, text: str, level: int, new_page: bool = False):
        if new_page:
            self.add_page()
        sizes = {1: 17, 2: 14, 3: 12}
        size = sizes.get(level, 11)
        self.set_font("Helvetica", "B", size)
        self.set_text_color(*NAVY)
        if level == 1:
            self.set_draw_color(*GOLD)
            self.set_line_width(0.8)
        self.multi_cell(0, 8 if level < 3 else 7, _safe(text),
                        new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        if level == 1:
            self.line(self.l_margin, self.get_y(), self.l_margin + 42, self.get_y())
            self.ln(3)
        else:
            self.ln(1)
        self.set_text_color(*DARK)

    def render_table(self, rows: list):
        """rows: list of cell-lists, first row is the header."""
        if len(rows) < 1:
            return
        ncols = max(len(r) for r in rows)
        rows = [r + [""] * (ncols - len(r)) for r in rows]
        avail = self.w - self.l_margin - self.r_margin
        # Widths proportional to content length, clamped.
        raw = []
        for c in range(ncols):
            raw.append(max(len(_safe(r[c])) for r in rows) + 4)
        total = sum(raw)
        widths = [max(22, avail * (r / total)) for r in raw]
        # Normalise to available width.
        widths = [w * avail / sum(widths) for w in widths]

        for ri, row in enumerate(rows):
            header_row = ri == 0
            # Measure row height: lines needed per cell.
            self.set_font("Helvetica", "B" if header_row else "", 8.5)
            heights = []
            for ci, cell in enumerate(row):
                lines = self.multi_cell(widths[ci] - 2, 5, _safe(cell),
                                        dry_run=True, output="LINES")
                heights.append(max(1, len(lines)) * 5 + 3)
            row_h = max(heights)
            if self.get_y() + row_h > self.h - self.b_margin:
                self.add_page()
            x_start = self.l_margin
            y_start = self.get_y()
            for ci, cell in enumerate(row):
                x = x_start + sum(widths[:ci])
                self.set_xy(x, y_start)
                if header_row:
                    self.set_fill_color(*NAVY)
                    self.set_text_color(255, 255, 255)
                elif ri % 2 == 0:
                    self.set_fill_color(*LIGHT)
                    self.set_text_color(*DARK)
                else:
                    self.set_fill_color(255, 255, 255)
                    self.set_text_color(*DARK)
                self.set_font("Helvetica", "B" if header_row else "", 8.5)
                self.set_draw_color(200, 204, 210)
                self.rect(x, y_start, widths[ci], row_h, style="DF")
                self.set_xy(x + 1, y_start + 1.5)
                self.multi_cell(widths[ci] - 2, 5, _safe(cell),
                                new_x=XPos.RIGHT, new_y=YPos.TOP)
            self.set_y(y_start + row_h)
            self.set_x(self.l_margin)
        self.set_text_color(*DARK)
        self.ln(3)

    def callout(self, text: str):
        self.set_fill_color(248, 243, 232)
        y0 = self.get_y()
        self.set_font("Helvetica", "", 10.5)
        self.set_text_color(*DARK)
        # Reserve a full-width box; measure first.
        lines = self.multi_cell(self.w - self.l_margin - self.r_margin - 6, 6,
                                _safe(text), dry_run=True, output="LINES")
        h = max(1, len(lines)) * 6 + 6
        if y0 + h > self.h - self.b_margin:
            self.add_page()
            y0 = self.get_y()
        self.rect(self.l_margin, y0, self.w - self.l_margin - self.r_margin, h, style="F")
        self.set_draw_color(*GOLD)
        self.set_line_width(1.2)
        self.line(self.l_margin, y0, self.l_margin, y0 + h)
        self.set_xy(self.l_margin + 3, y0 + 3)
        self.multi_cell(self.w - self.l_margin - self.r_margin - 6, 6, _safe(text),
                        new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(3)


def _parse_table_block(lines: list, i: int):
    rows = []
    while i < len(lines) and lines[i].strip().startswith("|"):
        cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
        # Skip the markdown separator row (|---|---|).
        if cells and all(set(c) <= set("-: ") for c in cells):
            i += 1
            continue
        rows.append([re.sub(r"\*\*(.*?)\*\*", r"\1", c) for c in cells])
        i += 1
    return rows, i


def _render_chart(pdf: ReportPDF, block_lines: list):
    """Draw one ```chart block as an image, or nothing if it is unusable."""
    spec = parse_chart_block("\n".join(block_lines))
    if not spec:
        return
    png = render_chart(spec)
    if not png:
        return
    avail = pdf.w - pdf.l_margin - pdf.r_margin
    height = avail * 0.46
    if pdf.get_y() + height + 10 > pdf.h - pdf.b_margin:
        pdf.add_page()
    tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    try:
        tmp.write(png)
        tmp.close()
        pdf.image(tmp.name, x=pdf.l_margin, w=avail, h=height)
    finally:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass
    pdf.ln(2)
    if spec.get("note"):
        pdf.rich_para("Note: " + spec["note"], size=8.5, color=GREY, space_after=4)


def _render_body(pdf: ReportPDF, markdown_text: str):
    lines = markdown_text.splitlines()
    i = 0
    while i < len(lines):
        raw = lines[i]
        line = raw.strip()
        i += 1
        if not line:
            pdf.ln(2)
            continue
        if line == "```chart":
            block = []
            while i < len(lines) and lines[i].strip() != "```":
                block.append(lines[i])
                i += 1
            i += 1  # closing fence
            _render_chart(pdf, block)
            continue
        if line.startswith("|"):
            rows, i = _parse_table_block(lines, i - 1)
            pdf.render_table(rows)
            continue
        if line.startswith("# "):
            pdf.heading(line[2:], 1, new_page=True)
            pdf.section_pages.setdefault(_safe(line[2:]), pdf.page_no())
            continue
        if line.startswith("## "):
            title = line[3:]
            # Sections flow on (no forced page break): a forced break per
            # section wasted half-pages and pushed a full report past 25 pages.
            # Break only if the heading would strand near the page bottom.
            if pdf.get_y() > pdf.h - 60:
                pdf.add_page()
            pdf.heading(title, 2, new_page=False)
            pdf.section_pages.setdefault(_safe(title), pdf.page_no())
            continue
        if line.startswith("### "):
            # Keep H3 with following text: add page if near bottom.
            if pdf.get_y() > pdf.h - 50:
                pdf.add_page()
            pdf.heading(line[4:], 3)
            continue
        if line.startswith("---"):
            pdf.set_draw_color(*GOLD)
            pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
            pdf.ln(4)
            continue
        if line.startswith("> "):
            pdf.callout(line[2:])
            continue
        if line.startswith(("- ", "* ")):
            pdf.rich_para("-  " + line[2:], size=11, indent=4)
            continue
        if re.match(r"^\d+\.\s", line):
            pdf.rich_para(line, size=11, indent=4)
            continue
        pdf.rich_para(line, size=11)


def _render(title: str, subtitle: str, prepared_for: str, markdown_text: str,
            contents_pages: dict | None) -> ReportPDF:
    pdf = ReportPDF(short_title=title)
    pdf.alias_nb_pages()
    # --- Cover ---
    pdf.add_page()
    pdf.ln(28)
    pdf.set_font("Helvetica", "B", 28)
    pdf.set_text_color(*NAVY)
    pdf.multi_cell(0, 13, _safe(title), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(3)
    pdf.set_draw_color(*GOLD)
    pdf.set_line_width(1.4)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.l_margin + 52, pdf.get_y())
    pdf.ln(6)
    pdf.set_font("Helvetica", "", 15)
    pdf.set_text_color(*DARK)
    pdf.multi_cell(0, 8, _safe(subtitle), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(8)
    pdf.set_font("Helvetica", "", 11)
    pdf.set_text_color(*GREY)
    pdf.multi_cell(0, 6, _safe(f"Prepared for: {prepared_for}"),
                   new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    from datetime import date
    pdf.multi_cell(0, 6, f"Date: {date.today().isoformat()}",
                   new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(10)
    pdf.callout(
        "How to use this report: start with the Executive Summary, then read the "
        "sections you ticked. Every market figure is an estimate shown as a range "
        "with its year and confidence level. Verify key figures, prices, and legal "
        "points against the original source before making spending decisions."
    )
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(*GREY)
    pdf.multi_cell(0, 5, "Research draft prepared from public sources and competitor "
                   "websites. See Sources, Limitations and Next Research at the end.",
                   new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    # --- Contents ---
    pdf.add_page()
    pdf.heading("Contents", 1)
    # Contents entries: top-level (#) and section (##) headings, in order.
    entries = []
    for raw in markdown_text.splitlines():
        s = raw.strip()
        if s.startswith("# "):
            entries.append((s[2:].strip(), 1))
        elif s.startswith("## "):
            entries.append((s[3:].strip(), 2))
    for title_text, level in entries:
        page = ""
        if contents_pages:
            page = str(contents_pages.get(_safe(title_text), ""))
        pdf.set_font("Helvetica", "B" if level == 1 else "", 11 if level == 1 else 10.5)
        pdf.set_text_color(*NAVY if level == 1 else DARK)
        label = _safe(title_text)
        if page:
            # Dotted leader is fragile in fpdf; use label + right-aligned page.
            pdf.cell(pdf.w - pdf.l_margin - pdf.r_margin - 14, 6, label,
                     new_x=XPos.RIGHT, new_y=YPos.TOP)
            pdf.set_font("Helvetica", "", 10.5)
            pdf.cell(14, 6, page, align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        else:
            pdf.multi_cell(0, 6, ("  " if level == 2 else "") + label,
                           new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(1 if level == 1 else 0)
    pdf.set_text_color(*DARK)
    # --- Body starts on a fresh page after Contents ---
    pdf.add_page()
    _render_body(pdf, markdown_text)
    return pdf


def markdown_to_pdf(title: str, markdown_text: str, subtitle: str = "",
                    prepared_for: str = "") -> tuple:
    """Returns (pdf_bytes, page_count). Two passes so Contents shows page numbers."""
    first = _render(title, subtitle, prepared_for, markdown_text, None)
    pages_map = dict(first.section_pages)
    second = _render(title, subtitle, prepared_for, markdown_text, pages_map)
    out = second.output()
    return bytes(out), second.page_no()
