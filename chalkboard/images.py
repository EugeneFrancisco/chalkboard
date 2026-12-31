"""Read display dimensions and render the primary photo of a HEIF file."""
from io import BytesIO
import struct
import threading

from PIL import ExifTags, Image
from pillow_heif import register_heif_opener


register_heif_opener(thumbnails=False, depth_images=False, aux_images=False)
IMAGE_LIMIT = 32 * 1024 * 1024
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
               ".gif": "image/gif", ".webp": "image/webp", ".bmp": "image/bmp",
               ".heic": "image/heic", ".heif": "image/heif"}
_IMAGE_ERRORS = (OSError, ValueError, SyntaxError, EOFError, RuntimeError, struct.error, Image.DecompressionBombError)
# A single decoded phone photo can occupy hundreds of MiB.
_heif_lock = threading.Lock()


def display_size(stream):
    """Read the header without decoding pixels. HEIF already applies container rotation."""
    try:
        with Image.open(stream, formats=("PNG", "JPEG", "GIF", "WEBP", "BMP", "HEIF")) as image:
            if "exif" in image.info and image.getexif().get(ExifTags.Base.Orientation) in (5, 6, 7, 8):
                return image.height, image.width
            return image.size
    except _IMAGE_ERRORS:
        return None


def browser_image(path, data):
    mime = IMAGE_TYPES.get(path.suffix.lower(), "image/png")
    if mime not in ("image/heic", "image/heif"):
        return data, mime
    try:
        with _heif_lock, Image.open(BytesIO(data), formats=("HEIF",)) as photo:
            if photo.width * photo.height > 64_000_000:
                raise ValueError("HEIF preview exceeds 64 megapixels.")
            output = BytesIO()
            if photo.mode != "RGB":
                photo = photo.convert("RGB")
            photo.save(output, "JPEG", quality=92, icc_profile=photo.info.get("icc_profile"))
            return output.getvalue(), "image/jpeg"
    except _IMAGE_ERRORS as exc:
        raise ValueError("Could not decode the HEIF photo within the 64 megapixel limit.") from exc
