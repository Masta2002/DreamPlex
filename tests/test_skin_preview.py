# -*- coding: utf-8 -*-
"""The preview of the skins: a sketch from the files of each one, the skin in use stays as it is."""
import os
import sys
import unittest
from unittest import mock
from xml.etree.ElementTree import fromstring

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: E402

helpers.setup_environment()

import DreamPlex.DP_SkinPreview as module  # noqa: E402

SOURCE = os.path.join(helpers.REPO_ROOT, "src", "DreamPlex")
BOX = "/usr/lib/enigma2/python/Plugins/Extensions/DreamPlex/"
NAMES = sorted(x[:-4] for x in os.listdir(os.path.join(SOURCE, "skins")))
realOpen = open


def here(path):
	return os.path.join(SOURCE, path[len(BOX):]) if str(path).startswith(BOX) else path


class _Case(unittest.TestCase):

	def setUp(self):
		for patch in (
			mock.patch.object(module.environment, "getSkinFiles", lambda name: tuple(os.path.join(SOURCE, "skins", f"{name}_FHD", x) for x in ("skin.xml", "params"))),
			mock.patch.object(module.environment, "checkSkin", lambda name: None),
			mock.patch.object(module, "exists", lambda path: os.path.exists(here(path))),
			mock.patch.object(module, "open", lambda path, *args, **kwargs: realOpen(here(path), *args, **kwargs), create=True),
		):
			patch.start()
			self.addCleanup(patch.stop)


class TestTheSketch(_Case):

	def test_every_skin(self):
		for name in NAMES:
			sketch = module.SkinSketch(name)
			svg = sketch.getSvg(960, 540)
			fromstring(svg)  # well formed
			self.assertNotIn("<text", svg)  # the box draws no letters of an SVG
			texts = [x[1] for x in sketch.texts]
			self.assertGreaterEqual(len([x for x in texts if x in sketch.ROWS]), 9, name)  # eight rows and the title
			self.assertLessEqual(len(texts), module.DPS_SkinPreview.TEXTS, name)
			for (left, top, width, height), text, family, size, color, x in sketch.texts:
				self.assertRegex(color, r"^#[0-9a-fA-F]{8}$", name)
				self.assertTrue(0 <= left < left + width <= 1920 and 0 <= top < top + height <= 1080 and 10 < size < 90, f"{name} {text}")
				self.assertIn(family, sketch.fonts, name)
			ids = module.reCompile(r'\bid="([^"]+)"').findall(svg)
			self.assertEqual(len(ids), len(set(ids)), name)
			self.assertLessEqual(set(module.reCompile(r"url\(#([^)]+)\)").findall(svg)), set(ids), name)

	def test_a_large_picture_has_a_small_one(self):
		"""Without it the preview would show the TV where the skin has a picture."""
		for name in NAMES:
			root = module.ElementTree.parse(module.environment.getSkinFiles(name)[0]).getroot()
			screen = next(x for x in root.iter("screen") if x.get("name") == "DPS_ViewList")
			hasPicture = any(x.get("size") == "1920,1080" and not x.get("pixmap").endswith(".svg") for x in screen.iter("ePixmap"))
			self.assertEqual(module.SkinSketch(name).picture is not None, hasPicture, name)

	def test_colors(self):
		sketch = module.SkinSketch("Glass")
		self.assertEqual([sketch.getColor(x) for x in ("#102030", "#40102030", "nothing", None)], ["#00102030", "#40102030", "#00ffffff", "#00ffffff"])
		before = len(sketch.shapes)
		sketch.addArea((0, 0, 1, 1), "background-pig")  # see-through
		self.assertEqual(len(sketch.shapes), before)


class TestTheScreen(_Case):

	def open(self, names, current):
		widgets = {}
		screen = module.DPS_SkinPreview.__new__(module.DPS_SkinPreview)
		screen.names, screen.current, screen.sketches, screen.close = names, current, {}, mock.Mock()
		mock.patch.object(module.DPS_SkinPreview, "__getitem__", lambda x, name: widgets.setdefault(name, mock.MagicMock()), create=True).start()
		self.addCleanup(mock.patch.stopall)
		widgets["shapes"] = mock.MagicMock()
		widgets["shapes"].instance.size.return_value.width.return_value = 960
		widgets["shapes"].instance.size.return_value.height.return_value = 540
		widgets["shapes"].instance.position.return_value.x.return_value = 900
		widgets["shapes"].instance.position.return_value.y.return_value = 165
		widgets["menu"] = mock.MagicMock()
		widgets["menu"].getSelectedIndex.return_value = names.index(current)
		for name in ("gFont", "ePoint", "eSize"):
			mock.patch.object(module, name, lambda *args: args).start()
		mock.patch.object(module, "LoadPixmap", return_value="small", create=True).start()
		screen.timer = mock.Mock()
		return screen, widgets

	def test_show_and_choose(self):
		screen, widgets = self.open(["default", "Glass"], "Glass")
		screen.start()
		widgets["menu"].moveToIndex.assert_called_once_with(1)
		widgets["picture"].instance.setPixmap.assert_called_with(None)
		texts = module.SkinSketch("Glass").texts
		place = texts[0][0]
		widgets["text0"].instance.move.assert_called_with((900 + round(place[0] / 2), 165 + round(place[1] / 2)))
		widgets["text0"].setText.assert_called_with(texts[0][1])
		widgets[f"text{screen.TEXTS - 1}"].setText.assert_called_with("")
		self.assertFalse(os.path.exists(screen.FILE))
		widgets["menu"].onSelectionChanged.append.call_args[0][0]()
		screen.timer.start.assert_called_once_with(screen.DELAY, True)
		widgets["menu"].getSelectedIndex.return_value = 0
		screen.showSketch()
		widgets["picture"].instance.setPixmap.assert_called_with("small")
		screen.choose()
		screen.close.assert_called_once_with("default")
		screen.keyCancel()
		screen.close.assert_called_with(None)

	def test_not_drawn_larger_than_needed(self):
		screen, widgets = self.open(["Glass"], "Glass")
		widgets["shapes"].instance.size.return_value.width.return_value = 1280
		widgets["shapes"].instance.size.return_value.height.return_value = 720
		with mock.patch.object(screen, "draw") as draw:
			screen.showSketch()
		self.assertEqual(draw.call_args[0][1:], (960, 540))
		size = module.SkinSketch("Glass").texts[0][3]
		self.assertEqual(widgets["text0"].instance.setFont.call_args[0][0][1], round(size * 1280 / 1920))  # the letters have the full size

	def test_a_broken_skin(self):
		screen, widgets = self.open(["Glass"], "Glass")
		with mock.patch.object(module, "SkinSketch", side_effect=ValueError("broken")):
			screen.showSketch()
		self.assertIn("broken", widgets["problem"].setText.call_args[0][0])
		widgets["shapes"].instance.setPixmap.assert_called_with(None)
		widgets["text0"].setText.assert_called_with("")


if __name__ == "__main__":
	unittest.main()
