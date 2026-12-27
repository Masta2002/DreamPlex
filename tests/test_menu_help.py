# -*- coding: utf-8 -*-
"""The main menu and the System menu say what the selected entry is for."""
import re
import unittest
from glob import glob
from os.path import join
from unittest import mock

try:
	from tests import helpers
except ImportError:  # direct invocation from the tests directory
	import helpers

helpers.setup_environment()

import DreamPlex.DP_MainMenu as mainmenu
from DreamPlex.DP_MenuEntries import Plugin


class TestTheHelp(unittest.TestCase):

	def getHelp(self, entry):
		screen, texts = mainmenu.DPS_MainMenu.__new__(mainmenu.DPS_MainMenu), []
		parts = {"menu": mock.Mock(getCurrent=lambda: entry), "help": mock.Mock(setText=texts.append)}
		with mock.patch.object(mainmenu.DPS_MainMenu, "__getitem__", lambda self, name: parts[name], create=True):
			screen.updateHelp()
		return texts[0]

	def test_every_entry_has_its_own(self):
		entries = mainmenu.DPS_MainMenu.getSettingsMenu(mock.Mock())
		texts = [self.getHelp(x) for x in entries + [("", x) for x in ("DPS_ServerConfig", "LiveTv", Plugin.MENU_SYSTEM)]]
		self.assertTrue(all(texts))
		self.assertEqual(len(set(texts)), len(texts))

	def test_the_kind_of_a_server(self):
		for kind, name in (("plex", "Plex"), ("jellyfin", "Jellyfin"), ("emby", "Emby")):
			server = mock.Mock()
			server.serverKind.value = kind
			with mock.patch.object(mainmenu.serverStatus, "getText", return_value="Offline."):
				self.assertRegex(self.getHelp(("Den", Plugin.MENU_SERVER, "", server)), f"{name} server.*\nOffline")
		self.assertEqual(self.getHelp(None), "")

	def test_every_skin_shows_it(self):
		skins = glob(join(helpers.PLUGIN_DIR if hasattr(helpers, "PLUGIN_DIR") else "src/DreamPlex", "skins", "*", "skin.xml"))
		self.assertGreater(len(skins), 10)
		for x in skins:
			with open(x, encoding="utf-8") as skin:
				screen = re.search(r'<screen name="DPS_MainMenu".*?</screen>', skin.read(), re.DOTALL)[0]
			self.assertIn('source="help"', screen, x)


if __name__ == "__main__":
	unittest.main()
