#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Makes the parts of the skins that nobody draws by hand. Needs Pillow.

- the icons that are only a word (TrueHD, DTS-HD, FLAC, PCM, 2.20), in the
  size of the ones next to them, and their entry at the end of "pixmaps"
- all pictures smaller without a loss, if oxipng is there (pip install pyoxipng)

There is only one size of each skin, for 1920x1080: DP_SkinScaler.py of the
plugin makes the others when the skin is loaded.
"""

from os import listdir, walk
from os.path import dirname, exists, join
from re import compile as reCompile

from PIL import Image, ImageDraw, ImageFont

try:
	from oxipng import StripChunks, optimize
except ImportError:
	optimize = None

PLUGIN = join(dirname(dirname(__file__)), "src", "DreamPlex")
SKINS = join(PLUGIN, "skins")
FONT = join(PLUGIN, "fonts", "OpenSans.ttf")

# new icon: the icon whose size it takes, the icon it stands behind in "pixmaps", the word
ICONS = (
	("audio-truehd", "audio-aac", "audio-opus", "TrueHD"),
	("audio-dtshd", "audio-aac", "audio-truehd", "DTS-HD"),
	("audio-flac", "audio-aac", "audio-dtshd", "FLAC"),
	("audio-pcm", "audio-aac", "audio-flac", "PCM"),
	("aspect-2.20", "aspect-2.35", "aspect-2.35", "2.20"),
)
MADE = ("BlackDon", "Blockbuster", "BlueLine", "Carousel", "Elegance", "Glass", "Plex_Experience", "Plexi", "YouPlex-Blue", "YouPlex-Green", "YouPlex-Purple", "YouPlex-Red")


class SkinMaker:
	def makeIcons(self):
		for skin in sorted(x for x in listdir(SKINS) if x.rpartition("_")[0] not in MADE):  # those have icons in other sizes
			icons = join(SKINS, skin, "icons")
			for name, like, x, text in ICONS:
				source = join(icons, f"{like}-fs8.png")
				if exists(source) and skin == "default_FHD":  # BlueMod uses these
					self.drawWord(Image.open(source).size, text).save(join(icons, f"{name}-fs8.png"), optimize=True)
			path = join(SKINS, skin, "skin.xml")
			content = self.read(path)
			for name, x, behind, x in ICONS:
				if f"/{name}-fs8.png" not in content:
					content = reCompile(rf'([^",]*/){behind}-fs8\.png(?=[",])').sub(rf"\g<0>,\g<1>{name}-fs8.png", content)
			self.write(path, content)

	def drawWord(self, size, text):
		# drawn larger and scaled down, small letters get clean edges that way
		width, height = size[0] * 4, size[1] * 4
		fontSize = int(height * 0.6)
		while True:
			font = ImageFont.truetype(FONT, fontSize)
			box = font.getbbox(text, stroke_width=fontSize // 28)
			if box[2] - box[0] <= width * 0.96:
				break
			fontSize -= 1
		image = Image.new("RGBA", (width, height), (255, 255, 255, 0))
		ImageDraw.Draw(image).text(((width - box[0] - box[2]) // 2, (height - box[1] - box[3]) // 2), text, font=font, fill="white", stroke_width=fontSize // 28)
		return image.resize(size, Image.LANCZOS)

	def squeeze(self, folder):
		"""A picture with a palette keeps it: as gray or RGBA the file can be
		smaller, but enigma2 needs four times the memory for it."""
		for path, x, names in walk(folder):
			for name in (x for x in names if x.endswith(".png")):
				source = join(path, name)
				hasPalette = Image.open(source).mode == "P"
				optimize(source, level=4, strip=StripChunks.safe(), grayscale_reduction=False, color_type_reduction=not hasPalette)

	def read(self, path):
		with open(path, encoding="utf-8") as handle:
			return handle.read()

	def write(self, path, content):
		with open(path, "w", encoding="utf-8", newline="\n") as handle:
			handle.write(content)


if __name__ == "__main__":
	maker = SkinMaker()
	maker.makeIcons()
	if optimize is not None:
		for name in listdir(SKINS):
			maker.squeeze(join(SKINS, name))
