"""Create bounded, inert downloads for a chat reply."""
import csv
from io import BytesIO, StringIO
import json
import re
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

from pydantic import Field

from app.tools import rich_output, report
from app.tools.registry import NoArguments

NAME = r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,79}\.(?:txt|md|csv|tsv|json|yaml|yml|xml|html|docx|pdf|xlsx|pptx)"
WORD_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
PACKAGE_NS = "http://schemas.openxmlformats.org/package/2006"
OFFICE_NS = "http://schemas.openxmlformats.org/officeDocument/2006"


class Draft(NoArguments):
    name: str = Field(pattern=f"^{NAME}$")
    content: str = Field(min_length=1, max_length=16000)


def sandbox_image(data):
    """Decode and normalize a small PNG without retaining supplied metadata."""
    from PIL import Image

    if not 0 < len(data) <= 16 * 1024:
        raise ValueError("Sandbox image exceeds the output limit")
    try:
        with Image.open(BytesIO(data), formats=["PNG"]) as image:
            if not 0 < image.width <= 1024 or not 0 < image.height <= 1024 or image.is_animated:
                raise ValueError("Use a static PNG at most 1024 by 1024")
            pixels = Image.new("RGBA",image.size)
            pixels.paste(image.convert("RGBA"))
            output = BytesIO()
            pixels.save(output,format="PNG")
    except (OSError, Image.DecompressionBombError) as exc:
        raise ValueError("Invalid sandbox PNG") from exc
    if output.tell() > 16 * 1024:
        raise ValueError("Normalized PNG exceeds the output limit")
    return output.getvalue()


def word_document(text, *, pages=None):
    def page(content):
        return "".join(
            f'<w:p><w:r><w:t xml:space="preserve">{escape(line)}</w:t></w:r></w:p>'
            for line in content.splitlines()
        )
    paragraphs = '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'.join(map(page, pages or [text]))
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as package:
        package.writestr("[Content_Types].xml", f'<Types xmlns="{PACKAGE_NS}/content-types">'
                         '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                         '<Override PartName="/word/document.xml" '
                         'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                         '</Types>')
        package.writestr("_rels/.rels", f'<Relationships xmlns="{PACKAGE_NS}/relationships">'
                         f'<Relationship Id="rId1" Type="{OFFICE_NS}/relationships/officeDocument" Target="word/document.xml"/>'
                         '</Relationships>')
        package.writestr("word/document.xml", f'<w:document xmlns:w="{WORD_NS}">'
                         f'<w:body>{paragraphs}<w:sectPr/></w:body></w:document>')
    return output.getvalue()


def render(draft):
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", draft.content):
        raise ValueError("Unsupported control characters")
    if draft.name.endswith((".docx",".xlsx",".pptx",".pdf")) and draft.content.startswith(report.PREFIX):
        return report.render(draft.name.rsplit(".",1)[1],draft.content)
    if draft.name.endswith(".docx"):
        return word_document(draft.content)
    if draft.name.endswith(".pdf"):
        return rich_output.pdf(draft.content)
    if draft.name.endswith(".xlsx"):
        return rich_output.spreadsheet(draft.content)
    if draft.name.endswith(".pptx"):
        return rich_output.slides(draft.content)
    if draft.name.endswith((".csv", ".tsv")):
        delimiter = "\t" if draft.name.endswith(".tsv") else ","
        output = StringIO(newline="")
        writer = csv.writer(output, delimiter=delimiter)
        try:
            for row in csv.reader(StringIO(draft.content, newline=""), delimiter=delimiter, strict=True):
                # Treat formula-like cells as text when opened by spreadsheet software.
                writer.writerow([
                    "'" + cell if cell.lstrip().startswith(("=", "+", "-", "@")) and
                    not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", cell) else cell for cell in row
                ])
        except csv.Error as exc:
            raise ValueError("Invalid CSV or TSV content") from exc
        return output.getvalue().encode("utf-8")
    if draft.name.endswith((".yaml",".yml",".xml",".html")):
        from app.tools import passive_output
        return passive_output.render(draft.name.rsplit(".",1)[1],draft.content)
    if draft.name.endswith(".json"):
        json.loads(draft.content)
    return draft.content.encode("utf-8")
