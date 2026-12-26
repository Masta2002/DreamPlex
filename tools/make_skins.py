#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Makes the parts of the skins that nobody draws by hand. Needs Pillow and numpy.

- the icons that are only a word (TrueHD, DTS-HD, FLAC, PCM, 2.20), in the
  size of the ones next to them, and their entry at the end of "pixmaps"
- the WQHD skins out of the FHD ones, at 4/3, and HD ones at 2/3 for those
  that have none drawn by hand

- all pictures smaller without a loss, if oxipng is there (pip install pyoxipng)

Run it after a change to an FHD skin. Do not edit the folders it makes.
"""

from concurrent.futures import ProcessPoolExecutor
from os import listdir, makedirs, walk
from os.path import basename, dirname, exists, isdir, join
from re import compile as reCompile
from shutil import copyfile, rmtree
from xml.etree.ElementTree import fromstring

from numpy import array, array_split, asarray, bincount, concatenate, unique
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
MADE = ("Blockbuster", "Carousel", "Glass", "Plex_Experience", "Plexi", "YouPlex-Blue", "YouPlex-Green", "YouPlex-Purple", "YouPlex-Red")  # HD and WQHD
WQHD = ("default", "BlueMod") + MADE
WIDTHS = {"HD": 1280, "WQHD": 2560}


class SkinMaker:
	def makeIcons(self):
		for skin in sorted(x for x in listdir(SKINS) if x.rpartition("_")[0] not in MADE):  # those have icons in other sizes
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

	def __init__(self):
		self.resolution, self.width = "WQHD", 2560

	def make(self, name, resolution):
		self.resolution, self.width = resolution, WIDTHS[resolution]
		source, target = join(SKINS, f"{name}_FHD"), join(SKINS, f"{name}_{resolution}")
		if isdir(target):
			rmtree(target)
		makedirs(target)
		skin = self.read(join(source, "skin.xml"))
		skin = self.scaleSkin(skin)
		size = f"{self.width},{self.width * 9 // 16}"
		skin = reCompile(rf'(<screen name="DPS_[^>]*?size="{size}")').sub(rf'\1 resolution="{size}"', skin)
		skin = self.useFolders(skin)
		fromstring(skin)
		self.write(join(target, "skin.xml"), skin)
		params = self.useFolders(self.scaleParams(self.read(join(source, "params"))))
		fromstring(params)
		self.write(join(target, "params"), params)
		self.copyPictures(source, target)
		if resolution == "HD":
			self.copyDefault(target)

	def scale(self, value):
		return str(round(int(value) * self.width / 1920))

	def scalePair(self, match):
		return f"{match[1]}{self.scale(match[2])}{match[3]}{self.scale(match[4])}"

	def scaleOne(self, match):
		return f"{match[1]}{self.scale(match[2])}"

	def scaleSkin(self, content):
		for pattern in (r'(\s(?:position|size|shadowOffset)=")(-?\d+)(\s*,\s*)(-?\d+)', r'(\b(?:pos|size)\s*=\s*\(\s*)(-?\d+)(\s*,\s*)(-?\d+)'):
			content = reCompile(pattern).sub(self.scalePair, content)
		for pattern in (r'(\sfont="[^";]*;\s*)(\d+)', r'(gFont\("[^"]*",\s*)(\d+)', r'(\s(?:itemHeight|scrollbarWidth)=")(\d+)', r'("itemHeight":\s*)(\d+)', r'(\sposition="center\s*,\s*)(-?\d+)', r'(\sposition=")(-?\d+)(?=\s*,\s*center)'):
			content = reCompile(pattern).sub(self.scaleOne, content)
		return content

	def scaleParams(self, content):
		# without backdropVideoWidth/Height "FHD" the window of the backdrop would stay small
		return reCompile(r'(\s(?:[a-zA-Z]*[hH]eight|[a-zA-Z]*[wW]idth|xCoord|yCoord)=")(-?\d+)').sub(self.scaleOne, content).replace('resolution="FHD"', f'resolution="{self.resolution}"')

	def useFolders(self, content):
		return reCompile(rf"/skins/({'|'.join(WQHD)})_FHD/").sub(rf"/skins/\1_{self.resolution}/", content)

	def copyDefault(self, target):
		"""There is no default_HD, and the names in the old one for HD are others: its own ones."""
		pattern = reCompile(r"/skins/default_HD/([\w./-]+)")
		for part in ("skin.xml", "params"):
			content = self.read(join(target, part))
			for name in sorted(set(pattern.findall(content))):
				makedirs(dirname(join(target, name)), exist_ok=True)
				self.scalePicture(join(SKINS, "default_FHD", name), join(target, name))
			self.write(join(target, part), pattern.sub(rf"/skins/{basename(target)}/\1", content))

	def copyPictures(self, source, target):
		for name in sorted(listdir(source)):
			path = join(source, name)
			if isdir(path):
				makedirs(join(target, name))
				self.copyPictures(path, join(target, name))
			elif name.endswith((".png", ".jpg")):
				self.scalePicture(path, join(target, name))

	def scalePicture(self, source, target):
		image = Image.open(source)
		size = tuple(max(1, round(x * self.width / 1920)) for x in image.size)
		if image.size == (1, 1):
			copyfile(source, target)
		elif target.endswith(".jpg"):
			image.resize(size, Image.LANCZOS).save(target, quality=90, subsampling=0)
		else:
			# palette pictures with alpha: through RGBA, back to a palette of the same kind
			scaled = image.convert("RGBA").resize(size, Image.LANCZOS)
			if image.mode == "P":
				scaled = self.usePalette(scaled, image.convert("RGBA"))
			scaled.save(target, optimize=True)

	def usePalette(self, scaled, original):
		"""The colors of the original and the most frequent new ones. The
		quantizers of Pillow that know alpha leave steps in dark gradients."""
		pixels, places = unique(asarray(scaled).reshape(-1, 4), axis=0, return_inverse=True)
		colors, counts = unique(asarray(original).reshape(-1, 4), axis=0, return_counts=True)
		colors = colors[(-counts).argsort()][:256]
		order = pixels[(-bincount(places.ravel())).argsort()]
		known = set(map(tuple, colors.tolist()))
		colors = array(colors.tolist() + [x for x in order.tolist() if tuple(x) not in known][:256 - len(colors)])
		nearest = concatenate([self.getNearest(x, colors) for x in array_split(pixels, len(pixels) // 4000 + 1)])
		result = Image.fromarray(nearest[places.ravel()].astype("uint8").reshape(scaled.size[::-1]), "L")
		result.putpalette(colors.astype("uint8").tobytes(), "RGBA")
		return result

	def getNearest(self, pixels, colors):
		# a color that nobody sees through its alpha does not count
		first, second = ((x[:, :3] * (x[:, 3:] / 255), x[:, 3:]) for x in (pixels.astype(float), colors.astype(float)))
		return sum(((x[:, None] - y[None]) ** 2).sum(axis=2) for x, y in zip(first, second)).argmin(axis=1)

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
	jobs = [(x, "WQHD") for x in WQHD] + [(x, "HD") for x in MADE]
	with ProcessPoolExecutor(min(6, len(jobs))) as pool:
		for x in [pool.submit(maker.make, *x) for x in jobs]:
			x.result()
		if optimize is not None:
			for x in [pool.submit(maker.squeeze, join(SKINS, x)) for x in listdir(SKINS)]:
				x.result()
