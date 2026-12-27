# -*- coding: utf-8 -*-
"""A title sent from a phone plays, or the television says why it does not.

For a server of plex.tv, the token of that server is asked from plex.tv each
time. With plex.tv out of reach the code went on with no answer in its hands
and ended in an exception, which the HTTP thread swallows: nothing played and
nothing was said, and the phone had been told that all was well.

Going on without the token is not enough either. A server that wants one sends
no titles, and the player would be opened with an empty list, which ends in an
IndexError on the main loop.

Read in the code on 2026-12-19; not seen on a receiver.
"""
from __future__ import absolute_import

import ast
import os
import sys
import threading
import types
import unittest
from unittest import mock

from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from xml.etree import ElementTree as etree

try:
	from tests import helpers, plexmock
	from tests.plextvmock import PlexTv
except ImportError:  # direct invocation from the tests directory
	import helpers
	import plexmock
	from plextvmock import PlexTv

helpers.setup_environment()

import DreamPlex.DP_PlexLibrary as library
import DreamPlex.DPH_RemoteHandler as remote
import DreamPlex.DPH_SubscriptionManager as subscriptions
from DreamPlex.DPH_Singleton import Singleton

KEY = "/library/metadata/7"
VIDEO = '<MediaContainer size="1"><Video ratingKey="7" key="%s" type="movie" title="A film"><Media id="1"><Part id="2" key="/library/parts/2/file.mkv" file="/film.mkv"/></Media></Video></MediaContainer>' % KEY
SERVERS = '<MediaContainer><Server machineIdentifier="other" accessToken="not this"/><Server machineIdentifier="home" accessToken="for home"/></MediaContainer>'


class _Closed(object):

	def close(self):
		pass


class _Remote(remote.RemoteHandler):
	"""The real handler, without the socket it is made with."""

	def __init__(self, mock):
		self.path = "/player/playback/playMedia?key=%s&address=%s&port=%s&machineIdentifier=home" % (KEY, mock.host, mock.port)
		self.headers, self.client_address, self.wfile = {}, ("127.0.0.1", 0), _Closed()
		self.commands = []
		self.playerCallback = self.commands.append

	def response(self, body, headers={}, code=200):
		pass


class TestRemotePlayback(unittest.TestCase):

	def setUp(self):
		self.addCleanup(setattr, library, "HTTPSConnection", library.HTTPSConnection)
		library.HTTPSConnection = self.plextv = PlexTv()
		self.mock = plexmock.MockPMS().start()
		self.addCleanup(self.mock.stop)

		self.entries = helpers.get_config().plugins.dreamplex.Entries
		self.addCleanup(self.entries.__setitem__, slice(None), self.entries[:])
		del self.entries[:]

		# the library that the screens are using
		self.inUse = helpers.make_plex_instance()
		del self.entries[:]
		Singleton().getPlexInstance(self.inUse)

	def add(self, connectionType, **values):
		return helpers.make_server_config(connectionType=connectionType, machineIdentifier="home",
			host=self.mock.host, port=self.mock.port, **values)

	def play(self):
		"""What reaches the main loop, by the name of the command."""
		handler = _Remote(self.mock)
		handler.answer_request()
		return dict((data["command"], data) for data in handler.commands if data["command"] not in ("idle", "updateCommandId"))

	def tokens(self):
		return set(record["headers"].get("x-plex-token") for record in self.mock.requests)

	def plays(self, commands):
		self.assertEqual(list(commands), ["playMedia"])
		self.assertEqual([entry[1]["ratingKey"] for entry in commands["playMedia"]["listViewList"]], ["7"])
		self.assertIs(Singleton().getPlexInstance(), self.inUse, "it changes when the player opens")

	def says(self, commands, expected):
		self.assertEqual(list(commands), ["showError"])
		self.assertIn(expected, commands["showError"]["message"])
		self.assertIs(Singleton().getPlexInstance(), self.inUse)

	def test_with_the_token_of_that_server(self):
		self.mock.add_xml(KEY, VIDEO)
		self.plextv.answers[("/pms/servers", "token")] = SERVERS
		self.add("2", myplexToken="token")
		self.plays(self.play())
		self.assertEqual(self.tokens(), set(["for home"]))

	def test_plex_tv_out_of_reach_and_the_server_wants_a_token(self):
		self.mock.add_error(KEY, 401)
		self.add("2", myplexToken="token")
		self.says(self.play(), "timed out")

	def test_plex_tv_out_of_reach_and_the_server_does_not(self):
		self.mock.add_xml(KEY, VIDEO)
		self.add("2", myplexToken="token")
		self.plays(self.play())
		self.assertEqual(self.tokens(), set([None]))

	def test_plex_tv_out_of_reach_and_a_token_that_we_have(self):
		# the libraries of plex.tv share one table of tokens, by address. The
		# one that a screen got for this server is used, and is still there
		for answers in (True, False):
			if not answers:
				self.mock.add_error(KEY, 401)
			else:
				self.mock.add_xml(KEY, VIDEO)
			del self.entries[:]
			self.add("2", myplexToken="token")
			self.inUse = library.PlexLibrary(self.entries[0])
			Singleton().getPlexInstance(self.inUse)
			address = "%s:%s" % (self.mock.host, self.mock.port)
			self.inUse.setAccessTokenHeader(address, "browsing")
			self.addCleanup(library.PlexLibrary.g_myplex_accessTokenDict.clear)
			commands = self.play()
			if answers:
				self.plays(commands)
			else:
				self.says(commands, "timed out")
			self.assertEqual(self.tokens(), set(["browsing"]))
			self.assertEqual(self.inUse.get_rawTokenForServer(address), "browsing")

	def test_the_account_can_not_sign_in_and_the_server_wants_a_token(self):
		self.mock.add_error(KEY, 401)
		self.add("0", localAuth=True, myplexUsername="someone", myplexPassword="made up")
		self.says(self.play(), "timed out")
		self.assertEqual([path for method, path, token in self.plextv.asked], ["/users/sign_in.xml"])

	def test_a_server_that_sends_nothing(self):
		self.mock.add_error(KEY, 401)
		self.add("0")
		self.says(self.play(), "401")

	def test_the_same_server_twice_and_one_of_them_plays(self):
		# by plex.tv and by its address, in either order
		self.mock.add_xml(KEY, VIDEO)
		self.plextv.answers[("/pms/servers", "token")] = "<MediaContainer/>"
		real = library.PlexLibrary.getMixedContentFromSection
		self.addCleanup(setattr, library.PlexLibrary, "getMixedContentFromSection", real)
		library.PlexLibrary.getMixedContentFromSection = lambda plex, *args, **kwargs: (
			([], {}) if plex.serverConfig_connectionType == "2" else real(plex, *args, **kwargs))
		for order in ("20", "02"):
			del self.entries[:]
			for connectionType in order:
				self.add(connectionType, myplexToken="token")
			Singleton().getPlexInstance(self.inUse)
			commands = self.play()
			self.plays(commands)
			self.assertEqual(commands["playMedia"]["plexInstance"].serverConfig_connectionType, "0")

	def test_no_server_of_ours(self):
		self.add("0").machineIdentifier.value = "another"
		self.says(self.play(), "not in the settings")

	def playQueue(self, more):
		"""@return: numbers of the titles, the one to start with, whether the next one follows"""
		handler = _Remote(self.mock)
		handler.path += more
		handler.answer_request()
		data = next(x for x in handler.commands if x["command"] == "playMedia")
		return [x[1]["ratingKey"] for x in data["listViewList"]], data["currentIndex"], data["autoPlayMode"], data["listViewList"][data["currentIndex"]][1].get("queue")

	def test_the_next_episodes_come_along(self):
		titles = "".join('<Video ratingKey="%s" key="/library/metadata/%s" playQueueItemID="%s" type="episode" title="x"/>' % x for x in ((6, 6, 60), (7, 7, 70), (8, 8, 80), (7, 7, 90)))
		self.mock.add_xml("/playQueues/3", '<MediaContainer playQueueID="3" playQueueVersion="1" playQueueSelectedItemID="90" size="4">%s</MediaContainer>' % titles)
		self.mock.add_xml(KEY, VIDEO)
		self.add("0")
		titles, position, isPlayedOn, queue = self.playQueue("&containerKey=%2FplayQueues%2F3%3Fown%3D1%26window%3D200")
		self.assertEqual((titles, position, isPlayedOn), (["6", "7", "8", "7"], 3, True))
		self.assertEqual(queue, {"containerKey": "/playQueues/3?own=1&window=200", "playQueueID": "3", "playQueueVersion": "1", "playQueueItemID": "90"})
		self.assertEqual(self.playQueue("&containerKey=%2FplayQueues%2F3&playQueueItemID=70")[1], 1)
		# a queue that is gone, or no queue at all
		for path in ("%2FplayQueues%2F4", "%2Flibrary%2Fmetadata%2F7"):
			self.assertEqual(self.playQueue("&containerKey=" + path), (["7"], 0, False, None))


class _Player(object):
	"""Stands for DP_Player: it notes what it is told."""

	currentIndex, more, isOver, state = 1, True, False, {}

	def __init__(self, session, *args, **kwargs):
		self.session, self.args, self.did = session, args, []
		self.startedByRemotePlayer = kwargs.get("startedByRemotePlayer", False)

	def __getattr__(self, name):
		if name in ("pauseService", "unPauseService", "playNextEntry", "playPreviousEntry", "doSeek", "doSeekRelative", "setVolume", "setStreams", "playTitleOfQueue"):
			return lambda *args: self.did.append((name,) + args)
		raise AttributeError(name)

	def nextPlaylistEntryAvailable(self):
		return self.more

	def leavePlayerConfirmed(self, answer):
		self.session.closed.append(self)

	def getPlayer(self):
		return {"video": {"playerid": 1, "type": "video"}}

	def getPlayerState(self):
		return {"progress": "61000", "duration": "120000", "state": "playing", "lastKey": self.args[0][0] if self.args else KEY, "server": ("http", "10.0.0.5", "32400", "home"), **self.state}

	def getVolume(self):
		return 40


class _Session(object):
	"""A screen closes on the next turn of the main loop, as in the images."""

	in_exec = True

	def __init__(self):
		self.current_dialog, self.closed, self.zapped, self.nav, self.dialog_stack = object(), [], [], self, []

	def openWithCallback(self, callback, screen, *args, **kwargs):
		self.callback, self.current_dialog = callback, screen(self, *args, **kwargs)

	def turn(self):
		while self.closed:
			self.closed.pop()
			self.current_dialog = object()
			self.callback(False)

	def getCurrentlyPlayingServiceOrGroup(self):
		return "live tv"

	def playService(self, service):
		self.zapped.append(service)


class _Standby(object):
	woken, inStandby = 0, None

	@classmethod
	def Power(cls):
		cls.woken += 1
		cls.inStandby = None


class _WithTheMainLoop(unittest.TestCase):
	"""DP_Remote.py needs the player, which can not be imported offline: its
	code runs here with the player of above in its place."""

	def stub(self, name, **values):
		"""A module that is imported when it is needed."""
		module = types.ModuleType(f"DreamPlex.{name}")
		module.__dict__.update(values)
		patch = mock.patch.dict(sys.modules, {module.__name__: module})
		patch.start()
		self.addCleanup(patch.stop)

	def setUp(self):
		path = os.path.join(helpers.REPO_ROOT, "src", "DreamPlex", "DP_Remote.py")
		with open(path, "rb") as handle:
			tree = ast.parse(handle.read(), filename=path)
		tree.body = [node for node in tree.body if not isinstance(node, ast.ImportFrom)]
		self.shown, self.daemon, self.session = [], [], _Session()
		_Standby.woken, _Standby.inStandby = 0, None

		class MessageBox(object):
			TYPE_INFO = 1

		class Notifications(object):
			AddNotification = staticmethod(lambda screen, text, **kwargs: self.shown.append(text))

		self.library = object()
		self.addCleanup(Singleton().getPlexInstance, Singleton().getPlexInstance())
		Singleton().getPlexInstance(self.library)
		self.scope = {"Singleton": Singleton, "SubscriptionManager": subscriptions.SubscriptionManager, "Standby": _Standby, "MessageBox": MessageBox, "Notifications": Notifications, "printl": lambda *args: None, "eTimer": None, "HttpDaemon": None}
		exec(compile(tree, path, "exec"), self.scope)
		self.scope["startPlayback"].__globals__["globalvars"].session = self.session

		self.scope["__name__"], self.scope["__package__"] = "DreamPlex.DP_Remote", "DreamPlex"
		self.stub("DP_Environment", environment=types.SimpleNamespace(open=lambda: None))
		self.stub("DP_Player", DP_Player=_Player)

	def tell(self, command, **data):
		data["command"] = command
		self.scope["globalvars"].daemon = types.SimpleNamespace(commands=[data])
		self.scope["gotThreadMsg"](None)

	def send(self, key):
		self.tell("playMedia", currentKey=key, listViewList=[key], currentIndex=0, libraryName="Mixed", autoPlayMode=False, resumeMode=False, playbackMode="0", startOffset=0, subtitleData=None, plexInstance=f"library of {key}")
		self.session.turn()

	def playing(self):
		dialog = self.session.current_dialog
		return dialog.args[0][0] if isinstance(dialog, _Player) else None


class TestTheCommands(_WithTheMainLoop):

	def test_a_message_is_shown(self):
		_Standby.inStandby = _Standby
		self.tell("showError", message="why")
		self.assertEqual((self.shown, _Standby.woken), (["why"], 1))

	def test_only_a_title_wakes_the_receiver(self):
		_Standby.inStandby = _Standby
		for command in ("idle", "pause", "stop"):
			self.tell(command)
		self.assertEqual(_Standby.woken, 0)
		self.send("a")
		self.assertEqual(_Standby.woken, 1)

	def test_the_player_does_what_the_app_says(self):
		self.send("a")
		player = self.session.current_dialog
		for command, data in (("pause", {}), ("play", {}), ("skipNext", {}), ("skipPrevious", {}), ("stepForward", {}), ("stepBack", {}), ("seekTo", {"offset": "61500"}), ("setVolume", {"volume": "30"}),
				("skipTo", {"key": "b", "itemId": "9"}), ("setStreams", {"audioId": "4", "subtitleId": None})):
			self.tell(command, **data)
		self.assertEqual(player.did, [("pauseService",), ("unPauseService",), ("playNextEntry",), ("playPreviousEntry",),
			("doSeekRelative", 2700000), ("doSeekRelative", -1350000), ("doSeek", 5535000), ("setVolume", 30), ("playTitleOfQueue", "b", "9"), ("setStreams", "4", None)])

	def test_a_menu_over_the_player(self):
		self.send("a")
		player = self.session.current_dialog
		self.session.dialog_stack, self.session.current_dialog = [(object(), True), (player, True)], object()
		self.tell("pause")
		self.assertEqual(player.did, [("pauseService",)])
		self.tell("stop")
		self.assertEqual(self.session.closed, [player])
		player.isOver = True
		self.tell("stop")
		self.tell("play")
		self.assertEqual((self.session.closed, len(player.did)), ([player], 1), "it only waits until it can close")

	def test_not_over_the_ends_of_the_list(self):
		self.send("a")
		player = self.session.current_dialog
		player.more, player.currentIndex = False, 0
		self.tell("skipNext")
		self.tell("skipPrevious")
		self.assertEqual(player.did, [])

	def test_without_a_player_nothing_happens(self):
		for command in ("pause", "play", "skipNext", "skipPrevious", "stepForward", "stepBack", "seekTo", "setVolume", "stop"):
			self.tell(command)
		self.assertEqual(self.session.zapped, [])

	def test_the_next_title_replaces_the_one_that_plays(self):
		self.send("a")
		self.send("b")
		self.assertEqual((self.playing(), self.session.zapped), ("b", []))

	def test_the_same_title_again_after_it_was_left_with_the_remote_control(self):
		self.send("a")
		self.session.current_dialog.leavePlayerConfirmed(True)
		self.session.turn()
		self.assertEqual((self.playing(), self.session.zapped), (None, ["live tv"]))
		self.send("a")
		self.assertEqual(self.playing(), "a")

	def test_stop_brings_live_tv_back(self):
		self.send("a")
		self.assertEqual(Singleton().getPlexInstance(), "library of a")
		self.tell("stop")
		self.session.turn()
		self.assertEqual((self.playing(), self.session.zapped), (None, ["live tv"]))
		self.assertIs(Singleton().getPlexInstance(), self.library, "the screens below go on with their own")

	def test_a_title_waits_until_the_standby_screen_is_gone(self):
		"""enigma2 crashes if a screen is opened while the one on top still closes."""
		timers = []

		class Timer(object):
			def __init__(self):
				self.callback = []
				timers.append(self)

			def start(self, ms, singleShot):
				pass

		self.scope["eTimer"] = Timer
		self.session.in_exec = False
		self.send("a")
		self.assertIsNone(self.playing())
		timers[0].callback[0]()
		self.assertIsNone(self.playing())
		self.session.in_exec = True
		timers[0].callback[0]()
		self.assertEqual((self.playing(), len(timers)), ("a", 1))


class TestTheAnswers(unittest.TestCase):
	"""What the app gets, over a real connection."""

	def setUp(self):
		self.commands = []
		self.session = types.SimpleNamespace(current_dialog=object(), dialog_stack=[])
		self.subMgr = subscriptions.SubscriptionManager()
		self.subMgr.session = self.session

		class Handler(remote.RemoteHandler):
			session, subMgr = self.session, self.subMgr
			playerCallback = staticmethod(self.commands.append)
			protocol_version = "HTTP/1.0"

		self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
		self.server.daemon_threads = True
		self.addCleanup(self.server.server_close)
		self.addCleanup(self.server.shutdown)
		threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

	def ask(self, path):
		connection = HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=5)
		self.addCleanup(connection.close)
		connection.request("GET", path, headers={"X-Plex-Client-Identifier": "phone"})
		answer = connection.getresponse()
		self.assertEqual(answer.status, 200, path)
		return etree.fromstring(answer.read())

	def video(self, tree):
		return [line for line in tree.findall("Timeline") if line.get("type") == "video"][0]

	def test_every_command_is_answered(self):
		for name in ("playback/pause", "playback/play", "playback/stop", "playback/skipNext", "playback/skipPrevious", "playback/stepForward", "playback/stepBack",
				"playback/seekTo?offset=1000", "playback/setParameters?volume=20", "playback/setParameters?shuffle=1", "timeline/unsubscribe", "timeline/subscribe?port=1", "mirror/details"):
			self.assertEqual(self.ask("/player/" + name).get("status"), "OK", name)
		self.assertIn({"command": "setVolume", "volume": "20"}, self.commands)

	def test_who_we_are(self):
		name = helpers.get_config().plugins.dreamplex.boxName
		self.addCleanup(setattr, name, "value", name.value)
		name.value = u"Pit's <K\u00fcche>"
		player = self.ask("/resources").find("Player")
		self.assertEqual((player.get("title"), player.get("product")), (name.value, "DreamPlex"))

	def test_the_state_without_a_player(self):
		tree = self.ask("/player/timeline/poll?commandID=5")
		self.assertEqual((tree.get("commandID"), tree.get("location"), self.video(tree).get("state")), ("5", "navigation", "stopped"))

	def test_the_state_of_the_player(self):
		self.session.current_dialog = _Player(self.session)
		tree = self.ask("/player/timeline/poll?commandID=6")
		line = self.video(tree)
		self.assertEqual(tree.get("location"), "fullScreenVideo")
		self.assertEqual([line.get(name) for name in ("state", "time", "duration", "seekRange", "volume", "ratingKey", "address", "port", "machineIdentifier")],
			["playing", "61000", "120000", "0-120000", "40", "7", "10.0.0.5", "32400", "home"])
		self.assertNotIn("audioStream", line.get("controllable"))

	def test_the_queue_and_the_streams(self):
		player = self.session.current_dialog = _Player(self.session)
		player.state = {"queue": {"containerKey": "/playQueues/3?own=1&window=200", "playQueueItemID": "90"}, "streams": {"audioStreamID": "4", "subtitleStreamID": 0}}
		line = self.video(self.ask("/player/timeline/poll?commandID=6"))
		self.assertEqual([line.get(name) for name in ("containerKey", "key", "playQueueItemID", "audioStreamID", "subtitleStreamID")], ["/playQueues/3?own=1&window=200", KEY, "90", "4", "0"])
		self.assertIn("audioStream,subtitleStream", line.get("controllable"))


class TestTheSubscribers(unittest.TestCase):

	def setUp(self):
		self.addCleanup(setattr, subscriptions.requests, "post", subscriptions.requests.post)
		self.sent = []
		subscriptions.requests.post = lambda host, port, path, body, *args: self.sent.append((host, body))
		self.manager = subscriptions.SubscriptionManager()
		self.manager.session = types.SimpleNamespace(current_dialog=_Player(None), dialog_stack=[])
		for name in ("a", "b"):
			self.manager.addSubscriber("http", name, "1", name, "0")

	def test_one_that_is_silent_is_dropped_the_other_stays(self):
		for second in range(40):
			self.manager.updateCommandID("a", str(second))
			self.manager.notify(self.manager.session.current_dialog.getPlayer())
		self.assertEqual(list(self.manager.subscribers), ["a"])

	def test_the_end_of_a_title_is_told_once(self):
		self.manager.removeSubscriber("b")
		self.manager.notify({"video": {"playerid": 1, "type": "video"}})
		self.manager.session.current_dialog = object()
		for _turn in range(3):
			self.manager.notify({})
		self.assertEqual([b'state="playing"' in body for host, body in self.sent], [True, False])


if __name__ == "__main__":
	unittest.main()
