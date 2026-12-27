# -*- coding: utf-8 -*-
"""The menu of a server as the user wants it: what is hidden and in which order the rest comes."""
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: E402

helpers.setup_environment()

import DreamPlex.DP_LibraryOrder as module  # noqa: E402
import DreamPlex.DP_ServerMenu as server_menu  # noqa: E402

order = module.libraryOrder
DECK = ("On Deck", 1, "mixedEntry", {"contentUrl": "http://a:1/library/onDeck"})
FILMS, SHOWS, KIDS = [(name, 1, "movieEntry", {"isSectionRoot": True, "uuid": f"u{number}", "key": str(number), "path": f"/library/sections/{number}/all"}) for number, name in ((1, "Films"), (2, "Shows"), (13, "Kids"))]
SEARCH = ("Search everywhere", 1, "mixedEntry", {"address": "a", "special": "search"})
ALL = [DECK, FILMS, SHOWS, KIDS, SEARCH]


class _Case(unittest.TestCase):

	def setUp(self):
		self.server = types.SimpleNamespace(libraryOrder=mock.Mock(value=""))
		wanted = module.config.plugins.dreamplex.arrangeLibraries
		self.addCleanup(setattr, wanted, "value", wanted.value)
		wanted.value = True
		patch = mock.patch.object(module, "configfile", create=True)
		patch.start()
		self.addCleanup(patch.stop)

	def names(self, rows):
		return [x[0] for x in order.arrange(self.server, rows)]


class TestTheOrder(_Case):

	def test_nothing_saved(self):
		self.assertEqual(order.arrange(self.server, ALL), ALL)

	def test_hidden_moved_and_a_new_library(self):
		order.write(self.server, [(SHOWS, False), (FILMS, True), (DECK, False), (SEARCH, False)])
		self.assertEqual(self.server.libraryOrder.value, "u2,-u1,onDeck,search")
		self.assertEqual(self.names(ALL), ["Shows", "On Deck", "Search everywhere", "Kids"])
		self.assertEqual(order.getHiddenSections(self.server, ALL), {"1"})

	def test_switched_off(self):
		self.server.libraryOrder.value = "u2,-u1"
		module.config.plugins.dreamplex.arrangeLibraries.value = False
		self.assertEqual((order.arrange(self.server, ALL), order.getHiddenSections(self.server, ALL)), (ALL, set()))

	def test_never_empty(self):
		self.server.libraryOrder.value = "-u1,-u2"
		self.assertEqual(self.names([FILMS, SHOWS]), ["Films", "Shows"])

	def test_a_menu_without_libraries_stays(self):
		self.server.libraryOrder.value = "search"
		kinds = [("Movies", 1, "movieEntry"), SEARCH]
		self.assertEqual(order.arrange(self.server, kinds), kinds)

	def test_a_part_keeps_the_rest(self):
		self.server.libraryOrder.value = "u1,-u2,u13,search"
		order.write(self.server, [(KIDS, True), (FILMS, False)])
		self.assertEqual(self.server.libraryOrder.value, "-u13,-u2,u1,search")


class TestTheScreen(_Case):

	def open(self, rows):
		menu = mock.Mock()
		menu.getSelectedIndex.return_value = 0
		screen = module.DPS_LibraryOrder.__new__(module.DPS_LibraryOrder)
		screen.serverConfig, screen.rows, screen.close = self.server, order.sort(self.server, rows), mock.Mock()
		mock.patch.object(module.DPS_LibraryOrder, "__getitem__", lambda screen, name: menu, create=True).start()
		self.addCleanup(mock.patch.stopall)
		return screen, menu

	def test_hide_and_move(self):
		screen, menu = self.open([FILMS, SHOWS])
		screen.toggle()
		self.assertEqual(menu.setList.call_args[0][0], ["-   Films   (hidden)", "+   Shows"])
		screen.moveUp()
		screen.moveDown()
		menu.moveToIndex.assert_called_once_with(1)
		screen.save()
		self.assertEqual(self.server.libraryOrder.value, "u2,-u1")
		screen.close.assert_called_once_with(True)

	def test_an_empty_list(self):
		screen, menu = self.open([])
		for key in (screen.toggle, screen.moveUp, screen.moveDown):
			key()


class TestTheMenu(_Case):

	def open(self):
		class Menu(server_menu.DPS_ServerMenu, dict):
			pass

		menu = Menu.__new__(Menu)
		menu.update(menu=mock.Mock(), keys=mock.Mock(instance=None))
		menu.g_serverConfig, menu.plexInstance, menu.session, menu.hero, menu.libraryRows = self.server, mock.Mock(), mock.Mock(), mock.Mock(), {}
		patch = mock.patch.object(server_menu, "newTitles")
		patch.start()
		self.addCleanup(patch.stop)
		return menu

	def test_the_key(self):
		menu = self.open()
		self.assertNotIn("menu", menu.getFooterKeys())
		menu.onKeyMenu()  # nothing loaded yet
		menu.session.openWithCallback.assert_not_called()
		menu.showLibraries(ALL)
		self.assertIn("menu", menu.getFooterKeys())
		menu.onKeyMenu()
		callback, screen, serverConfig, rows = menu.session.openWithCallback.call_args[0]
		self.assertEqual((screen, rows), (module.DPS_LibraryOrder, ALL))
		order.write(self.server, [(FILMS, True)])
		callback(True)
		self.assertEqual([x[0] for x in menu["menu"].setList.call_args[0][0]], ["On Deck", "Shows", "Kids", "Search everywhere"])
		self.assertEqual(menu.hero.load.call_args[0][1:], (ALL, {"1"}))
		menu.onArranged()
		self.assertEqual(menu["menu"].setList.call_count, 2)

	def test_only_if_it_is_wanted(self):
		menu = self.open()
		menu.showLibraries(ALL)
		module.config.plugins.dreamplex.arrangeLibraries.value = False
		menu.onKeyMenu()
		menu.session.openWithCallback.assert_not_called()


if __name__ == "__main__":
	unittest.main()
