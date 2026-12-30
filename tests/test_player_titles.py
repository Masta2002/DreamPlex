# -*- coding: utf-8 -*-
"""From one title to the next, into standby and back, cover, audio track.
DP_Player needs the InfoBar of enigma2, so its handlers are compiled out of
the source (see test_session_reports)."""

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: E402

helpers.setup_environment()

import DreamPlex.DP_Players as playersModule  # noqa: E402
from DreamPlex.DPH_Common import getSizedUrl  # noqa: E402
import test_session_reports as reports  # noqa: E402

HANDLERS = (
	"nextPlaylistEntryAvailable", "leaveTitle", "endWinding", "playNextEntry", "playPreviousEntry", "doEofInternal", "onStandby", "stopWatchers", "leaveAfterStandby",
	"startAudioWatcher", "audioTrackWatcher", "setAudioTrack", "getLanguageName", "startSubtitleWatcher", "startTimelineWatcher",
	"setPoster", "showPoster", "onPosterLoaded", "renderPoster", "buildPosterData", "removeTempPoster", "getServiceTitle",
	"playTitleOfQueue", "getStreams", "setStreams", "tellServer",
)
LANGUAGES = {"de": ("German", ""), "deu": ("German", ""), "ger": ("German", ""), "en": ("English", ""), "eng": ("English", "")}


class Tracks(object):
	def __init__(self, languages, current=0):
		self.languages, self.current, self.selected = languages, current, []

	def getNumberOfTracks(self):
		return len(self.languages)

	def getCurrentTrack(self):
		return self.current

	def getTrackInfo(self, index):
		return type("Info", (), {"getLanguage": lambda x: self.languages[index]})()

	def selectTrack(self, index):
		self.selected.append(index)


class Switch(object):
	def __init__(self, value):
		self.value = value


class TitlesCase(reports.PlayerCase):
	def setUp(self):
		before = reports.HANDLERS
		reports.HANDLERS = before + HANDLERS
		try:
			reports.PlayerCase.setUp(self)
		finally:
			reports.HANDLERS = before
		self.scope = type(self.player).onStandby.__globals__
		self.scope.update({
			"PlaybackClock": reports.PlaybackClock,
			"LanguageCodes": LANGUAGES, "players": playersModule.players,
			"language": type("Language", (), {"getLanguage": staticmethod(lambda: "de_DE")}),
			"AUDIO_ATTEMPTS": 3, "AUDIO_INTERVAL_MS": 1000, "SUBTITLE_INTERVAL_MS": 3000,
			"Standby": type("Standby", (), {"inStandby": None}),
		})
		patch = mock.patch.object(playersModule, "LanguageCodes", LANGUAGES)
		patch.start()
		self.addCleanup(patch.stop)
		self.closed, self.played = [], []
		self.player.close = self.closed.append
		self.player.playMedia = lambda: self.played.append(self.player.currentIndex)
		self.player.hideHint = lambda: None
		self.player.seekAction = 0
		self.player.tempPoster = None
		self.player.listViewList = [None, None]
		self.player.listCount = 1  # two titles
		self.player.currentIndex = 0
		self.player.autoPlayMode = True

	def stopped(self):
		self.reports.deliver()
		return [x for x in self.said() if x[0] == "stopped"]


class TestTheEndOfATitle(TitlesCase):
	def testTheLastOfTwoTitlesIsPlayed(self):
		self.player.playbackClock.start(5990)
		self.player.doEofInternal(True)
		self.assertEqual(self.played, [1])
		self.assertFalse(self.player.nextPlaylistEntryAvailable())

	def testTheTitleBeforeItIsWatched(self):
		self.player.playbackClock.start(5700)
		self.player.doEofInternal(True)
		self.assertEqual(self.stopped(), [("stopped", "session-A", reports.LENGTH)])

	def testABrokenConnectionIsNotTheEnd(self):
		self.player.autoPlayMode = False
		self.player.doEofInternal(True)
		self.assertEqual(self.stopped(), [("stopped", "session-A", 600)])

	def testSkippingATitleKeepsItsPosition(self):
		self.player.playNextEntry()
		self.assertEqual(self.stopped(), [("stopped", "session-A", 600)])


class TestTheApp(TitlesCase):
	"""What an app asks for besides pause and stop."""

	def testATitleOfTheQueue(self):
		self.player.listViewList = [(x, {"key": x, "playQueueItemID": y}) for x, y in (("a", "1"), ("b", "2"), ("a", "3"))]
		for key, itemId, expected in (("a", "3", [2]), ("a", "3", []), ("b", None, [1]), ("c", "9", []), (None, None, [])):
			self.player.playTitleOfQueue(key, itemId)
			self.assertEqual(self.played, expected, (key, itemId))
			self.played.clear()

	def testSoundAndSubtitles(self):
		sound, told, shown = Tracks(["de", "en"], 1), [], []
		interfaces = {"audioTracks": sound, "subtitle": type("Subtitles", (), {"getSubtitleList": staticmethod(lambda: [(2, 0, 1, 0, "de"), (3, 1, 6, 0, "en")])})}
		self.player.getServiceInterface = interfaces.get
		self.player.enableSubtitleNow = shown.append
		self.player.disableSubtitleNow = lambda: shown.append(None)
		self.player.tellServer = lambda setStream, streamId, track: told.append((setStream, streamId, track["partid"]))
		library = self.player.plexInstance = type("Library", (), {"setAudioById": "sound", "setSubtitleById": "subtitles"})
		self.player.playbackData = {"tracks": {"2": [{"id": "10", "partid": "1"}, {"id": "11", "partid": "1"}], "3": [{"id": "20", "partid": "1"}, {"id": "21", "partid": "1"}]}}
		self.player.playbackType = "0"
		self.assertEqual(self.player.getStreams(), {"audioStreamID": "11", "subtitleStreamID": 0})
		self.player.selected_subtitle = (3, 1, 6, 0, "en")
		self.assertEqual(self.player.getStreams()["subtitleStreamID"], "21")

		self.player.setStreams("10")
		self.player.setStreams(subtitleId="21")
		self.player.setStreams(subtitleId="0")
		self.player.setStreams("99", "98")
		self.assertEqual((sound.selected, shown), ([0], [(3, 1, 6, 0, "en"), None]))
		self.assertEqual(told, [(library.setAudioById, "10", "1"), (library.setSubtitleById, "21", "1"), (library.setSubtitleById, 0, "1")])

		self.player.playbackType = "1"  # the server has put them into the stream
		self.assertEqual(self.player.getStreams(), {})
		self.player.setStreams("10")
		self.assertEqual(sound.selected, [0])


class TestTheClock(TitlesCase):
	def startAt(self, resume):
		self.player.resume = resume
		self.player.resumeStamp = 1200
		self.player.startTimelineWatcher()
		return self.player.playbackClock.tell()

	def testResumed(self):
		self.assertEqual(self.startAt(True), 1200)

	def testFromTheStartAlthoughThereIsAResumePoint(self):
		self.assertEqual(self.startAt(False), 0)

	def testBackFromTheLibrary(self):
		clock = self.player.playbackClock
		self.later(30)
		self.player.startTimelineWatcher(clock)
		self.assertEqual(self.player.playbackClock.tell(), 630)


class TestStandby(TitlesCase):
	def testTheServerIsToldAndThePlayerLeaves(self):
		class inStandby(object):
			prev_running_service = "the stream"

		self.scope["Standby"].inStandby = inStandby
		self.player.leaveAfterStandby()
		self.assertEqual(self.closed, [])

		self.player.onStandby(None)
		self.player.onStandby(None)
		self.assertIsNone(inStandby.prev_running_service)
		self.assertEqual(self.stopped(), [("stopped", "session-A", 600)])
		self.assertGreater(self.player.timelineWatcher.stopped, 0)

		self.player.leaveAfterStandby()
		self.assertEqual(self.closed, [(False, )])


class TestTheAudioTrack(TitlesCase):
	def select(self, languages, current=0):
		tracks = Tracks(languages, current)
		self.player.getServiceInterface = lambda name: tracks
		return self.player.setAudioTrack(), tracks.selected

	def testTheLanguageOfTheReceiver(self):
		for name in ("de", "ger", "deu", "de-DE", "German"):
			self.assertEqual(self.select(["eng", name]), (True, [1]), name)

	def testNothingToChange(self):
		self.assertEqual(self.select(["deu", "eng"]), (True, []))
		self.assertEqual(self.select(["deu", "eng", "deu"], 2), (True, []))
		self.assertEqual(self.select(["eng", "und"]), (True, []))

	def testItWaitsForTheTracksButNotForEver(self):
		self.scope["config"] = type("config", (), {"plugins": type("p", (), {"dreamplex": type("d", (), {"autoLanguage": Switch(True)})})})
		tracks = Tracks([])
		self.player.getServiceInterface = lambda name: tracks
		self.player.startAudioWatcher()
		for x in range(3):
			self.assertEqual(self.player.audioWatcher.stopped, 0)
			self.player.audioTrackWatcher()
		self.assertEqual(self.player.audioWatcher.stopped, 1)


class TestTheDisplay(TitlesCase):
	def name(self, **data):
		self.player.title = "Pilot"
		self.player.selection = ("", data)
		return self.player.getServiceTitle()

	def testAnEpisodeNamesItsShow(self):
		self.assertEqual(self.name(type="episode", grandparentTitle="Show", parentIndex="1", index="2"), "Show - S01E02 Pilot")
		self.assertEqual(self.name(type="episode", grandparentTitle="Show"), "Show - Pilot")

	def testTheRestKeepsItsTitle(self):
		self.assertEqual(self.name(type="movie"), "Pilot")
		self.player.selection = None
		self.assertEqual(self.player.getServiceTitle(), "Pilot")


class TestTheCover(TitlesCase):
	def setUp(self):
		TitlesCase.setUp(self)
		# only this server: with a second one of the same name the files have other names
		servers = mock.patch.object(helpers.get_config().plugins.dreamplex, "Entries", [self.player.plexInstance.getServerConfig()])
		servers.start()
		self.addCleanup(servers.stop)
		self.loads, self.shown = [], []
		self.scope.update({
			"fileExists": lambda path: False, "join": os.path.join, "getSizedUrl": getSizedUrl,
			"downloadToFile": lambda url, target, header, onDone, screen: self.loads.append((url, target)),
			"config": type("config", (), {"plugins": type("p", (), {"dreamplex": type("d", (), {"mediafolderpath": Switch("/m/"), "lcd4linux": Switch(False)})})}),
		})
		self.player.width, self.player.height, self.player.EXpicloadPoster = 10, 15, type("pic", (), {"setPara": lambda *x: None})()
		self.player.showPoster = lambda: self.shown.append(self.player.whatPoster)

		# a skin without a cover
		type(self.player).__getitem__ = lambda player, name: type("widget", (), {"instance": None, "hide": lambda x: None})()

	def title(self, isShow, media_id, **data):
		self.player.isShow, self.player.media_id, self.player.show_id = isShow, media_id, "77"
		self.player.selection = ("", dict(data, server=self.player.server))
		self.player.setPoster()

	def testEachTitleHasItsOwn(self):
		self.title(False, "1", thumb="u1&width=999&height=999")
		self.title(False, "2", thumb="u2")
		self.assertEqual(self.loads, [("u1&width=10&height=15", "/m/testserver_1_poster_10x15_v2.jpg"), ("u2", "/m/testserver_2_poster_10x15_v2.jpg")])
		self.player.onPosterLoaded(self.loads[0][1], None)  # too late
		self.assertEqual(self.shown, [])
		self.player.onPosterLoaded(self.loads[1][1], None)
		self.assertEqual(self.shown, [self.loads[1][1]])

	def testAnEpisode(self):
		self.title(True, "1", art="episode", parentThumb="season")
		self.title(True, "1", art="episode")  # never as the cover of the season
		self.assertEqual(self.loads, [("season", "/m/testserver_77_poster_10x15_v2.jpg"), ("episode", "/m/testserver_1_poster_10x15_v2.jpg")])


if __name__ == "__main__":
	unittest.main()
