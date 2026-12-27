# -*- coding: utf-8 -*-
"""A new server is asked for its kind first, and the list of the servers shows it."""
import re
import unittest
from glob import glob
from os.path import exists, join
from unittest import mock

try:
	from tests import helpers
except ImportError:  # direct invocation from the tests directory
	import helpers

helpers.setup_environment()

import DreamPlex.DP_Server as server
from DreamPlex.DP_Libraries import libraries

SKINS = join(helpers.REPO_ROOT, "src", "DreamPlex", "skins")


class Session:
	def __init__(self):
		self.opened = []

	def openWithCallback(self, callback, screen, *args, **kwargs):
		self.opened.append((callback, screen, args, kwargs))


class TestTheQuestion(unittest.TestCase):

	def test_the_kind_comes_first(self):
		session, onClosed = Session(), mock.Mock()
		server.DPS_ServerConfig.askForKind(session, onClosed)
		onKind, screen, x, more = session.opened.pop()
		self.assertIs(screen, server.ChoiceBox)
		self.assertEqual(more["list"], [("Plex", "plex"), ("Jellyfin", "jellyfin"), ("Emby", "emby")])
		onKind(more["list"][2])
		self.assertEqual(session.opened, [(onClosed, server.DPS_ServerConfig, (None, ), {"kind": "emby"})])

	def test_exit_adds_nothing(self):
		session = Session()
		server.DPS_ServerConfig.askForKind(session, None)
		session.opened.pop()[0](None)
		self.assertEqual(session.opened, [])


class TestTheSigns(unittest.TestCase):

	def test_each_kind_has_one(self):
		for kind in libraries.NAMES:
			self.assertTrue(exists(join(SKINS, "default_FHD", "icons", f"server-{kind}.svg")), kind)

	def test_the_main_menu_has_a_picture_for_each_kind(self):
		count = 0
		for path in glob(join(SKINS, "*", "skin.xml")):
			with open(path, encoding="utf-8") as handle:
				found = re.findall(r'pixmap="[^"]*/skins/([^"]*)"[^>]*>\s*<convert type="MenuEntryCompare">(server|jellyfin|emby)Entry<', handle.read())
			self.assertEqual(len({y for x, y in found}), 3 if found else 0, path)
			for picture, kind in found:
				count += 1
				self.assertTrue(exists(join(SKINS, picture)), picture)
				self.assertIn(kind if kind != "server" else "plex", picture)
		self.assertEqual(count, 30)

	def test_each_skin_shows_it_and_its_columns_are_below_their_names(self):
		skins = glob(join(SKINS, "*", "skin.xml"))
		self.assertGreater(len(skins), 10)
		for path in skins:
			with open(path, encoding="utf-8") as handle:
				screen = re.search(r'<screen name="DPS_Server".*?</screen>', handle.read(), re.S)[0]
			self.assertIn("png = 5", screen, path)
			left = int(re.search(r'"entryList"[^>]*?position="(\d+),', screen)[1])
			names = [int(x) - left for x in re.findall(r'position="(\d+),\d+"[^>]*text="(?:IP / plex\.tv|Port / e-mail|Active)"', screen)]
			columns = [int(x) for x in re.findall(r"pos = \((\d+), \d+\)[^)]*\)[^)]*text = [123]", screen)]
			self.assertEqual(len(columns), 3, path)
			self.assertIn(names, ([], columns), path)


if __name__ == "__main__":
	unittest.main()
