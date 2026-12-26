# -*- coding: utf-8 -*-
"""The skins of the package: readable lists, the WQHD ones as made from the
FHD ones, and a picture for what the server names."""

import ast
import os
import re
import sys
import unittest
from glob import glob
from xml.etree.ElementTree import parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: E402

helpers.setup_environment()

from DreamPlex.DP_View import DP_View  # noqa: E402

SKINS = os.path.join(helpers.REPO_ROOT, "src", "DreamPlex", "skins")
MADE = ("Blockbuster", "Carousel", "Glass", "Plex_Experience", "Plexi", "YouPlex-Blue", "YouPlex-Green", "YouPlex-Purple", "YouPlex-Red")
LISTS = {"config", "content", "entryList", "filelist", "menu", "listview"}


def luminance(color):
	parts = [int(color[-6:][x:x + 2], 16) / 255 for x in (0, 2, 4)]
	red, green, blue = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in parts]
	return 0.2126 * red + 0.7152 * green + 0.0722 * blue


class TestSkins(unittest.TestCase):
	def eachSkin(self):
		for name in sorted(os.listdir(SKINS)):
			yield name, parse(os.path.join(SKINS, name, "skin.xml")).getroot()

	def testTheListsAreReadable(self):
		dark = luminance("212121")
		for name, root in self.eachSkin():
			colors = {x.get("name"): x.get("value") for x in root.iter("color")}
			for screen in root.iter("screen"):
				for widget in screen.iter("widget"):
					if (widget.get("name") or widget.get("source")) in LISTS and widget.get("render") != "Pixmap" and widget.get("size") not in ("1,1", "1,0"):
						for attribute in ("foregroundColor", "foregroundColorSelected"):
							color = widget.get(attribute)
							self.assertIsNotNone(color, f"{name} {screen.get('name')}: without {attribute} the one of the box skin comes through")
							contrast = (luminance(colors.get(color, color)) + 0.05) / (dark + 0.05)
							self.assertGreater(contrast, 4.5, f"{name} {screen.get('name')} {attribute}")

	def testWqhd(self):
		for name in ("default", "BlueMod") + MADE:
			small, large = (parse(os.path.join(SKINS, f"{name}_{x}", "skin.xml")).getroot() for x in ("FHD", "WQHD"))
			before, after = (list(x.iter()) for x in (small, large))
			self.assertEqual(len(before), len(after))
			for old, new in zip(before, after):
				self.assertEqual("center" in old.get("position", ""), "center" in new.get("position", ""))
				if "center," in old.get("position", "") and old.get("position") != "center,center":
					self.assertEqual(int(new.get("position").split(",")[1]), round(int(old.get("position").split(",")[1]) * 4 / 3), name)
				if old.get("size", "").replace(" ", "") == "1920,1080":
					self.assertEqual(new.get("size"), "2560,1440")
			for screen in large.iter("screen"):
				if screen.get("name").startswith("DPS_"):
					self.assertEqual(screen.get("resolution"), "2560,1440", "a box skin in FHD would have it enlarged once more")
			with open(os.path.join(SKINS, f"{name}_WQHD", "params"), encoding="utf-8") as handle:
				self.assertIn('resolution="WQHD"', handle.read())

	def testNothingPointsToAnotherResolution(self):
		for name in ["default_WQHD", "BlueMod_WQHD"] + [f"{x}_{y}" for x in MADE for y in ("HD", "WQHD")]:
			for part in ("skin.xml", "params"):
				with open(os.path.join(SKINS, name, part), encoding="utf-8") as handle:
					self.assertEqual({x for x in re.findall(r"skins/[\w-]+_(\w+)/", handle.read())}, {name.rpartition("_")[2]}, name)

	def testEveryPictureAndFontIsThere(self):
		"""Also those in the folder of another skin."""
		box = "/usr/lib/enigma2/python/Plugins/Extensions/DreamPlex/"
		for name in sorted(os.listdir(SKINS)):
			for part in ("skin.xml", "params"):
				with open(os.path.join(SKINS, name, part), encoding="utf-8") as handle:
					for path in set(re.findall(box + r"([^\",\s;]+\.\w+)", re.sub(r"<!--.*?-->", "", handle.read(), flags=re.S))):
						self.assertTrue(os.path.isfile(os.path.join(helpers.REPO_ROOT, "src", "DreamPlex", path)), f"{name}/{part}: {path}")

	def testEachSkinHasTheScreensOfTheDefaultOne(self):
		screens = {name: {x.get("name") for x in root.iter("screen") if x.get("name").startswith("DPS_")} for name, root in self.eachSkin()}
		for name, own in screens.items():
			self.assertEqual(own, screens["default_FHD"], name)

	def testTheCountersOfTheSyncAreNotOnItsMessages(self):
		for name, root in self.eachSkin():
			screen = next(x for x in root.iter("screen") if x.get("name") == "DPS_Syncer")
			boxes = {}
			for widget in screen.iter("widget"):
				if widget.get("name") in ("output", "progress"):
					left, top = (int(x) for x in widget.get("position").split(","))
					width, height = (int(x) for x in widget.get("size").split(","))
					boxes[widget.get("name")] = left, top, left + width, top + height
			output, progress = boxes["output"], boxes["progress"]
			overlap = [min(output[x + 2], progress[x + 2]) - max(output[x], progress[x]) for x in (0, 1)]
			self.assertLessEqual(min(overlap), 1, name)  # 1: from rounding

	def testEachWidgetHasItsComponent(self):
		"""One without it is an error in the log of the box, one with a wrong name is a missing key."""
		classes = {}
		for path in glob(os.path.join(helpers.REPO_ROOT, "src", "DreamPlex", "*.py")):
			with open(path, encoding="utf-8") as handle:
				for node in ast.walk(ast.parse(handle.read())):
					if isinstance(node, ast.ClassDef):
						keys = [x.slice for x in ast.walk(node) if isinstance(x, ast.Subscript) and isinstance(x.ctx, ast.Store) and ast.unparse(x.value) == "self"]
						classes[node.name] = {x.value for x in keys if isinstance(x, ast.Constant)}, [ast.unparse(x) for x in node.bases]
		classes.update(DPS_VideoPlayer=(set(), ["DP_Player"]), DPS_MusicPlayer=(set(), ["DP_Player"]), DPS_ViewList=(set(), ["DP_View"]), DPS_ViewBackdrop=(set(), ["DP_View"]))
		made = re.compile(r"[+-]?\d|L\d|Title|config|HelpWindow|hero[A-Z]\w+|(session|global)\..*")  # made in a loop or by enigma2

		def getNames(name):
			own, bases = classes.get(name, (set(), []))
			return own.union(*(getNames(x) for x in bases))

		for name, root in self.eachSkin():
			for screen in root.iter("screen"):
				if screen.get("name").startswith("DPS_"):
					self.assertIn(screen.get("name"), classes, name)
					widgets = {x.get("name") or x.get("source") for x in screen.iter("widget")}
					self.assertEqual({x for x in widgets - getNames(screen.get("name")) if not made.fullmatch(x)}, set(), f"{name} {screen.get('name')}")

	def testThePicturesAreAllThere(self):
		tables = {"codec": DP_View.CODEC_PIXMAPS, "sound": DP_View.SOUND_PIXMAPS, "resolution": DP_View.RESOLUTION_PIXMAPS, "rated": DP_View.RATED_PIXMAPS, "aspect": dict(DP_View.ASPECT_PIXMAPS)}
		for name, root in self.eachSkin():
			for widget in root.iter("widget"):
				if widget.get("name") in tables and widget.get("pixmaps"):
					self.assertGreater(len(widget.get("pixmaps").split(",")), max(tables[widget.get("name")].values()), f"{name} {widget.get('name')}")


class Widget(object):
	def __init__(self, count):
		self.pixmaps, self.number = [None] * count, None

	def setPixmapNum(self, number):
		self.number = number

	def show(self):
		pass

	def hide(self):
		self.number = None


class TestThePictures(unittest.TestCase):
	def shown(self, widget, method, count=20, **media):
		view = {"widget": Widget(count)}
		screen = type("View", (DP_View,), {"__init__": lambda x: None, "__getitem__": lambda x, name: view["widget"]})()
		screen.details = dict(media, mediaDataArr=[media])
		getattr(screen, method)()
		return view["widget"].number

	def testSound(self):
		for codec, profile, number in (("dca", "", 0), ("dca", "ma", 8), ("truehd", "", 7), ("ac3", "", 1), ("wma", "", None), ("", "", None)):
			self.assertEqual(self.shown("sound", "handleSoundPixmaps", audioCodec=codec, audioProfile=profile), number, codec)

	def testAnOlderSkinHasFewer(self):
		self.assertIsNone(self.shown("sound", "handleSoundPixmaps", count=7, audioCodec="truehd"))

	def testAspect(self):
		for aspect, number in (("1.33", 0), ("1.78", 1), ("1.85", 1), ("2.20", 3), ("2.35", 2), ("2.39", 2), ("", None)):
			self.assertEqual(self.shown("aspect", "handleAspectPixmaps", aspectRatio=aspect), number, aspect)

	def testRated(self):
		for rating, number in (("de/6", 6), ("6", 6), ("FSK 12", 7), ("de/0", 4), ("PG-13", 0), ("Not Rated", 5), ("gb/15", None)):
			self.assertEqual(self.shown("rated", "handleRatedPixmaps", contentRating=rating), number, rating)

	def testVideo(self):
		self.assertEqual(self.shown("codec", "handleCodecPixmaps", videoCodec="hevc"), 4)
		self.assertEqual(self.shown("resolution", "handleResolutionPixmaps", videoResolution="4k"), 3)


if __name__ == "__main__":
	unittest.main()
