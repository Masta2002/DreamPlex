# -*- coding: utf-8 -*-
"""The screens "About" and "System check": what they find out, and that they
show nothing secret - users post them in forums."""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: E402

helpers.setup_environment()

import plexmock  # noqa: E402

from Components.config import config  # noqa: E402
import DreamPlex.DP_About as about  # noqa: E402
import DreamPlex.DP_SystemCheck as check  # noqa: E402
import DreamPlex.DP_SystemInfo as info  # noqa: E402

TOKEN = "made-up-secret"


class _Label:
	text = ""

	def setText(self, text):
		self.text = text


class _List:
	def __init__(self):
		self.rows, self.index = [], 0

	def setList(self, rows):
		self.rows = rows

	def getCurrent(self):
		return self.rows[self.index] if self.rows else None


class _Case(unittest.TestCase):

	def setUp(self):
		self.folder = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, self.folder, True)
		self.folders = dict.fromkeys(("media", "cache", "config"), self.folder)
		self.pms = plexmock.MockPMS().start()
		self.addCleanup(self.pms.stop)

	def server(self, **more):
		return {**{"name": "Home", "host": self.pms.host, "url": f"http://{self.pms.host}:{self.pms.port}", "token": TOKEN, "usesPlexTv": False}, **more}

	def checks(self, servers, player="4097"):
		return {x[0]: x[1:3] for x in info.systemInfo.getChecks(servers, self.folders, player)}


class TestTheServer(_Case):

	def test_fine(self):
		self.pms.add_xml("/identity", '<MediaContainer version="1.43.6"/>')
		self.pms.add_xml("/library/sections", "<MediaContainer/>")
		self.assertEqual(info.systemInfo.askServer(self.server()), ("1.43.6", True, ""))
		self.assertEqual([x["headers"].get("x-plex-token") for x in self.pms.requests], [None, TOKEN])

	def test_it_refuses(self):
		self.pms.add_xml("/identity", '<MediaContainer version="1.43.6"/>')
		version, isSignedIn, error = info.systemInfo.askServer(self.server())
		self.assertEqual((version, isSignedIn, error[:4]), ("1.43.6", False, "HTTP"))
		isFine, hint = self.checks([self.server()])["Home: connection to the server"]
		self.assertEqual((isFine, "refuses" in hint, TOKEN in hint), (False, True, False))

	def test_it_is_off(self):
		server = self.server(url="http://127.0.0.1:9")
		self.assertEqual(info.systemInfo.askServer(server)[:2], ("", False))
		self.assertIn("does not answer", self.checks([server])["Home: connection to the server"][1])

	def test_plex_tv(self):
		server = self.server(host=None, usesPlexTv=True)
		for answer, expected in (((True, True, ""), True), ((True, False, "HTTP 401"), False), ((False, False, "timed out"), False)):
			with mock.patch.object(info.SystemInfo, "askPlexTv", return_value=answer):
				checks = self.checks([server])
				self.assertEqual(checks["Home: account at plex.tv"][0], expected)
				self.assertNotIn("Home: connection to the server", checks)


class TestTheReceiver(_Case):

	def test_folders(self):
		self.assertTrue(self.checks([])["Folder for pictures"][0])
		self.folders["media"] = os.path.join(self.folder, "gone")
		checks = self.checks([])
		self.assertEqual((checks["Folder for pictures"][0], checks["Folder for settings"][0]), (False, True))
		self.assertIn("gone", checks["Folder for pictures"][1])
		self.assertNotIn("Free space for pictures", checks)

	def test_only_what_is_used_is_checked(self):
		names = set(self.checks([]))
		self.assertNotIn("ServiceApp", names)
		self.assertTrue({"ServiceApp", "exteplayer3"} <= set(self.checks([], "5002")))

	def test_the_packages(self):
		with mock.patch.object(info, "which", return_value=None):
			packages = {x[0]: x[3] for x in info.systemInfo.getChecks([], self.folders, "4097") if not x[1]}
		self.assertEqual((packages["Programs for backdrop videos"], packages["Server"]), ("ffmpeg", ""))

	def test_you_tube_only_if_it_is_chosen(self):
		with mock.patch.object(info.youTube, "PROGRAM", "/gone/yt-dlp"):
			self.assertNotIn("Trailers of YouTube", self.checks([]))
			with mock.patch.object(info.SystemInfo, "askServer", return_value=("1", True, "")):
				self.assertFalse(self.checks([self.server(usesYouTube=True)])["Trailers of YouTube"][0])

	def test_no_server(self):
		self.assertFalse(self.checks([])["Server"][0])

	def test_storage(self):
		with open(os.path.join(self.folder, "1_poster.jpg"), "wb") as handle:
			handle.write(b"x" * 2048)
		lines = dict(info.systemInfo.getStorage(self.folders))
		self.assertIn("Free", lines)
		self.assertIn("Log file", lines)


class TestTheScreens(_Case):

	def test_problems_come_first_and_ok_says_what_to_do(self):
		screen = check.DPS_SystemCheck.__new__(check.DPS_SystemCheck)
		widgets = {"header": _Label(), "content": _List(), "btn_green": mock.Mock(), "btn_greenText": mock.Mock()}
		screen.session = mock.Mock()
		with mock.patch.object(check.DPS_SystemCheck, "__getitem__", lambda self, name: widgets[name], create=True):
			screen.onChecks([("Clock", True, "a", ""), ("Folder", False, "do this", "")], None)
			self.assertEqual([x[0] for x in widgets["content"].rows], ["Problem  -  Folder", "OK  -  Clock"])
			self.assertIn("1", widgets["header"].text)
			screen.showHint()
			self.assertEqual(screen.session.open.call_args[0][1], "do this")
			widgets["content"].index = 1
			screen.showHint()
			self.assertNotEqual(screen.session.open.call_args[0][1], "a")
			screen.onChecks(None, OSError("broken"))
			self.assertIn("broken", widgets["header"].text)

	def test_about(self):
		screen = about.DPS_About.__new__(about.DPS_About)
		skin = mock.Mock(value="default")
		with mock.patch.object(config.plugins.dreamplex, "skin", skin, create=True), mock.patch.object(about, "getSkinResolution", lambda: "FHD"), mock.patch.object(about, "getSkinAuthors", lambda: "someone"):
			left = screen.getLeftText()
		self.pms.add_xml("/identity", '<MediaContainer version="1.43.6-abc"/>')
		self.pms.add_xml("/library/sections", "<MediaContainer/>")
		right = screen.getRightText([self.server()], self.folders)
		self.assertIn("default FHD (someone)", left)
		self.assertIn("1.26.9", left)
		for text in ("  Home: Plex 1.43.6\n", "local network, signed in", screen.REPOSITORY):
			self.assertIn(text, right)
		self.assertNotIn(TOKEN, right)
		self.assertLessEqual(len(left.split("\n")), 13)
		self.assertLessEqual(len(screen.getRightText([self.server()] * 4, self.folders).split("\n")), 18)  # the smallest place of a skin


class TestTheInstallation(unittest.TestCase):

	def setUp(self):
		self.screen = check.DPS_SystemCheck.__new__(check.DPS_SystemCheck)
		self.screen.__dict__["widgets"] = {"header": _Label(), "content": _List(), "btn_green": mock.Mock(), "btn_greenText": mock.Mock()}
		patch = mock.patch.object(check.DPS_SystemCheck, "__getitem__", lambda screen, name: screen.widgets[name], create=True)
		patch.start()
		self.addCleanup(patch.stop)
		self.screen.session = self.session = mock.Mock()
		self.screen.startChecks = mock.Mock()
		self.screen.packages, self.screen.wanted = [], []

	def test_green_installs_all_and_ok_one(self):
		self.screen.onChecks([("Fine", True, "", "a"), ("Tools", False, "Needs b", "b"), ("Server", False, "None", ""), ("Library", False, "Needs c", "c")], None)
		self.assertEqual(self.screen.packages, ["b", "c"])
		self.assertEqual(self.screen.widgets["btn_green"].method_calls, [mock.call.show()])
		self.screen.installAll()
		self.screen.install(True)
		self.assertEqual(self.session.openWithCallback.call_args[0][-1], ["opkg update", "opkg install b c"])
		self.screen.showHint()
		self.screen.install(True)
		self.assertEqual(self.session.openWithCallback.call_args[0][-1], ["opkg update", "opkg install b"])
		self.screen.onInstalled()
		self.screen.startChecks.assert_called_once_with()

	def test_nothing_without_a_yes_or_a_package(self):
		self.screen.onChecks([("Server", False, "None", "")], None)
		self.screen.installAll()
		self.screen.showHint()
		self.screen.install(False)
		self.session.openWithCallback.assert_not_called()
		self.assertEqual(self.session.open.call_args[0][1], "None")


if __name__ == "__main__":
	unittest.main()
