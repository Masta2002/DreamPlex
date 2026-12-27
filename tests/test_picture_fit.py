# -*- coding: utf-8 -*-
"""A picture fills its place without a line of dots, and the display shows whole details."""
import os
import shutil
import struct
import tempfile
import unittest

from unittest import mock

try:
	from tests import helpers
except ImportError:  # direct invocation from the tests directory
	import helpers

helpers.setup_environment()

import DreamPlex.DP_Display as display
from DreamPlex.DPH_Common import pictureFit


def jpeg(width, height):
	table = b"\xff\xc4" + struct.pack(">H", 6) + b"abcd"
	return b"\xff\xd8\xff\xe0" + struct.pack(">H", 16) + b"\0" * 14 + table + b"\xff\xc2" + struct.pack(">HBHH", 17, 8, height, width) + b"\0" * 10


def png(width, height):
	return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", width, height)


class TestThePlace(unittest.TestCase):

	def setUp(self):
		self.folder = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, self.folder)
		self.path = os.path.join(self.folder, "a.jpg")

	def fit(self, content, width, height):
		with open(self.path, "wb") as handle:
			handle.write(content)
		return pictureFit.getPara(self.path, width, height)

	def test_the_shape_is_read(self):
		for content in (jpeg(293, 164), png(293, 164)):
			self.fit(content, 1, 1)
			self.assertEqual(pictureFit.getShape(self.path), (293, 164))

	def test_a_missing_pixel_is_filled(self):
		self.assertEqual(self.fit(jpeg(293, 164), 224, 126)[:4], (224, 126, 0, 0))
		self.assertEqual(self.fit(jpeg(400, 600), 137, 206)[2:4], (0, 0))
		self.assertEqual(self.fit(jpeg(600, 400), 206, 137)[2:4], (0, 0))

	def test_another_shape_is_not_stretched(self):
		self.assertEqual(self.fit(jpeg(500, 500), 120, 180)[2:4], (1, 1))
		self.assertEqual(self.fit(png(500, 500), 180, 120)[2:4], (1, 1))

	def test_a_file_that_says_nothing_keeps_its_shape(self):
		for content in (b"", b"GIF89a", b"\xff\xd8", b"\xff\xd8\xff", b"\xff\xd8\xff\xc4\0\0" + b"\0" * 30, jpeg(0, 0), png(0, 5), png(5, 5)[:20]):
			self.assertEqual(self.fit(content, 10, 10)[2:4], (1, 1))
		self.assertEqual(pictureFit.getPara(os.path.join(self.folder, "none"), 10, 10)[2:4], (1, 1))
		self.assertEqual(pictureFit.getPara(None, 10, 10)[2:4], (1, 1))


class TestTheDetails(unittest.TestCase):

	def show(self, text, room, hasInstance=True):
		"""@param room: letters in the line"""
		texts = []
		instance = mock.Mock() if hasInstance else None
		if hasInstance:
			instance.size.return_value = mock.Mock(**{"width.return_value": room, "height.return_value": 20})
			instance.calculateSize.side_effect = lambda: mock.Mock(**{"width.return_value": len(texts[-1]), "height.return_value": 20})
		screen = display.DPS_DisplayTitle.__new__(display.DPS_DisplayTitle)
		with mock.patch.object(display.DPS_DisplayTitle, "__getitem__", lambda self, name: mock.Mock(instance=instance, setText=texts.append), create=True):
			screen.showInfo(text)
		return texts[-1]

	def test_the_last_one_that_does_not_fit_is_left_out(self):
		self.assertEqual(self.show("1994   1:30:00   1080p   Drama", 24), "1994   1:30:00   1080p")

	def test_all_of_them(self):
		self.assertEqual(self.show("1994   Drama", 24), "1994   Drama")

	def test_the_first_one_stays_and_nothing_is_fine(self):
		self.assertEqual(self.show("a long one   b", 3), "a\u00a0long\u00a0one")
		self.assertEqual(self.show("", 3), "")

	def test_the_star_stays_with_its_number(self):
		self.assertEqual(self.show("1994   \u2605 8.6", 24), "1994   \u2605\u00a08.6")

	def test_a_small_display_has_no_line_for_it(self):
		self.assertEqual(self.show("a   b", 1, False), "a   b")

	def test_a_skin_without_the_picture_asks_for_none(self):
		for size, count in ((-1, 0), (120, 1)):
			poster = mock.Mock()
			poster.instance.size.return_value = mock.Mock(**{"width.return_value": size, "height.return_value": size})
			screen = display.DPS_DisplayTitle.__new__(display.DPS_DisplayTitle)
			screen.pictures, screen.pictureBox, screen.showText, screen.showInfo = mock.Mock(), None, mock.Mock(), mock.Mock()
			with mock.patch.object(display.DPS_DisplayTitle, "__getitem__", lambda self, name: poster, create=True):
				screen.showTitle({"title": "a", "type": "movie"})
			self.assertEqual(screen.pictures.add.call_count, count)


class TestTheBar(unittest.TestCase):

	def test_an_empty_one_is_not_drawn_full(self):
		"""enigma2 draws the whole picture of a bar where nothing is filled"""
		screen = display.DPS_DisplayPlayer.__new__(display.DPS_DisplayPlayer)
		screen.source = mock.Mock(**{"getPlaybackPosition.return_value": None, "getMediaDuration.return_value": 0})
		parts = {name: mock.Mock(text="", value=0) for name in ("progress",) + screen.TIMES}
		with mock.patch.object(display, "isScreenClosed", lambda x: False), mock.patch.object(display.DPS_DisplayPlayer, "__getitem__", lambda self, name: parts[name], create=True):
			screen.showTimes()
		self.assertEqual(parts["progress"].value, 1)

	def test_no_skin_has_a_bar_made_of_a_picture(self):
		import glob
		import re
		folder = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "DreamPlex", "skins", "*", "skin.xml")
		files = glob.glob(folder)
		self.assertTrue(files)
		for name in files:
			with open(name, encoding="utf-8") as handle:
				self.assertEqual(re.findall(r'render="Progress"[^>]*pixmap=', handle.read()), [], name)


if __name__ == "__main__":
	unittest.main()
