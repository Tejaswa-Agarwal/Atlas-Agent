"""One-shot text-only PDF reader, executed in a resource-limited subprocess."""
import json
import os
import resource
import sys
import subprocess

MAX_SECTIONS = 512
MAX_PAGES = 100


def isolated(command, **kwargs):
    binary = "/usr/bin/"+command[0]
    arguments = ["/usr/bin/bwrap","--unshare-all","--die-with-parent","--cap-drop","ALL",
                 "--ro-bind",binary,binary,"--ro-bind","/usr/lib","/usr/lib",
                 "--ro-bind-try","/usr/lib64","/usr/lib64","--symlink","usr/lib","/lib",
                 "--symlink","usr/lib64","/lib64","--ro-bind","/usr/share/tesseract-ocr","/usr/share/tesseract-ocr",
                 "--size","4194304","--tmpfs","/tmp","--chdir","/tmp","--dev","/dev",
                 "--clearenv","--setenv","OMP_THREAD_LIMIT","1","--",binary,*command[1:]]
    return subprocess.run(arguments,timeout=3,check=True,stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL,env={},**kwargs).stdout


def recognize(file, index):
    offset = file.tell()
    try:
        file.seek(0)
        image = isolated(["pdftoppm","-f",str(index),"-l",str(index),"-singlefile",
                          "-scale-to","1600","-gray","-"],stdin=file)
        return isolated(["tesseract","stdin","stdout","-l","eng","--psm","6"],input=image).decode().strip()
    finally:
        file.seek(offset)


def read_pages(file, limit, ocr=False, tables=False):
    from pypdf import PdfReader

    document = PdfReader(file, strict=True)
    if document.is_encrypted:
        raise ValueError("encrypted PDF")
    grid = None
    if tables:
        import pdfplumber
        file.seek(0)
        grid = pdfplumber.open(file)
    sections = []
    remaining = limit
    partial = len(document.pages) > MAX_PAGES
    for index, page in enumerate(document.pages[:MAX_PAGES], 1):
        content = (page.extract_text() or "").replace("\x00", "").strip()
        if not content and ocr and index <= 3:
            recognized = recognize(file,index)
            if recognized:
                content = "[OCR estimate, verify against source]\n"+recognized
        if not content:
            partial = True
        if grid and index <= 10:
            for number,table in enumerate(grid.pages[index-1].extract_tables(),1):
                content += f"\nTable {number} (inferred)\n"+json.dumps(table,ensure_ascii=False)
        elif grid:
            partial = True
        if len(content) > remaining:
            partial = True
        content = content[:remaining]
        remaining -= len(content)
        for offset in range(0, len(content), 4000):
            if len(sections) >= MAX_SECTIONS:
                return sections, True
            sections.append([f"Page {index}", content[offset:offset + 4000]])
        if remaining <= 0:
            return sections, True
    metadata = document.metadata or {}
    for key in ("/Title","/Author","/Subject","/Keywords","/CreationDate"):
        if metadata.get(key):
            text = f"{key[1:]}: {metadata[key]}"
            if len(sections)>=MAX_SECTIONS or len(text)>min(remaining,4000):
                partial = True
                continue
            remaining -= len(text)
            sections.append(["PDF metadata",text])
    return sections, partial


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_AS, (384 * 1024 * 1024, 384 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_CPU, (8, 9))
    with os.fdopen(int(sys.argv[1]), "rb") as source:
        result = read_pages(source, int(sys.argv[2]), "--ocr" in sys.argv, "--tables" in sys.argv)
    print(json.dumps(result, ensure_ascii=True))
