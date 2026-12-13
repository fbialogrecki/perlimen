from io import BytesIO
from pathlib import Path

import pytest
from media.images import InvalidImageError, process_image
from PIL import Image, JpegImagePlugin


def test_process_image_rejects_more_than_sixteen_million_pixels(tmp_path: Path) -> None:
    path = tmp_path / "large.png"
    Image.new("1", (5_000, 4_000)).save(path, format="PNG")

    with pytest.raises(InvalidImageError, match="image dimensions are too large"):
        process_image(path, "image/png", "post_image")


def test_process_image_resizes_before_rgb_conversion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "large.png"
    Image.new("RGBA", (2_000, 1_000), color=(20, 40, 60, 255)).save(path, format="PNG")
    converted_sizes: list[tuple[int, int]] = []
    original_convert = Image.Image.convert

    def record_convert(image: Image.Image, *args: object, **kwargs: object) -> Image.Image:
        mode = args[0] if args else kwargs.get("mode")
        if mode == "RGB":
            converted_sizes.append(image.size)
        return original_convert(image, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Image.Image, "convert", record_convert)

    processed = process_image(path, "image/png", "post_image")

    assert set(processed.derivatives) == {"post_1280", "post_480"}
    assert converted_sizes
    assert (2_000, 1_000) not in converted_sizes
    assert max(width * height for width, height in converted_sizes) <= 1280 * 1280


@pytest.mark.parametrize(
    ("context", "expected", "decode_size"),
    [
        ("event_poster", {"post_1280": (1280, 960), "post_480": (480, 360)}, (2304, 1728)),
        ("page_avatar", {"avatar_512": (512, 512), "avatar_256": (256, 256)}, (1152, 864)),
    ],
)
def test_large_jpeg_decodes_at_reduced_resolution(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    context: str,
    expected: dict[str, tuple[int, int]],
    decode_size: tuple[int, int],
) -> None:
    path = tmp_path / "large.jpg"
    Image.new("RGB", (4608, 3456), color=(200, 80, 10)).save(path)
    decoded: list[tuple[int, int]] = []
    load = JpegImagePlugin.JpegImageFile.load

    def track_load(image: JpegImagePlugin.JpegImageFile) -> object:
        decoded.append(image.size)
        return load(image)

    monkeypatch.setattr(JpegImagePlugin.JpegImageFile, "load", track_load)
    processed = process_image(path, "image/jpeg", context)
    assert (processed.width, processed.height) == (4608, 3456)
    assert decoded and decoded[0] == decode_size
    assert (4608, 3456) not in decoded
    assert set(processed.derivatives) == set(expected)
    for name, data in processed.derivatives.items():
        with Image.open(BytesIO(data)) as frame:
            assert frame.size == expected[name]
            assert frame.format == "WEBP"


def test_oversize_jpeg_cannot_bypass_limits_by_drafting(tmp_path: Path) -> None:
    path = tmp_path / "oversize.jpg"
    Image.new("L", (5000, 3300)).save(path)
    with pytest.raises(InvalidImageError, match="dimensions are too large"):
        process_image(path, "image/jpeg", "user_avatar")
