# -*- coding: utf-8 -*-
"""The banner with suggestions in the menu of a server."""
import unittest
from unittest import mock

try:
	from tests import helpers, plexmock, test_wall
except ImportError:  # direct invocation from the tests directory
	import helpers
	import plexmock
	import test_wall

helpers.setup_environment()

import DreamPlex.DP_Hero as hero
import DreamPlex.DP_ServerMenu as server_menu
import DreamPlex.DPH_Common as common
from DreamPlex.DPH_Singleton import Singleton


class _Widget(test_wall._Widget):
	def setValue(self, value):
		self.value = value


class _Screen(dict):
	def __init__(self):
		self.session = test_wall._Session()
		self.onLayoutFinish, self.onShow, self.onHide, self.onClose = [], [], [], []


class _Menu(object):
	def __init__(self, count):
		self.index, self.rows = 0, count

	def getIndex(self):
		return self.index

	def count(self):
		return self.rows

	def top(self):
		self.index = 0

	def selectNext(self):
		self.index = (self.index + 1) % self.rows

	def selectPrevious(self):
		self.index = (self.index - 1) % self.rows

	pageUp = pageDown = top


class TestTheBanner(unittest.TestCase):

	def setUp(self):
		self.server = plexmock.MockPMS().start()
		self.addCleanup(self.server.stop)
		self.plex = helpers.make_plex_instance(host=self.server.host, port=self.server.port)
		Singleton().getPlexInstance(self.plex)
		timer = mock.Mock()
		for target, name, stand_in in ((hero, "Label", _Widget), (hero, "Pixmap", _Widget), (hero, "ProgressBar", _Widget), (hero, "PictureLoader", test_wall._Loader), (hero, "eTimer", lambda: timer), (common, "reactor", None)):
			patch = mock.patch.object(target, name, stand_in)
			patch.start()
			self.addCleanup(patch.stop)
		self.timer = timer
		self.screen = _Screen()
		self.banner = hero.HeroBanner(self.screen)
		for start in self.screen.onLayoutFinish:
			start()

	def load(self, deck=(), new=(), libraries=('<Directory key="1" hidden="0"/>',)):
		if libraries is not None:
			self.server.add_xml("/library/sections", test_wall.container(*libraries))
		self.server.add_xml("/library/onDeck", test_wall.container(*deck))
		self.server.add_xml("/library/recentlyAdded", test_wall.container(*new))
		self.banner.load(self.plex, [("On Deck", 1, "mixedEntry", {"contentUrl": "x"}), ("Films", 1, "movieEntry", {"isSectionRoot": True, "address": self.server.address})])

	def titles(self):
		return [x[1][1]["ratingKey"] for x in self.banner.entries]

	def test_what_was_started_first_and_nothing_twice(self):
		self.load([test_wall.video("1", "A"), test_wall.video("2", "B")], [test_wall.video("2", "B"), test_wall.video("3", "C"), '<Directory ratingKey="9" type="season" title="S" key="/x"/>', '<Directory ratingKey="8" type="artist" title="M" key="/y"/>'])
		self.assertEqual(self.titles(), ["1", "2", "3", "9"])
		self.assertEqual((self.screen["heroTitle"].text, self.screen["heroKind"].text), ("A (1979)" if "(" in self.screen["heroTitle"].text else "A", "Continue watching"))
		self.assertTrue(self.screen["heroTitle"].visible)
		self.assertFalse(self.screen["heroFrame"].visible)

	def test_without_the_hidden_libraries(self):
		def video(key, library):
			return test_wall.video(key, "T").replace("<Video ", '<Video librarySectionID="%s" ' % library, 1)

		libraries = ['<Directory key="1" hidden="0"/>', '<Directory key="2" hidden="1"/>', '<Directory key="3" hidden="2"/>', '<Directory key="4"/>']
		titles = [video(str(x), 2) for x in range(10, 30)] + [video("1", 1), video("2", 2), video("3", 3), video("4", 4), test_wall.video("5", "T")]
		self.load(titles, libraries=libraries)
		self.assertEqual(self.titles(), ["1", "4"])
		setting = hero.config.plugins.dreamplex.heroWithoutHidden
		self.addCleanup(setattr, setting, "value", setting.value)
		setting.value = False
		self.banner.askedFor = None
		self.load(titles[-5:], libraries=libraries)
		self.assertEqual(self.titles(), ["1", "2", "3", "4", "5"])

	def test_the_menu_that_puts_libraries_together(self):
		"""It has no library in it that says where the server is."""
		video = test_wall.video("1", "A").replace("<Video ", '<Video librarySectionID="%s" ', 1)
		self.server.add_xml("/library/sections", test_wall.container('<Directory key="1" uuid="u1"/>', '<Directory key="2" uuid="u2"/>', '<Directory key="3" uuid="u3" hidden="1"/>'))
		self.server.add_xml("/library/onDeck", test_wall.container(*(video.replace('"1"', '"%s"' % x) % x for x in (1, 2, 3))))
		self.server.add_xml("/library/recentlyAdded", test_wall.container())
		menu = [("Films", 5, "movieEntry", {}), ("Shows", 6, "showEntry", {})]
		self.plex.signIn()
		self.banner.load(self.plex, menu, {"u2"})
		self.assertEqual(self.titles(), ["1"])
		with mock.patch.object(self.plex, "isAddressKnown", lambda: False):  # several servers: only their libraries say it
			self.banner.askedFor, self.banner.entries = None, []
			self.banner.load(self.plex, menu)
		self.assertEqual((self.titles(), self.banner.askedFor), ([], None))

	def test_nothing_if_the_libraries_are_not_known(self):
		self.load([test_wall.video("1", "A")], libraries=None)
		self.assertEqual(self.titles(), [])

	def test_only_a_few(self):
		self.load(new=[test_wall.video(str(x), "T%d" % x) for x in range(30)])
		self.assertEqual(len(self.titles()), self.banner.LIMIT)

	def test_they_take_turns_but_not_while_ok_belongs_to_it(self):
		self.load([test_wall.video("1", "A"), test_wall.video("2", "B")])
		for x in range(self.banner.SECONDS):
			self.banner.tick()
		self.assertEqual(self.banner.index, 1)
		self.banner.select(True)
		for x in range(self.banner.SECONDS * 2):
			self.banner.tick()
		self.assertEqual(self.banner.index, 1)

	def test_nothing_to_show(self):
		self.load()
		self.assertFalse(self.banner.select(True))
		self.banner.open()
		self.assertEqual(self.screen.session.opened, [])
		self.assertFalse(self.screen["heroTitle"].visible)
		self.assertFalse(self.screen["heroBack"].visible)

	def test_a_skin_without_it(self):
		for attributes in (None, []):  # openATV, OpenViX
			self.screen["heroTitle"].skinAttributes = attributes
			self.load([test_wall.video("1", "A")])
			self.assertEqual(self.banner.entries, [])

	def test_the_keys_of_the_menu(self):
		self.load([test_wall.video("1", "A"), test_wall.video("2", "B")])
		banner = self.banner

		class Menu(server_menu.DPS_ServerMenu):
			def __init__(self):
				self.widgets, self.hero = {"menu": _Menu(2)}, banner

			def __getitem__(self, name):
				return self.widgets[name]

		menu = Menu()
		menu.down()
		self.assertFalse(banner.selected)
		menu.down()
		self.assertTrue(banner.selected)
		menu.right()
		self.assertEqual(banner.index, 1)
		menu.okbuttonClick()
		self.assertIs(self.screen.session.opened[0][1], hero.DPS_TitleDetails)
		self.assertEqual(self.screen.session.opened[0][2][0][1]["ratingKey"], "2")
		menu.cancel()  # back to the list, the menu stays
		self.assertEqual((banner.selected, menu["menu"].index, menu.menuStep), (False, 1, 0))
		menu.down()
		menu.up()
		self.assertEqual((banner.selected, menu["menu"].index), (False, 1))
		menu.down()
		menu.down()
		self.assertEqual((banner.selected, menu["menu"].index), (False, 0))


if __name__ == "__main__":
	unittest.main()
