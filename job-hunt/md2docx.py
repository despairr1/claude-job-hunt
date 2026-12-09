# /// script
# requires-python = ">=3.12"
# dependencies = ["python-docx>=1.1"]
# ///
"""Turn a resume or cover letter written in simple Markdown into a plain, ATS-friendly .docx.

    uv run md2docx.py resume.md resume.docx
    uv run md2docx.py --selftest

Understands: "# " name line, "## " section headings, "- " bullets, **bold**, *italic*, plain paragraphs.
Single column, no tables, text boxes, headers or images: what applicant tracking systems parse best.
"""

import re
import sys
import tempfile
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt

INLINE = re.compile(r"(\*\*[^*]+\*\*|\*[^*]+\*)")


def add_runs(par, text):
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            par.add_run(part[2:-2]).bold = True
        elif part.startswith("*") and part.endswith("*"):
            par.add_run(part[1:-1]).italic = True
        else:
            par.add_run(part)


def convert(md: str) -> Document:
    doc = Document()
    for s in doc.sections:
        s.top_margin = s.bottom_margin = Inches(0.7)
        s.left_margin = s.right_margin = Inches(0.8)
    style = doc.styles["Normal"]
    style.font.name, style.font.size = "Calibri", Pt(10.5)
    style.paragraph_format.space_after = Pt(3)

    first = True
    for line in md.splitlines():
        line = line.rstrip()
        if not line:
            continue
        if line.startswith("# "):
            p = doc.add_paragraph()
            r = p.add_run(line[2:].strip())
            r.bold, r.font.size = True, Pt(18)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif line.startswith("## "):
            h = doc.add_heading(line[3:].strip(), level=2)
            h.paragraph_format.space_before = Pt(10)
        elif line.startswith("- "):
            add_runs(doc.add_paragraph(style="List Bullet"), line[2:].strip())
        else:
            p = doc.add_paragraph()
            add_runs(p, line)
            if first:  # headline and contact lines sit centred under the name
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if line.startswith("## "):
            first = False
    return doc


def selftest():
    md = "# Jane Doe\n\n**AI Engineer**\n\nCity | 555 | a@b.c\n\n## Skills\n\n- **LLMs:** Claude, *OpenAI*\n\nPlain line."
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "t.docx"
        convert(md).save(out)
        text = [p.text for p in Document(out).paragraphs]
    assert text[0] == "Jane Doe", text
    assert "Skills" in text and "LLMs: Claude, OpenAI" in text, text
    assert not any("*" in t for t in text), text
    print("selftest ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    elif len(sys.argv) == 3:
        convert(Path(sys.argv[1]).read_text(encoding="utf-8")).save(sys.argv[2])
        print("wrote", sys.argv[2])
    else:
        sys.exit(__doc__)
