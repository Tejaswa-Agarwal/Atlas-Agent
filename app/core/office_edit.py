"""Targeted edits to existing OOXML packages in a bounded subprocess."""
import json
import os
import re
import resource
import sys
from zipfile import ZipFile, ZIP_STORED

from app.core import office_extract as office

PARTS = {
    "docx": r"word/(document|header[0-9]+|footer[0-9]+)\.xml",
    "pptx": r"ppt/(slides/slide|notesSlides/notesSlide)[0-9]+\.xml",
}
MAIN = {"docx":"word/document.xml", "pptx":"ppt/presentation.xml", "xlsx":"xl/workbook.xml"}


def change(raw, kind, target, value):
    from lxml import etree
    root = etree.fromstring(raw, etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False))
    if root.getroottree().docinfo.doctype:
        raise ValueError
    if kind == "xlsx":
        ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
        cells = [node for node in root.iter(ns+"c") if node.get("r") == target.upper()]
        if len(cells) != 1 or cells[0].find(ns+"f") is not None:
            raise ValueError
        cell = cells[0]
        for child in list(cell):
            cell.remove(child)
        cell.set("t", "inlineStr")
        text = etree.SubElement(etree.SubElement(cell, ns+"is"), ns+"t")
        text.set("{http://www.w3.org/XML/1998/namespace}space","preserve")
        text.text = value
    else:
        namespace = ("http://schemas.openxmlformats.org/wordprocessingml/2006/main" if kind == "docx"
                     else "http://schemas.openxmlformats.org/drawingml/2006/main")
        matches = 0
        for node in root.iter("{"+namespace+"}t"):
            if node.text and target in node.text:
                matches += node.text.count(target)
                if matches > 500:
                    raise ValueError
                node.text = node.text.replace(target, value)
        if not matches:
            return raw, False
    return etree.tostring(root, encoding="UTF-8", xml_declaration=True), True


def edit(source, output, kind, target, value, sheet):
    office.check_directory(source)
    with ZipFile(source) as archive, ZipFile(output, "w", compression=ZIP_STORED) as result:
        entries = office.validated_entries(archive)
        if MAIN[kind] not in entries or "[Content_Types].xml" not in entries:
            raise ValueError
        labels = office.worksheet_names(archive, entries) if kind == "xlsx" else {}
        changed = False
        total = 0
        for name, info in entries.items():
            if any(token in name.lower() for token in ("vbaproject", "activex", "_xmlsignatures", "embeddings/")):
                raise ValueError
            raw = office.contents(archive, info)
            if name.endswith((".xml", ".rels")):
                office.xml(archive, info)
            if (labels.get(name) == sheet if kind == "xlsx" else re.fullmatch(PARTS[kind], name)):
                raw, updated = change(raw, kind, target, value)
                changed |= updated
            total += len(raw)
            if len(raw) > office.MAX_MEMBER or total > office.MAX_EXPANDED:
                raise ValueError
            result.writestr(name, raw)
        if not changed:
            raise ValueError


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_AS, (384 << 20, 384 << 20))
    resource.setrlimit(resource.RLIMIT_CPU, (8, 9))
    maximum = int(sys.argv[1])
    resource.setrlimit(resource.RLIMIT_FSIZE, (maximum, maximum))
    with os.fdopen(int(sys.argv[2]), "wb") as destination, os.fdopen(int(sys.argv[4]), "rb") as source:
        edit(source, destination, *json.load(sys.stdin))
