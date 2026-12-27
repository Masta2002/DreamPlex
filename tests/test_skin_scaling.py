"""The skins are made for 1920x1080, enigma2 makes them fit the box."""

import os
import re
import sys
import unittest
from glob import glob
from unittest import mock
from xml.etree import ElementTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: E402

helpers.setup_environment()

from DreamPlex import DPH_Common  # noqa: E402

PLUGIN = os.path.join(helpers.REPO_ROOT, "src", "DreamPlex")
SKINS = os.path.join(PLUGIN, "skins")
PREFIX = "/usr/lib/enigma2/python/Plugins/Extensions/DreamPlex/"


class TestTheSkins(unittest.TestCase):
	def eachScreen(self):
		for name in sorted(os.listdir(SKINS)):
			for screen in ElementTree.parse(os.path.join(SKINS, name, "skin.xml")).getroot().iter("screen"):
				yield name, screen

	def getSize(self, path):
		with open(path.replace(PREFIX, PLUGIN + "/"), encoding="utf-8") as handle:
			return [float(x) for x in re.search(r'<svg\b[^>]*?\swidth="([\d.]+)"\s+height="([\d.]+)"', handle.read()).groups()]

	def testEachScreenSaysWhatItIsMadeFor(self):
		for name, screen in self.eachScreen():
			if screen.get("name").startswith("DPS_"):
				self.assertEqual(screen.get("resolution"), "1920,1080", f"{name} {screen.get('name')}")

	def testEachPictureIsScaled(self):
		"""enigma2 does so only when it is told to. RatingStars makes its picture itself."""
		for name, screen in self.eachScreen():
			for element in screen.iter():
				if (element.get("pixmap") or element.get("pixmaps") or element.get("name", "").startswith("btn_") and element.get("font") is None) and element.get("name") != "rating_stars":
					self.assertEqual(element.get("scale"), "1", f"{name} {screen.get('name')} {element.attrib}")

	def testWhatEnigma2CannotScale(self):
		"""It enlarges an SVG in a folder with this name, the size in the file is the one for 1280x720"""
		for name, screen in self.eachScreen():
			for element in screen.iter("widget"):
				for path in (element.get("selectionPixmap"), element.get("pointer", "").split(":")[0]):
					if path:
						self.assertRegex(path, r"/skin_default/[^/]+\.svg$", name)
				if element.get("selectionPixmap"):
					height = element.get("itemHeight") or re.search(r'"itemHeight": *(\d+)', element.find("convert").text)[1]
					self.assertGreaterEqual(self.getSize(element.get("selectionPixmap"))[1] * 1.5, int(height) - 1.01, f"{name} {screen.get('name')}")

	def testEachFileIsInThePackage(self):
		with open(os.path.join(PLUGIN, "..", "setup.py"), encoding="utf-8") as handle:
			patterns = [x for x in re.findall(r"'([^']+)'", handle.read()) if x.startswith("skins/")]
		packed = {os.path.normpath(y) for x in patterns for y in glob(os.path.join(PLUGIN, x))}
		found = {os.path.normpath(os.path.join(folder, x)) for folder, y, names in os.walk(SKINS) for x in names}
		self.assertEqual(sorted(found - packed), [])


class TestTheParams(unittest.TestCase):
	def scale(self, made, box):
		params = ElementTree.ElementTree(ElementTree.fromstring('<xml><screen name="a" width="816" height="460"/><movieView posterHeight="268" itemsPerPage="15" backdropVideoWidth="1920"><element xCoord="-51" yCoord="127" visible="True"/></movieView></xml>'))
		with mock.patch.object(DPH_Common, "skinResolution", made), mock.patch.object(DPH_Common, "getBoxResolution", lambda: box):
			DPH_Common.scaleSkinParams(params)
		return [x.get(y) for x, y in zip([*params.iter("screen")] * 2 + [*params.iter("movieView")] * 3 + [*params.iter("element")] * 2, ("width", "height", "posterHeight", "itemsPerPage", "backdropVideoWidth", "xCoord", "yCoord"))]

	def testTheSizeOfTheBox(self):
		self.assertEqual(self.scale("FHD", "HD"), ["544", "307", "179", "15", "1280", "-34", "85"])
		self.assertEqual(self.scale("FHD", "WQHD"), ["1088", "613", "357", "15", "2560", "-68", "169"])
		self.assertEqual(self.scale("HD", "FHD"), ["1224", "690", "402", "15", "2880", "-76", "190"])

	def testNothingToDo(self):
		for made in ("FHD", "None"):
			self.assertEqual(self.scale(made, "FHD"), ["816", "460", "268", "15", "1920", "-51", "127"])

	def testTheSignsInTheLists(self):
		with mock.patch.object(DPH_Common, "skinResolution", "FHD"), mock.patch.object(DPH_Common, "getBoxResolution", lambda: "HD"), mock.patch.object(DPH_Common, "loadSVG") as load:
			DPH_Common.loadPicture("seen.svg")
		self.assertAlmostEqual(load.call_args[0][4], 2 / 3)


if __name__ == "__main__":
	unittest.main()
