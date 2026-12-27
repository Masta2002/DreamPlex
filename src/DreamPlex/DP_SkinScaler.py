"""
DreamPlex Plugin by DonDavici, 2012
and jbleyel 2021

Original -> https://github.com/oe-alliance/DreamPlex
Fork -> https://github.com/oe-alliance/DreamPlex

DreamPlex Plugin is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 2 of the License, or
(at your option) any later version.

DreamPlex Plugin is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
"""
from importlib.util import find_spec
from os import makedirs, stat
from os.path import basename, dirname, isfile, join
from re import compile as reCompile
from shutil import rmtree

from skin import getSkinFactor, parameters

from . import __version__
from .__common__ import printl2 as printl


class SkinScaler:
	"""Makes a skin fit the resolution of the box when it is drawn for another
	one, so the package needs each skin only once. The copy is in the memory and
	made again after a restart of the receiver.

	positions, sizes, fonts: other numbers, also in the templates of the lists,
	where enigma2 does not scale itself
	SVG: another width and height, enigma2 draws it sharp in any size
	small pictures: scaled here, as enigma2 does not scale those in lists and bars
	large pictures: enigma2 scales them while it draws, that costs no time here"""

	FOLDER = "/tmp/dreamplex-skin"
	WIDTHS = {"HD": 1280, "FHD": 1920, "WQHD": 2560}
	LARGE = 500000  # pixels
	PAIRS = [reCompile(x) for x in (
		r'(\s(?:position|size|shadowOffset)=")(-?\d+)(\s*,\s*)(-?\d+)',
		r'(\b(?:pos|size)\s*=\s*\(\s*)(-?\d+)(\s*,\s*)(-?\d+)',
		r'(\spointer="[^":]+:)(\d+)(,)(\d+)',
	)]
	NUMBERS = [reCompile(x) for x in (
		r'(\sfont="[^";]*;\s*)(\d+)',
		r'(gFont\("[^"]*",\s*)(\d+)',
		r'(\s(?:itemHeight|scrollbarWidth)=")(\d+)',
		r'("itemHeight":\s*)(\d+)',
		r'(\sposition="center\s*,\s*)(-?\d+)',
		r'(\sposition=")(-?\d+)(?=\s*,\s*center)',
	)]
	PARAMS = reCompile(r'(\s(?:[a-zA-Z]*[hH]eight|[a-zA-Z]*[wW]idth|xCoord|yCoord)=")(-?\d+)')
	RESOLUTION = reCompile(r'(<skinParams\b[^>]*\sresolution=")(\w+)')
	SCREEN = reCompile(r'(<screen\b[^>]*\sname="DPS_[^>]*?)(\s?/?>)')
	PICTURE = reCompile(r'"([^":]+\.(?:png|jpg|svg)(?:\s*,\s*[^":]+\.(?:png|jpg|svg))*)(?=[":])')
	ELEMENT = reCompile(r'<(?:ePixmap|widget)\b[^>]*\spixmaps?="[^>]*>')
	SVG_SIZE = reCompile(r'(<svg\b[^>]*?\swidth=")([\d.]+)("\s+height=")([\d.]+)')

	def __init__(self):
		self.factor = 1

	def getFiles(self, files, resolution):
		"""@param files: skin file, params file
		@return: the same, or those of a copy in the size of the box"""
		result = files
		try:
			params = self.read(files[1])
			found = self.RESOLUTION.search(params)
			made = found[2] if found else None
			svgFactor = self.getSvgFactor()
			if made in self.WIDTHS and (made != resolution or svgFactor != 1):
				result = self.getCopy(files, params, made, resolution, svgFactor)
		except (OSError, ValueError) as error:  # no such skin, not UTF-8, or the memory is full
			printl(f"{files[0]} is not scaled: {error}", self, "E")
		return result

	def getCopy(self, files, params, made, resolution, svgFactor):
		isOwn = dirname(files[0]) == dirname(files[1])  # a skin of the box without params gets those of another skin
		folder = join(self.FOLDER, f"{basename(dirname(files[0]))}_{resolution}")
		copy = join(folder, "skin.xml") if isOwn else files[0], join(folder, "params")
		done = join(folder, "done")
		stamp = f"{__version__} {svgFactor} {find_spec('PIL') is not None} {[stat(x).st_mtime for x in files]}"
		if not isfile(done) or self.read(done) != stamp:
			self.factor = self.WIDTHS[resolution] / self.WIDTHS[made]
			rmtree(self.FOLDER, ignore_errors=True)
			makedirs(folder)
			skin = self.scaleSkin(self.read(files[0]), resolution) if isOwn else ""
			params = self.RESOLUTION.sub(rf"\g<1>{resolution}", self.PARAMS.sub(self.scaleNumber, params))
			# scale="0" forbids enigma2 to do it
			fixed = {y for x in self.ELEMENT.findall(skin) if ' scale="0"' in x for y in self.getPictures(x)}
			pictures = self.scalePictures(self.getPictures(skin) | self.getPictures(params), folder, svgFactor, fixed)
			if isOwn:
				self.write(copy[0], self.ELEMENT.sub(lambda x: self.useScale(x[0], pictures), skin), pictures)
			self.write(copy[1], params, pictures)
			self.write(done, stamp)
		return copy

	def getSvgFactor(self):
		"""A skin of the box can order that enigma2 enlarges every SVG."""
		return getSkinFactor() if str(parameters.get("AutoscaleSVG", -1)) == "1" else 1

	def scaleNumber(self, match):
		return f"{match[1]}{round(int(match[2]) * self.factor)}"

	def scalePair(self, match):
		return f"{match[1]}{round(int(match[2]) * self.factor)}{match[3]}{round(int(match[4]) * self.factor)}"

	def scaleSkin(self, content, resolution):
		for pattern in self.PAIRS:
			content = pattern.sub(self.scalePair, content)
		for pattern in self.NUMBERS:
			content = pattern.sub(self.scaleNumber, content)
		width = self.WIDTHS[resolution]
		return self.SCREEN.sub(lambda x: x[0] if " resolution=" in x[1] else f'{x[1]} resolution="{width},{width * 9 // 16}"{x[2]}', content)

	def getPictures(self, content):
		return {x.strip() for match in self.PICTURE.finditer(content) for x in match[1].split(",")}

	def scalePictures(self, names, folder, svgFactor, fixed=()):
		"""@param fixed: those that are scaled here, however large they are
		@return: the names of the copies, None for a picture enigma2 scales"""
		try:
			from PIL import Image  # only needed here, and not on every box
		except ImportError:
			Image = None
			printl("without python3-pillow the pictures in lists keep their size", self, "W")
		pictures = {}
		for number, name in enumerate(sorted(x for x in names if isfile(x))):
			target = join(folder, f"{number}-{basename(name)}")
			if name.endswith(".svg"):
				self.scaleSvg(name, target, svgFactor)
				pictures[name] = target
			elif self.factor != 1:
				pictures[name] = target if Image and self.scalePicture(Image, name, target, name in fixed) else None
		return pictures

	def scaleSvg(self, source, target, svgFactor):
		def setSize(match):
			width, height = (max(1, round(float(x) * self.factor)) / svgFactor for x in (match[2], match[4]))
			return f"{match[1]}{width:g}{match[3]}{height:g}"

		self.write(target, self.SVG_SIZE.sub(setSize, self.read(source), count=1))

	def scalePicture(self, Image, source, target, isFixed):
		"""@return: False for a large one, enigma2 scales it"""
		isScaled = False
		try:
			with Image.open(source) as image:
				if isFixed or image.width * image.height < self.LARGE:
					size = tuple(max(1, round(x * self.factor)) for x in image.size)
					if source.endswith(".jpg"):
						image.convert("RGB").resize(size, Image.LANCZOS).save(target, quality=90, subsampling=0)
					else:
						image.convert("RGBA").resize(size, Image.LANCZOS).save(target, compress_level=1)
					isScaled = True
		except (OSError, ValueError, SyntaxError) as error:  # that is what Pillow says to a damaged one
			printl(f"{source}: {error}", self, "W")
		return isScaled

	def useScale(self, element, pictures):
		names = self.getPictures(element)
		if any(x in pictures and pictures[x] is None for x in names) and " scale=" not in element and 'render="Progress"' not in element:
			element = element.replace(" ", ' scale="1" ', 1)
		return element

	def read(self, path):
		with open(path, encoding="utf-8") as handle:
			return handle.read()

	def write(self, path, content, pictures=None):
		if pictures:
			content = self.PICTURE.sub(lambda x: '"' + ",".join(pictures.get(y.strip()) or y.strip() for y in x[1].split(",")), content)
		with open(path, "w", encoding="utf-8") as handle:
			handle.write(content)


skinScaler = SkinScaler()
