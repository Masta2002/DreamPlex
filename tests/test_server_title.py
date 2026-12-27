"""With several servers the title says on which one we are."""

import os
import types
import unittest
from unittest import mock
from xml.etree.ElementTree import parse

try:
	from tests import helpers
except ImportError:  # started from inside tests/
	import helpers
helpers.setup_environment()

from Components.config import config
from DreamPlex import DPH_ScreenHelper
from DreamPlex.DP_ServerMenu import DPS_ServerMenu


class Titled:
	title = ""

	def setTitle(self, title, showPath=True):
		self.title = title


class View(DPH_ScreenHelper.ShowsServerName, Titled):
	pass


class TestTheServerInTheTitle(unittest.TestCase):
	def setUp(self):
		self.library = types.SimpleNamespace(getServerName=lambda: self.name)
		self.name = "Jellyfin"
		for patch in (mock.patch.object(DPH_ScreenHelper.Singleton, "getPlexInstance", lambda x, *y: self.library), mock.patch.object(config.plugins.dreamplex, "Entries", [])):
			patch.start()
			self.addCleanup(patch.stop)
		self.setServers(True, True)
		self.view = View()

	def setServers(self, *states):
		config.plugins.dreamplex.Entries[:] = [types.SimpleNamespace(state=types.SimpleNamespace(value=x)) for x in states]

	def getTitle(self, title):
		self.view.setTitle(title)
		return self.view.title

	def test_only_with_several_servers(self):
		self.assertEqual(self.getTitle("Movies"), "Jellyfin \u203a Movies")
		self.setServers(True, False)  # one of them is turned off
		self.assertEqual(self.getTitle("Movies"), "Movies")

	def test_not_twice_and_not_without_a_title(self):
		"""The title is put back as it was read from the screen after "Loading..."."""
		self.assertEqual(self.getTitle(self.getTitle("Movies")), "Jellyfin \u203a Movies")
		self.assertEqual(self.getTitle(" "), " ")
		self.library = None
		self.assertEqual(self.getTitle("Movies"), "Movies")

	def test_a_long_name(self):
		self.name = "The server in the living room"
		self.assertEqual(self.getTitle("Movies"), "The server in the l\u2026 \u203a Movies")

	def test_the_menu_says_where_we_are(self):
		rows = [("Movies", ), ("Shows", )]
		menu = types.SimpleNamespace(getServerTitle=self.view.getServerTitle, menuStep=0, currentMenuDataDict={0: rows}, currentIndexDict={0: 1})
		self.assertEqual(DPS_ServerMenu.getMenuTitle(menu, []), "Server Menu")
		menu.menuStep = 1
		self.assertEqual(DPS_ServerMenu.getMenuTitle(menu, []), "Shows")
		self.setServers(True)
		self.assertEqual(DPS_ServerMenu.getMenuTitle(menu, []), "Server Menu")

	def test_an_empty_filter_leaves_the_title_of_the_menu(self):
		menu = mock.Mock(menuStep=2, g_serverDataMenu=[("All", )])
		menu.getMenuTitle = lambda entries: f"step {menu.menuStep}"
		DPS_ServerMenu.onFilterDataReady(menu, [], None)
		menu.setTitle.assert_called_once_with("step 1")
		menu = mock.Mock(menuStep=2, g_serverDataMenu=[("All", )])
		menu.getMenuTitle = lambda entries: f"step {menu.menuStep}"
		DPS_ServerMenu.onServerDataReady(menu, [], None)
		menu.setTitle.assert_called_once_with("step 1")

	def test_each_skin_has_a_place_for_it(self):
		folder = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "DreamPlex", "skins")
		for skin in os.listdir(folder):
			root = parse(os.path.join(folder, skin, "skin.xml")).getroot()
			for name in ("DPS_ServerMenu", "DPS_ViewList", "DPS_ViewBackdrop"):
				screen = next(x for x in root.iter("screen") if x.get("name") == name)
				widths = [int(x.get("size").split(",")[0]) for x in screen.iter("widget") if x.get("source") == "Title"]
				with self.subTest(skin=skin, screen=name):
					self.assertTrue(widths and min(widths) >= 400, widths)


if __name__ == "__main__":
	unittest.main()
