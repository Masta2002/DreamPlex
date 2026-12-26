# -*- coding: utf-8 -*-
"""Pictures of new titles in the background, the menus on the left, the display."""
import os
import shutil
import tempfile
import unittest
from unittest import mock
from xml.etree import ElementTree

try:
	from tests import helpers, plexmock
except ImportError:  # direct invocation from the tests directory
	import helpers
	import plexmock

helpers.setup_environment()

import DreamPlex.DP_Display as display
import DreamPlex.DP_NewTitles as newTitles
import DreamPlex.DP_Wall as wall
import DreamPlex.__common__ as common
from Components.config import config
from DreamPlex.DP_MenuLeft import menuLeft

SIZES = {("poster", 122, 183), ("backdrop", 640, 360)}


class _Settings(unittest.TestCase):

	def choose(self, name, value):
		setting = getattr(config.plugins.dreamplex, name)
		self.addCleanup(setattr, setting, "value", setting.value)
		setting.value = value

	def patch(self, target, name, stand_in):
		patch = mock.patch.object(target, name, stand_in)
		patch.start()
		self.addCleanup(patch.stop)


class TestNewTitles(_Settings):

	def setUp(self):
		self.folder = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, self.folder)
		self.server = plexmock.MockPMS().start()
		self.addCleanup(self.server.stop)
		self.plex = helpers.make_plex_instance(host=self.server.host, port=self.server.port)
		self.server.add_xml("/library/sections/1/all", '<MediaContainer size="2" totalSize="900"><Video ratingKey="1" type="movie" title="A" thumb="/t/1" art="/a/1"/><Video ratingKey="2" type="movie" title="B" thumb="/t/2"/></MediaContainer>')
		self.choose("mediafolderpath", self.folder)
		self.choose("newTitles", True)
		self.patch(common, "reactor", None)
		self.loaded = []
		self.patch(newTitles, "downloadToFile", self.download)
		self.titles = newTitles.NewTitles()
		self.titles.BREATH = 0
		self.titles.getSizes = lambda name: SIZES
		self.entry = ("Films", 1, "movieEntry", {"type": "movie", "isSectionRoot": True, "contentUrl": "http://%s/library/sections/1" % self.server.address})

	def download(self, url, target, headers, onDone, inThread):
		self.assertFalse(inThread)
		self.loaded.append(os.path.basename(target))
		open(target, "w").close()
		onDone(target, None)

	def names(self, *names):
		prefix = self.plex.getServerName().lower()
		return sorted("%s_%s_v2.jpg" % (prefix, x) for x in names)

	def test_only_what_is_missing_and_there(self):
		open(os.path.join(self.folder, self.names("1_poster_122x183")[0]), "w").close()
		self.titles.start(self.plex, [self.entry, ("System", 2, "x"), ("Music", 1, "m", {"type": "artist", "isSectionRoot": True, "contentUrl": "x"})])
		self.assertEqual(sorted(self.loaded), self.names("1_backdrop_640x360", "2_poster_122x183"))

	def test_once_an_hour_and_again_after_a_film(self):
		self.titles.start(self.plex, [self.entry])
		count = len(self.loaded)
		for name in os.listdir(self.folder):
			os.remove(os.path.join(self.folder, name))
		self.titles.start(self.plex, [self.entry])
		self.assertEqual(len(self.loaded), count)
		self.titles.stop()
		self.titles.start(self.plex, [self.entry])
		self.assertEqual(len(self.loaded), 2 * count)

	def test_a_film_stops_it(self):
		def stop(*args, **kwargs):
			self.download(*args, **kwargs)
			self.titles.stop()

		self.patch(newTitles, "downloadToFile", stop)
		self.titles.start(self.plex, [self.entry])
		self.assertEqual(len(self.loaded), 1)

	def test_off_and_unreachable(self):
		self.choose("newTitles", False)
		self.titles.start(self.plex, [self.entry])
		self.choose("newTitles", True)
		self.server.stop()
		self.titles.start(self.plex, [self.entry])
		self.assertEqual(self.loaded, [])

	def test_the_sizes_are_those_of_the_wall(self):
		self.patch(newTitles, "getViews", lambda name: [("List", "DP_ViewMovies", {"settings": {"posterWidth": "195", "posterHeight": "268", "backdropWidth": "1", "backdropHeight": "2"}})])
		sizes = newTitles.NewTitles().getSizes("shows")
		width, height = wall.DPS_PosterWall.getLayout()[1][2:4]
		self.assertEqual(sizes, {("poster", 195, 268), ("backdrop", 1, 2), ("poster", width, height), ("banner", 396, 73)})


class TestTheDownload(_Settings):

	def test_an_error_is_told_in_the_thread_of_the_caller(self):
		answers = []
		common.downloadToFile("http://127.0.0.1:9/x", os.path.join(tempfile.gettempdir(), "never.jpg"), None, lambda target, error: answers.append(error), inThread=False)
		self.assertEqual(len(answers), 1)
		self.assertIsNotNone(answers[0])


class TestTheMenu(_Settings):

	def test_only_if_it_is_wanted(self):
		class Menu(object):
			g_horizontal_menu, miniTv, onLayoutFinish = True, False, []

		menu = Menu()
		self.choose("menuLeft", False)
		menuLeft.apply(menu, "DPS_MainMenuLeft")
		self.assertTrue(menu.g_horizontal_menu)
		self.choose("menuLeft", True)
		menuLeft.apply(menu, "DPS_ServerMenuLeft", hasUser=True)
		self.assertEqual((menu.g_horizontal_menu, menu.miniTv, menu.skinName, menu.width, menu.height), (False, True, ["DPS_ServerMenuLeft"], 544, 306))
		names = [x.get("name") or x.get("source") for x in ElementTree.fromstring(menu.skin).iter("widget")]
		self.assertEqual(names, ["Title", "global.CurrentTime", "menu", "miniTv", "text_HomeUserLabel", "text_HomeUser", "btn_green", "btn_greenText", "heroFrame", "heroPoster", "heroKind", "heroProgress", "heroTitle", "heroMeta", "heroSummary", "heroKey"])
		self.choose("heroBanner", False)
		menuLeft.apply(menu, "DPS_ServerMenuLeft", hasUser=True)
		self.assertEqual((menu.width, menu.height), (720, 405))
		self.assertNotIn("hero", menu.skin)
		self.choose("heroBanner", True)
		menuLeft.apply(menu, "DPS_MainMenuLeft")
		self.assertNotIn("hero", menu.skin)


class _Size(object):
	def __init__(self, size):
		self.values = size

	def width(self):
		return self.values[0]

	def height(self):
		return self.values[1]


class TestTheDisplay(_Settings):

	def use(self, *size):
		self.patch(display.displayLayout, "getSize", lambda: size)

	def test_everything_is_on_it_and_nothing_on_another(self):
		for size in ((800, 480), (800, 320), (480, 320), (400, 240), (320, 240), (220, 176), (255, 64), (140, 32), (132, 64), (128, 32), (96, 64)):
			self.use(*size)
			for isPlayer in (False, True):
				root = ElementTree.fromstring(display.displayLayout.buildSkin("X", isPlayer))
				boxes = []
				for widget in root.iter("widget"):
					x, y = [int(v) for v in widget.get("position").split(",")]
					width, height = [int(v) for v in widget.get("size").split(",")]
					self.assertTrue(x >= 0 and y >= 0 and width > 0 and height > 0 and x + width <= size[0] and y + height <= size[1], (size, widget.attrib))
					boxes.append((x, y, x + width, y + height))
					if widget.get("font"):
						self.assertLessEqual(int(widget.get("font").split(";")[1]), height, (size, widget.attrib))
				for a in boxes:
					for b in boxes:
						self.assertTrue(a is b or a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1], (size, a, b))

	def test_only_if_it_is_wanted(self):
		screen = display.ShowsOnDisplay()
		self.use(400, 240)
		self.choose("displaySkin", False)
		self.assertIsNone(screen.createSummary())
		self.choose("displaySkin", True)
		self.assertIs(screen.createSummary(), display.DPS_DisplayTitle)
		self.use(0, 0)
		self.assertIsNone(screen.createSummary())

	def test_it_follows_the_screen(self):
		self.use(132, 64)

		class Text(object):
			instance, text = None, ""

			def __init__(self, text=""):
				pass

			def setText(self, text):
				self.text = text

			def hide(self):
				pass

		class Loader(object):
			def __init__(self, screen, onPicture):
				pass

			def clear(self):
				pass

			close = clear

		for target, name, stand_in in ((display, "Label", Text), (display, "Pixmap", Text), (wall, "PictureLoader", Loader)):
			self.patch(target, name, stand_in)

		class Summary(display.DPS_DisplayPlayer):
			def __setitem__(self, name, widget):
				self.__dict__.setdefault("widgets", {})[name] = widget

			def __getitem__(self, name):
				return self.widgets[name]

		screen = display.ShowsOnDisplay()
		screen.getTitle = lambda: "Films"
		screen.initDisplay()
		summary = Summary(None, screen)
		summary.start()
		self.assertEqual(summary["title"].text, "Films")
		screen.showOnDisplay({"type": "episode", "title": "Pilot", "grandparentTitle": "Show", "parentIndex": "1", "index": "2"})
		self.assertTrue(summary["title"].text.startswith("Show - "), summary["title"].text)
		self.assertIn("Pilot", summary["title"].text)
		summary.stop()
		self.assertEqual(screen.onDisplay, [])
		screen.__dict__.clear()  # as enigma2 does it with a closed screen
		summary.stop()


if __name__ == "__main__":
	unittest.main()
