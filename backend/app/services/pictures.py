"""Pictures from phones and from the office. Nothing that arrives is stored as it is."""

import warnings
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.errors import AppError

LARGEST_FILE = 8_000_000
LARGEST_SIDE = 1600
MOST_PIXELS = 50_000_000
KNOWN = ("JPEG", "PNG", "WEBP")
Image.MAX_IMAGE_PIXELS = MOST_PIXELS


def clean_picture(data: bytes, side: int = LARGEST_SIDE) -> bytes:
    """Reads the real type, turns the picture upright and paints it again. So hidden data, like the place of the photo, is gone."""
    if len(data) > LARGEST_FILE:
        raise AppError(413, "too_large", "This picture is larger than 8 MB. Please take a smaller one.", {"file": "At most 8 MB."})
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data), formats=KNOWN) as picture:
                upright = ImageOps.exif_transpose(picture).convert("RGBA")
    except (UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning, OSError, ValueError, SyntaxError) as error:
        raise AppError(422, "no_picture", "This is not a picture that we can read. Please use JPG, PNG or WebP.", {"file": "JPG, PNG or WebP."}) from error
    upright.thumbnail((side, side), Image.Resampling.LANCZOS)
    # Pictures of products often have no background. They get a white one.
    painted = Image.new("RGB", upright.size, "white")
    painted.paste(upright, mask=upright.getchannel("A"))
    out = BytesIO()
    painted.save(out, "WEBP", quality=80, method=4)
    return out.getvalue()
