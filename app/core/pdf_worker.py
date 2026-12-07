"""One-shot text-only PDF reader, executed in a resource-limited subprocess."""
import json
import os
import resource
import sys

MAX_SECTIONS = 512
MAX_PAGES = 100


def read_pages(file, limit):
    from pypdf import PdfReader

    document = PdfReader(file, strict=True)
    if document.is_encrypted:
        raise ValueError("encrypted PDF")
    sections = []
    remaining = limit
    partial = len(document.pages) > MAX_PAGES
    for index, page in enumerate(document.pages[:MAX_PAGES], 1):
        content = (page.extract_text() or "").replace("\x00", "").strip()
        if not content:
            # A page can be image-only. Never claim successful OCR.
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
    return sections, partial


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_AS, (384 * 1024 * 1024, 384 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_CPU, (8, 9))
    with os.fdopen(int(sys.argv[1]), "rb") as source:
        result = read_pages(source, int(sys.argv[2]))
    print(json.dumps(result, ensure_ascii=True))
