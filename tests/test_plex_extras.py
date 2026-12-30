# -*- coding: utf-8 -*-
"""Search, cast, rating, subtitles, watchlist, lyrics, speed and the way round, on a server that answers."""
import socket
import unittest
from unittest import mock

try:
	from tests import helpers, plexmock, test_wall
except ImportError:  # direct invocation from the tests directory
	import helpers
	import plexmock
	import test_wall

helpers.setup_environment()

import DreamPlex.DP_Wall as wall
import DreamPlex.DPH_Relay as relay
import DreamPlex.DP_TitleMenu as title_menu
import DreamPlex.DP_PlayerExtras as player_extras
from Components.config import config
import DreamPlex.DP_MusicCover as music_cover
from DreamPlex.DP_Lyrics import DPS_Lyrics, LyricsText
from DreamPlex.DP_PlexExtras import PlexExtras

video, container = test_wall.video, test_wall.container
GUID = 'guid="plex://movie/abc"'


class _Case(test_wall._Case):

	def setUp(self):
		test_wall._Case.setUp(self)
		self.extras = PlexExtras(self.plex)
		self.address = self.server.address
		for name, value in (("runInThread", self.atOnce),):
			patch = mock.patch.object(title_menu, name, value)
			patch.start()
			self.addCleanup(patch.stop)

	def atOnce(self, work, onDone, screen=None):
		try:
			result = work()
		except Exception as e:
			onDone(None, e)
		else:
			onDone(result, None)

	def asked(self, path):
		return [x for x in self.server.requests if x["path"] == path]


class TestTheSearch(_Case):

	HUBS = '<MediaContainer><Hub type="movie">%s</Hub><Hub type="show"><Directory ratingKey="50" key="/library/metadata/50/children" type="show" title="Alien Nation"/></Hub><Hub type="actor"><Directory key="/x" type="tag" title="Alien"/></Hub><Hub type="track"><Track ratingKey="70" key="/library/metadata/70" type="track" title="Alien Song"><Media><Part key="/p/70.mp3"/></Media></Track></Hub><Hub type="top">%s</Hub></MediaContainer>'

	def test_all_kinds_each_once(self):
		self.server.add_xml("/hubs/search", self.HUBS % (video("1", "Alien"), video("1", "Alien")))
		rows = self.extras.search(self.address, "a & ü")[0]
		self.assertEqual([(x[0], x[1]["type"], x[1]["tagType"]) for x in rows], [("Alien", "movie", "Video"), ("Alien Nation", "show", "Directory"), ("Alien Song", "track", "Track")])
		self.assertEqual(self.asked("/hubs/search")[0]["query"]["query"], ["a & ü"])

	def test_nothing_says_so(self):
		self.server.add_xml("/hubs/search", "<MediaContainer/>")
		screen = self.open(wall.DPS_PosterWall, "mixed", lambda: self.extras.search(self.address, "x"), "x", False)
		self.assertEqual(screen["status"].text, "Nothing was found.")

	def test_a_song_is_played_as_music(self):
		self.server.add_xml("/hubs/search", self.HUBS % (video("1", "Alien"), ""))
		screen = self.open(wall.DPS_PosterWall, "mixed", lambda: self.extras.search(self.address, "x"), "x", False)
		screen.press("left", "ok")
		player, args = screen.session.opened[-1][1:3]
		self.assertEqual((player, len(args[0]), args[1], args[2]), (self.player, 1, 0, "music"))


class TestThePeople(_Case):

	def test_from_the_page_to_the_titles_of_all_libraries(self):
		self.server.add_xml("/library/sections/1/all", container(video("1", "Alien")))
		self.server.add_xml("/library/sections/2/all", container('<Directory ratingKey="50" key="/library/metadata/50/children" type="show" title="Lost"/>'))
		self.server.add_xml("/library/sections", '<MediaContainer><Directory key="1" type="movie"/><Directory key="2" type="show"/><Directory key="3" type="artist"/></MediaContainer>')
		entry = self.load("/library/sections/1/all")[0][0]
		self.server.add_xml("/library/metadata/1", '<MediaContainer><Video ratingKey="1"><Director id="8" tag="Scott"/><Role id="9" tag="Weaver" role="Ripley"/><Role tag="nobody"/></Video></MediaContainer>')
		screen = self.open(wall.DPS_TitleDetails, entry, "movies")
		screen.press("left")
		self.assertEqual(screen["list"].rows, ["Scott  (Director)", "Weaver  (Ripley)"])
		screen.press("down", "ok")
		opened, args = screen.session.opened[-1][1:3]
		self.assertIs(opened, wall.DPS_PosterWall)
		self.server.reset_requests()
		self.assertEqual([x[0] for x in args[1]()[0]], ["Alien", "Lost"])
		self.assertEqual([x["query"].get("actor") for x in self.server.requests if x["path"].endswith("/all")], [["9"], ["9"]])


class TestTheMenuOfATitle(_Case):

	def wall(self, more=""):
		self.server.add_xml("/library/sections/1/all", container(video("1", "Alien", more=more)))
		return self.open(wall.DPS_PosterWall, "movies", lambda: self.load("/library/sections/1/all"))

	def choose(self, screen, index):
		callback, _screen, _args, kwargs = screen.session.opened[-1]
		callback(kwargs["list"][index])

	def test_stars(self):
		screen = self.wall('userRating="6.0"')
		self.assertIn("My rating: 3/5", screen["info"].text)
		self.server.add_raw("/:/rate", "text/plain", "")
		screen.press("menu")
		self.choose(screen, 0)
		self.assertEqual(screen.session.opened[-1][3]["selection"], 2)
		self.choose(screen, 0)
		request = self.asked("/:/rate")[0]
		self.assertEqual((request["method"], request["query"]["key"], request["query"]["rating"]), ("PUT", ["1"], ["10"]))
		self.assertIn("My rating: 5/5", screen["info"].text)
		screen.press("menu")
		self.choose(screen, 0)
		self.choose(screen, 5)
		self.assertEqual(self.asked("/:/rate")[1]["query"]["rating"], ["-1"])
		self.assertNotIn("My rating", screen["info"].text)

	def test_a_server_that_says_no(self):
		screen = self.wall()
		self.server.add_error("/:/rate", 500)
		screen.press("menu")
		self.choose(screen, 0)
		self.choose(screen, 0)
		self.assertIs(screen.session.opened[-1][1], title_menu.MessageBox)
		self.assertNotIn("My rating", screen["info"].text)

	def test_subtitles(self):
		screen = self.wall()
		self.server.add_xml("/library/metadata/1/subtitles", '<MediaContainer><Stream key="/library/streams/x?y=1" title="Alien.srt" providerTitle="OpenSubtitles" codec="srt" languageCode="eng"/></MediaContainer>')
		before = '<MediaContainer><Video ratingKey="1"><Media><Part id="2">%s</Part></Media></Video></MediaContainer>'
		self.server.add_xml("/library/metadata/1", before % "")
		self.server.add_raw("/library/parts/2", "text/plain", "")
		screen.press("menu")
		self.choose(screen, 1)
		rows = screen.session.opened[-1][3]["list"]
		self.assertEqual([x[0] for x in rows], ["Alien.srt (OpenSubtitles, SRT)", "Search in another language"])

		def arrive(seconds):
			self.server.add_xml("/library/metadata/1", before % '<Stream id="77" streamType="3" language="English" format="srt"/>')

		with mock.patch("DreamPlex.DP_PlexExtras.sleep", arrive):
			self.choose(screen, 0)
		put = [x for x in self.asked("/library/metadata/1/subtitles") if x["method"] == "PUT"]
		self.assertEqual(put[0]["query"]["key"], ["/library/streams/x?y=1"])
		self.assertEqual(self.asked("/library/parts/2")[0]["query"]["subtitleStreamID"], ["77"])
		self.assertIn("The subtitles are there", screen.session.opened[-1][2][0])

	def test_subtitles_that_never_come(self):
		self.server.add_xml("/library/metadata/1", container(video("1", "Alien")))
		self.server.add_xml("/library/metadata/1/subtitles", "<MediaContainer/>")
		with mock.patch("DreamPlex.DP_PlexExtras.sleep") as wait:
			self.assertFalse(self.extras.loadSubtitle(self.address, "1", "/x"))
		self.assertEqual(wait.call_count, PlexExtras.SUBTITLE_TRIES)


class TestTheWatchlist(_Case):

	def setUp(self):
		_Case.setUp(self)
		self.plex.serverConfig_myplexToken = "account"
		patch = mock.patch.object(PlexExtras, "DISCOVER", "http://%s/discover" % self.address)
		patch.start()
		self.addCleanup(patch.stop)

	def test_only_with_an_account(self):
		def names():
			return [x[0] for x in self.plex.getMenuOfServer("x")]

		self.assertEqual(names(), ["Search everywhere", "Watchlist", "Plex channels"])
		self.plex.serverConfig_myplexToken = ""
		self.assertEqual(names(), ["Search everywhere"])

	def test_a_home_user_does_not_get_the_list_of_the_owner(self):
		settings = self.plex.getServerConfig()
		for name, value in (("myplexHomeUsers", True), ("myplexCurrentHomeUser", "Kid"), ("myplexCurrentHomeUserId", 7), ("myplexId", "5"), ("myplexToken", "account")):
			setting = getattr(settings, name)
			self.addCleanup(setattr, setting, "value", setting.value)
			setting.value = value
		self.assertIsNone(self.extras.getAccountToken())
		self.plex.serverConfig_myplexToken = "token of the kid"  # changed to since the start
		self.assertEqual(self.extras.getAccountToken(), "token of the kid")

	def test_what_the_server_has_comes_first(self):
		self.server.add_xml("/discover/library/sections/watchlist/all", '<MediaContainer><Video ratingKey="zzz" guid="plex://movie/zzz" type="movie" title="Gone" thumb="https://image/x"/><Video ratingKey="abc" guid="plex://movie/abc" type="movie" title="Alien"/></MediaContainer>')
		self.server.add_xml("/library/all", container(video("1", "Alien", more=GUID)))
		screen = self.open(wall.DPS_PosterWall, "mixed", lambda: self.extras.getWatchlist(self.address), "", False)
		self.assertEqual([(x[0], x[1]["tagType"], x[1]["ratingKey"]) for x in screen.entries], [("Alien", "Video", "1"), ("Gone", "Online", "zzz")])
		screen.press("left")
		self.assertIn("not on this server", screen["info"].text)
		screen.press("ok", "green", "yellow")
		self.assertTrue(all(x[1] is title_menu.MessageBox for x in screen.session.opened))
		self.assertEqual(len(screen.getTitleFunctions(screen.entries[1])), 1)
		self.assertEqual({x["headers"].get("x-plex-token") for x in self.server.requests if x["path"].startswith("/discover")}, {"account"})

	def test_on_and_off(self):
		path = "/discover/library/metadata/abc/userState"
		for state, action, answer in (("", "addToWatchlist", True), ('watchlistedAt="1700000000"', "removeFromWatchlist", False)):
			self.server.add_xml(path, "<MediaContainer><UserState %s/></MediaContainer>" % state)
			self.server.add_raw("/discover/actions/" + action, "text/plain", "")
			self.assertIs(self.extras.changeWatchlist("abc"), answer)
			self.assertEqual(self.server.requests[-1]["query"]["ratingKey"], ["abc"])

	def test_an_account_that_does_not_answer_changes_nothing(self):
		self.server.add_error("/discover/library/metadata/abc/userState", 500)
		self.assertIsNone(self.extras.changeWatchlist("abc"))
		self.assertEqual([x for x in self.server.requests if "/actions/" in x["path"]], [])

	def test_an_episode_stands_for_its_show(self):
		for data, guid in (({"type": "episode", "guid": "plex://episode/1", "grandparentGuid": "plex://show/2"}, "2"), ({"type": "movie", "guid": "local://5"}, None), ({}, None)):
			self.assertEqual(self.extras.getGuid(data), guid)


class TestTheLyrics(_Case):

	XML = '<MediaContainer><Lyrics><Line><Span text="One" startOffset="1000"/></Line><Line/><Line><Span text="Two " startOffset="5000"/><Span text="b"/></Line></Lyrics></MediaContainer>'

	def test_the_kinds(self):
		for text, lines, hasTimes in (
			("[ar:Me]\n[00:01.50][01:02]One\n[00:05:20]Two", [(1.5, "One"), (5.2, "Two"), (62.0, "One")], True),
			("One\n\nTwo", [(None, "One"), (None, ""), (None, "Two")], False),
			(b"\xef\xbb\xbfOne", [(None, "One")], False), (None, [], False), ("<broken", [], False)):
			read = LyricsText(text)
			self.assertEqual((read.lines, read.hasTimes), (lines, hasTimes))
		self.assertEqual([x[1] for x in LyricsText(self.XML).lines], ["One", "", "Two b"])

	def test_the_line(self):
		timed, plain = LyricsText("[00:01]a\n[00:05]b"), LyricsText("a\nb\nc\nd")
		self.assertEqual([timed.getIndex(x, 9) for x in (0, 1, 4, 5, 99)], [-1, 0, 0, 1, 1])
		self.assertEqual([plain.getIndex(x, 100) for x in (0, 49, 50, 100, 300)], [0, 1, 2, 3, 3])
		self.assertEqual(plain.getIndex(5, 0), 0)

	def test_from_the_server(self):
		self.server.add_xml("/library/metadata/7", '<MediaContainer><Track><Media><Part><Stream streamType="2"/><Stream streamType="4" key="/library/streams/9"/></Part></Media></Track></MediaContainer>')
		self.server.add_raw("/library/streams/9", "text/plain", "[00:01]a")
		self.assertEqual(LyricsText(self.extras.getLyrics(self.address, "7")).lines, [(1.0, "a")])
		self.server.add_xml("/library/metadata/7", "<MediaContainer><Track/></MediaContainer>")
		self.assertIsNone(self.extras.getLyrics(self.address, "7"))

	def test_the_screen(self):
		position = [0]
		with mock.patch("DreamPlex.DP_Lyrics.Label", test_wall._Widget), mock.patch("DreamPlex.DP_Lyrics.eTimer"), mock.patch.object(DPS_Lyrics, "onHide", [], create=True):
			screen = test_wall.real(DPS_Lyrics)(None, lambda: position[0], lambda: 10)
			screen.setData("[00:01]a\n[00:05]b")
			seen = []
			for position[0] in (0, 1, 6):
				screen.follow()
				seen.append([screen["line%d" % x].text for x in (3, 4, 5)])
			self.assertEqual(seen, [["", "", "a"], ["", "a", "b"], ["a", "b", ""]])
			screen.setData(None)
			self.assertEqual(screen["line4"].text, "There are no lyrics for this song.")


class TestTheCoverOfASong(unittest.TestCase):

	SONG = {"type": "track", "title": "Lied", "ratingKey": "101", "parentRatingKey": "1", "grandparentTitle": "Band", "parentTitle": "Album", "server": "x", "parentThumb": "http://x/photo?a=1&width=999&height=999"}

	def newPlayer(self, data):
		player = player_extras.PlayerExtras()
		player.session, player.plexInstance, player.lyrics, player.musicCover = mock.Mock(), mock.Mock(), None, None
		player.getTitleData = lambda: data
		return player

	def test_only_for_songs(self):
		for data, isWanted, expected in ((self.SONG, True, True), (self.SONG, False, False), ({"type": "movie"}, True, False)):
			player = self.newPlayer(data)
			with mock.patch.object(player_extras.config.plugins.dreamplex.musicCover, "value", isWanted):
				player.showMusicCover()
			self.assertEqual(player.musicCover is not None, expected)

	def test_the_lyrics_have_its_place(self):
		player = self.newPlayer(self.SONG)
		player.showMusicCover()
		cover = player.musicCover
		player.lyrics = mock.Mock()
		player.showMusicCover()
		self.assertIsNone(player.musicCover)
		player.session.deleteDialog.assert_called_once_with(cover)
		player.endLyrics()
		self.assertIsNotNone(player.musicCover)

	def test_what_is_shown(self):
		screen = mock.MagicMock(COVER=400, factor=1.5, wanted=None)
		parts = {x: mock.Mock() for x in ("cover", "song", "artist", "album")}
		screen.__getitem__.side_effect = parts.__getitem__
		plex = mock.Mock(**{"getPicturePrefix.return_value": "home"})
		with mock.patch.object(music_cover, "downloadToFile") as load:
			music_cover.DPS_MusicCover.showSong(screen, self.SONG, plex)
			music_cover.DPS_MusicCover.showSong(screen, dict(self.SONG, title="Next"), plex)
		load.assert_called_once()  # the same album
		self.assertEqual(load.call_args[0][0], "http://x/photo?a=1&width=600&height=600")
		self.assertTrue(load.call_args[0][1].endswith("home_1_poster_600x600_v2.jpg"))
		self.assertEqual([parts[x].setText.call_args[0][0] for x in ("song", "artist", "album")], ["Next", "Band", "Album"])
		screen.picload.reset_mock()
		music_cover.DPS_MusicCover.onCover(screen, "another", None)
		screen.picload.startDecode.assert_not_called()


class TestTheSpeed(unittest.TestCase):

	def test_a_player_without_slow_motion_plays_on(self):
		for knows, states, messages in ((True, ["slow"], 0), (False, ["slow", "play"], 1)):
			player = player_extras.PlayerExtras()
			player.session, player.SEEK_STATE_PLAY, asked = mock.Mock(), "play", []

			def setSeekState(state):
				asked.append(state)
				player.seekstate = state if knows or state == "play" else "pause"

			player.setSeekState = setSeekState
			player.setSpeed("slow")
			self.assertEqual((asked, player.session.open.call_count), (states, messages))


class TestTheWayRound(unittest.TestCase):

	TREE = '<MediaContainer><Device clientIdentifier="other"><Connection relay="1" uri="https://9-9.x.plex.direct:8443"/></Device><Device clientIdentifier="mine"><Connection relay="0" uri="https://1-1.x.plex.direct:32400"/><Connection relay="1" uri="https://2-2.x.plex.direct:8443"/></Device></MediaContainer>'

	def setUp(self):
		from xml.etree import ElementTree
		self.relays = relay.Relays()
		self.plex = mock.Mock()
		self.plex.getXmlTreeFromPlex.return_value = ElementTree.fromstring(self.TREE)

	def test_only_if_nobody_answers(self):
		server = plexmock.MockPMS().start()
		self.addCleanup(server.stop)
		self.assertEqual(self.relays.getAddress(self.plex, server.address, "mine"), server.address)
		self.plex.getXmlTreeFromPlex.assert_not_called()
		with socket.socket() as closed:
			closed.bind(("127.0.0.1", 0))
			address = "127.0.0.1:%d" % closed.getsockname()[1]
		self.assertEqual([self.relays.getAddress(self.plex, address, "mine") for _x in range(2)], ["2-2.x.plex.direct:8443"] * 2)
		self.assertEqual(self.plex.getXmlTreeFromPlex.call_count, 1)

	def test_none_or_not_wanted(self):
		with mock.patch.object(self.relays, "isReachable", return_value=False):
			self.assertEqual(self.relays.getAddress(self.plex, "a:1", "unknown"), "a:1")
			self.plex.getXmlTreeFromPlex.return_value = False
			self.assertEqual(self.relays.getAddress(self.plex, "b:1", "mine"), "b:1")
			with mock.patch.object(config.plugins.dreamplex.useRelay, "value", False):
				self.assertEqual(self.relays.getAddress(self.plex, "c:1", "mine"), "c:1")

	def test_it_is_https(self):
		for url, wanted in (("http://2-2.x.plex.direct:8443/a?b", "https://2-2.x.plex.direct:8443/a?b"), ("http://10.0.0.2:32400/a?u=http://x.plex.direct", None), ("https://a.plex.direct/", None)):
			self.assertEqual(self.relays.getUrl(url), wanted or url)


class TestTheCovers(_Case):

	def test_the_large_picture_waits_for_the_cursor(self):
		self.server.add_xml("/library/sections/1/all", container(*[video(str(x), "T%d" % x) for x in range(20)]))
		with mock.patch.object(wall, "eTimer") as timer:
			screen = self.open(wall.DPS_CoverWall, "movies", lambda: self.load("/library/sections/1/all"))
			self.assertEqual((screen.skinName, screen.places, len(screen.pictures.wanted)), (["DPS_CoverWall"], 15, 15))
			screen.press("right", "right")
			self.assertEqual((screen.backdrops.wanted, screen["backdrop"].visible), ([], False))
			timer().callback.append.call_args[0][0]()
			self.assertEqual(screen.backdrops.wanted, [("backdrop", "2", "backdrop")])
			screen.showBackdrop("backdrop", "picture")
			self.assertTrue(screen["backdrop"].visible)
			screen.press("levelNext", "red")
			self.assertEqual(screen.answer, ((1,),))

	def test_the_ground_has_the_colours_of_the_picture(self):
		from xml.etree import ElementTree
		first = video("1", "A").replace("</Video>", '<UltraBlurColors topLeft="ff8040" topRight="102030" bottomRight="wrong" bottomLeft="000000"/></Video>')
		self.assertIn("UltraBlur", first)
		self.server.add_xml("/library/sections/1/all", container(first, video("2", "B")))
		with mock.patch.object(wall, "eTimer"):
			screen = self.open(wall.DPS_StageWall, "movies", lambda: self.load("/library/sections/1/all"))
			self.assertEqual((screen.skinName, screen.places), (["DPS_StageWall"], 8))
			colors = wall.shade.getColors(screen.entries[0][1])
			self.assertEqual(colors, ["#542a15", "#102030", "#000000", "#0d1219"], "the brightest is made dark, the wrong one is the default")
			for page in (wall.shade.STAGE, wall.shade.TITLE, wall.shade.COVERS, wall.shade.POSTERS):
				svg = wall.shade.getSvg(screen.entries[0][1], 640, 360, page)
				ElementTree.fromstring(svg)
				self.assertIn("#542a15", svg)
			shown = []
			screen.showGround = lambda: shown.append(screen.entries[screen.index][1])
			screen.loadBackdrop()
			screen.showBackdrop("backdrop", "picture")
			self.assertTrue(screen["backdrop"].visible)
			self.assertIs(shown[0], screen.entries[0][1])
			screen.press("right")
			self.assertTrue(screen["backdrop"].visible, "until the next one is there")

	def test_the_colours_can_be_switched_off_for_each_page(self):
		self.server.add_xml("/library/sections/1/all", container(video("1", "A"), video("2", "B")))
		settings = config.plugins.dreamplex
		widget = mock.Mock()
		widget.instance.size.return_value.width.return_value = 1280
		widget.instance.size.return_value.height.return_value = 720
		data = {"colors": {"topLeft": "102030"}}
		for page, screenClass in ((wall.shade.POSTERS, wall.DPS_PosterWall), (wall.shade.COVERS, wall.DPS_CoverWall), (wall.shade.STAGE, wall.DPS_StageWall)):
			for isOn in (True, False):
				with mock.patch.object(getattr(settings, page), "value", isOn), mock.patch.object(wall, "eTimer") as timer, mock.patch.object(wall.shade, "load", return_value="picture") as load:
					screen = self.open(screenClass, "movies", lambda: self.load("/library/sections/1/all"))
					self.assertEqual('name="ground"' in screen.skin, isOn or page == wall.shade.STAGE, page)
					if page == wall.shade.POSTERS:
						self.assertEqual(timer().start.called, isOn)
					wall.shade.show(widget, data, page)
					self.assertEqual(load.call_args[0][0], data if isOn else {})
		with mock.patch.object(settings.colorsTitle, "value", False):
			skin = wall.DPS_TitleDetails.buildSkin(wall.DPS_TitleDetails.__new__(wall.DPS_TitleDetails))
			self.assertIn('name="shade"', skin)
			self.assertNotIn('name="ground"', skin)

	def test_without_a_place_in_the_skin_nothing_is_drawn(self):
		widget = mock.Mock()
		widget.instance.size.return_value.width.return_value = 0
		with mock.patch.object(wall.shade, "load") as load:
			wall.shade.show(widget, {}, wall.shade.TITLE)
			widget.instance = None
			wall.shade.show(widget, {}, wall.shade.TITLE)
		load.assert_not_called()


if __name__ == "__main__":
	unittest.main()
