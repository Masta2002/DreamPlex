# -*- coding: utf-8 -*-
"""Player and remote control: what the review of December 2026 found."""

import os
import socket
import sys
import threading
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: E402

helpers.setup_environment()

import test_player_titles as titles  # noqa: E402
import test_remote_play as remotePlay  # noqa: E402
import test_session_reports as reports  # noqa: E402

import DreamPlex.DPH_PlexGdm as gdm  # noqa: E402
import DreamPlex.DPH_RemoteHandler as handler  # noqa: E402
import DreamPlex.DPH_RemoteListener as listener  # noqa: E402
import DreamPlex.DPH_StillPicture as stillPicture  # noqa: E402

HANDLERS = (
	"playDisc", "onDiscClosed", "setMainFilm",
	"onMediaOptionsReady", "showProblem", "onPlayerDataReady", "playSelectedMedia", "checkResume", "showBuffer", "removeTempPoster", "seekWatcher", "seekToStartPos", "seekToMinute", "getPlayer", "getPlayerState", "resumePlayerData", "setEnigmaServiceId",
	"play", "playMedia", "buildPlayerData", "bufferFull", "bufferInfo", "exitFunction", "onExitAnswered", "subtitleChecker", "enableSubtitleNow", "disableSubtitleNow",
	"onPlayerClosed", "leavePlayer", "getSubtitlePosition", "startSubtitleTrack", "showSubtitleTrack",
)


class Timer(reports._Timer):
	active = False

	def start(self, ms, singleShot=False):
		reports._Timer.start(self, ms, singleShot)
		self.active = True

	def stop(self):
		reports._Timer.stop(self)
		self.active = False

	def isActive(self):
		return self.active


class PlayerCase(titles.TitlesCase):
	def setUp(self):
		before = titles.HANDLERS
		titles.HANDLERS = before + HANDLERS
		try:
			titles.TitlesCase.setUp(self)
		finally:
			titles.HANDLERS = before
		self.asked = []  # (work, onDone) of the requests to the server
		self.exitMode = types.SimpleNamespace(value="2")
		self.player.shown = False
		self.scope.update({
			"runInThread": lambda work, onDone, screen=None: self.asked.append((work, onDone)),
			"RESUME_ATTEMPTS": 5, "RESUME_ATTEMPTS_NO_POSITION": 20, "join": os.path.join,
			"config": types.SimpleNamespace(plugins=types.SimpleNamespace(dreamplex=types.SimpleNamespace(exitFunction=self.exitMode)),
				misc=types.SimpleNamespace(standbyCounter=types.SimpleNamespace(removeNotifier=lambda function: None))),
			"_": lambda text: text,
			"MessageBox": types.SimpleNamespace(TYPE_YESNO=0),
		})
		del self.player.playMedia
		self.lib.setPlaybackType = lambda mode: None
		self.lib.getMediaOptionsToPlay = lambda mediaId, *args, **kwargs: mediaId
		self.player.wantedPlayer = self.player.startOffset = None
		self.player.listViewList = [(str(x), {"ratingKey": str(x), "server": "s", "tagType": "Video"}) for x in range(3)]
		self.player.listCount = 2
		self.player.playbackMode = "1"
		self.player.playerData = {0: {}}
		self.player.setPoster = lambda: None
		self.player.skipTimer, self.player.timelineWatcher = Timer(), Timer()
		self.player.skipTimer.start(1000)
		self.sound = []
		self.player.doPause = self.sound.append


class TestTheNextTitle(PlayerCase):
	def testTheCountdownEndsWithTheTitle(self):
		"""It went on each second until the server had answered, and each time one title further."""
		hidden = []
		self.player.hideHint = lambda: hidden.append(True)
		self.player.playNextEntry(EOF=True)
		self.assertEqual((self.player.skipTimer.active, hidden), (False, [True]))

	def testTheTranscoderOfTheTitleBeforeIsStopped(self):
		self.player.playNextEntry()
		self.reports.deliver()
		self.assertEqual(self.said(), [("stopped", "session-A", 600), ("torn down", "session-A")])

	def testNextTwice(self):
		done = []
		self.player.onMediaOptionsReady = lambda options, error: done.append(options)
		self.player.playNextEntry()
		self.player.playNextEntry()
		for work, onDone in self.asked:
			onDone(work(), None)
		self.assertEqual((self.player.currentIndex, done), (2, ["2"]))
		self.reports.deliver()
		self.assertEqual([x[0] for x in self.said()], ["stopped", "torn down"], "a title is left once")

	def testStopWhileTheNextOneLoads(self):
		self.player.playbackClock.start(5700)
		self.player.playNextEntry(EOF=True)
		self.player.leavePlayerConfirmed(True)
		self.assertEqual(self.stopped(), [("stopped", "session-A", reports.LENGTH)], "watched, and it stays that")

	def testTheEndToldTwice(self):
		self.player.doEofInternal(True)
		self.player.doEofInternal(False)
		self.assertEqual(self.player.currentIndex, 1)

	def testOverTheEnds(self):
		for method, index, expected in (("playNextEntry", 2, 0), ("playPreviousEntry", 0, 2), ("playPreviousEntry", 2, 1), ("playPreviousEntry", 20, 2)):
			self.player.currentIndex = index
			getattr(self.player, method)()
			self.assertEqual(self.player.currentIndex, expected, (method, index))

	def testAnExtraWithoutAList(self):
		self.player.listViewList, self.player.listCount = [], -1
		self.player.playNextEntry()
		self.player.playPreviousEntry()
		self.assertEqual((self.asked, self.reports.handed), ([], []))

	def testTheAnswerAboutResumingIsTheOneOfThisTitle(self):
		seen = []
		player = self.player
		player.resume = True  # the title before
		player.playbackData = {}
		player.session = types.SimpleNamespace(nav=types.SimpleNamespace(stopService=lambda: None, getCurrentService=lambda: None,
			playService=lambda service: seen.append(player.resume)))
		player.sref = player.subtitleData = None
		player.plexInstance = types.SimpleNamespace(getSelectedEmbeddedSubtitleData=lambda: None)
		for name in ("setServiceReferenceData", "startStreamCheck", "startTimelineWatcher", "startAudioWatcher", "startExtras", "disableSubtitleNow"):
			setattr(player, name, lambda: None)
		player.play()
		self.assertEqual(seen, [False])


class TestTheSubtitlesOfTheServer(PlayerCase):
	def testTheTrackIsShownAsSoonAsThePlayerKnowsIt(self):
		shown = []
		lists = [None, [], [(2, 0, 1, 0, "eng"), (2, 1, 1, 0, "ger")]]
		self.scope.update({"SUBTITLE_START_MS": 500, "SUBTITLE_ATTEMPTS": 9, "eTimer": Timer})
		self.player.enableSubtitleNow = shown.append
		self.player.getServiceInterface = lambda name: types.SimpleNamespace(getSubtitleList=lambda: lists.pop(0))
		self.player.startSubtitleTrack(1)
		watcher = self.player.subtitleWatcher
		for x in range(3):
			self.assertTrue(watcher.isActive())
			self.player.showSubtitleTrack()
		self.assertEqual((shown, watcher.isActive(), self.player.subtitleWatcher), ([(2, 1, 1, 0, "ger")], False, None))


	def testWhereTheyAreInTheListOfThePlayer(self):
		"""A file next to the film was handed over, and nobody turned it on."""
		inside = {"3": [{}, {}]}
		self.scope["players"] = types.SimpleNamespace(PROGRAMS={5002: "exteplayer3"})
		for service, playbackType, data, wanted in (
			(5002, "0", {"subtitlePosition": 1, "tracks": inside}, 1),
			(4097, "0", {"subtitlePosition": 1, "tracks": inside}, None),  # enigma2 finds it by its language
			(5002, "0", {"hasSubtitleFile": True, "tracks": inside}, 2),
			(5002, "1", {"hasSubtitleFile": True, "tracks": inside}, 0),  # a converted film has none inside
			(4097, "0", {"hasSubtitleFile": True, "tracks": inside}, 0),
			(4097, "1", {"hasSubtitleFile": True, "tracks": {}}, 0),
			(5002, "1", {"subtitlePosition": 1}, None),  # drawn into the picture
			(5002, "0", {}, None)
		):
			self.player.ENIGMA_SERVICE_ID, self.player.playbackType, self.player.playbackData = service, playbackType, data
			self.assertEqual(self.player.getSubtitlePosition(), wanted, (service, playbackType, data))


class TestLeaving(PlayerCase):
	def testTheTitleEndsWithAMenuOpen(self):
		"""enigma2 raises an error when a screen is closed that is not on top."""
		self.player.autoPlayMode = self.player.execing = False
		self.player.doEofInternal(True)
		self.assertEqual((self.closed, self.player.skipTimer.active), ([], False))
		self.player.leaveAfterStandby()  # the menu is gone
		self.assertEqual(self.closed, [(False, )])

	def testAFilmThatWasSeenIsHandedBack(self):
		"""The caller offers similar titles for it."""
		data = {"type": "movie"}
		self.player.getTitleData, self.player.reportEnd = lambda: data, lambda EOF=False: None
		for answer, isSeen, isExtra, wanted in (("EOF", True, False, (False, data)), ("EOF", False, False, (False, )), ("EOF", True, True, (False, )), (True, True, False, (False, ))):
			self.player.isSeen, self.player.isExtraData, self.player.execing = isSeen, isExtra, True
			self.player.leavePlayerConfirmed(answer)
			self.assertEqual(self.closed.pop(), wanted)

	def testThePlayerClosesWhereEnigma2LetsIt(self):
		"""close() in onExecBegin is kept for the next time by enigma2: the screen stayed black and took no key."""
		with open(os.path.join(helpers.REPO_ROOT, "src", "DreamPlex", "DP_Player.py"), encoding="utf-8") as handle:
			source = handle.read()
		self.assertIn("self.onShown.append(self.leaveAfterStandby)", source)
		self.assertNotIn("onExecBegin.append", source)

	def testStandbyWhileATitleLoads(self):
		self.player.onPlayerDataReady = lambda *args: self.fail("it starts in standby")
		self.player.media_id = "1"
		self.player.buildPlayerData("http://test/1")
		self.player.onStandby(None)
		self.asked[0][1]({}, None)

	def testBackToTheLibraryWithoutACover(self):
		self.player.exitFunction()
		self.assertEqual(self.closed, [(True, (self.player.playerData, None, reports.MOVIE_ID, 0))])

	def testExitWhileATitleLoads(self):
		self.player.playNextEntry()
		self.player.currentIndex = 0  # one that has been played before
		self.player.exitFunction()
		self.assertEqual(self.closed, [(False, )])

	def testExitCanBeTurnedOff(self):
		self.exitMode.value = "0"
		self.player.exitFunction()
		self.assertEqual(self.closed, [])

	def testExitTakesTheInfoBarAwayFirst(self):
		"""Who was used to that from TV ended the film (openATV board, 2027-01-01)."""
		self.player.hide = lambda: setattr(self.player, "shown", False)
		for mode, expected in (("0", 0), ("1", 1), ("2", 1)):
			del self.closed[:]
			self.exitMode.value, self.player.shown = mode, True
			self.player.exitFunction()
			self.assertEqual((self.closed, self.player.shown), ([], False), mode)
			self.player.exitFunction()
			self.assertEqual(len(self.closed), expected, mode)

	def testExitAsksFirst(self):
		asked = []
		self.exitMode.value = "3"
		self.player.session = types.SimpleNamespace(openWithCallback=lambda callback, *args: asked.append(callback), nav=self.player.session.nav)
		self.player.exitFunction()
		asked[0](False)
		asked[0]()
		self.assertEqual(self.closed, [])
		asked[0](True)
		self.assertEqual(self.closed, [(False, )])
		asked[0](True)  # over already
		self.assertEqual(len(self.closed), 1)

	def testNothingIsAskedWhileATitleLoads(self):
		self.exitMode.value = "3"
		self.player.playNextEntry()
		self.player.shown = True
		self.player.exitFunction()
		self.assertEqual(self.closed, [(False, )])

	def testTheSoundIsBackAfterWinding(self):
		for leave in (self.player.onPlayerClosed, self.player.playNextEntry):
			self.player.seekAction = 8
			leave()
			self.assertEqual((self.player.seekAction, self.sound), (0, [False]))
			del self.sound[:]
		del self.player.seekAction  # OpenViX does not wind like this
		self.player.onPlayerClosed()
		self.assertEqual(self.sound, [])


class TestAPauseAndTheBuffer(PlayerCase):
	def testTheSignOnTheDisplay(self):
		said = []
		self.player.onChangedEntry = [lambda *args: said.append(args)]
		for text in (">", "||", "END", ">> 4x", "<< 8x", "/2"):
			self.player.showStateOnDisplay((0, 0, 0, text))
		self.assertEqual(said, [(">", "", 0), ("||", "", 1), ("END", "", 2), (">> 4x", "4x", 3), ("<< 8x", "8x", 4), ("/2", "/2", 5)])

	def testAFullBufferDoesNotEndAPause(self):
		self.player.pauseService()
		self.player.bufferFull()
		self.assertEqual(self.player.seekstate, self.player.SEEK_STATE_PAUSE)

	def testThePlayersOfServiceAppAreNotAsked(self):
		"""enigma2 hands out a tuple with nothing in it, reading it ends the whole GUI."""
		asked = []
		self.player.session = types.SimpleNamespace(nav=types.SimpleNamespace(getCurrentService=lambda: asked.append(1)))
		for number, expected in ((5001, 0), (5002, 0), (4097, 1)):
			self.player.ENIGMA_SERVICE_ID = number
			self.player.bufferInfo()
			self.assertEqual(len(asked), expected)

	def testItDoesNotKeepTheReportsFromLeaving(self):
		self.player.timelineWatcher.start(5000)
		self.player.bufferFull()
		self.assertEqual(len(self.player.timelineWatcher.started), 1)
		self.player.timelineWatcher.stop()
		self.player.bufferFull()
		self.assertTrue(self.player.timelineWatcher.active)

	def testAJumpThatIsTurnedDownMovesNothing(self):
		self.player.getSeek = lambda: None
		self.player.doSeek(1000 * 90000)
		self.player.doSeekRelative(30 * 90000)
		self.assertEqual(self.player.playbackClock.tell(), 600)
		del self.player.getSeek
		self.player.doSeek(1000 * 90000)
		self.player.doSeekRelative(30 * 90000)
		self.assertEqual(self.player.playbackClock.tell(), 1030)


class TestTheSubtitles(PlayerCase):
	def choose(self, *subtitles):
		chosen = []
		self.player.enableSubtitle = chosen.append
		self.player.getCurrentServiceSubtitle = lambda: types.SimpleNamespace(getSubtitleList=lambda: subtitles)
		self.player.subtitleData = {"id": 1, "languageCode": "de"}
		self.player.plexInstance = types.SimpleNamespace(getServerConfig=lambda: types.SimpleNamespace(useForcedSubtitles=types.SimpleNamespace(value=False)))
		self.player.subtitleWatcher = Timer()
		self.player.subtitleChecker()
		return chosen

	def testAKindThatIsNotKnownDoesNotEndTheSearch(self):
		german = (2, 1, 4, 0, "ger")
		self.assertEqual(self.choose((2, 0, 7, 0, "eng"), german), [None, german])

	def testTheOneThatWasChosenOfSomeInOneLanguage(self):
		forced, text, whole = (3, 0, 6, 0, "ger"), (2, 1, 1, 0, "ger"), (3, 2, 6, 0, "ger")
		self.player.playbackData = {"tracks": {"3": [{"id": 4}, {"id": 5}, {"id": 1}]}}
		self.assertEqual(self.choose(forced, text, whole), [None, whole])
		self.assertEqual(self.choose(forced, text), [None, forced])  # the player does not know it
		self.assertEqual(self.choose(forced, text, (3, 2, 6, 0, "eng")), [None, forced])  # counted in another way


class TestTheCommandsOfTheApp(remotePlay._WithTheMainLoop):
	def testATitleSentWhileOneFromTheLibraryPlays(self):
		"""It was put aside for good, and started after the next one that was sent."""
		timers = []

		def makeTimer():
			timers.append(Timer())
			return timers[-1]

		self.scope["eTimer"] = makeTimer
		self.session.openWithCallback(lambda answer: None, remotePlay._Player, ["local"])
		self.send("a")
		self.assertIsNone(self.playing())
		timers[0].callback[0]()
		self.assertEqual(self.playing(), "a")
		self.session.current_dialog.leavePlayerConfirmed(True)
		self.session.turn()
		self.assertEqual((self.playing(), self.session.zapped), (None, ["live tv"]))

	def testTheStateRightAfterItWasTurnedOn(self):
		self.assertFalse(self.scope["isRemoteRunning"]())


class TestTheDaemon(unittest.TestCase):
	def testTheOldestCommandFirst(self):
		daemon = listener.HttpDaemon(None)
		for command in ("stop", "playMedia"):
			daemon.addCommand({"command": command})
		self.assertEqual([daemon.commands.pop()["command"] for x in range(2)], ["stop", "playMedia"])

	def testAPortThatIsTaken(self):
		port = helpers.get_config().plugins.dreamplex.remotePort
		self.addCleanup(setattr, port, "value", port.value)
		with socket.socket() as other:
			other.bind(("", 0))
			other.listen()
			port.value = other.getsockname()[1]
			daemon = listener.HttpDaemon(None)
			daemon.isRunning = True
			daemon.openPort = type("Server", (listener.ThreadingHTTPServer,), {"allow_reuse_address": False})
			daemon.run()
		self.assertEqual((daemon.httpd, daemon.isRunning), (None, False))
		daemon.stop()

	def testNoSearchPossible(self):
		self.addCleanup(setattr, listener, "PlexGdm", listener.PlexGdm)
		self.addCleanup(setattr, listener, "getMyIp", listener.getMyIp)
		listener.PlexGdm, listener.getMyIp = None, lambda: "127.0.0.1"
		daemon = listener.HttpDaemon(None)
		self.assertTrue(daemon.start(), "another try does not help")
		self.assertFalse(daemon.isRunning)

	def testTheReceiverIsFasterThanItsNetwork(self):
		self.addCleanup(setattr, listener, "getMyIp", listener.getMyIp)
		listener.getMyIp = lambda: None
		self.assertFalse(listener.HttpDaemon(None).start())


class TestTheRequests(unittest.TestCase):
	def ask(self, path):
		commands, answers = [], []

		class Handler(handler.RemoteHandler):
			def __init__(self):
				self.path, self.headers, self.client_address = path, {}, ("127.0.0.1", 0)
				self.playerCallback = commands.append

			def response(self, body, headers=None, code=200):
				answers.append(code)

		Handler().answer_request()
		return answers, [x["command"] for x in commands]

	def testNonsenseStaysAwayFromTheMainLoop(self):
		for query in ("setParameters?volume=loud", "seekTo?offset=nan", "seekTo?offset=1e999", "pause?commandID=x"):
			self.assertEqual(self.ask("/player/playback/" + query), ([400], []), query)

	def testTheRest(self):
		self.assertEqual(self.ask("/player/playback/seekTo?offset=1000.5"), ([200], ["updateCommandId", "seekTo"]))
		self.assertEqual(self.ask("/player/playback/stepBack?commandID=3"), ([200], ["updateCommandId", "stepBack"]))

	def testThePlayerIsAskedOnTheMainLoop(self):
		self.addCleanup(setattr, handler, "callOnMainLoop", handler.callOnMainLoop)
		waiting, answers = [], []
		asked = threading.Event()

		def later(function, *args):
			waiting.append(function)
			asked.set()

		handler.callOnMainLoop = later
		threads = []

		class Handler(handler.RemoteHandler):
			subMgr = types.SimpleNamespace(msg=lambda players: threads.append(threading.current_thread()) or "INSERTCOMMANDID")

			def __init__(self):
				pass

			def getPlayers(self):
				return {}

			def response(self, body, headers=None, code=200):
				answers.append(body)

		thread = threading.Thread(target=lambda: Handler().answerPoll("5"))
		thread.start()
		self.assertTrue(asked.wait(5))
		waiting[0]()
		thread.join(5)
		self.assertEqual((threads, answers), ([threading.current_thread()], ["5"]))


class TestTheSearch(unittest.TestCase):
	def setUp(self):
		self.addCleanup(setattr, gdm, "getMyIp", gdm.getMyIp)
		self.addCleanup(setattr, gdm, "getBoxInformation", gdm.getBoxInformation)
		gdm.getMyIp, gdm.getBoxInformation = lambda: "10.0.0.9", lambda: ("maker", "box")
		self.client = gdm.PlexGdm()
		self.client.setClientDetails()

	def testEachLineOfTheReceiver(self):
		lines = self.client.client_data.splitlines()
		self.assertIn("Product: box (10.0.0.9)", lines)
		self.assertTrue([x for x in lines if x.startswith("Version: ")])

	def testAnAppThatSearchesIsAnswered(self):
		"""The question is bytes: compared with a text it ended the thread."""
		client, sent = self.client, []

		class Socket(object):
			def __init__(self, *args):
				self.questions = [b"something else", b"M-SEARCH * HTTP/1.1\r\n"]

			def __enter__(self):
				return self

			def __exit__(self, *args):
				sent.append("closed")

			def setsockopt(self, *args):
				pass

			bind = settimeout = setsockopt

			def recvfrom(self, size):
				if self.questions:
					return self.questions.pop(0), ("app", 1)
				client._registration_is_running = False
				raise TimeoutError

			def sendto(self, data, address):
				sent.append((data.split()[0], address[0]))

		self.addCleanup(setattr, gdm, "socket", gdm.socket)
		gdm.socket = Socket
		client._registration_is_running = True
		client.client_update()
		self.assertEqual(sent, [(b"HELLO", "239.0.0.250"), (b"HTTP/1.0", "app"), (b"BYE", "239.0.0.250"), "closed"])

	def testAServer(self):
		server = self.client.getServer("10.0.0.5", "HTTP/1.0 200 OK\r\nServer-Class: secondary\r\nName: At home: cellar\r\nPort: 32400\r\n")
		self.assertEqual([server[x] for x in ("server", "serverName", "port")], ["10.0.0.5", "At home: cellar", "32400"])


class TestTheBackdropVideo(unittest.TestCase):
	def testShownOnceThereIsOne(self):
		shown = []
		picture = stillPicture.StillPicture(None)
		picture.showiframe = types.SimpleNamespace(showStillpicture=shown.append, finishStillPicture=lambda: shown.append("end"))
		for attributes in (None, []):  # openATV, OpenViX
			picture.skinAttributes = attributes
			picture.postWidgetCreate(None)
			picture.setStillPicture("a.m1v" if attributes is None else "a2.m1v")
		self.assertEqual(shown, [], "a skin without the widget")
		picture.skinAttributes = [("position", "0,0")]
		picture.postWidgetCreate(None)
		for name in ("b.m1v", "b.m1v", "c.m1v"):
			picture.setStillPicture(name)
		picture.finishStillPicture()
		self.assertEqual(shown, ["b.m1v", "c.m1v", "end"])


if __name__ == "__main__":
	unittest.main()
