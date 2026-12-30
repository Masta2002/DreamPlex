"""A title that the server refuses: the player says so, and nothing of it counts as played."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: E402

helpers.setup_environment()

from DreamPlex.DP_PlayerExtras import SkipPlan, StreamCheck  # noqa: E402
import test_player_titles as titles  # noqa: E402
import test_session_reports as reports  # noqa: E402

HANDLERS = "startStreamCheck", "checkStream", "onStreamChecked", "leavePlayer"


class TestTheCheck(unittest.TestCase):
	def take(self, *answers):
		check = StreamCheck(0, 0)
		return [check.take(x) for x in answers], check.isOpen

	def testTwoRefusalsInARow(self):
		self.assertEqual(self.take(404, 404), ([False, True], True))
		self.assertEqual(self.take(404, None, "cut", "cut"), ([False, False, False, True], True))

	def testItComes(self):
		self.assertEqual(self.take(500, False), ([False, False], False))

	def testNoAnswerIsNoRefusal(self):
		self.assertEqual(self.take(None, None), ([False, False], True))
		self.assertEqual(self.take(None, None, None), ([False, False, False], False))


class TestThePlayer(titles.TitlesCase):
	def setUp(self):
		before = titles.HANDLERS
		titles.HANDLERS = before + HANDLERS
		try:
			super().setUp()
		finally:
			titles.HANDLERS = before
		self.messages, self.asked, self.answer, self.waiting = [], [], 404, None
		notifications = type("Notifications", (), {"AddNotification": staticmethod(lambda screen, text, **more: self.messages.append(text))})

		def runInThread(work, onDone, screen=None):
			answer = work()
			if self.waiting is None:
				onDone(answer, None)
			else:
				self.waiting.append(lambda: onDone(answer, None))

		self.scope.update({"StreamCheck": StreamCheck, "Notifications": notifications, "MessageBox": type("MessageBox", (), {"TYPE_ERROR": 3}), "runInThread": runInThread, "_": lambda text: text})
		self.lib.getRefusal = lambda url, source: self.asked.append((url, source)) or self.answer
		player = self.player
		player.url, player.playbackData = "http://s/a.mkv", {"sourceUrl": "http://s/b"}
		player.isExtraData, player.execing, player.loading = False, True, None
		player.playedSince, player.pictureAfter = 1, None

	def begin(self, resume, stamp=600):
		self.player.resume, self.player.resumeStamp = resume, stamp
		self.player.startStreamCheck()
		clock = reports.PlaybackClock(timeSource=self.wall)
		clock.start(stamp if resume else 0)
		self.player.startTimelineWatcher(clock)

	def reported(self):
		self.reports.deliver()
		return [(x[0], x[2]) for x in self.said() if x[0] in ("playing", "stopped")]

	def testRefused(self):
		self.begin(resume=False)
		self.later(5)
		self.player.updateTimeline()
		self.player.checkStream()
		self.assertEqual((self.messages, self.closed), ([], []))
		self.player.checkStream()
		self.assertIn("404", self.messages[0])
		self.assertEqual(self.closed, [(False, )])
		self.assertEqual(self.reported(), [("playing", 0), ("playing", 0), ("stopped", 600)])
		self.assertEqual(self.asked[0], ("http://s/a.mkv", "http://s/b"))

	def testTheConnectionIsClosed(self):
		self.answer = "cut"
		self.begin(resume=True)
		self.player.checkStream()
		self.player.checkStream()
		self.assertIn("can not read", self.messages[0])

	def testItPlays(self):
		self.answer = False
		self.begin(resume=False)
		self.player.checkStream()
		self.player.checkStream()
		self.assertEqual((len(self.asked), self.messages), (1, []))
		self.later(30)
		self.player.handleProgress()
		self.assertEqual(self.reported()[-1], ("stopped", 30))

	def testNobodyIsAskedWithAPicture(self):
		for change in ({"playedSince": None}, {"pictureAfter": 700}, {"getPlayPosition": lambda: (0, 90000)}):
			with self.subTest(change):
				self.begin(resume=False)
				before = {x: getattr(self.player, x) for x in change}
				for name, value in change.items():
					setattr(self.player, name, value)
				self.player.checkStream()
				self.assertEqual((self.asked, self.player.isStreamInDoubt()), ([], False))
				for name, value in before.items():
					setattr(self.player, name, value)

	def testNotForFiles(self):
		self.player.url = "/media/a.mkv"
		self.begin(resume=False)
		self.player.checkStream()
		self.assertFalse(self.player.isStreamInDoubt())
		self.assertEqual(self.asked, [])

	def testAnExtraTellsItToo(self):
		self.player.isExtraData = "1", "x"
		self.begin(resume=False)
		self.player.checkStream()
		self.player.checkStream()
		self.assertIn("404", self.messages[0])

	def testItWaitsForAMenu(self):
		self.begin(resume=False)
		self.player.execing = False
		self.player.streamTimer.stop()
		self.player.checkStream()
		self.assertEqual(self.asked, [])
		self.assertEqual(len(self.player.streamTimer.started), 2)

	def testAnAnswerForTheTitleBefore(self):
		self.waiting = []
		self.begin(resume=False)
		self.player.checkStream()
		self.player.checkStream()
		self.player.startStreamCheck()
		for answer in self.waiting:
			answer()
		self.assertEqual((self.messages, self.player.streamCheck.refusals), ([], 0))

	def testTheEndOfARefusedTitleIsNotWatched(self):
		self.begin(resume=False, stamp=0)
		self.player.handleProgress(EOF=True)
		self.assertEqual((self.reported()[-1], self.player.isSeen), (("stopped", 0), False))


class TestOtherParts(unittest.TestCase):
	def testTheyFollowTheSettings(self):
		for kind, isIntro in (("recap", True), ("commercial", True), ("preview", False)):
			marker = [{"type": kind, "start": 10, "end": 40}]
			for intro, credits, expected in ((SkipPlan.ASK, SkipPlan.OFF, isIntro), (SkipPlan.OFF, SkipPlan.ASK, not isIntro)):
				self.assertEqual(SkipPlan(marker, 3000, intro, credits).look(12), ("ask", kind, 40) if expected else None)


if __name__ == "__main__":
	unittest.main()
