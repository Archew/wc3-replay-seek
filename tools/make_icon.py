"""Generate assets/icon.ico and assets/icon.png (original artwork: pink rounded tile, clock ring, fast-forward arrows)."""
import os
from PIL import Image, ImageDraw, ImageFilter

S = 1024
here = os.path.dirname(os.path.abspath(__file__))
out = os.path.join(here, "..", "assets")
os.makedirs(out, exist_ok=True)

img = Image.new("RGBA", (S, S), (0, 0, 0, 0))

# gradient tile
grad = Image.new("RGBA", (S, S))
gd = ImageDraw.Draw(grad)
top, bot = (255, 122, 184), (190, 40, 120)
for y in range(S):
    t = y / (S - 1)
    gd.line([(0, y), (S, y)], fill=tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)) + (255,))
mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle([40, 40, S - 40, S - 40], radius=220, fill=255)
img.paste(grad, (0, 0), mask)

d = ImageDraw.Draw(img)
# soft highlight on the upper half
hl = Image.new("RGBA", (S, S), (0, 0, 0, 0))
ImageDraw.Draw(hl).ellipse([-200, -520, S + 200, 470], fill=(255, 255, 255, 46))
img = Image.alpha_composite(img, Image.composite(hl, Image.new("RGBA", (S, S)), mask))
d = ImageDraw.Draw(img)

# clock ring with a gap at the top-right (motion)
c, r, w = S // 2, 330, 58
d.arc([c - r, c - r, c + r, c + r], start=-40, end=280, fill=(255, 255, 255, 255), width=w)
# small tick at 12 o'clock
d.rounded_rectangle([c - 18, c - r + 70, c + 18, c - r + 150], radius=18, fill=(255, 255, 255, 235))

# fast-forward double triangle, centred
def tri(x0, h):
    return [(x0, c - h), (x0 + h * 1.05, c), (x0, c + h)]
h = 150
d.polygon(tri(c - 175, h), fill=(255, 255, 255, 255))
d.polygon(tri(c - 15, h), fill=(255, 255, 255, 255))

# subtle drop shadow under the glyphs
img = img.filter(ImageFilter.SMOOTH)
img.save(os.path.join(out, "icon.png"))
img.save(os.path.join(out, "icon.ico"), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("written to", os.path.abspath(out))
