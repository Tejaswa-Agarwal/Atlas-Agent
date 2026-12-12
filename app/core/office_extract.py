"""Bounded, passive extraction from Office packages and ZIP text archives."""
from dataclasses import dataclass
from importlib.util import find_spec
import csv
from io import SEEK_END, TextIOWrapper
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
STRUCTURED = {"json","xml","yaml","yml","html","md"}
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
    presentation = "ppt/presentation.xml"
    if presentation in entries:
        targets = package_targets(archive, entries, presentation)
        names = []
        for node in xml(archive, entries[presentation]).iter():
            if local(node.tag) == "sldId":
                key = next((v for k,v in node.attrib.items() if k.endswith("}id")), None)
                target = targets.get(key, "")
                if target not in entries or not re.fullmatch(r"ppt/slides/slide[0-9]+\.xml", target):
                    raise ValueError("Invalid slide relationship")
                if len(names) >= MAX_ENTRIES or any(path == target for _, path in names):
                    raise ValueError("Duplicate or excessive slide references")
                names.append((len(names)+1, target))
        if not names:
            raise ValueError("No displayed slides")
    for number, name in sorted(names):
        slide = xml(archive, entries[name])
        yield Section(f"Slide {number}", "\n".join(text(node) for node in slide.iter() if local(node.tag) == "p"))


def package_targets(archive, entries, document):
    folder, filename = document.split("/")
    relationships = f"{folder}/_rels/{filename}.rels"
    if relationships not in entries:
        return {}
    targets = {}
    for rel in xml(archive, entries[relationships]):
        target = rel.get("Target", "")
        if rel.get("TargetMode") != "External" and rel.get("Id"):
            targets[rel.get("Id")] = target[1:] if target.startswith("/") else folder + "/" + target
    return targets


def worksheet_names(archive, entries):
    workbook = "xl/workbook.xml"
    if workbook not in entries:
        return {}
    targets = package_targets(archive, entries, workbook)
    labels = {}
    for node in xml(archive, entries[workbook]).iter():
        if local(node.tag) == "sheet":
            key = next((v for k,v in node.attrib.items() if local(k) == "id"), None)
            if key in targets:
                labels[targets[key]] = node.get("name", "")[:64]
    return labels


def sheets(archive, entries, *, structured=False):
    names = [(int(match[1]), name) for name in entries
             if (match := re.fullmatch(r"xl/worksheets/sheet(\d+)\.xml", name))]
    if not names or "xl/vbaProject.bin" in entries:
        raise ValueError("Expected a macro-free spreadsheet")
    labels = worksheet_names(archive, entries)
    strings = []
    if "xl/sharedStrings.xml" in entries:
        strings = [text(node) for node in xml(archive, entries["xl/sharedStrings.xml"]) if local(node.tag) == "si"]
    for number, name in sorted(names):
        title = labels.get(name) or f"Sheet {number}"
        sheet = xml(archive, entries[name])
        for index, line in enumerate((node for node in sheet.iter() if local(node.tag) == "row"), 1):
            entries_in_row = []
            fields = {}
            for cell in line:
                label = cell.get("r", "")
                value = next((node.text or "" for node in cell if local(node.tag) == "v"), "")
                if cell.get("t") == "s" and value.isascii() and value.isdigit() and len(value) < 8:
                    position = int(value)
                    value = strings[position] if position < len(strings) else ""
                elif cell.get("t") == "inlineStr":
                    value = text(cell)
                formula = next((node for node in cell if local(node.tag) == "f"), None)
                if formula is not None:
                    cached = f"cached value {value}" if value else "recalculation required"
                    value = f"formula ={formula.text or '[shared]'} ({cached})"
                if value:
                    if structured:
                        address = re.fullmatch(r"([A-Z]{1,3})([0-9]+)",label)
                        if not address or address[1] in fields or address[2]!=line.get("r",str(index)):
                            raise ValueError("Missing or ambiguous cell address")
                        fields[address[1]] = value
                    entries_in_row.append(f"{label}: {value}")
            if entries_in_row and structured:
                yield title,line.get("r",str(index)),fields
            elif entries_in_row:
                yield Section(f"{title}, row {line.get('r', str(index))}", " | ".join(entries_in_row))


def extract_pdf(file, limit, ocr=False, tables=False):
    if tables and find_spec("pdfplumber") is None:
        raise ValueError("Install requirements-pdf-tables.txt for optional PDF table detection")
    if ocr and not all(os.access("/usr/bin/"+name,os.X_OK) for name in ("pdftoppm","tesseract","bwrap")):
        raise ValueError("OCR requires Linux Bubblewrap, Poppler utilities, Tesseract and English language data")
    if find_spec("pypdf") is None:
        raise ValueError("Install the optional document requirements to index PDF text")
    # Suppress parser logs, which can contain untrusted PDF data. The child receives
    # only a descriptor to the original and emits a size-bounded JSON projection.
    file.seek(0)
    try:
        result = subprocess.run([sys.executable, "-m", "app.core.pdf_worker", str(file.fileno()), str(limit),
                                 "--ocr" if ocr else "", "--tables" if tables else ""],
                                pass_fds=(file.fileno(),), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                env={"PYTHONPATH": os.environ.get("PYTHONPATH", "")}, timeout=12, check=True)
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
        raise ValueError("PDF extraction failed. Check format, processing limits and optional OCR namespace support") from exc
    sections, partial = json.loads(result.stdout)
    return [Section(location, text) for location, text in sections], partial


def delimited(file, extension, limit):
    file.seek(0)
    stream = TextIOWrapper(file, encoding="utf-8-sig", newline="")
    sections = []
    try:
        def lines():
            while line := stream.readline(16385):
                if len(line) > 16384:
                    raise ValueError("Delimited line exceeds 16384 characters")
                yield line

        reader = csv.reader(lines(), delimiter="," if extension == "csv" else "\t", strict=True)
        for index, cells in enumerate(reader, 1):
            if index > 512 or len(cells) > 256:
                return sections, True
            value = json.dumps(cells, ensure_ascii=False)
            if len(value) > min(4000, limit):
                return sections, True
            sections.append(Section(f"Record {index}", value))
            limit -= len(value)
        return sections, False
    except (csv.Error, UnicodeError) as exc:
        raise ValueError("Malformed or oversized delimited record") from exc
    finally:
        stream.detach()


def extract(file, extension, text_suffixes, limit=MAX_TEXT):
    if extension in STRUCTURED:
        if extension in ("yaml","yml") and find_spec("yaml") is None:
            raise ValueError("Install the optional document requirements for YAML")
        file.seek(0)
        try:
            child = subprocess.run([sys.executable,"-m","app.core.structured_worker",str(file.fileno()),
                                    extension,str(min(limit,MAX_TEXT))],pass_fds=(file.fileno(),),
                                   env={"PYTHONPATH":os.environ.get("PYTHONPATH","")},timeout=7,check=True,
                                   stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as exc:
            raise ValueError("Check structured syntax, nesting and 4 MiB source limit. XML DTDs and YAML aliases are disabled.") from exc
        sections,partial = json.loads(child.stdout)
        return [Section(location,text) for location,text in sections], partial
    if extension in {"csv", "tsv"}:
        return delimited(file, extension, limit)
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


def sheet_records(file, worksheet, columns):
    check_directory(file)
    output = []
    remaining = MAX_TEXT
    try:
        with ZipFile(file) as archive:
            for title,number,fields in sheets(archive,validated_entries(archive),structured=True):
                if title != worksheet:
                    continue
                values = [fields.get(key,"") for key in columns]
                remaining -= sum(map(len,values))
                if remaining<0 or len(output)>=512:
                    raise ValueError("Worksheet exceeds analysis limit")
                output.append((f"{title}, row {number}",values))
    except (BadZipFile, ElementTree.ParseError, UnicodeError, NotImplementedError) as exc:
        raise ValueError("Invalid worksheet package") from exc
    if not output:
        raise ValueError("No populated records for this worksheet")
    return output
