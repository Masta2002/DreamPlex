# -*- coding: utf-8 -*-
"""A DVD or a Blu-ray as an image or a folder: which player gets it, and when the server converts it."""
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

try:
	from tests import helpers, test_media_browser as browser, test_review_player as review
except ImportError:  # direct invocation from the tests directory
	import helpers
	import test_media_browser as browser
	import test_review_player as review

helpers.setup_environment()

from DreamPlex.DP_Disc import Discs, discs

FOLDER = "/films/Heat"


class _Folder(unittest.TestCase):

	def setUp(self):
		folder = tempfile.TemporaryDirectory()
		self.addCleanup(folder.cleanup)
		self.folder = folder.name.replace("\\", "/")

	def make(self, name, content=b""):
		path = f"{self.folder}/{name}"
		os.makedirs(os.path.dirname(path), exist_ok=True)
		with open(path, "wb") as handle:
			handle.write(content)
		return path


class TestTheKind(_Folder):

	def test_by_the_name(self):
		names = ("/f/Heat.ISO", "C:\\f\\Heat.img", "/f/Heat/VIDEO_TS", "/f/Heat/BDMV/", "/f/Heat.mkv", "/f/Heat", "")
		self.assertEqual([discs.getKindOfName(x) for x in names], ["image", "image", "dvd", "bluray", None, None, None])

	def test_of_a_folder(self):
		self.make("a/VIDEO_TS/VIDEO_TS.IFO")
		self.make("b/BDMV/STREAM/00000.m2ts")
		self.make("c/film.mkv")
		self.assertEqual(discs.getDisc(f"{self.folder}/a"), ("dvd", f"{self.folder}/a"))
		self.assertEqual(discs.getDisc(f"{self.folder}/a/VIDEO_TS/"), ("dvd", f"{self.folder}/a"))
		self.assertEqual(discs.getDisc(f"{self.folder}/b"), ("bluray", f"{self.folder}/b"))
		self.assertIsNone(discs.getDisc(f"{self.folder}/c"))
		self.assertIsNone(discs.getDisc(f"{self.folder}/nothing"))

	def test_of_an_image(self):
		for name, content, kind in (("a.iso", b"x" * 5000 + b"\x08VIDEO_TS", "dvd"), ("b.iso", b"x" * 5000 + b"\x08BDMV", "bluray"), ("c.iso", b"x", "dvd")):
			path = self.make(name, content)
			self.assertEqual(discs.getDisc(path), (kind, path))
		with mock.patch.object(Discs, "LARGEST_DVD", 0):
			self.assertEqual(discs.getDisc(path), ("bluray", path))


class TestThePlayers(unittest.TestCase):

	def test_the_one_that_is_there(self):
		self.assertIsNone(discs.getModule("bluray"))  # the stubs have none
		module = types.ModuleType("Screens.DVD")
		module.DVDPlayer = object()
		module.__spec__ = mock.Mock()
		session = mock.Mock()
		with mock.patch.dict(sys.modules, {"Screens.DVD": module}):
			self.assertEqual(discs.getModule("dvd"), ("Screens.DVD", "DVDPlayer"))
			discs.open(session, "callback", "dvd", "/media/net/Heat.iso")
		session.openWithCallback.assert_called_once_with("callback", module.DVDPlayer, dvd_filelist=["/media/net/Heat.iso"])


class TestAtTheServer(browser._Case):
	DISC = {"VideoType": "Dvd", "Container": ""}

	def setUp(self):
		super().setUp()
		self.server.post(self.path("/Items/f1/PlaybackInfo"), {"PlaySessionId": "ps1", "MediaSources": [{"TranscodingUrl": "/videos/f1/master.m3u8?a=b"}]})
		change = mock.patch.dict(browser.SOURCE, Path=FOLDER, Protocol="File", **self.DISC)
		change.start()
		self.addCleanup(change.stop)

	def playLocal(self, mode, module=("m", "n")):
		with mock.patch.object(self.library, "findLocalFile", lambda: "file:/media/net/Heat"), mock.patch.object(discs, "getDisc", lambda path: ("dvd", path)), mock.patch.object(discs, "getModule", lambda kind: module):
			return self.play(mode)

	def test_it_is_converted_without_a_mount(self):
		for mode in "012":
			data = self.play(mode)
			self.assertIn("main.m3u8", data["playUrl"])
			self.assertEqual((data["playbackType"], data["disc"], data["fallback"]), ("1", None, mode == "2"))

	def test_the_disc_itself_where_it_is_mounted(self):
		for mode in "02":
			data = self.playLocal(mode)
			self.assertEqual((data["disc"], data["playbackType"], data["fallback"]), (("dvd", "/media/net/Heat"), "2", False))
		self.assertEqual(self.server.asked(self.path("/Items/f1/PlaybackInfo")), [])

	def test_converted_if_that_is_wanted(self):
		data = self.playLocal("1")
		self.assertEqual((data["disc"], data["playbackType"]), (None, "1"))

	def test_converted_without_a_player_for_it(self):
		data = self.playLocal("2", module=None)
		self.assertEqual((data["disc"], data["playbackType"], data["fallback"]), (None, "1", False))

	def test_the_next_title_is_no_disc(self):
		self.playLocal("0")
		with mock.patch.dict(browser.SOURCE, Path="/films/Alien.mkv", VideoType="VideoFile", Container="mkv"):
			data = self.play("0")
		self.assertEqual((data["disc"], data["playbackType"]), (None, "0"))

	def test_a_server_that_does_not_convert_it(self):
		self.server.post(self.path("/Items/f1/PlaybackInfo"), {"ErrorCode": "NoCompatibleStream", "MediaSources": []})
		self.assertIsNone(self.play("0"))
		self.assertIn("can not read", self.library.getLastErrorMessage())


class TestAtTheServerEmby(browser.EmbyMixin, TestAtTheServer):
	DISC = {"Container": "dvd"}


class TestThePlayerOfTheTitle(review.PlayerCase):

	def setUp(self):
		super().setUp()
		self.discs = self.scope["discs"] = mock.Mock()
		self.player.close = mock.Mock()
		self.player.showProblem = mock.Mock()
		self.player.isExtraData = False
		self.player.isOver = False
		self.player.playerData = {0: {"disc": ("dvd", "/media/net/Heat"), "fallback": False, "resumeStamp": 5}}

	def test_it_gives_way_to_the_one_for_discs(self):
		self.player.playSelectedMedia()
		self.discs.open.assert_called_once_with(self.player.session, self.player.onDiscClosed, "dvd", "/media/net/Heat")
		self.player.onDiscClosed()
		self.player.close.assert_called_once_with((False, ))

	def test_after_standby_it_is_closed_only_once(self):
		self.player.isOver = True
		self.player.onDiscClosed()
		self.player.close.assert_not_called()

	def test_a_player_that_does_not_start(self):
		self.discs.open.side_effect = ImportError("no")
		self.player.playSelectedMedia()
		self.player.showProblem.assert_called_once()


if __name__ == "__main__":
	unittest.main()
