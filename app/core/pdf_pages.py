"""Descriptor-only PDF page assembly. No input paths or provider credentials."""
import json
import os
import resource
import sys
from contextlib import ExitStack

MAX_PAGES = 100


def page_numbers(value, count):
    if not value:
        if count > MAX_PAGES:
            raise ValueError
        return range(count)
    result = []
    for item in value.split(","):
        endpoints = item.strip().split("-")
        if len(endpoints) > 2 or not all(s.strip().isdigit() for s in endpoints):
            raise ValueError
        start, end = int(endpoints[0]), int(endpoints[-1])
        if not 1 <= start <= end <= count or len(result)+end-start+1 > MAX_PAGES:
            raise ValueError
        result.extend(range(start-1, end))
    return result


def assemble(inputs, output, ranges):
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    for source, value in zip(inputs, ranges, strict=True):
        reader = PdfReader(source, strict=True)
        if reader.is_encrypted:
            raise ValueError
        for index in page_numbers(value, len(reader.pages)):
            if len(writer.pages) >= MAX_PAGES:
                raise ValueError
            writer.add_page(reader.pages[index], excluded_keys=["/Annots", "/AA", "/PresSteps"])
    if not writer.pages:
        raise ValueError
    writer.write(output)


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_AS, (384 << 20, 384 << 20))
    resource.setrlimit(resource.RLIMIT_CPU, (8, 9))
    maximum = int(sys.argv[1])
    resource.setrlimit(resource.RLIMIT_FSIZE, (maximum, maximum))
    with ExitStack() as stack:
        destination = stack.enter_context(os.fdopen(int(sys.argv[2]), "wb"))
        sources = [stack.enter_context(os.fdopen(int(fd), "rb")) for fd in sys.argv[4:]]
        assemble(sources, destination, json.loads(sys.argv[3]))
