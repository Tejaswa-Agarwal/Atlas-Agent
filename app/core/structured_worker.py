"""Extract inert structured text in a resource-bounded child."""
from html.parser import HTMLParser
import json
import os
import re
import resource
import sys
from xml.etree import ElementTree


def mapping(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def leaves(data, path="$", depth=0):
    if depth > 48 or len(path)>512:
        raise ValueError
    if isinstance(data, (dict,list)) and data:
        for key, value in (data.items() if isinstance(data,dict) else enumerate(data)):
            yield from leaves(value, path+"["+json.dumps(key,ensure_ascii=False)+"]",depth+1)
    else:
        yield path, json.dumps(data,ensure_ascii=False,allow_nan=False)


def elements(node, path="", depth=0):
    if depth>48:
        raise ValueError
    path += "/"+node.tag
    if len(path)>512:
        raise ValueError
    for name,value in node.attrib.items():
        yield path+"/@"+name,value
    if node.text:
        yield path,node.text
    for number, child in enumerate(node,1):
        yield from elements(child,path+f"[child {number}]",depth+1)
        if child.tail:
            yield path,child.tail


class HTML(HTMLParser):
    hidden = {"script","style","template","noscript","iframe"}
    headings = {"h1","h2","h3","h4","h5","h6","title"}

    def __init__(self):
        super().__init__()
        self.skip = []
        self.heading = "HTML"
        self.title = None
        self.sections = []

    def handle_starttag(self, tag, attrs):
        if tag in self.hidden:
            self.skip.append(tag)
        elif not self.skip and tag in self.headings:
            self.title = []

    def handle_endtag(self, tag):
        if self.skip:
            if tag == self.skip[-1]:
                self.skip.pop()
        elif tag in self.headings and self.title is not None:
            title = " ".join(self.title)
            self.heading = title[:120] or "HTML"
            self.sections.append((self.heading,title))
            self.title = None

    def handle_data(self, data):
        if not self.skip and data.strip():
            if self.title is None:
                self.sections.append((self.heading, data))
            else:
                self.title.append(data.strip())


def records(text, kind):
    if kind == "json":
        return leaves(json.loads(text,object_pairs_hook=mapping))
    if kind in ("yaml","yml"):
        import yaml
        class Loader(yaml.SafeLoader):
            def compose_node(self, parent, index):
                if self.check_event(yaml.AliasEvent):
                    raise ValueError
                return super().compose_node(parent,index)

            def construct_mapping(self,node,deep=False):
                return mapping(self.construct_pairs(node,deep=True))
        return leaves(yaml.load(text,Loader=Loader))
    if kind=="xml":
        if re.search(r"<!\s*(DOCTYPE|ENTITY)", text,re.I):
            raise ValueError
        return elements(ElementTree.fromstring(text))
    if kind=="md":
        def sections():
            location = "Markdown"
            for line in text.splitlines():
                if re.match(r"^#{1,6}\s+",line):
                    location = line.lstrip("# ").strip()[:120] or location
                yield location,line
        return sections()
    parser = HTML()
    parser.feed(text)
    parser.close()
    return parser.sections


def project(stream, kind, budget):
    raw = stream.read(4*1024*1024+1)
    if len(raw)>4*1024*1024:
        raise ValueError
    result = []
    for path,value in records(raw.decode("utf-8-sig"),kind):
        value = value.replace("\x00","").strip()
        if len(path)>512:
            raise ValueError
        for start in range(0,len(value),4000):
            if budget<=0 or len(result)>=512:
                return result,True
            chunk = value[start:start+4000]
            result.append((path,chunk[:budget]))
            budget -= len(chunk)
            if budget<0:
                return result,True
    return result,False


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_AS,(192 << 20,192 << 20))
    resource.setrlimit(resource.RLIMIT_CPU,(4,5))
    with os.fdopen(int(sys.argv[1]),"rb") as stream:
        print(json.dumps(project(stream,sys.argv[2],int(sys.argv[3]))))
