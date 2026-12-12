"""Append a normalized user-selected image to a Word or PowerPoint copy."""
from io import BytesIO
import os
import resource
import sys

from app.workers.office_render import preflight


def append(source, photo, destination, kind):
    from PIL import Image, ImageOps
    preflight(source, kind)
    with Image.open(photo, formats=["PNG","JPEG"]) as raw:
        if raw.width*raw.height>16000000 or raw.is_animated:
            raise ValueError
        raw.thumbnail((1600,1600))
        oriented = ImageOps.exif_transpose(raw)
        clean = Image.new("RGBA",oriented.size)
        clean.paste(oriented.convert("RGBA"))
        image = BytesIO()
        clean.save(image,format="PNG")
        if image.tell()>4<<20:
            raise ValueError
        image.seek(0)
    if kind=="docx":
        from docx import Document
        from docx.shared import Inches
        document = Document(source)
        section = document.sections[-1]
        width = (section.page_width or Inches(8.5))-(section.left_margin or Inches(1))-(section.right_margin or Inches(1))
        height = (section.page_height or Inches(11))-(section.top_margin or Inches(1))-(section.bottom_margin or Inches(1))
        scale = min(width/clean.width,height/clean.height)
        document.add_picture(image,width=int(clean.width*scale),height=int(clean.height*scale))
    elif kind=="pptx":
        from pptx import Presentation
        document = Presentation(source)
        layout = min(document.slide_layouts,key=lambda item:len(item.placeholders))
        slide = document.slides.add_slide(layout)
        scale = min(document.slide_width/clean.width,document.slide_height/clean.height)
        w,h = int(clean.width*scale),int(clean.height*scale)
        slide.shapes.add_picture(image,(document.slide_width-w)//2,(document.slide_height-h)//2,w,h)
    else:
        raise ValueError
    document.save(destination)


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_AS,(384<<20,384<<20))
    resource.setrlimit(resource.RLIMIT_CPU,(8,9))
    maximum = int(sys.argv[1])
    resource.setrlimit(resource.RLIMIT_FSIZE,(maximum,maximum))
    with os.fdopen(int(sys.argv[2]),"wb") as output, os.fdopen(int(sys.argv[4]),"rb") as doc, os.fdopen(int(sys.argv[5]),"rb") as picture:
        append(doc,picture,output,sys.argv[3])
