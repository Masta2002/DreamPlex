"""
DreamPlex Plugin by DonDavici, 2012
and jbleyel 2021

Original -> https://github.com/oe-alliance/DreamPlex
Fork -> https://github.com/oe-alliance/DreamPlex

Some of the code is from other plugins:
all credits to the coders :-)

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
from os.path import join
from re import compile as reCompile

from enigma import loadSVG

from Components.Pixmap import Pixmap
from Tools.Directories import resolveFilename, SCOPE_PLUGINS

from .DPH_Common import printl2 as printl


class KeyStrip:
	"""
	The keys that do something on a screen besides the coloured ones, as small
	pictures side by side at the right end of a place in the skin.
	"""

	FOLDER = resolveFilename(SCOPE_PLUGINS, "Extensions/DreamPlex/skins/default_FHD/icons")
	PATH = "/tmp/dreamplex-keys.svg"
	ORDER = ("groups", "ok", "play", "menu", "info", "video", "audio", "text", "exit", "digits", "scroll", "channel")  # the last one stands beside the numbers of the levels
	HEIGHT, GAP = 40, 9  # as the pictures were drawn
	PICTURE = reCompile(r'<svg [^>]*viewBox="0 0 (\d+) \d+">(.*)</svg>')

	def __init__(self):
		self.pictures = {}

	def getPicture(self, name):
		"""@return: width and shapes"""
		if name not in self.pictures:
			with open(join(self.FOLDER, f"key-{name}.svg"), encoding="utf-8") as handle:
				width, shapes = self.PICTURE.search(handle.read()).groups()
			self.pictures[name] = int(width), shapes
		return self.pictures[name]

	def getSvg(self, names, width, height):
		pictures = [self.getPicture(x) for x in self.ORDER if x in names]
		total = sum(x[0] + self.GAP for x in pictures) - self.GAP
		factor = min(height / self.HEIGHT, width / max(1, total))
		left, top, parts = width - total * factor, (height - self.HEIGHT * factor) / 2, []
		for wide, shapes in pictures:
			parts.append(f'<g transform="translate({left:.2f} {top:.2f}) scale({factor:.4f})">{shapes}</g>')
			left += (wide + self.GAP) * factor
		return f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">{"".join(parts)}</svg>'

	def load(self, names, width, height):
		picture = None
		try:
			with open(self.PATH, "w", encoding="utf-8") as handle:
				handle.write(self.getSvg(names, width, height))
			picture = loadSVG(self.PATH, 0)  # 0: not from the memory of enigma2, see DP_Shade.py
		except OSError as e:
			printl(f"no keys: {e}", self, "W")
		return picture


keyStrip = KeyStrip()


class ShowsKeys:
	"""
	For skinners: "keys" (Pixmap, alphatest="blend"), a place in the bottom line
	for the pictures of the keys, they stand at its right end.
	"""

	footerKeys = ("ok", "exit")
	keysOnScreen = None

	def initKeys(self):
		self["keys"] = Pixmap()
		self.onLayoutFinish.append(self.showKeys)

	def getFooterKeys(self):
		"""@return: names of KeyStrip.ORDER, what does something now"""
		return self.footerKeys

	def showKeys(self):
		instance = self["keys"].instance
		names = tuple(self.getFooterKeys())
		if instance is not None and names != self.keysOnScreen:  # a skin may do without
			size = instance.size()
			picture = keyStrip.load(names, size.width(), size.height()) if size.width() > 0 else None
			if picture is not None:
				self.keysOnScreen = names
				instance.setPixmap(picture)
