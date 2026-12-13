from __future__ import annotations

import warnings
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError
from PIL.Image import DecompressionBombError, DecompressionBombWarning


@dataclass(frozen=True)
class ProcessedImage:
    content_type: str
    width: int
    height: int
    derivatives: dict[str, bytes]


class InvalidImageError(ValueError):
    pass


_CONTENT_TYPES_BY_FORMAT = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
}
MAX_IMAGE_PIXELS = 16_000_000
MAX_IMAGE_DIMENSION = 8192
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS


def _validate_dimensions(image: Image.Image) -> None:
    width, height = image.size
    if (
        width <= 0
        or height <= 0
        or width > MAX_IMAGE_DIMENSION
        or height > MAX_IMAGE_DIMENSION
        or width * height > MAX_IMAGE_PIXELS
    ):
        raise InvalidImageError("image dimensions are too large")


def _webp_bytes(frame: Image.Image) -> bytes:
    output = BytesIO()
    if frame.mode != "RGB":
        frame = frame.convert("RGB")
    frame.save(output, format="WEBP", quality=86, method=6)
    return output.getvalue()


def _derivatives(image: Image.Image, context: str) -> dict[str, bytes]:
    if context in {"user_avatar", "page_avatar"}:
        if image.format == "JPEG":
            image.draft(None, (512, 512))
        return {
            f"avatar_{size}": _webp_bytes(
                ImageOps.fit(image, (size, size), method=Image.Resampling.LANCZOS)
            )
            for size in (512, 256)
        }
    if context in {"post_image", "event_poster"}:
        # Pillow computes the exact aspect ratio before asking libjpeg for
        # a reduced decode. Keep some headroom for the final Lanczos pass.
        gap = 1.25 if image.format == "JPEG" else 2.0
        image.thumbnail((1280, 1280), Image.Resampling.LANCZOS, reducing_gap=gap)
        large = _webp_bytes(image)
        image.thumbnail((480, 480), Image.Resampling.LANCZOS)
        return {"post_1280": large, "post_480": _webp_bytes(image)}
    raise InvalidImageError("unsupported media asset context")


def process_image(path: Path, declared_content_type: str, context: str) -> ProcessedImage:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", DecompressionBombWarning)
            with Image.open(path) as image:
                _validate_dimensions(image)
                width, height = image.size
                content_type = _CONTENT_TYPES_BY_FORMAT.get(image.format or "")
                if content_type is None:
                    raise InvalidImageError("unsupported image format")
                if content_type != declared_content_type:
                    raise InvalidImageError("declared content type does not match image bytes")
                derivatives = _derivatives(image, context)
    except (DecompressionBombError, DecompressionBombWarning) as exc:
        raise InvalidImageError("image dimensions are too large") from exc
    except (UnidentifiedImageError, OSError) as exc:
        raise InvalidImageError("invalid image bytes") from exc

    return ProcessedImage(content_type, width, height, derivatives)
