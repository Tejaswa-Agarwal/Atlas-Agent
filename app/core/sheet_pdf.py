"""Export a bounded workbook data listing without evaluating any formulas."""
import os
import resource
import sys

from app.core.office_extract import extract
from app.tools.rich_output import pdf


def export(source):
    rows, partial = extract(source,"xlsx",set(),60000)
    if partial or not rows:
        raise ValueError
    lines = ["Worksheet data | Formula caches may be stale. No recalculation performed.",""]
    lines.extend(row.location+" | "+row.text for row in rows)
    return pdf("\n".join(lines))


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_AS, (256 << 20, 256 << 20))
    resource.setrlimit(resource.RLIMIT_CPU, (8, 9))
    maximum = int(sys.argv[1])
    resource.setrlimit(resource.RLIMIT_FSIZE, (maximum, maximum))
    with os.fdopen(int(sys.argv[2]), "wb") as destination, os.fdopen(int(sys.argv[4]), "rb") as source:
        destination.write(export(source))
