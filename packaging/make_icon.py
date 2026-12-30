"""Draws packaging/icon.png (the app icon). Only needed when changing the design."""
from pathlib import Path

from PIL import Image, ImageDraw

S = 1024
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle((40, 40, S - 40, S - 40), 200, fill="#14171c")
green, white, blue = "#5adc6e", "#ffffff", "#2f6fed"
# lifter at the bottom of a squat, side view
ear, shoulder, hip, knee, ankle, toe = (600, 250), (560, 380), (370, 600), (640, 610), (530, 830), (690, 830)
for a, b in ((shoulder, hip), (hip, knee), (knee, ankle), (ankle, toe)):
    d.line((a, b), fill=green, width=44)
for y in range(200, 860, 70):                       # mid-foot plumb line
    d.line(((585, y), (585, y + 36)), fill=blue, width=14)
d.ellipse((ear[0] - 62, ear[1] - 62, ear[0] + 62, ear[1] + 62), fill=white)
d.ellipse((shoulder[0] - 105, shoulder[1] - 105, shoulder[0] + 105, shoulder[1] + 105), outline=blue, width=30)
for x, y in (shoulder, hip, knee, ankle, toe):
    d.ellipse((x - 36, y - 36, x + 36, y + 36), fill=white)
img.resize((512, 512), Image.LANCZOS).save(Path(__file__).with_name("icon.png"))
