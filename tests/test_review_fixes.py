# -*- coding: utf-8 -*-
"""Library, player and lists: what the second review of December 2026 fixed."""

import os
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock
from xml.etree import ElementTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: E402

helpers.setup_environment()

import plexmock  # noqa: E402
import test_review_player as review  # noqa: E402

import DreamPlex.DP_Display as display  # noqa: E402
import DreamPlex.DP_Lyrics as lyrics  # noqa: E402
import DreamPlex.DP_Mappings as mappings  # noqa: E402
import DreamPlex.DP_NewTitles as newTitles  # noqa: E402
import DreamPlex.DP_Syncer as syncer  # noqa: E402
import DreamPlex.DP_ThreeD as threeD  # noqa: E402
from DreamPlex import _  # noqa: E402
from DreamPlex.DP_PlexLibrary import PlexLibrary  # noqa: E402

PTS = 90000


class TestTheLibrary(unittest.TestCase):

	def setUp(self):
		self.mock = plexmock.MockPMS().start()
		self.addCleanup(self.mock.stop)
		self.plex = helpers.make_plex_instance(mock=self.mock)

	def test_the_token_does_not_follow_to_another_host(self):
		other = plexmock.MockPMS().start()
		self.addCleanup(other.stop)
		other.add_xml("/x", "<MediaContainer/>")
		self.plex.setAccessTokenHeader(self.mock.address, "secret")
		# the same receiver under two names: for the token these are two servers
		self.mock.add_redirect("/x", "http://localhost:%s/x" % other.port)
		self.plex.doRequest("http://%s/x" % self.mock.address, extraHeaders={"X-Plex-Token": "secret", "X-Else": "stays"})
		self.assertEqual(self.mock.requests[-1]["headers"]["x-plex-token"], "secret")
		self.assertNotIn("x-plex-token", other.requests[-1]["headers"])
		self.assertEqual(other.requests[-1]["headers"]["x-else"], "stays")

	def test_and_stays_with_the_same_host(self):
		self.mock.add_xml("/y", "<MediaContainer/>")
		self.mock.add_redirect("/x", "/y")
		self.plex.setAccessTokenHeader(self.mock.address, "secret")
		self.plex.doRequest("http://%s/x" % self.mock.address)
		self.assertEqual([x["headers"].get("x-plex-token") for x in self.mock.requests], ["secret", "secret"])
		hosts = {self.plex.getHostOfServer(x) for x in ("10.0.0.5:32400", "10.0.0.5:443", "10-0-0-5.0123abc.plex.direct:32400", "10.0.0.5")}
		self.assertEqual(hosts, {"10.0.0.5"})

	def test_names_that_begin_like_an_address(self):
		for url, server, path in (("http://httpserver:1/a/b?c=http://x/y", "httpserver:1", "/a/b?c=http://x/y"), ("plex.example:2/a", "plex.example:2", "/a"), ("https://plexbox", "plexbox", "/")):
			self.assertEqual((self.plex.getServerFromURL(url), self.plex.getUrlPathFormURL(url)), (server, path))

	def test_the_subtitles_belong_to_the_chosen_version(self):
		title = ElementTree.fromstring("""<Video><Media><Part id="1" key="/1"><Stream id="10" streamType="3" key="/s/10" codec="srt"/><Stream id="11" streamType="3" key="/s/11" codec="srt" selected="1"/></Part></Media>
			<Media><Part id="2" key="/2"><Stream id="20" streamType="3" forced="1" default="1" index="4" languageCode="ger"/></Part></Media></Video>""")
		data = {"parts": [], "external": {}, "pictures": {}}
		self.plex.g_tracks, self.plex.g_forcedSubtitles = {}, {}
		self.plex.g_serverConfig.useForcedSubtitles.value = True
		self.plex.addVersions("s:1", title, data)
		self.assertEqual({x: y["id"] for x, y in data["external"].items()}, {0: "11"}, "the one that is selected, not the first one")
		self.plex.setSelectedVersion(0)
		self.assertIsNone(self.plex.getSelectedEmbeddedSubtitleData())
		self.plex.setSelectedVersion(1)
		self.assertEqual(self.plex.getSelectedEmbeddedSubtitleData()["id"], "20")

	def test_a_name_is_not_looked_up_on_the_main_loop(self):
		serverConfig = helpers.make_server_config()
		serverConfig.connectionType.value, serverConfig.dns.value = "1", "plex.example"
		with mock.patch("socket.gethostbyname", side_effect=AssertionError("looked up")):
			self.assertEqual(PlexLibrary(serverConfig).g_host, "plex.example")


class _Seek(object):
	"""What a service tells about its position."""

	def __init__(self, position, length):
		self.position, self.length = position, length

	def getPlayPosition(self):
		return self.position

	def getLength(self):
		return self.length

	def seek(self):
		return self


class TestThePlayer(review.PlayerCase):

	def resume(self, position, length, playbackType="0", canSeek=True):
		"""@return: number of attempts, the jumps"""
		player, jumps = self.player, []
		service = _Seek(position, length)
		player.session = types.SimpleNamespace(nav=types.SimpleNamespace(getCurrentService=lambda: service))
		player.getSeek = lambda: service if canSeek else None
		player.doSeek = jumps.append
		player.playbackType, player.mhSeekHack, player.resumeStamp = playbackType, 0, 600.0
		player.seekwatcherThread = watcher = review.Timer()
		watcher.start(900)
		count = 0
		while watcher.isActive() and count < 50:
			count += 1
			player.seekWatcher()
		return count, jumps

	def test_the_jump_to_the_resume_point(self):
		self.assertEqual(self.resume((0, 2 * PTS), (0, 6000 * PTS)), (1, [600 * PTS]))

	def test_a_stream_without_a_position_is_not_waited_for_for_good(self):
		self.assertEqual(self.resume((-1, 0), (-1, 0), playbackType="1"), (5, [600 * PTS]))
		self.assertEqual(self.resume((-1, 0), (-1, 0)), (20, [600 * PTS]))

	def test_a_jump_that_enigma2_would_turn_down_is_not_taken_for_done(self):
		count, jumps = self.resume((0, 2 * PTS), (0, 6000 * PTS), canSeek=False)
		self.assertEqual((count, jumps, self.player.resumeStamp), (50, [], 600.0))

	def test_exit_in_the_question_for_the_minute(self):
		jumps = []
		self.player.skipTo = jumps.append
		for answer in (None, 0, 12):
			self.player.seekToMinute(answer)
		self.assertEqual(jumps, [720])

	def test_the_transcoder_is_kept_alive_in_a_pause_only(self):
		self.player.transcoderHeartbeat = None
		self.scope["eTimer"] = review.Timer
		self.player.pauseService()
		first = self.player.transcoderHeartbeat
		self.assertTrue(first.isActive())
		self.player.unPauseService()
		self.assertFalse(first.isActive())
		self.player.pauseService()
		self.assertIs(self.player.transcoderHeartbeat, first)
		self.player.unPauseService()
		self.player.playbackType, self.player.transcoderHeartbeat = "0", None
		self.player.pauseService()
		self.assertIsNone(self.player.transcoderHeartbeat, "nothing is transcoded")

	def test_subtitles_chosen_by_hand_stay(self):
		self.player.subtitleData = {"id": 1, "languageCode": "de"}
		self.player.subtitleWatcher = watcher = review.Timer()
		watcher.start(3000)
		self.player.selected_subtitle = (2, 0, 1, 0, "eng")
		self.player.getCurrentServiceSubtitle = lambda: self.fail("asked for the tracks")
		self.player.subtitleChecker()
		self.assertFalse(watcher.isActive())

	def test_the_answer_for_the_app_while_a_title_loads(self):
		self.player.selection, self.player.isOver = ("1", {"server": "10.0.0.5:32400"}), False
		self.player.media_id, self.player.loading = "9", object()
		state = self.player.getPlayerState()
		self.assertEqual((state["state"], state["progress"], state["lastKey"], state["server"][1:3]), ("buffering", 0, "/library/metadata/9", ("10.0.0.5", "32400")))
		self.player.loading, self.player.playbackData = None, {}
		self.assertEqual((self.player.getPlayerState()["state"], self.player.getPlayerState()["progress"]), ("playing", 600000))
		self.player.seekstate = self.player.SEEK_STATE_EOF
		self.assertEqual(self.player.getPlayerState(), {})

	def test_back_from_the_library_with_a_letter_chosen(self):
		"""The list is shorter then, and the title has another place in it."""
		player = self.player
		title = {"title": "B", "resumeStamp": "0"}
		player.sessionData, player.currentIndex = ({7: title}, None, "id", 7), 0
		player.listViewList = [("B", {"ratingKey": "b"})]
		for name in ("renderPoster", "setPlayerData", "setEnigmaServiceId", "showBuffer", "startExtras"):
			setattr(player, name, lambda: None)
		player.startTimelineWatcher = lambda clock: None
		player.resumePlayerData()
		self.assertEqual((player.playerData, player.selection[0]), ({0: title}, "B"))

	def test_the_app_says_where_to_go_on(self):
		self.player.startOffset, self.player.playSelectedMedia, self.player.setPlayerData = 61000, lambda: None, lambda: None
		self.player.currentIndex = 0
		self.player.onPlayerDataReady({"resumeStamp": 5}, None)
		self.player.currentIndex = 1
		self.player.onPlayerDataReady({"resumeStamp": 5}, None)
		self.assertEqual([self.player.playerData[x]["resumeStamp"] for x in (0, 1)], [61000, 5])

	def test_no_dialog_of_enigma2_is_left(self):
		gone = []
		self.player.session = types.SimpleNamespace(deleteDialog=gone.append)
		self.player.hideVBILineScreen, self.player.screenSaver = "line", "saver"
		self.player.onPlayerClosed()
		self.assertEqual(gone, ["line", "saver"])


class TestTheLists(unittest.TestCase):

	def rows(self, content=None):
		folder = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, folder)
		rows = mappings.DPS_MappingsEntryList.__new__(mappings.DPS_MappingsEntryList)
		rows.serverID, rows.location = "1", os.path.join(folder, "mountMappings")
		if content is not None:
			with open(rows.location, "w", encoding="utf-8") as handle:
				handle.write(content)
		return rows

	def test_a_new_number_is_not_that_of_another_row(self):
		rows = self.rows('<xml><server id="1"><mapping id="5"/><mapping id="2"/></server></xml>')
		rows.addNewMapping("/a", "/b")
		self.assertEqual([x.get("id") for x in mappings.getXmlContent(rows.location).iter("mapping")], ["5", "2", "6"])

	def test_a_damaged_file_is_not_written_over(self):
		rows = self.rows("<xml><server")
		with self.assertRaises(OSError):
			rows.addNewMapping("/a", "/b")
		with open(rows.location, encoding="utf-8") as handle:
			self.assertEqual(handle.read(), "<xml><server")


class TestTheRest(unittest.TestCase):

	def test_a_line_of_a_song_without_a_time(self):
		text = lyrics.LyricsText('<Lyrics><Line><Span text="one" startOffset="1000"/></Line><Line/><Line><Span text="two" startOffset="5000"/></Line></Lyrics>')
		self.assertTrue(text.hasTimes)
		self.assertEqual([text.lines[text.getIndex(x, 0)][1] for x in (1.5, 5.5)], ["", "two"])
		self.assertFalse(lyrics.LyricsText('<Lyrics><Line><Span text="one"/></Line></Lyrics>').hasTimes)

	def test_the_names_of_3d_films(self):
		names = {x: threeD.threeD.any.search(x) is not None for x in ("Film.Half-OU.1080p.mkv", "Film.Side.by.Side.mkv", "Film.3D.HSBS.mkv", "Film.mkv", "You.mkv", "Side.Street.mkv")}
		self.assertEqual([x for x in names if names[x]], ["Film.Half-OU.1080p.mkv", "Film.Side.by.Side.mkv", "Film.3D.HSBS.mkv"])

	def test_a_run_that_was_stopped_ends_although_a_new_one_begins(self):
		runs = []
		titles_ = newTitles.NewTitles()
		titles_.getSizes = lambda name: set()
		setting = helpers.get_config().plugins.dreamplex.newTitles
		self.addCleanup(setattr, setting, "value", setting.value)
		setting.value = True
		titles_.work = lambda plex, jobs, stopped: runs.append(stopped)
		entry = ("Films", 1, "movieEntry", {"type": "movie", "isSectionRoot": True, "contentUrl": "http://x/1"})
		with mock.patch.object(newTitles, "runInThread", lambda work, onDone, screen: work()):
			titles_.start(None, [entry])
			titles_.stop()
			titles_.start(None, [entry])
		self.assertEqual([x.is_set() for x in runs], [True, False])

	def test_a_display_of_16_lines(self):
		setting = helpers.get_config().plugins.dreamplex.displayLongTitles
		self.addCleanup(setattr, setting, "value", setting.value)
		builders = [x for x in vars(display).values() if hasattr(x, "fitTitle") and not isinstance(x, type)]
		self.assertTrue(builders)
		for value in ("scroll", "pages", "shrink"):
			setting.value = value
			for builder in builders:
				builder.getTitle((0, 0, 132, 0), 12, "")
				builder.fitTitle("A long title that does not fit", builder.titleBox)

	def test_the_sync_reads_each_list_once(self):
		asked = []

		def rows(name, *keys):
			def answer(url):
				asked.append(url)
				return [(x, {"ratingKey": x, "server": "s:1", "key": "/k/%s" % x, "title": x, "summary": "long"}, None, None, "http://s:1/k/%s" % x) for x in keys], {}
			return answer

		thread = syncer.BackgroundMediaSyncer("sync", helpers.make_server_config())
		thread.plexInstance = types.SimpleNamespace(
			getAllSections=lambda: [("Shows", 1, "showEntry", {"contentUrl": "http://s:1/library/sections/2"})], getListOfSection=lambda url, name: "%s/%s" % (url, name),
			getShowsFromSection=rows("shows", "a", "b"), getSeasonsOfShow=rows("seasons", "c"), getEpisodesOfSeason=rows("episodes", "d", "e"))
		thread.getSizes = lambda: set()
		seen = []
		thread.syncTitle = lambda data, sizes: seen.append(data) or (1, 0)
		thread.run()
		self.assertEqual(asked, ["http://s:1/library/sections/2/all"] + ["http://s:1/k/a", "http://s:1/k/c", "http://s:1/k/b", "http://s:1/k/c"])
		self.assertEqual([x["ratingKey"] for x in seen], list("abcdecde"))
		self.assertNotIn("summary", seen[0], "a whole library would not fit into the memory")
		self.assertEqual(thread.messages[-1], (syncer.THREAD_FINISHED, _("Finished: %d new pictures, %d failed.") % (8, 0)))
		progress = [x[1] for x in thread.messages if x[0] == syncer.THREAD_PROGRESS]
		self.assertTrue(progress[-1].endswith(": 0"), progress)


if __name__ == "__main__":
	unittest.main()
