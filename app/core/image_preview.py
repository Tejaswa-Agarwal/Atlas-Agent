"""Optional local vision derivative. The uploaded source remains immutable."""
from importlib.util import find_spec
from io import BytesIO

MAX_PIXELS = 16_000_000


class ImagePreparationError(Exception):
    pass


def available():
    return find_spec("PIL") is not None


def prepare(file, max_bytes):
    from PIL import Image, ImageOps

    try:
        with Image.open(file, formats=["PNG", "JPEG"]) as source:
            if source.width * source.height > MAX_PIXELS:
                raise ImagePreparationError("Image exceeds the 16 megapixel processing limit")
            # Draft can reduce JPEG decode memory before applying the display orientation.
            source.draft("RGB", (1600, 1600))
            with ImageOps.exif_transpose(source) as oriented:
                oriented.thumbnail((1600, 1600))
                if "A" in oriented.getbands() or "transparency" in oriented.info:
                    rgba = oriented.convert("RGBA")
                    result = Image.new("RGB", oriented.size, "white")
                    result.paste(rgba, mask=rgba.getchannel("A"))
                    rgba.close()
                else:
                    result = oriented.convert("RGB")
                with result:
                    for quality in (85, 72, 55, 40):
                        buffer = BytesIO()
                        result.save(buffer, "JPEG", quality=quality)
                        if buffer.tell() <= max_bytes:
                            return buffer.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ImagePreparationError("Atlas could not prepare this PNG or JPEG for model analysis") from exc
    raise ImagePreparationError("Atlas could not fit the prepared image within the model limit")
