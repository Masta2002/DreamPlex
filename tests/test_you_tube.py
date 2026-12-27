# -*- coding: utf-8 -*-
"""Trailers of YouTube: what yt-dlp is asked, what becomes of its answer, and the way to the player."""
import json
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: E402

helpers.setup_environment()

import DreamPlex.DP_YouTube as module  # noqa: E402

FOUND = {"entries": [
	{"id": "abc", "title": "A film - Trailer", "channel": "Studio", "duration": 125.0},
	{"id": "live", "title": "Live", "live_status": "is_live"},
	{"id": "def", "title": "No length", "channel": None, "duration": None}
]}


def answer(text="", error="", code=0):
	return types.SimpleNamespace(stdout=text.encode(), stderr=error.encode(), returncode=code)


class TestTheProgram(unittest.TestCase):

	def run_with(self, result):
		patch = mock.patch.object(module, "run", **({"side_effect": result} if isinstance(result, Exception) else {"return_value": result}))
		self.addCleanup(patch.stop)
		return patch.start()

	def test_search(self):
		run = self.run_with(answer(json.dumps(FOUND)))
		self.assertEqual(module.youTube.search("A film; reboot"), [("A film - Trailer  -  Studio  -  0:02:05", "abc"), ("No length", "def")])
		command = run.call_args[0][0]
		self.assertEqual((type(command), command[-1], run.call_args[1].get("shell")), (tuple, "ytsearch10:A film; reboot", None))

	def test_nothing_found(self):
		self.run_with(answer('{"entries": []}'))
		self.assertEqual(module.youTube.search("x"), [])

	def test_the_address(self):
		self.run_with(answer("https://one/x.m3u8\n"))
		self.assertEqual(module.youTube.getUrl("abc"), "https://one/x.m3u8")
		self.run_with(answer("https://picture\nhttps://sound\n"))
		self.assertEqual(module.youTube.getUrl("abc"), "https://picture&suburi=https://sound")

	def test_the_scripts_of_you_tube_only_if_it_has_to_be(self):
		run = self.run_with(answer("https://one"))
		module.youTube.getUrl("abc")
		self.assertIn(module.youTube.FAST, run.call_args[0][0])
		self.assertIn("--force-ipv4", run.call_args[0][0])
		run.side_effect = [answer("", "no", 1), answer("https://two")]
		self.assertEqual(module.youTube.getUrl("abc"), "https://two")
		self.assertNotIn(module.youTube.FAST, run.call_args[0][0])

	def test_it_fails(self):
		for result, text in ((answer("", "a\nERROR: gone\n", 1), "ERROR: gone"), (answer("", "", 2), "yt-dlp: 2"), (answer("\n"), "YouTube does not answer."), (module.TimeoutExpired("yt-dlp", 1), "YouTube does not answer.")):
			self.run_with(result)
			with self.subTest(text), self.assertRaises(RuntimeError) as raised:
				module.youTube.getUrl("abc")
			self.assertEqual(str(raised.exception), text)


class _Session:
	"""As in enigma2: a screen answers only after it has closed."""

	def __init__(self):
		self.opened = []

	def open(self, screen, *args, **kwargs):
		self.opened.append((screen, args, kwargs))

	def openWithCallback(self, callback, screen, *args, **kwargs):
		dialog = types.SimpleNamespace(session=self, execing=True, answers=[], callback=callback)

		def close(*result):
			self.assertExecing(dialog)
			dialog.execing = False
			callback(*result)

		dialog.close = close
		self.opened.append((screen, args, kwargs, dialog))
		return dialog

	def assertExecing(self, dialog):
		if not dialog.execing:
			raise AssertionError("closed twice")


class TestTheWay(unittest.TestCase):

	def setUp(self):
		self.session = _Session()
		self.work = []
		self.trailer = module.YouTubeTrailer(self.session)
		self.play = mock.patch.object(self.trailer, "play").start()
		mock.patch.object(module, "runInThread", lambda work, onDone, screen=None: self.work.append((work, onDone))).start()
		self.isInstalled = mock.patch.object(module.YouTube, "isInstalled", return_value=True).start()
		mock.patch.object(module.YouTube, "search", return_value=[("One", "abc")]).start()
		mock.patch.object(module.YouTube, "getUrl", return_value="https://x").start()
		self.addCleanup(mock.patch.stopall)

	def finish(self, error=None):
		work, onDone = self.work.pop()
		onDone(None if error else work(), error)

	def test_all_the_way(self):
		self.trailer.open({"title": "A film", "year": "2008"})
		self.assertIn("A film 2008 trailer", self.session.opened[-1][1][0])
		self.finish()
		self.assertEqual((self.session.opened[-1][0], self.session.opened[-1][2]["list"]), (module.ChoiceBox, [("One", "abc")]))
		self.session.opened[-1][3].close(("One", "abc"))
		self.finish()
		self.play.assert_called_once_with("One", "https://x")

	def test_left_while_it_searches(self):
		self.trailer.open({"title": "A film"})
		self.session.opened[-1][3].close(True)
		with self.assertRaisesRegex(AssertionError, "closed twice"):  # enigma2 does not call a closed screen
			self.finish()
		self.assertEqual(len(self.session.opened), 1)

	def test_an_error_is_said(self):
		self.trailer.open({"title": "A film"})
		self.finish(RuntimeError("gone"))
		self.assertEqual(self.session.opened[-1][1][0], "gone")

	def test_not_installed(self):
		self.isInstalled.return_value = False
		self.trailer.open({"title": "A film"})
		self.assertIn("python3-yt-dlp", self.session.opened[-1][1][0])
		self.assertEqual(self.work, [])

	def test_the_words(self):
		for data, words in (
			({"type": "movie", "title": "A", "year": 2008}, "A 2008 trailer"),
			({"type": "season", "title": "Season 1", "parentTitle": "Show", "year": 2008}, "Show trailer"),
			({"type": "episode", "title": "E", "grandparentTitle": "Show"}, "Show trailer"),
			({"title": "Video"}, "Video trailer")
		):
			self.assertEqual(self.trailer.getWords(data), words)


class TestThePlayer(unittest.TestCase):

	def test_only_one_that_takes_two_streams(self):
		for chosen, expected in ((4097, 4097), (5001, 4097), (5002, 5002)):
			player = types.ModuleType("DreamPlex.DP_YouTubePlayer")
			player.DPS_YouTubePlayer = object
			with mock.patch.object(module.players, "getServiceId", return_value=chosen), mock.patch.object(module, "eServiceReference") as service, mock.patch.dict(sys.modules, {player.__name__: player}):
				session = _Session()
				module.YouTubeTrailer(session).play("One", "https://x")
				self.assertEqual(service.call_args[0], (expected, 0, "https://x"))
				self.assertEqual(session.opened[0][0], object)


if __name__ == "__main__":
	unittest.main()
