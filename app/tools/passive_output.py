"""Produce small, non-executable markup and data downloads."""
from html import escape
from html.parser import HTMLParser
import re
from xml.etree import ElementTree

from app.core.structured_worker import records


class StaticHTML(HTMLParser):
    tags = frozenset(("html head title body main article section header footer h1 h2 h3 h4 h5 h6 p "
                      "blockquote pre code strong em b i ul ol li table thead tbody tfoot tr th td br hr div span").split())

    def __init__(self):
        super().__init__()
        self.parts = ['<!doctype html><meta charset="utf-8">']

    def handle_starttag(self, tag, attrs):
        if tag not in self.tags or attrs:
            raise ValueError("Only plain formatting tags are supported")
        self.parts.append(f"<{tag}>")

    def handle_endtag(self, tag):
        if tag not in self.tags:
            raise ValueError
        self.parts.append(f"</{tag}>")

    def handle_data(self, data):
        self.parts.append(escape(data))


def render(kind, content):
    if kind == "html":
        parser = StaticHTML()
        parser.feed(content)
        parser.close()
        return "".join(parser.parts).encode()
    if kind == "xml":
        if re.search(r"<!\s*(?:DOCTYPE|ENTITY)|<\?(?!xml\s)",content,re.I):
            raise ValueError("Unsupported XML instruction")
        try:
            root = ElementTree.fromstring(content)
        except ElementTree.ParseError as exc:
            raise ValueError("Invalid XML") from exc
        if any("}" in node.tag or node.tag.lower() in {"svg","html","script","style"}
               or any("}" in attr or attr.lower().startswith("on") for attr in node.attrib)
               for node in root.iter()):
            raise ValueError("Choose plain XML data")
        return ElementTree.tostring(root,encoding="utf-8",xml_declaration=True)
    import yaml
    try:
        list(records(content,kind))
    except (yaml.YAMLError,TypeError,OverflowError) as exc:
        raise ValueError("Use plain YAML without tags or aliases") from exc
    return content.encode("utf-8")
