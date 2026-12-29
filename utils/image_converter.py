import logging

from PIL import Image, ImageOps

_logger = logging.getLogger(__name__)

MAX_SIDE = 1000


def to_webp(source):
    """
    Converts an image to Webp and shrinks it, so its longest side is at most MAX_SIDE.
    The source is deleted, or replaced when it already is a .webp file.

    Args:
        source (pathlib.Path): Path to source image

    Returns:
        destination (pathlib.Path): Path to new image
    """

    destination = source.with_suffix(".webp")
    try:
        with Image.open(source) as original:
            image = ImageOps.exif_transpose(original)
        image.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
        image.save(destination, format="webp", quality=80, method=6)
    except Exception:
        source.unlink()
        raise

    if source != destination:
        source.unlink()

    return destination
