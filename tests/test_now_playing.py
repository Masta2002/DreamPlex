# -*- coding: utf-8 -*-
"""What other plugins such as LCD4linux can ask the player.

LCD4linux showed "+1374 min" for a .ts file of 107 minutes: it asks enigma2,
which only estimates the length of such a file from the network (2027-01-01).
"""
import os
import tempfile
import unittest

try:
	from tests import helpers
except ImportError:  # direct invocation from the tests directory
	import helpers

helpers.setup_environment()

from DreamPlex.DP_PlayerExtras import nowPlaying, PlayerExtras  # noqa: E402


class _Player:
	SEEK_STATE_PLAY, SEEK_STATE_PAUSE, SEEK_STATE_EOF = "play", "pause", "eof"
	seekstate = SEEK_STATE_PLAY
	timelineWatcher, loading, isOver, whatPoster = object(), None, False, None
	position = 242.7

	def getServiceTitle(self):
		return "2012"

	def getMediaDuration(self):
		return 9081

	def getPlaybackPosition(self):
		return self.position


class _Closed:
	"""Only what closeExtras() needs."""

	class _Any:
		def __getattr__(self, name):
			return lambda *args: None

	wholePicture = skipTimer = session = _Any()
	hint = None

	def hideLyrics(self):
		pass

	hideMusicCover = hideLyrics


class TestNowPlaying(unittest.TestCase):

	def setUp(self):
		self.addCleanup(setattr, nowPlaying, "player", None)
		self.player = nowPlaying.player = _Player()

	def test_the_times_of_the_server(self):
		self.assertEqual(nowPlaying.getData(), {"Active": True, "Title": "2012", "Length": 9081, "CurrentTime": 242, "Paused": False, "CoverFile": ""})

	def test_pause(self):
		self.player.seekstate = self.player.SEEK_STATE_PAUSE
		self.assertTrue(nowPlaying.getData()["Paused"])

	def test_no_position_yet(self):
		self.player.position = None
		self.assertEqual(nowPlaying.getData()["CurrentTime"], 0)

	def test_cover(self):
		with tempfile.TemporaryDirectory() as folder:
			self.player.whatPoster = os.path.join(folder, "poster.jpg")
			self.assertEqual(nowPlaying.getData()["CoverFile"], "", "it is still on its way")
			with open(self.player.whatPoster, "w"):
				pass
			self.assertEqual(nowPlaying.getData()["CoverFile"], self.player.whatPoster)

	def test_nothing_while_no_title_plays(self):
		for name, value in (("timelineWatcher", None), ("loading", object()), ("isOver", True), ("seekstate", _Player.SEEK_STATE_EOF)):
			player = nowPlaying.player = _Player()
			setattr(player, name, value)
			self.assertEqual(nowPlaying.getData(), {}, name)
		nowPlaying.player = None
		self.assertEqual(nowPlaying.getData(), {})

	def test_gone_with_the_player(self):
		closed = nowPlaying.player = _Closed()
		PlayerExtras.closeExtras(closed)
		self.assertIsNone(nowPlaying.player)

	def test_the_next_player_stays(self):
		PlayerExtras.closeExtras(_Closed())
		self.assertIs(nowPlaying.player, self.player)


if __name__ == "__main__":
	unittest.main()
