"""Saves text as a Word document, without opening Word."""
from __future__ import annotations

import os
import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
TYPES = (HEAD + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
         '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
         '<Default Extension="xml" ContentType="application/xml"/>'
         + "".join(f'<Override PartName="/word/{n}.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.{t}+xml"/>'
                   for n, t in (("document", "document.main"), ("styles", "styles"), ("numbering", "numbering"))) + "</Types>")
RELS = HEAD + ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="r1" '
               'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/{}" Target="{}"/>{}</Relationships>')
STYLES = HEAD + (f'<w:styles {W}><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/>'
                 '<w:sz w:val="22"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="264" w:lineRule="auto"/></w:pPr>'
                 '</w:pPrDefault></w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
                 + "".join(f'<w:style w:type="paragraph" w:styleId="Heading{i}"><w:name w:val="heading {i}"/><w:basedOn w:val="Normal"/>'
                           f'<w:next w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:before="{b}" w:after="80"/><w:outlineLvl w:val="{i - 1}"/></w:pPr>'
                           f'<w:rPr><w:b/><w:sz w:val="{s}"/></w:rPr></w:style>' for i, s, b in ((1, 34, 0), (2, 27, 240), (3, 23, 200))) + "</w:styles>")
NUMBERING = HEAD + (f'<w:numbering {W}>' + "".join(
    f'<w:abstractNum w:abstractNumId="{i}"><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="{f}"/><w:lvlText w:val="{t}"/>'
    f'<w:pPr><w:ind w:left="500" w:hanging="300"/></w:pPr></w:lvl></w:abstractNum>' for i, f, t in ((0, "bullet", "•"), (1, "decimal", "%1.")))
    + "{}</w:numbering>")


def _runs(text: str) -> str:
    """**bold** and plain text."""
    out = []
    for i, part in enumerate(re.split(r"\*\*(.+?)\*\*", text)):
        if part:
            clean = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", "", part)
            out.append(f'<w:r>{"<w:rPr><w:b/></w:rPr>" if i % 2 else ""}<w:t xml:space="preserve">{escape(clean)}</w:t></w:r>')
    return "".join(out)


def _body(text: str) -> tuple[str, int]:
    paras, lists, numbered = [], 1, False
    for line in text.replace("\r\n", "\n").split("\n"):
        line = line.rstrip()
        if not line.strip():
            continue
        style, number = "", re.match(r"\s*\d+[.)]\s+", line)
        if m := re.match(r"(#{1,3})\s+", line):
            style, line = f'<w:pStyle w:val="Heading{len(m[1])}"/>', line[m.end():]
        elif m := re.match(r"\s*[-*•]\s+", line):
            style, line = '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr>', line[m.end():]
        elif number:
            lists += not numbered  # each new list starts again at 1
            style, line = f'<w:numPr><w:ilvl w:val="0"/><w:numId w:val="{lists}"/></w:numPr>', line[number.end():]
        numbered = bool(number)
        paras.append(f"<w:p>{f'<w:pPr>{style}</w:pPr>' if style else ''}{_runs(line.strip())}</w:p>")
    return "".join(paras), lists


def documents_folder() -> Path:
    from win32com.shell import shell, shellcon
    return Path(shell.SHGetFolderPath(0, shellcon.CSIDL_PERSONAL, None, 0))


def save_document(name: str, text: str, folder: Path | None = None) -> Path:
    """Write `text` (with #, -, 1. and ** marks) as a new Word document. Never replaces a file."""
    folder = folder or documents_folder()
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", os.path.splitext(name)[0] if name.lower().endswith(".docx") else name)
    stem = " ".join(stem.split()).strip(". ")[:80] or "PC Pilot"
    if re.fullmatch(r"(?i)con|prn|aux|nul|com\d|lpt\d", stem):
        stem += " document"
    body, lists = _body(text)
    page = '<w:sectPr><w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="720" w:footer="720" w:gutter="0"/></w:sectPr>'
    nums = '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>' + "".join(
        f'<w:num w:numId="{i}"><w:abstractNumId w:val="1"/><w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/></w:lvlOverride></w:num>' for i in range(2, lists + 1))
    more = "".join(f'<Relationship Id="r{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/{t}" Target="{t}.xml"/>'
                   for i, t in ((2, "numbering"),))
    parts = {"[Content_Types].xml": TYPES, "_rels/.rels": RELS.format("officeDocument", "word/document.xml", ""),
             "word/_rels/document.xml.rels": RELS.format("styles", "styles.xml", more), "word/styles.xml": STYLES,
             "word/numbering.xml": NUMBERING.format(nums), "word/document.xml": f"{HEAD}<w:document {W}><w:body>{body or '<w:p/>'}{page}</w:body></w:document>"}
    for i in range(1, 1000):
        path = folder / (f"{stem}.docx" if i == 1 else f"{stem} ({i}).docx")
        try:
            with open(path, "xb") as f, zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
                for part, data in parts.items():
                    z.writestr(part, data)
            return path
        except FileExistsError:
            continue
    raise OSError("There are too many documents with that name.")
