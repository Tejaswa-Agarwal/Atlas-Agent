"""Bounded, passive extraction from Office packages and ZIP text archives."""
from dataclasses import dataclass
from importlib.util import find_spec
from io import SEEK_END
import json
import os
from pathlib import PurePosixPath
import re
import stat
import struct
import subprocess
import sys
from xml.etree import ElementTree
from zipfile import ZipFile, BadZipFile

MAX_DIRECTORY = 512 * 1024
MAX_ENTRIES = 256
MAX_MEMBER = 4 * 1024 * 1024
MAX_EXPANDED = 24 * 1024 * 1024
MAX_TEXT = 1_000_000
OFFICE = {"docx", "xlsx", "pptx"}
ARCHIVES = {*OFFICE, "zip"}
DOCUMENTS = {*ARCHIVES, "pdf"}


@dataclass
class Section:
    location: str
    text: str


def suffix(name):
    return name.rsplit(".", 1)[-1].lower()


def check_directory(file):
    file.seek(0, SEEK_END)
    file_size = file.tell()
    file.seek(max(0, file_size - 65557))
    tail = file.read(65557)
    end = tail.rfind(b"PK\x05\x06")
    if end < 0 or len(tail) - end < 22:
        raise ValueError("ZIP directory is missing")
    disk, directory_disk, entries_on_disk, entries, size, offset, comment = struct.unpack_from("<HHHHIIH", tail, end + 4)
    if (disk != 0 or directory_disk != 0 or entries != entries_on_disk or entries > MAX_ENTRIES
            or size > MAX_DIRECTORY or offset + size != file_size - len(tail) + end
            or comment != len(tail) - end - 22):
        raise ValueError("ZIP directory exceeds processing limits or uses an unsupported layout")
    file.seek(0)


def validated_entries(archive):
    total = 0
    entries = {}
    aliases = set()
    for info in archive.infolist():
        name = info.orig_filename
        path = PurePosixPath(name)
        mode = info.external_attr >> 16
        if ("\x00" in name or "\\" in name or ":" in name or path.is_absolute()
                or any(piece in ("", ".", "..") for piece in name.rstrip("/").split("/"))
                or name.casefold() in aliases or stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR)
                or info.flag_bits & 1):
            raise ValueError("ZIP contains an unsafe entry")
        aliases.add(name.casefold())
        if info.is_dir():
            continue
        total += info.file_size
        if (total > MAX_EXPANDED or info.file_size > MAX_MEMBER
                or info.file_size > max(1, info.compress_size) * 200):
            raise ValueError("ZIP expansion limit exceeded")
        entries[name] = info
    return entries


def contents(archive, info):
    with archive.open(info) as source:
        data = source.read(min(info.file_size, MAX_MEMBER) + 1)
    if len(data) != info.file_size:
        raise ValueError("ZIP member size mismatch")
    return data


def xml(archive, info):
    data = contents(archive, info).decode("utf-8-sig")
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)", data, re.I):
        raise ValueError("XML document types and entities are forbidden")
    return ElementTree.fromstring(data)


def local(tag):
    return tag.rsplit("}", 1)[-1]


def text(node):
    return "".join(child.text or "" for child in node.iter() if local(child.tag) == "t")


def word(archive, entries):
    name = "word/document.xml"
    if name not in entries or "word/vbaProject.bin" in entries:
        raise ValueError("Expected a macro-free Word document")
    root = xml(archive, entries[name])
    body = next((part for part in root if local(part.tag) == "body"), None)
    if body is None:
        raise ValueError("Word document has no body")
    for idx, node in enumerate(body, 1):
        kind = local(node.tag)
        if kind == "p":
            yield Section(f"Document paragraph {idx}", text(node))
        elif kind == "tbl":
            for number, item in enumerate(node, 1):
                cells = [text(cell) for cell in item if local(cell.tag) == "tc"]
                if cells:
                    yield Section(f"Document table {idx}, row {number}", " | ".join(cells))


def slides(archive, entries):
    names = [(int(match[1]), name) for name in entries
             if (match := re.fullmatch(r"ppt/slides/slide(\d+)\.xml", name))]
    if not names or "ppt/vbaProject.bin" in entries:
        raise ValueError("Expected a macro-free presentation")
    for number, name in sorted(names):
        slide = xml(archive, entries[name])
        yield Section(f"Slide {number}", "\n".join(text(node) for node in slide.iter() if local(node.tag) == "p"))


def sheets(archive, entries):
    names = [(int(match[1]), name) for name in entries
             if (match := re.fullmatch(r"xl/worksheets/sheet(\d+)\.xml", name))]
    if not names or "xl/vbaProject.bin" in entries:
        raise ValueError("Expected a macro-free spreadsheet")
    strings = []
    if "xl/sharedStrings.xml" in entries:
        strings = [text(node) for node in xml(archive, entries["xl/sharedStrings.xml"]) if local(node.tag) == "si"]
    for number, name in sorted(names):
        sheet = xml(archive, entries[name])
        for index, line in enumerate((node for node in sheet.iter() if local(node.tag) == "row"), 1):
            entries_in_row = []
            for cell in line:
                label = cell.get("r", "")
                value = next((node.text or "" for node in cell if local(node.tag) == "v"), "")
                if cell.get("t") == "s" and value.isascii() and value.isdigit() and len(value) < 8:
                    position = int(value)
                    value = strings[position] if position < len(strings) else ""
                elif cell.get("t") == "inlineStr":
                    value = text(cell)
                if value:
                    entries_in_row.append(f"{label}: {value}")
            if entries_in_row:
                yield Section(f"Sheet {number}, row {line.get('r', str(index))}", " | ".join(entries_in_row))


def extract_pdf(file, limit):
    if find_spec("pypdf") is None:
        raise ValueError("Install the optional document requirements to index PDF text")
    # Suppress parser logs, which can contain untrusted PDF data. The child receives
    # only a descriptor to the original and emits a size-bounded JSON projection.
    file.seek(0)
    try:
        result = subprocess.run([sys.executable, "-m", "app.core.pdf_worker", str(file.fileno()), str(limit)],
                                pass_fds=(file.fileno(),), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                env={"PYTHONPATH": os.environ.get("PYTHONPATH", "")}, timeout=12, check=True)
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
        raise ValueError("PDF text extraction failed or reached its processing budget") from exc
    sections, partial = json.loads(result.stdout)
    return [Section(location, text) for location, text in sections], partial


def extract(file, extension, text_suffixes, limit=MAX_TEXT):
    if extension == "pdf":
        return extract_pdf(file, limit)
    check_directory(file)
    try:
        with ZipFile(file) as archive:
            entries = validated_entries(archive)
            if extension == "zip":
                partial = False

                def zip_text():
                    nonlocal partial
                    for name, item in entries.items():
                        if suffix(name) not in text_suffixes:
                            partial = True
                            continue
                        try:
                            yield Section(name, contents(archive, item).decode("utf-8-sig"))
                        except UnicodeDecodeError:
                            partial = True

                documents = zip_text()
            else:
                partial = False
                reader = {"docx": word, "pptx": slides, "xlsx": sheets}[extension]
                documents = reader(archive, entries)
            sections = []
            remaining = limit
            for section in documents:
                value = section.text.replace("\x00", "").strip()
                if len(value) > remaining or len(sections) >= 512:
                    partial = True
                    value = value[:remaining] if len(sections) < 512 else ""
                remaining -= len(value)
                for start in range(0, len(value), 4000):
                    if len(sections) >= 512:
                        partial = True
                        break
                    sections.append(Section(section.location, value[start:start + 4000]))
                if partial and (remaining == 0 or len(sections) >= 512):
                    break
            return sections, partial
    except (BadZipFile, ElementTree.ParseError, UnicodeError, NotImplementedError) as exc:
        raise ValueError("Invalid or unsupported document container") from exc
