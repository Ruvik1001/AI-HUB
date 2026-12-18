"""Build a lightweight SysForge wordmark PNG for pptx embedding (no cairo)."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).with_name("sysforge-logo.png")
W, H = 520, 120
img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# Brand blues from sysforge.ru CSS
BLUE = (1, 136, 254, 255)  # #0188FE
CYAN = (120, 210, 255, 255)  # #78D2FF
WHITE = (255, 255, 255, 255)

# Geometric mark inspired by site logo proportions
d.polygon([(8, 10), (8, 110), (28, 98), (28, 58), (48, 70), (48, 42), (28, 30), (28, 22)], fill=BLUE)
d.polygon([(52, 38), (72, 50), (72, 78), (52, 90), (52, 62)], fill=CYAN)

try:
    font = ImageFont.truetype("arial.ttf", 54)
    font_sm = ImageFont.truetype("arial.ttf", 18)
except OSError:
    font = ImageFont.load_default()
    font_sm = font

d.text((92, 28), "SysForge", fill=WHITE, font=font)
d.text((94, 88), "digital solutions", fill=CYAN, font=font_sm)
img.save(OUT, "PNG")
print("wrote", OUT, OUT.stat().st_size)
