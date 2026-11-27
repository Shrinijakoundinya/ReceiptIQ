import io
from PIL import Image, ImageDraw, ImageFont
import pypdf


def create_synthetic_image(
    text: str = "RECEIPT\nSTORE 123\nTOTAL 15.50",
    format: str = "JPEG",
    size: tuple[int, int] = (600, 800),
    rotation_angle: int = 0,
    blank: bool = False,
) -> bytes:
    """Generate a clean synthetic receipt image with rendered text."""
    image = Image.new("RGB", size, color=(255, 255, 255))
    draw = ImageDraw.Draw(image)

    if not blank:
        # Draw some receipt-like content
        lines = text.split("\n")
        y = 50
        for line in lines:
            draw.text((40, y), line, fill=(0, 0, 0))
            y += 40

    if rotation_angle != 0:
        image = image.rotate(rotation_angle, expand=True, fillcolor=(255, 255, 255))

    buf = io.BytesIO()
    image.save(buf, format=format)
    return buf.getvalue()


def create_synthetic_pdf(text: str = "SAMPLE RECEIPT INVOICE\nTOTAL: $42.00") -> bytes:
    """Generate a minimal valid single-page PDF document."""
    # Create an image first, then save as PDF via Pillow
    img = Image.new("RGB", (600, 800), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((50, 50), text, fill=(0, 0, 0))

    buf = io.BytesIO()
    img.save(buf, format="PDF")
    return buf.getvalue()


def create_corrupt_image() -> bytes:
    """JPEG header followed by garbage bytes."""
    return b"\xFF\xD8\xFF\xE0\x00\x10JFIF" + b"\x00" * 20 + b"INVALID_GARBAGE_PAYLOAD"


def create_spoofed_file() -> bytes:
    """Plain ASCII text masquerading as an image."""
    return b"This is just plain text content masquerading as a receipt.jpg image file."
