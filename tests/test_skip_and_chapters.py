# -*- coding: utf-8 -*-
"""Intro, credits, the countdown to the next title, chapters, https."""

import os
import sys
import unittest
from glob import glob
from os.path import join
from xml.etree.ElementTree import fromstring

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: E402

helpers.setup_environment()

from DreamPlex.DP_PlayerExtras import PlaybackTime, PlayerExtras, SkipPlan  # noqa: E402
from plexmock import MockPMS  # noqa: E402

INTRO = {"type": "intro", "start": 60, "end": 120}
CREDITS = {"type": "credits", "start": 2800, "end": 2995}
MIDDLE = {"type": "credits", "start": 2500, "end": 2600}
OFF, ASK, AUTO = SkipPlan.OFF, SkipPlan.ASK, SkipPlan.AUTOMATIC

VIDEO = """<MediaContainer><Video ratingKey="1" duration="3000000" title="t">
<Media id="1" videoCodec="h264"><Part id="2" key="/library/parts/2/file.mkv" file="/m/file.mkv"/></Media>
<Marker type="intro" startTimeOffset="60500" endTimeOffset="120900"/><Marker type="credits" startTimeOffset="2800000" endTimeOffset="2995000" final="1"/>
<Marker type="intro" startTimeOffset="broken"/>
<Chapter index="1" startTimeOffset="0" endTimeOffset="600000"/><Chapter index="2" tag="Second" startTimeOffset="600000" endTimeOffset="1200000"/>
</Video></MediaContainer>"""


class TestThePlan(unittest.TestCase):
	def plan(self, markers=(INTRO, CREDITS), duration=3000, intro=ASK, credits=ASK, countdown=0):
		return SkipPlan(list(markers), duration, intro, credits, countdown)

	def testAsk(self):
		plan = self.plan()
		self.assertEqual([plan.look(x) for x in (59, 60, 100, 119, 121)], [None, ("ask", "intro", 120), ("ask", "intro", 120), None, None])
		self.assertEqual(plan.look(2800), ("ask", "credits", 2995))

	def testRefused(self):
		plan = self.plan()
		plan.refuse(70)
		self.assertIsNone(plan.look(80))
		self.assertEqual(plan.look(2900), ("ask", "credits", 2995))

	def testAcceptedOnlyOnce(self):
		"""The player starts with the picture before the target, that is still in the intro."""
		player = PlayerExtras.__new__(PlayerExtras)
		player.skipPlan, player.skipTarget, player.jumps = self.plan(), 120, []
		player.hideHint = lambda: None
		player.getPlaybackPosition = lambda: 61
		player.skipTo = player.jumps.append
		player.acceptSkip()
		self.assertEqual(player.jumps, [120])
		self.assertTrue(player.isOkUsed)
		self.assertIsNone(player.skipPlan.look(116))

	def testOnItsOwnButOnlyOnce(self):
		plan = self.plan(intro=AUTO)
		self.assertEqual(plan.look(61), ("seek", 120))
		self.assertIsNone(plan.look(65), "gone back to see it")

	def testOff(self):
		plan = self.plan(intro=OFF, credits=OFF)
		self.assertEqual((plan.markers, plan.look(61), plan.look(2801)), ([], None, None))

	def testTheNextTitleComesWithTheCredits(self):
		plan = self.plan(credits=AUTO, countdown=10)
		self.assertEqual([plan.look(x) for x in (2801, 2806, 2811)], [("countdown", 10), ("countdown", 5), ("next",)])

	def testWithoutCreditsAtTheEnd(self):
		plan = self.plan(markers=(MIDDLE,), countdown=10)
		self.assertEqual(plan.look(2550), ("ask", "credits", 2600))
		self.assertEqual(plan.look(2991), ("countdown", 10))

	def testNoNextTitlePlease(self):
		plan = self.plan(credits=OFF, countdown=10)
		plan.look(2801)
		plan.refuse(2802)
		self.assertIsNone(plan.look(2803))

	def testGoneBackAndForth(self):
		plan = self.plan(credits=OFF, countdown=10)
		plan.look(2805)
		self.assertIsNone(plan.look(1000))
		self.assertEqual(plan.look(2850), ("countdown", 10))


class Player(PlayerExtras):
	def __init__(self, position, duration=3000):
		self.position, self.duration, self.sought = position, duration, []
		self.chapters = [{"title": "", "start": x, "end": 0} for x in (0, 600, 1200)]

	def getPlaybackPosition(self):
		return self.position

	def getMediaDuration(self):
		return self.duration

	def doSeek(self, pts):
		self.sought.append(pts // 90000)


class TestTheChapters(unittest.TestCase):
	def go(self, position, method):
		player = Player(position)
		getattr(player, method)()
		return player.sought

	def testForward(self):
		self.assertEqual([self.go(x, "nextChapter") for x in (0, 599, 600, 1500)], [[600], [600], [1200], []])

	def testBack(self):
		self.assertEqual([self.go(x, "previousChapter") for x in (2, 603, 700, 1201)], [[0], [0], [600], [600]])

	def press(self, player, *methods):
		player.sought, player.lastChapterEnd = [], 0
		for method in methods:
			getattr(player, method)()
		return player.sought

	def testTwice(self):
		"""The player goes on saying the old position at first, or one before the chapter."""
		player = Player(1210)
		self.assertEqual(self.press(player, "previousChapter", "previousChapter", "previousChapter", "previousChapter"), [1200, 600, 0, 0])
		self.assertEqual(self.press(player, "previousChapter", "nextChapter", "previousChapter"), [1200, 600])
		player.position = 598
		self.assertEqual(self.press(player, "nextChapter", "nextChapter", "nextChapter"), [600, 1200])

	def testNeverPastTheEnd(self):
		player = Player(10)
		player.skipTo(3000)
		self.assertEqual(player.sought, [2998])


class TestTheTimeOnTheScreen(unittest.TestCase):
	def testOfThePlayerAndNotOfTheService(self):
		service = PlaybackTime(Player(700)).service
		self.assertEqual(service.seek().getPlayPosition(), (0, 700 * 90000))
		self.assertEqual(service.seek().getLength(), (0, 3000 * 90000))
		self.assertEqual(service.cueSheet().getCutList(), [(0, 2), (600 * 90000, 2), (1200 * 90000, 2)])

	def testNotPlayingYet(self):
		self.assertEqual(PlaybackTime(Player(None, 0)).seek().getPlayPosition(), (0, 0))

	def testEverySkinAsksThePlayer(self):
		for name in glob(join(helpers.REPO_ROOT, "src", "DreamPlex", "skins", "*", "skin.xml")):
			with open(name, encoding="utf8") as f:
				text = f.read()
			for widget in fromstring(text).iter("widget"):
				if widget.get("source") == "session.CurrentService":  # only the channel beside the lists
					self.assertEqual([x.get("type") for x in widget.iter("convert")], ["ServiceName"], name)
			self.assertIn('source="playbackTime"', text, name)


class TestTheServer(unittest.TestCase):
	def setUp(self):
		self.mock = MockPMS().start()
		self.addCleanup(self.mock.stop)
		self.mock.add_xml("/library/metadata/1", VIDEO)

	def testItNamesThem(self):
		library = helpers.make_plex_instance(mock=self.mock)
		video = library.getAudioSubtitlesMedia(self.mock.address, "1", "Video", False)["videoData"]
		self.assertEqual(video["markers"], [{"type": "intro", "start": 60, "end": 120}, {"type": "credits", "start": 2800, "end": 2995}])
		self.assertEqual([(x["title"], x["start"]) for x in video["chapters"]], [("", 0), ("Second", 600)])
		self.assertEqual(self.mock.requests[-1]["query"]["includeMarkers"], ["1"])

	def testHttps(self):
		library = helpers.make_plex_instance(mock=self.mock, secureConnection=True)
		self.assertEqual(library.getContentUrl(self.mock.address, "/x"), f"https://{self.mock.address}/x")
		self.assertEqual(helpers.make_plex_instance(mock=self.mock).http, "http")


if __name__ == "__main__":
	unittest.main()
