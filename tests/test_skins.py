# -*- coding: utf-8 -*-
"""The skins of the package: readable lists and a picture for what the server names."""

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

from DreamPlex.DP_MediaFacts import mediaFacts  # noqa: E402
from DreamPlex.DP_View import DP_View  # noqa: E402

SKINS = os.path.join(helpers.REPO_ROOT, "src", "DreamPlex", "skins")
LISTS = {"config", "content", "entryList", "filelist", "menu", "listview"}


def luminance(color):
	parts = [int(color[-6:][x:x + 2], 16) / 255 for x in (0, 2, 4)]
	red, green, blue = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in parts]
	return 0.2126 * red + 0.7152 * green + 0.0722 * blue


class TestSkins(unittest.TestCase):
	def eachSkin(self):
		for name in sorted(os.listdir(SKINS)):
			yield name, parse(os.path.join(SKINS, name, "skin.xml")).getroot()

	def testSeeThroughGradients(self):
		"""enigma2 ignores "fill-opacity" on a gradient: the empty stars looked like the full ones."""
		for path in glob(os.path.join(SKINS, "*", "**", "*.svg"), recursive=True):
			with open(path, encoding="utf-8") as handle:
				self.assertNotRegex(handle.read(), r'fill="url[^>]*fill-opacity|fill-opacity[^>]*fill="url', path)

	def testTheAboutTextIsInFrontOfTheBackground(self):
		"""A ScrollLabel hands its zPosition on to the text in it and stays at 0 itself."""
		for name, root in self.eachSkin():
			screen = next(x for x in root.iter("screen") if x.get("name") == "DPS_About")
			for picture in screen.iter("ePixmap"):
				if picture.get("size") == "1920,1080":
					self.assertLess(int(picture.get("zPosition", 0)), 0, name)

	def testTheGroundOfTheWindowIsPaintedBelowThePicture(self):
		"""Without alphatest enigma2 takes a picture of the full size as opaque and leaves out what is below it: the screen before stayed there when the picture was not drawn."""
		for name, root in self.eachSkin():
			for screen in root.iter("screen"):
				for picture in screen.iter("ePixmap"):
					if picture.get("position") == "0,0" and picture.get("size") == "1920,1080":
						self.assertEqual((picture.get("alphatest"), picture.get("transparent") == "0"), ("blend", False), f"{name} {screen.get('name')}")

	def testTheFolderIsNotOnItsName(self):
		for name, root in self.eachSkin():
			widgets = {x.get("name"): x for x in next(x for x in root.iter("screen") if x.get("name") == "DPS_PathSelector").iter("widget")}
			places = [[int(y) for x in ("position", "size") for y in widgets[z].get(x).split(",")] for z in ("targetText", "target")]
			self.assertLessEqual(places[0][0] + places[0][2], places[1][0], name)
			self.assertIsNotNone(widgets["filelist"].get("selectionPixmap"), name)

	def testTheListsAreReadable(self):
		"""Against the dark ground, and the letters of the selected row against its bar."""
		dark = luminance("212121")
		for name, root in self.eachSkin():
			colors = {x.get("name"): x.get("value") for x in root.iter("color")}
			for screen in root.iter("screen"):
				for widget in screen.iter("widget"):
					if (widget.get("name") or widget.get("source")) in LISTS and widget.get("render") != "Pixmap" and widget.get("size") not in ("1,1", "1,0"):
						for attribute in ("foregroundColor", "foregroundColorSelected"):
							color = widget.get(attribute)
							self.assertIsNotNone(color, f"{name} {screen.get('name')}: without {attribute} the one of the box skin comes through")
							light, ground = luminance(colors.get(color, color)), dark
							bar = widget.get("selectionPixmap") if attribute == "foregroundColorSelected" else None
							if bar and bar.endswith(".svg"):
								ground = self.getBarLight(bar)
							contrast = (max(light, ground) + 0.05) / (min(light, ground) + 0.05)
							self.assertGreater(contrast, 3 if bar else 4.5, f"{name} {screen.get('name')} {attribute}")  # 3: enough for letters of this size

	def getBarLight(self, path):
		"""@return: the mean of the first and the last colour behind the text, thin lines at the edge are left out"""
		with open(os.path.join(helpers.REPO_ROOT, "src", "DreamPlex", path.split("/DreamPlex/", 1)[1]), encoding="utf-8") as handle:
			text = handle.read()
		colors = re.findall(r'stop-color="#(\w{6})"', text) or re.findall(r'rx="\d+" fill="#(\w{6})"', text) or re.findall(r'fill="#(\w{6})"', text)[:1]
		return sum(luminance(x) for x in colors) / len(colors)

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

	def testTheListComesBeforeItsPictures(self):
		"""The first widget of a source is the one that enigma2 asks for the chosen entry, OK did nothing with a picture there."""
		for name, skin in self.eachSkin():
			for screen in skin.iter("screen"):
				renderers = {}
				for widget in screen.iter("widget"):
					renderers.setdefault(widget.get("source"), []).append(widget.get("render"))
				wrong = [x for x, y in renderers.items() if x and "Listbox" in y and y[0] != "Listbox"]
				self.assertEqual(wrong, [], f"{name} {screen.get('name')}")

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
		tables = {"codec": mediaFacts.CODECS, "sound": mediaFacts.SOUNDS, "resolution": mediaFacts.RESOLUTIONS, "rated": mediaFacts.RATINGS, "aspect": dict(mediaFacts.ASPECTS)}
		some = {
			"codec": {"VC1": "vc1", "H264": "h264", "HEVC": "hevc", "VVC": "vvc", "MSMPEG4V3": "divx"},
			"sound": {"DCA": "dts", "AC3": "ac3", "MP2": "mp2", "EAC3-ATMOS": "eac3-atmos", "TRUEHD-ATMOS": "truehd-atmos", "DCA-X": "dtsx", "DCA-MA": "dtshd-ma", "DCA-HRA": "dtshd", "ALAC": "alac"},
			"resolution": {"1080": "1080", "SD": "sd", "2160": "4k", "8K": "8k", "4K-HDR": "4k-hdr", "4K-DV": "4k-dv", "1080-HLG": "1080-hlg"},
			"rated": {"PG-13": "pg13", "0": "fsk0", "18": "fsk18", "TV-MA": "tv-ma", "15": "15", "17": "17"},
			"aspect": {1.5: "4_3", 1.72: "1.66", 1.81: "16_9", 2.1: "1.85", 2.28: "2.20", 99: "2.35"},
		}
		for name, root in self.eachSkin():
			for widget in root.iter("widget"):
				kind = widget.get("name")
				if kind in tables and widget.get("pixmaps"):
					pictures = [re.sub(r".*/[a-z]+-(.*)\.svg$", r"\1", x) for x in widget.get("pixmaps").split(",")]
					self.assertGreater(len(pictures), max(tables[kind].values()), f"{name} {kind}")
					for key, picture in some[kind].items():
						self.assertEqual(pictures[tables[kind][key]], picture, f"{name} {kind} {key}")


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
	def shown(self, widget, method, count=30, **media):
		view = {"widget": Widget(count)}
		screen = type("View", (DP_View,), {"__init__": lambda x: None, "__getitem__": lambda x, name: view["widget"]})()
		screen.details = dict(media, mediaDataArr=[media])
		getattr(screen, method)()
		return view["widget"].number

	def testSound(self):
		sounds = mediaFacts.SOUNDS
		for codec, profile, name, key in (
			("dca", "", "", "DCA"), ("dca", "ma", "", "DCA-MA"), ("dca", "hra", "", "DCA-HRA"), ("dca", "ma", "Film.DTS-X.7.1.mkv", "DCA-X"), ("dca", "ma", "Film.DTS-HD.MA.5.1.x264.mkv", "DCA-MA"),
			("truehd", "", "", "TRUEHD"), ("truehd", "", "Film.TrueHD.Atmos.7.1.mkv", "TRUEHD-ATMOS"), ("eac3", "", "Film.DDP5.1.Atmos.mkv", "EAC3-ATMOS"), ("eac3", "", "Film.DDPA5.1.mkv", "EAC3-ATMOS"),
			("eac3", "", "Atmosphere.mkv", "EAC3"), ("ac3", "", "Film.Atmos.mkv", "AC3"), ("pcm_s16le", "", "", "PCM")):
			self.assertEqual(self.shown("sound", "handleSoundPixmaps", audioCodec=codec, audioProfile=profile, Parts=[{"file": f"/films/{name}"}]), sounds[key], f"{codec} {profile} {name}")
		for codec in ("cook", ""):
			self.assertIsNone(self.shown("sound", "handleSoundPixmaps", audioCodec=codec))

	def testTheRangeStandsInTheName(self):
		for name, expected in (
			("Film.2021.2160p.UHD.HDR10.mkv", "HDR"), ("Film 2021 (4K HDR).mkv", "HDR"), ("Film.HDR10+.mkv", "HDR10+"), ("Film.HDR10Plus.DV.mkv", "DV"), ("Film.Dolby.Vision.mkv", "DV"),
			("Film.HLG.ts", "HLG"), ("Film.2021.1080p.mkv", ""), ("Adventure.DVD.mkv", ""), ("C:\\Filme HDR\\Film.mkv", "")):
			self.assertEqual(mediaFacts.getRange({"Parts": [{"file": name}]}), expected, name)

	def testTheLineBelowTheTitle(self):
		media = {"videoResolution": "4k", "audioCodec": "eac3", "Parts": [{"file": "/f/Film.DV.Atmos.mkv"}]}
		self.assertEqual(mediaFacts.getText(media), ["4K", "DV", "DD+ Atmos"])
		self.assertEqual(mediaFacts.getText({"videoResolution": "1080", "audioCodec": "dca"}), ["1080p", "", "DTS"])
		self.assertEqual(mediaFacts.getText({}), ["", "", ""])

	def testAnOlderSkinHasFewer(self):
		self.assertIsNone(self.shown("sound", "handleSoundPixmaps", count=7, audioCodec="truehd"))

	def testAspect(self):
		for aspect, number in (("1.33", 0), ("1.66", 4), ("1.78", 1), ("1.85", 5), ("2.20", 3), ("2.35", 2), ("2.39", 2), ("", None)):
			self.assertEqual(self.shown("aspect", "handleAspectPixmaps", aspectRatio=aspect), number, aspect)

	def testRated(self):
		for rating, number in (("de/6", 6), ("6", 6), ("FSK 12", 7), ("de/0", 4), ("PG-13", 0), ("Not Rated", 5), ("gb/15", 25), ("TV-MA", 16), ("gb/12A", 18), ("X", None)):
			self.assertEqual(self.shown("rated", "handleRatedPixmaps", contentRating=rating), number, rating)

	def testVideo(self):
		self.assertEqual(self.shown("codec", "handleCodecPixmaps", videoCodec="hevc"), 4)
		self.assertEqual(self.shown("resolution", "handleResolutionPixmaps", videoResolution="4k"), 3)
		self.assertEqual(self.shown("resolution", "handleResolutionPixmaps", videoResolution="2160", Parts=[{"file": "/f/Film.HDR.mkv"}]), 8)
		self.assertEqual(self.shown("resolution", "handleResolutionPixmaps", videoResolution="720", Parts=[{"file": "/f/Film.HDR.mkv"}]), 1)


if __name__ == "__main__":
	unittest.main()
