#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Makes the parts of the skins that nobody draws by hand. Needs Pillow.

- the icons that are only a word (TrueHD, DTS-HD, FLAC, PCM, 2.20), in the
  size of the ones next to them, and their entry at the end of "pixmaps"
- default_WQHD and BlueMod_WQHD out of the FHD ones, at 4/3

Run it after a change to an FHD skin. Do not edit the WQHD folders.
"""

from os import listdir, makedirs
from os.path import dirname, exists, isdir, join
from re import compile as reCompile
from shutil import copyfile, rmtree
from xml.etree.ElementTree import fromstring

from PIL import Image, ImageDraw, ImageFont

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
WQHD = ("default", "BlueMod")


class SkinMaker:
	def makeIcons(self):
		for skin in sorted(listdir(SKINS)):
			icons = join(SKINS, skin, "icons")
			for name, like, x, text in ICONS:
				source = join(icons, f"{like}-fs8.png")
				if exists(source) and skin in ("default", "default_FHD"):  # BlueMod uses these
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

	def makeWqhd(self, name):
		source, target = join(SKINS, f"{name}_FHD"), join(SKINS, f"{name}_WQHD")
		if isdir(target):
			rmtree(target)
		makedirs(target)
		skin = self.read(join(source, "skin.xml"))
		main, mark, summaries = skin.partition('<screen name="DreamPlexPlayerSummary"')  # the display keeps its size
		main = self.scaleSkin(main)
		main = reCompile(r'(<screen name="DPS_[^>]*?size="2560,1440")').sub(r'\1 resolution="2560,1440"', main)
		skin = self.useFolders(main + mark + summaries)
		fromstring(skin)
		self.write(join(target, "skin.xml"), skin)
		params = self.useFolders(self.scaleParams(self.read(join(source, "params"))))
		fromstring(params)
		self.write(join(target, "params"), params)
		self.copyPictures(source, target)

	def scale(self, value):
		return str(round(int(value) * 4 / 3))

	def scalePair(self, match):
		return f"{match[1]}{self.scale(match[2])}{match[3]}{self.scale(match[4])}"

	def scaleOne(self, match):
		return f"{match[1]}{self.scale(match[2])}"

	def scaleSkin(self, content):
		for pattern in (r'(\s(?:position|size|shadowOffset)=")(-?\d+)(\s*,\s*)(-?\d+)', r'(\b(?:pos|size)\s*=\s*\(\s*)(-?\d+)(\s*,\s*)(-?\d+)'):
			content = reCompile(pattern).sub(self.scalePair, content)
		for pattern in (r'(\sfont="[^";]*;\s*)(\d+)', r'(gFont\("[^"]*",\s*)(\d+)', r'(\s(?:itemHeight|scrollbarWidth)=")(\d+)', r'("itemHeight":\s*)(\d+)'):
			content = reCompile(pattern).sub(self.scaleOne, content)
		return content

	def scaleParams(self, content):
		# without backdropVideoWidth/Height "FHD" the window of the backdrop would stay small
		return reCompile(r'(\s(?:[a-zA-Z]*[hH]eight|[a-zA-Z]*[wW]idth|xCoord|yCoord)=")(-?\d+)').sub(self.scaleOne, content).replace('resolution="FHD"', 'resolution="WQHD"')

	def useFolders(self, content):
		return reCompile(rf"/skins/({'|'.join(WQHD)})_FHD/").sub(r"/skins/\1_WQHD/", content)

	def copyPictures(self, source, target):
		for name in sorted(listdir(source)):
			path = join(source, name)
			if isdir(path):
				makedirs(join(target, name))
				self.copyPictures(path, join(target, name))
			elif name.endswith(".png"):
				self.scalePicture(path, join(target, name))

	def scalePicture(self, source, target):
		image = Image.open(source)
		size = tuple(max(1, round(x * 4 / 3)) for x in image.size)
		if image.size == (1, 1):
			copyfile(source, target)
		else:
			# palette pictures with alpha: through RGBA, back to a palette of the same kind
			scaled = image.convert("RGBA").resize(size, Image.LANCZOS)
			if image.mode == "P":
				scaled = scaled.quantize(256, method=Image.Quantize.FASTOCTREE)
			scaled.save(target, optimize=True)

	def read(self, path):
		with open(path, encoding="utf-8") as handle:
			return handle.read()

	def write(self, path, content):
		with open(path, "w", encoding="utf-8", newline="\n") as handle:
			handle.write(content)


if __name__ == "__main__":
	maker = SkinMaker()
	maker.makeIcons()
	for x in WQHD:
		maker.makeWqhd(x)
