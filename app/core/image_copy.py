"""Create a bounded, metadata-free PNG or JPEG copy in a short-lived process."""
import os
import resource
import sys


def resize(source, destination, edge, jpeg):
    from PIL import Image, ImageOps
    with Image.open(source, formats=["PNG","JPEG"]) as raw:
        if raw.is_animated or raw.width*raw.height>16000000:
            raise ValueError
        raw.thumbnail((edge,edge),Image.Resampling.LANCZOS)
        with ImageOps.exif_transpose(raw) as oriented:
            pixels = oriented.convert("RGBA")
            if jpeg:
                clean = Image.new("RGB",pixels.size,"white")
                clean.paste(pixels,mask=pixels.getchannel("A"))
                clean.save(destination,"JPEG",quality=90)
            else:
                clean = Image.new("RGBA",pixels.size)
                clean.paste(pixels)
                clean.save(destination,"PNG")


if __name__=="__main__":
    resource.setrlimit(resource.RLIMIT_AS,(384<<20,384<<20))
    resource.setrlimit(resource.RLIMIT_CPU,(8,9))
    maximum = int(sys.argv[1])
    resource.setrlimit(resource.RLIMIT_FSIZE,(maximum,maximum))
    edge,kind = sys.argv[3].split(":")
    with os.fdopen(int(sys.argv[2]),"wb") as output, os.fdopen(int(sys.argv[4]),"rb") as source:
        resize(source,output,int(edge),kind=="jpeg")
