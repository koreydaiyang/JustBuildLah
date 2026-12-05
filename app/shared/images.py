"""Upload sanitising: decode to prove the type, bound the size, strip metadata by
re-encoding onto a fresh canvas, and never trust the client's filename or MIME."""

from __future__ import annotations

import io

from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import get_settings

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


class ImageError(ValueError):
    """The upload is not an acceptable image (HTTP 422)."""


def _open(data: bytes, max_edge: int) -> Image.Image:
    """Check the container, then decode. The full decode is the proof that the bytes
    really are an image; verify() adds the PNG checksum pass, which decoding skips."""
    settings = get_settings()
    if not data:
        raise ImageError("The file is empty.")
    if len(data) > settings.max_upload_bytes:
        raise ImageError(f"Each image must be {settings.max_upload_bytes // (1024 * 1024)} MB or smaller.")
    try:
        probe = Image.open(io.BytesIO(data))
        if probe.format not in ALLOWED_FORMATS:
            raise ImageError("Use a JPEG, PNG or WebP image.")
        width, height = probe.size
        if width < 16 or height < 16:
            raise ImageError("The image is too small.")
        if width * height > settings.max_image_pixels:
            raise ImageError("The image has too many pixels. Use a smaller photo.")
        probe.verify()  # cheap: no pixels are decoded here
        image = Image.open(io.BytesIO(data))  # verify() leaves the first handle unusable
        if image.format == "JPEG":
            # Let the JPEG decoder skip detail we are about to throw away: a 12 MP phone
            # photo is decoded at half or a quarter scale, never below the target size.
            image.draft("RGB", (max_edge, max_edge))
        if getattr(image, "is_animated", False):
            image.seek(0)
        image.load()
        return image
    except ImageError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError, SyntaxError):
        raise ImageError("That file is not a readable JPEG, PNG or WebP image.") from None


def read_upload(upload) -> bytes:
    """Read an UploadFile, at most one byte past the limit, so an oversized file is
    never fully buffered here."""
    limit = get_settings().max_upload_bytes
    data = upload.file.read(limit + 1)
    if len(data) > limit:
        raise ImageError(f"Each image must be {limit // (1024 * 1024)} MB or smaller.")
    return data


def _flatten(image: Image.Image, max_edge: int) -> Image.Image:
    """Apply EXIF rotation, shrink, and paint onto a brand-new white RGB canvas.
    The new canvas carries no EXIF, ICC, GPS or text chunks from the upload."""
    image = ImageOps.exif_transpose(image) or image
    image.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
    rgba = image.convert("RGBA")
    canvas = Image.new("RGB", rgba.size, (255, 255, 255))
    canvas.paste(rgba, mask=rgba.getchannel("A"))
    return canvas


def sanitize_photo(data: bytes) -> tuple[bytes, str, str]:
    """Home photo -> clean JPEG. Returns (bytes, extension, mime)."""
    max_edge = get_settings().max_image_edge
    canvas = _flatten(_open(data, max_edge), max_edge)
    out = io.BytesIO()
    canvas.save(out, format="JPEG", quality=88)
    return out.getvalue(), "jpg", "image/jpeg"


def sanitize_drawing(data: bytes) -> tuple[bytes, str, str]:
    """Doodle -> clean PNG on white. Rejects a blank canvas before any model call."""
    canvas = _flatten(_open(data, 1024), 1024)
    low, high = canvas.convert("L").getextrema()
    if high - low < 8:
        raise ImageError("The drawing looks empty. Draw something first, or pick the sample guide.")
    out = io.BytesIO()
    canvas.save(out, format="PNG", compress_level=6)  # optimize=True costs several times more for a few percent
    return out.getvalue(), "png", "image/png"


def normalize_generated(data: bytes) -> bytes:
    """Validate an image returned by the model by decoding it, then re-encode as PNG
    (keeping transparency if the model produced any)."""
    try:
        image = Image.open(io.BytesIO(data))
        if image.format not in ALLOWED_FORMATS:
            raise ImageError("Unsupported generated image type.")
        image.load()
    except ImageError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError, SyntaxError):
        raise ImageError("The generated image could not be decoded.") from None
    image.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
    rgba = image.convert("RGBA")
    clean = Image.new("RGBA", rgba.size, (0, 0, 0, 0))
    clean.paste(rgba)
    out = io.BytesIO()
    clean.save(out, format="PNG", compress_level=6)
    return out.getvalue()
