from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/Library/Fonts/Arial.ttf",
    "C:/Windows/Fonts/arial.ttf",
)

BILL = [
    "DEMO DATA - SPECIMEN, NOT A REAL BILL",
    "PASCHIMANCHAL VIDYUT VITRAN NIGAM LTD",
    "ELECTRICITY BILL",
    "Consumer Name: MOHD SALIM",
    "Address: H No 12, Peetal Basti, Lajpat Nagar",
    "Moradabad, Uttar Pradesh 244001",
    "Bill Date: 05/12/2026    Due Date: 20/12/2026",
    "Units consumed: 210 kWh    Sanctioned load: 2 kW",
    "Amount payable: Rs. 1,640.00",
]

SALES = [
    "DEMO DATA - SPECIMEN",
    "SALES REGISTER  FY 2025-26",
    "Salim Brass Works, Moradabad",
    "Invoice No   Party Name          Amount",
    "KS-101       Jaipur Crafts       2,40,000",
    "KS-102       Delhi Home Decor    3,10,500",
    "Grand Total  Rs. 18,40,500.00",
]

RENT = [
    "DEMO DATA - SPECIMEN",
    "RENT AGREEMENT",
    "This agreement is made between the landlord Shri Anil Gupta",
    "and the tenant Mohd Salim for the premises below.",
    "Premises: Shop 4, Gali Peetal, Moradabad 244001",
    "Monthly rent: Rs. 6,500",
    "Period: 01/04/2026 valid till 31/03/2027",
]

CHEQUE = [
    "DEMO DATA - SPECIMEN, CANCELLED",
    "STATE BANK OF INDIA  Moradabad Main Branch",
    "IFSC: SBIN0000684",
    "A/c No: 30481234567",
    "Pay ________________________ CANCELLED",
]


def _font(size: int) -> ImageFont.ImageFont:
    for candidate in FONT_CANDIDATES:
        if Path(candidate).is_file():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default(size=size)


def render_page(lines: list[str], *, width: int = 1700, size: int = 40, angle: float = 0.0) -> Image.Image:
    font = _font(size)
    height = 160 + len(lines) * int(size * 1.8)
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    for index, line in enumerate(lines):
        draw.text((90, 80 + index * int(size * 1.8)), line, fill=(20, 20, 20), font=font)
    if angle:
        image = image.rotate(angle, expand=True, fillcolor="white")
    return image


def png_bytes(lines: list[str], **kwargs) -> bytes:
    buffer = io.BytesIO()
    render_page(lines, **kwargs).save(buffer, format="PNG")
    return buffer.getvalue()


def jpeg_bytes(lines: list[str], **kwargs) -> bytes:
    buffer = io.BytesIO()
    render_page(lines, **kwargs).save(buffer, format="JPEG", quality=85)
    return buffer.getvalue()
