"""A skin of the plugin next to the one of the box."""

import os
import re
import sys
import tempfile
import unittest
from shutil import rmtree
from unittest import mock
from xml.etree import ElementTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: E402

helpers.setup_environment()

from DreamPlex import DP_SkinLoader  # noqa: E402

SKINS = os.path.join(helpers.REPO_ROOT, "src", "DreamPlex", "skins")
PLUGIN = os.path.join(helpers.REPO_ROOT, "src", "DreamPlex")
BOX_COLORS = {"background": "box", "white": "box white"}  # of the box


class TestSkinLoader(unittest.TestCase):
	def setUp(self):
		self.colors, self.screens = {}, {}
		self.reloadBoxSkin()
		for name, value in (("colors", self.colors), ("domScreens", self.screens), ("loadSkin", self.loadSkin), ("_", lambda x: x.upper())):
			patch = mock.patch.object(DP_SkinLoader, name, value)
			patch.start()
			self.addCleanup(patch.stop)
		self.loader = DP_SkinLoader.SkinLoader()

	def reloadBoxSkin(self):
		self.colors.clear()
		self.colors.update(BOX_COLORS)
		self.screens.clear()
		self.clock = (ElementTree.fromstring('<screen name="clockpanel"/>'), "box/")
		self.screens["clockpanel"] = self.clock

	def loadSkin(self, path):  # as enigma2 does
		root = ElementTree.parse(path).getroot()
		for color in root.findall("colors/color"):
			self.colors[color.get("name")] = color.get("value")
		for screen in root.findall("screen"):
			self.screens[screen.get("name")] = (screen, f"{os.path.dirname(path)}/")

	def load(self, name, skinResolution="FHD", boxResolution="FHD"):
		self.loader.load(os.path.join(SKINS, name, "skin.xml"), skinResolution, boxResolution)

	def testTheBoxKeepsItsColorsAndPanels(self):
		for name in sorted(os.listdir(SKINS)):
			self.load(name)
			self.assertEqual({x: self.colors[x] for x in BOX_COLORS}, BOX_COLORS, name)
			self.assertIs(self.screens["clockpanel"], self.clock, name)
			self.assertEqual({x for x in self.screens if not x.startswith(("DPS_", "DreamPlex"))}, {"clockpanel"}, name)

	def testEveryColorAndPanelIsFound(self):
		for name in sorted(os.listdir(SKINS)):
			self.load(name)
			for screen, x in self.loader.screens.values():
				for element in screen.iter():
					for attribute, value in element.items():
						if "Color" in attribute:
							for color in value.split(","):
								self.assertTrue(color.startswith("#") or (color in self.colors and color not in BOX_COLORS), f"{name} {screen.get('name')} {attribute}={color}")
					if element.tag == "panel":
						self.assertIn(element.get("name"), self.loader.screens, name)

	def testTheBoxChangedItsSkin(self):
		self.assertFalse(self.loader.isLoaded())
		self.load("default_FHD")
		self.assertTrue(self.loader.isLoaded())
		self.reloadBoxSkin()
		self.assertFalse(self.loader.isLoaded())
		self.load("default_FHD")
		self.assertTrue(self.loader.isLoaded())

	def testNothingIsLeftOfTheOldSkin(self):
		self.load("default_FHD")
		old = set(self.loader.screens)
		self.load("YouPlex-Red_FHD")
		self.assertFalse((old - set(self.loader.screens)) & set(self.screens))

	def testASkinForAnotherResolutionIsScaled(self):
		folder = tempfile.mkdtemp()
		self.addCleanup(rmtree, folder)
		path = os.path.join(folder, "skin.xml")
		with open(path, "w", encoding="utf-8") as handle:
			handle.write('<skin><screen name="DPS_Server"/><screen name="DPS_About" resolution="1280,720"/></skin>')
		self.loader.load(path, "FHD", "WQHD")
		self.assertEqual(self.screens["DPS_Server"][0].get("resolution"), "1920,1080")
		self.assertEqual(self.screens["DPS_About"][0].get("resolution"), "1280,720")
		self.loader.load(path, "FHD", "FHD")
		self.assertIsNone(self.screens["DPS_Server"][0].get("resolution"))

	def testTheTextsAreTranslated(self):
		"""enigma2 looks for them in its own catalogue only"""
		for name in sorted(os.listdir(SKINS)):
			self.load(name)
			for screen, x in self.loader.screens.values():
				for label in screen.iter("eLabel"):
					text = label.get("text", "")
					self.assertEqual(text, text.upper(), name)

	def testTheScreensInTheCode(self):
		"""OpenViX knows only the older names of these attributes, openATV both"""
		for name in sorted(x for x in os.listdir(PLUGIN) if x.endswith(".py")):
			with open(os.path.join(PLUGIN, name), encoding="utf-8") as handle:
				self.assertEqual(re.findall(r'\b(?:horizontalAlignment|verticalAlignment|alphaTest|wrap)="', handle.read()), [], name)


if __name__ == "__main__":
	unittest.main()
