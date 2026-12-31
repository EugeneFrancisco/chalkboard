"""Read display dimensions and render the primary photo of a HEIF file."""
from functools import cache
from io import BytesIO
import struct
import threading


IMAGE_LIMIT = 32 * 1024 * 1024
_HEIF_TYPES = {".heic": "image/heic", ".heif": "image/heif"}
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
               ".gif": "image/gif", ".webp": "image/webp", ".bmp": "image/bmp",
               **_HEIF_TYPES}
_IMAGE_ERRORS = (OSError, ValueError, SyntaxError, EOFError, RuntimeError, struct.error)
# A single decoded phone photo can occupy hundreds of MiB.
_heif_lock = threading.Lock()


@cache
def _pillow(*, heif):
    # An editable checkout can update before its dependencies. Load codecs
    # only when needed, so a missing HEIF plugin also leaves JPEG sizing intact.
    try:
        from PIL import Image
        if heif:
            from pillow_heif import register_heif_opener
            register_heif_opener(thumbnails=False, depth_images=False, aux_images=False)
    except (ImportError, OSError):
        return None
    return Image


def display_size(path, stream):
    """Read the header without decoding pixels. HEIF already applies container rotation."""
    heif = path.suffix.lower() in _HEIF_TYPES
    Image = _pillow(heif=heif)
    if Image is None:
        return None
    formats = ("HEIF",) if heif else ("PNG", "JPEG", "GIF", "WEBP", "BMP")
    try:
        with Image.open(stream, formats=formats) as image:
            # EXIF orientation tag 274 swaps the displayed axes for values 5–8.
            if "exif" in image.info and image.getexif().get(274) in (5, 6, 7, 8):
                return image.height, image.width
            return image.size
    except (*_IMAGE_ERRORS, Image.DecompressionBombError):
        return None


def browser_image(path, data):
    suffix = path.suffix.lower()
    if suffix not in _HEIF_TYPES:
        return data, IMAGE_TYPES.get(suffix, "image/png")
    Image = _pillow(heif=True)
    if Image is None:
        raise ValueError("Install Pillow and pillow-heif in Chalkboard's Python environment and restart the viewer.")
    try:
        with _heif_lock, Image.open(BytesIO(data), formats=("HEIF",)) as photo:
            if photo.width * photo.height > 64_000_000:
                raise ValueError("HEIF preview exceeds 64 megapixels.")
            output = BytesIO()
            if photo.mode != "RGB":
                photo = photo.convert("RGB")
            photo.save(output, "JPEG", quality=92, icc_profile=photo.info.get("icc_profile"))
            return output.getvalue(), "image/jpeg"
    except (*_IMAGE_ERRORS, Image.DecompressionBombError) as exc:
        raise ValueError("Could not decode the HEIF photo within the 64 megapixel limit.") from exc
