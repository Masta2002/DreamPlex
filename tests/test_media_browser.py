# -*- coding: utf-8 -*-
"""Jellyfin and Emby: sign in, lists, playback and what the server hears, on a server that answers."""
import os
import re
import unittest
from tempfile import TemporaryDirectory
from unittest import mock

try:
	from tests import helpers, mediabrowsermock
except ImportError:  # direct invocation from the tests directory
	import helpers
	import mediabrowsermock

helpers.setup_environment()

from Components.config import config
from DreamPlex import DP_SignIn
from DreamPlex.DP_Config import initServerEntryConfig
from DreamPlex.DP_Libraries import libraries
from DreamPlex.DP_Players import players
from DreamPlex.DPH_Common import getSizedUrl, maskSecrets
from DreamPlex.DPH_MediaBrowserFinder import mediaBrowserFinder

MINUTE = 60 * 10000000

VIDEO = {"Type": "Video", "Index": 0, "Codec": "hevc", "Width": 3840, "Height": 1600, "AspectRatio": "2.40:1", "RealFrameRate": 23.976025, "VideoRangeType": "DOVIWithHDR10"}
SOURCE = {
	"Id": "src1", "Container": "mkv", "Path": "/films/Alien.mkv", "Size": 1000, "Bitrate": 20000000, "RunTimeTicks": 100 * MINUTE, "DefaultAudioStreamIndex": 2, "DefaultSubtitleStreamIndex": 3,
	"MediaStreams": [
		VIDEO,
		{"Type": "Audio", "Index": 1, "Codec": "ac3", "Language": "eng", "Channels": 6},
		{"Type": "Audio", "Index": 2, "Codec": "dts", "Profile": "DTS-HD MA", "Language": "deu", "Channels": 6},
		{"Type": "Subtitle", "Index": 3, "Codec": "subrip", "Language": "deu", "IsForced": True, "IsDefault": True},
		{"Type": "Subtitle", "Index": 4, "Codec": "PGSSUB", "Language": "eng"},
		{"Type": "Subtitle", "Index": 5, "Codec": "subrip", "Language": "fra", "IsExternal": True}
	]
}
FILM = {
	"Id": "f1", "Type": "Movie", "Name": "Alien", "ProductionYear": 1979, "CommunityRating": 8.13, "RunTimeTicks": 100 * MINUTE, "Overview": "In space", "Genres": ["Horror", "SF"],
	"Studios": [{"Name": "Fox"}], "UserData": {"Played": False, "PlayCount": 3, "PlaybackPositionTicks": 5 * MINUTE}, "ImageTags": {"Primary": "t1"}, "BackdropImageTags": ["b1"], "MediaSources": [SOURCE],
	"People": [{"Name": "Scott", "Type": "Director", "Id": "p1"}, {"Name": "Weaver", "Type": "Actor", "Role": "Ripley", "Id": "p2"}]
}
SHOW = {"Id": "s1", "Type": "Series", "Name": "Bones", "RecursiveItemCount": 10, "UserData": {"UnplayedItemCount": 4}, "ImageTags": {}}
EPISODE = {
	"Id": "e1", "Type": "Episode", "Name": "Pilot", "IndexNumber": 1, "ParentIndexNumber": 2, "SeriesName": "Bones", "SeriesId": "s1", "SeasonId": "n2", "SeasonName": "Season 2",
	"UserData": {"Played": True}, "ImageTags": {"Primary": "t2"}, "ParentBackdropItemId": "s1", "ParentBackdropImageTags": ["b2"], "SeriesPrimaryImageTag": "t3"
}


def items(*entries):
	return {"Items": list(entries), "TotalRecordCount": len(entries)}


class _Case(unittest.TestCase):
	KIND = "jellyfin"

	def setUp(self):
		self.server = mediabrowsermock.MediaBrowserMock()
		self.addCleanup(self.server.close)
		entries = config.plugins.dreamplex.Entries
		before = list(entries)
		self.addCleanup(lambda: entries.__setitem__(slice(None), before))
		self.settings = initServerEntryConfig()
		for name, value in (("serverKind", self.KIND), ("ip", [127, 0, 0, 1]), ("port", self.server.port), ("userName", "Ann"), ("userPassword", "pass word"), ("playbackType", "0")):
			getattr(self.settings, name).value = value
		self.server.post(self.path("/Users/AuthenticateByName"), {"AccessToken": "tok1", "User": {"Id": "u1", "Name": "Ann"}})
		self.library = libraries.create(self.settings)

	def path(self, path):
		return f"{'/emby' if self.KIND == 'emby' else ''}{path}"

	def user(self, path):
		return f"/emby/Users/u1{path}" if self.KIND == "emby" else path

	def film(self, **more):
		self.server.get(self.user("/Items/f1"), {**FILM, **more})
		parts = self.library.getMediaOptionsToPlay("f1", "")[1]
		self.library.setSelectedVersion(parts[0][7])
		return parts

	def play(self, mode="0"):
		self.library.setPlaybackType(mode)
		part = self.film()[0]
		return self.library.playLibraryMedia("f1", self.library.mediaType({"key": part[0], "file": part[1]}, self.library.g_currentServer))


class TestSignIn(_Case):

	def test_once_for_many_requests(self):
		self.server.get(self.user("/Items/f1"), FILM)
		self.library.getItem("f1")
		self.library.getItem("f1")
		self.assertEqual([x["body"] for x in self.server.asked(self.path("/Users/AuthenticateByName"))], [{"Username": "Ann", "Pw": "pass word"}])
		header = self.server.asked(self.user("/Items/f1"))[0]["headers"]
		if self.KIND == "emby":
			self.assertEqual(header["X-Emby-Token"], "tok1")
		else:
			self.assertIn('Token="tok1"', header["Authorization"])
		self.assertEqual((self.settings.userToken.value, self.settings.userId.value), ("tok1", "u1"))

	def test_the_token_is_only_for_its_user_and_server(self):
		self.library.signIn()
		self.assertEqual(libraries.create(self.settings).token, "tok1")
		self.settings.userName.value = "Bob"
		self.assertEqual(libraries.create(self.settings).token, "")
		self.settings.userName.value, self.settings.port.value = "ann", 1
		self.assertEqual(libraries.create(self.settings).token, "")

	def test_a_token_that_is_over_is_replaced(self):
		self.library.token, self.library.userId = "old", "u1"
		self.server.get(self.user("/Items/f1"), lambda request: FILM if "tok1" in str(request["headers"]) else 401)
		self.assertEqual(self.library.getItem("f1")["Name"], "Alien")
		self.assertIsNone(self.library.lastError)

	def test_a_wrong_password_is_said_and_asked_once_per_request(self):
		self.server.post(self.path("/Users/AuthenticateByName"), 401)
		self.assertFalse(self.library.checkAccount())
		self.assertIn("password", self.library.lastError)

	def test_an_api_key_acts_for_the_user(self):
		self.settings.accessToken.value = "key1"
		self.server.get(self.path("/Users"), [{"Id": "u0", "Name": "Admin"}, {"Id": "u1", "Name": "ann"}])
		library = libraries.create(self.settings)
		library.signIn()
		self.assertEqual((library.token, library.userId), ("key1", "u1"))
		self.assertEqual(self.server.asked(self.path("/Users/AuthenticateByName")), [])

	def test_no_other_server_gets_the_token(self):
		self.library.signIn()
		self.assertEqual(self.library.getRequestHeaders("example.com:80"), {})
		self.assertNotIn("tok1", self.library.appendTokenToUrl("http://example.com/a.mkv"))

	def test_an_address_with_a_path(self):
		self.settings.connectionType.value, self.settings.dns.value = "1", "https://my.server/media/"
		self.assertEqual(libraries.create(self.settings).getContentUrl(None, "/Items"), f"http://my.server:{self.server.port}/media{self.path('/Items')}")

	def test_another_program_on_the_port_is_said(self):
		self.server.get(self.user("/Items/f1"), b"<html>")
		self.assertEqual(self.library.getItem("f1"), {})
		self.assertIn("kind of the server", self.library.lastError)

	def test_nothing_secret_in_the_log(self):
		for text in ("http://a/x?ApiKey=abc123", "http://a/x?api_key=abc123", '{"Username": "Ann", "Pw": "abc123"}', 'Client="D", Token="abc123"', "/QuickConnect/Connect?secret=abc123"):
			self.assertNotIn("abc123", maskSecrets(text))


class TestTheMenus(_Case):

	def rows(self, *views, **more):
		self.server.get(self.user("/Views") if self.KIND == "emby" else "/UserViews", {"Items": [{"Id": x, "Name": x.upper(), "CollectionType": x} for x in views]})
		return self.library.getAllSections(**more)

	def test_the_libraries(self):
		self.server.get(self.user("/Items"), lambda request: {"Items": [], "TotalRecordCount": int(request["query"].get("IncludeItemTypes") == "Photo")})
		rows = self.rows("movies", "tvshows", "music", "homevideos", "books", "livetv")
		self.assertEqual([x[3]["type"] for x in rows if x[3].get("isSectionRoot")], ["movie", "show", "artist", "photo"])
		self.assertEqual([x[3]["type"] for x in self.rows("movies", "tvshows", myFilter="tvshow") if x[3].get("isSectionRoot")], ["show"])

	def test_no_library_is_an_empty_list(self):
		self.assertEqual(self.rows(), [])
		self.assertTrue(self.library.lastError)

	def test_the_menu_by_kinds_of_media(self):
		"""The one that opens with the settings as they come."""
		rows = self.library.getSectionTypes()
		self.assertEqual([x[2] for x in rows], ["movieEntry", "showEntry", "musicEntry", "pictureEntry", "mixedEntry", "mixedEntry"])

	def test_it_has_what_the_screens_ask_for(self):
		"""Else a menu that Plex has does not open here."""
		source = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "DreamPlex")
		onlyPlex = {  # behind settings and questions that only Plex has
			"getHomeUsersFromPlex", "getNewMyPlexToken", "getPlexUserTokenForLocalServerAuthentication", "getSharedServerForPlexUser", "getXmlTreeFromPlex", "getXmlTreeFromUrl",
			"g_myplex_password", "g_myplex_username", "serverConfig_myplexToken", "setAccessTokenHeader", "switchHomeUser"
		}
		used = set()
		for name in sorted(os.listdir(source)):
			if name.endswith(".py") and not name.startswith(("DP_Plex", "DP_MediaBrowser", "DPH_Plex")):
				with open(os.path.join(source, name), encoding="utf-8") as handle:
					used |= {(x, name) for x in re.findall(r"\bplexInstance\.(\w+)", handle.read())}
		self.assertGreater(len(used), 50)
		self.assertEqual(sorted(x for x in used if x[0] not in onlyPlex and not hasattr(self.library, x[0])), [])

	def test_every_filter_has_its_address(self):
		data = next(x[3] for x in self.rows("movies") if x[3].get("isSectionRoot"))
		menu = {x[3]["key"]: x[3] for x in self.library.getSectionFilter(data)}
		self.assertIn("Filters=IsUnplayed", menu["unwatched"]["contentUrl"])
		self.assertTrue(menu["search"]["hasPromptTag"])
		self.assertIn("&SearchTerm=a%20b", self.library.addSearch(menu["search"]["contentUrl"], "a%20b"))
		self.server.get(self.path("/Years"), items({"Name": "1999", "Id": "1"}, {"Name": "1991", "Id": "2"}, {"Name": "1979", "Id": "3"}))
		decades = self.library.getSectionFilter(menu["decade"])
		self.assertEqual([x[0] for x in decades], ["1990s", "1970s"])
		self.assertIn("Years=1999,1991", decades[0][3]["contentUrl"])
		sorted_ = self.library.getSectionFilter(self.library.getSectionFilter(data)[-2][3])
		self.assertTrue(all("SortBy=" in x[3]["contentUrl"] for x in sorted_))


class TestTheLists(_Case):

	def test_a_film(self):
		self.library.signIn()
		self.server.get(self.user("/Items"), items(FILM))
		title, data, menu, state, x = self.library.getMoviesFromSection(self.library.getItemsUrl())[0][0]
		self.assertEqual((title, state, data["viewCount"], data["viewOffset"], data["duration"]), ("Alien", "started", "0", "300000", "6000000"))
		self.assertEqual((data["rating"], data["genre"], data["studio"], data["tagType"], data["nextViewMode"]), ("8.1", "Horror / SF", "Fox", "Video", "play"))
		media = data["mediaDataArr"][0]
		self.assertEqual((media["videoResolution"], media["videoFrameRate"], media["bitrate"], media["audioCodec"], media["aspectRatio"]), ("4k", "23.976", "20000", "dca", "2.40"))
		self.assertIn("maxWidth=200&maxHeight=300", getSizedUrl(data["thumb"], 200, 300))
		self.assertNotIn("tok1", data["thumb"])
		self.assertEqual((menu["watchedURL"][0], menu["unwatchURL"][0]), ("POST", "DELETE"))

	def test_shows_and_episodes(self):
		self.server.get(self.path("/Shows/s1/Seasons"), items(SHOW))
		row = self.library.getShowsFromSection(self.library.getUrl("/Shows/s1/Seasons"))[0][0]
		self.assertEqual((row[3], row[1]["viewedLeafCount"], row[1]["nextViewMode"]), ("started", "6", "ShowSeasons"))
		self.server.get(self.path("/Shows/s1/Episodes"), items(EPISODE))
		rows, header = self.library.getEpisodesOfSeason(self.library.getUrl("/Shows/s1/Episodes"))
		data = rows[0][1]
		self.assertEqual((rows[0][0], rows[0][3], header), ("1. Pilot", "seen", {"title1": "Bones", "title2": "Season 2"}))
		self.assertIn("/s1/Images/Backdrop", data["thumb"])
		self.assertIn("/e1/Images/Primary", data["art"])
		self.assertIn("/s1/Images/Primary", data["parentThumb"])

	def test_all_pages_or_none(self):
		self.library.PAGE_SIZE = 2
		self.library.signIn()
		films = [{**FILM, "Id": f"f{x}"} for x in range(5)]
		self.server.get(self.user("/Items"), lambda request: {"Items": films[int(request["query"]["StartIndex"]):][:2], "TotalRecordCount": 5})
		self.assertEqual(len(self.library.getMoviesFromSection(self.library.getItemsUrl())[0]), 5)
		self.server.get(self.user("/Items"), lambda request: 500 if request["query"]["StartIndex"] == "2" else {"Items": films[:2], "TotalRecordCount": 5})
		self.assertEqual(self.library.getMoviesFromSection(self.library.getItemsUrl()), ([], {}))
		self.assertIn("500", self.library.lastError)

	def test_on_deck_has_each_show_once(self):
		self.library.signIn()
		self.server.get(self.user("/Items/Resume") if self.KIND == "emby" else "/UserItems/Resume", items(FILM, EPISODE))
		self.server.get(self.path("/Shows/NextUp"), items({**EPISODE, "Id": "e2"}, {**EPISODE, "Id": "x1", "SeriesId": "s9"}))
		self.assertEqual([x["Id"] for x in self.library.getOnDeck()], ["f1", "e1", "x1"])

	def test_favourites(self):
		self.server.get(self.user("/Items/f1"), FILM)
		path = self.user("/FavoriteItems/f1") if self.KIND == "emby" else "/UserFavoriteItems/f1"
		self.server.post(path, {})
		self.assertTrue(self.library.createExtras().changeWatchlist("f1"))
		self.assertEqual(self.server.asked(path)[0]["method"], "POST")

	def test_the_people(self):
		self.server.get(self.user("/Items/f1"), FILM)
		self.assertEqual(self.library.createExtras().getPeople("", "f1"), [("Scott", "", "director", "p1"), ("Weaver", "Ripley", "actor", "p2")])


class TestPlayback(_Case):

	def test_the_version(self):
		part = self.film()[0]
		self.assertEqual(part[1:], ("/films/Alien.mkv", "mkv", 1000, 6000000, "4k", "hevc", 0, "DV"))
		self.assertEqual([(x["codec"], x["selected"]) for x in self.library.getTracks("2")], [("ac3", "0"), ("dca", "1")])
		self.assertEqual([x["codec"] for x in self.library.getTracks("3")], ["srt", "pgssub"])  # the file next to it is not counted
		self.assertEqual(self.library.getAudioCodec(), "dca")

	def test_the_file_as_it_is(self):
		data = self.play()
		self.assertIn(f"{self.path('/Videos/f1/stream.mkv')}?static=true&MediaSourceId=src1", data["playUrl"])
		self.assertIn("key=tok1" if self.KIND == "emby" else "ApiKey=tok1", data["playUrl"])
		self.assertEqual((data["playbackType"], data["resumeStamp"]), ("0", 300000))

	def convert(self, request):
		self.asked = request["body"]
		return {"PlaySessionId": "ps1", "MediaSources": [{"TranscodingUrl": f"/videos/f1/master.m3u8?PlaySessionId=ps1&{'api_key' if self.KIND == 'emby' else 'ApiKey'}=tok1"}]}

	def test_only_the_sound_is_converted(self):
		self.settings.convertSound.value = True
		self.server.post(self.path("/Items/f1/PlaybackInfo"), self.convert)
		data = self.play()
		self.assertEqual((data["playbackType"], data["playSessionID"]), ("1", "ps1"))
		self.assertIn(self.path("/videos/f1/main.m3u8"), data["playUrl"])
		self.assertEqual(data["playUrl"].count("tok1"), 1)
		profile = self.asked["DeviceProfile"]["TranscodingProfiles"][0]
		self.assertEqual((profile["AudioCodec"].split(",")[0], "hevc" in profile["VideoCodec"], self.asked["AudioStreamIndex"], self.asked["SubtitleStreamIndex"]), ("ac3", True, 2, -1))

	def test_pictures_are_drawn_into_a_converted_film(self):
		self.server.post(self.path("/Items/f1/PlaybackInfo"), self.convert)
		self.library.setSubtitleById("", "5", "f1")
		self.play("1")
		self.assertEqual(self.asked["SubtitleStreamIndex"], 4)
		self.assertEqual({x["Property"] for x in self.asked["DeviceProfile"]["CodecProfiles"][0]["Conditions"]}, {"Width", "Height", "VideoBitDepth"})

	def test_the_player_for_a_converted_film(self):
		"""The one of enigma2 is some seconds ahead of the picture with these streams."""
		self.server.post(self.path("/Items/f1/PlaybackInfo"), self.convert)
		for isThere, mode, wanted, expected in ((True, "1", None, players.EXTEPLAYER3), (False, "1", None, players.DEFAULT), (True, "0", None, players.DEFAULT), (True, "1", players.DEFAULT, players.DEFAULT)):
			with mock.patch("DreamPlex.DP_Players.isServiceAppInstalled", return_value=isThere), mock.patch.object(players, "getProgram", return_value="exteplayer3"):
				self.library.setWantedPlayer(wanted)
				self.assertEqual(self.play(mode)["serviceId"], expected, (isThere, mode, wanted))

	def test_text_subtitles_go_to_the_player_as_a_file(self):
		self.server.post(self.path("/Items/f1/PlaybackInfo"), self.convert)
		self.library.setSubtitleById("", "4", "f1")
		folder = TemporaryDirectory()
		self.addCleanup(folder.cleanup)
		with mock.patch.object(config.plugins.dreamplex.playerTempPath, "value", folder.name), mock.patch.object(self.library, "readSubtitles", return_value=b"1\n00:00:01,000 --> 00:00:02,000\nHello\n"):
			data = self.play()  # the player finds the track inside the file
			self.assertEqual((data["subtitlePosition"], "&suburi=" in data["playUrl"]), (0, False))
			self.assertIn("&suburi=file://", self.play("1")["playUrl"])
			self.library.setSubtitleById("", "6", "f1")  # a file at the server
			for mode in ("0", "1"):
				self.assertIn("&suburi=file://", self.play(mode)["playUrl"], mode)
		self.assertEqual(self.asked["SubtitleStreamIndex"], -1)

	def test_the_choice_of_tracks(self):
		self.server.get(self.user("/Items/f1"), FILM)
		self.library.setAudioById("", "2", "f1")
		self.library.setSubtitleById("", 0, "f1")
		self.assertEqual([x["selected"] for x in self.library.getAudioById("", "f1")], ["1", "0"])
		self.assertEqual(self.library.getSelectedSubtitleDataById("", "f1")["id"], -1)
		self.assertEqual(self.library.getSubtitlesById("", "f1")[0]["id"], 0)

	def test_the_reports(self):
		session = self.play()["playSessionID"]
		reports = [self.library.getReport(state, "", "f1", second, 6000, session) for state, second in (("playing", 0), ("paused", 9), ("stopped", 10))]
		self.assertEqual([x[1].rsplit("/", 1)[-1] for x in reports], ["Playing", "Progress", "Stopped"])
		self.assertEqual((reports[1][2]["IsPaused"], reports[2][2]["PositionTicks"], reports[0][2]["MediaSourceId"]), (True, 100000000, "src1"))
		self.server.post(self.path("/Sessions/Playing"), b"")
		self.assertIsNot(self.library.send(reports[0]), False)
		self.assertEqual(self.server.asked(self.path("/Sessions/Playing"))[0]["body"]["ItemId"], "f1")

	def test_the_intro_and_the_credits(self):
		second = MINUTE // 60
		self.server.get("/MediaSegments/f1", {"Items": [{"Type": "Outro", "StartTicks": 5900 * second, "EndTicks": 6000 * second}, {"Type": "Intro", "StartTicks": 10 * second, "EndTicks": 70 * second}]})
		marks = [{"StartPositionTicks": x * second, "MarkerType": y} for x, y in ((10, "IntroStart"), (70, "IntroEnd"), (5900, "CreditsStart"))] if self.KIND == "emby" else []
		self.film(Chapters=[{"StartPositionTicks": 0, "Name": "One"}, {"StartPositionTicks": 600 * second, "Name": "Two"}, *marks])
		data = self.library.streams["videoData"]
		self.assertEqual(data["markers"], [{"type": "intro", "start": 10, "end": 70}, {"type": "credits", "start": 5900, "end": 6000}])
		self.assertEqual(data["chapters"], [{"title": "One", "start": 0, "end": 600}, {"title": "Two", "start": 600, "end": 6000}])


class TestQuickConnect(_Case):

	def test_a_code_instead_of_a_password(self):
		self.server.post("/QuickConnect/Initiate", {"Secret": "sec1", "Code": "123456"})
		self.server.get("/QuickConnect/Connect", {"Authenticated": False})
		self.server.post("/Users/AuthenticateWithQuickConnect", {"AccessToken": "tok2", "User": {"Id": "u2", "Name": "Bob"}})
		pin = DP_SignIn.QuickConnectPin(self.library)
		self.assertEqual(pin.request(), "123456")
		self.assertIsNone(pin.getAccount())
		self.server.get("/QuickConnect/Connect", {"Authenticated": True})
		self.assertEqual(pin.getAccount(), {"username": "Bob"})
		self.assertEqual((self.settings.userName.value, self.settings.userToken.value, libraries.create(self.settings).token), ("Bob", "tok2", "tok2"))

	def test_switched_off_at_the_server(self):
		self.server.post("/QuickConnect/Initiate", 401)
		with self.assertRaisesRegex(OSError, "switched off"):
			DP_SignIn.QuickConnectPin(self.library).request()


class TestEmbyConnect(_Case):
	KIND = "emby"

	def setUp(self):
		_Case.setUp(self)
		self.isConfirmed, self.isExpired = False, False
		self.servers = [{"SystemId": "other", "AccessKey": "wrong"}, {"SystemId": "SYS1", "AccessKey": "key1"}]
		patch = mock.patch.object(DP_SignIn.EmbyConnectPin, "ADDRESS", f"http://127.0.0.1:{self.server.port}/service")
		patch.start()
		self.addCleanup(patch.stop)
		self.server.post("/service/pin", {"Pin": "12345"})
		self.server.get("/service/pin", lambda request: {"Pin": "12345", "IsConfirmed": self.isConfirmed, "IsExpired": self.isExpired})
		self.server.post("/service/pin/authenticate", {"UserId": "c1", "AccessToken": "ctok"})
		self.server.get("/service/servers", lambda request: self.servers)
		self.server.get("/emby/System/Info/Public", {"Id": "sys1"})
		self.server.get("/emby/Connect/Exchange", lambda request: {"LocalUserId": "u2", "AccessToken": "tok2"} if request["headers"].get("X-Emby-Token") == "key1" else 401)
		self.server.get("/emby/Users/u2", lambda request: {"Id": "u2", "Name": "Bob"} if request["headers"].get("X-Emby-Token") == "tok2" else 401)
		self.pin = DP_SignIn.EmbyConnectPin(self.library)
		self.assertEqual(self.pin.request(), "12345")

	def test_a_code_instead_of_a_password(self):
		self.assertIsNone(self.pin.getAccount())
		self.assertFalse(self.pin.isExpired())
		self.isConfirmed = True
		self.assertEqual(self.pin.getAccount(), {"username": "Bob"})
		self.assertEqual((self.settings.userName.value, self.settings.userToken.value, libraries.create(self.settings).token), ("Bob", "tok2", "tok2"))
		created, confirmed = self.server.asked("/service/pin")[0], self.server.asked("/service/pin/authenticate")[0]
		self.assertEqual((confirmed["body"]["pin"], confirmed["body"]["deviceId"]), ("12345", created["body"]["deviceId"]))
		self.assertTrue(created["headers"]["X-Application"].startswith("DreamPlex/"))
		servers = self.server.asked("/service/servers")[0]
		self.assertEqual((servers["query"]["userId"], servers["headers"]["X-Connect-Usertoken"]), ("c1", "ctok"))

	def test_a_code_that_is_too_old(self):
		self.isExpired = True
		self.assertIsNone(self.pin.getAccount())
		self.assertTrue(self.pin.isExpired())
		self.pin.request()
		self.server.get("/service/pin", 404)
		self.assertIsNone(self.pin.getAccount())
		self.assertTrue(self.pin.isExpired())

	def test_a_server_that_is_not_linked_yet(self):
		self.isConfirmed, linked, self.servers = True, self.servers, self.servers[:1]
		with self.assertRaisesRegex(DP_SignIn.SignInError, "not linked"):
			self.pin.getAccount()
		self.servers = linked  # done meanwhile, the code is not used a second time
		self.assertEqual(self.pin.getAccount(), {"username": "Bob"})
		self.assertEqual(len(self.server.asked("/service/pin/authenticate")), 1)

	def test_only_the_service_gets_the_token_of_the_account(self):
		self.isConfirmed = True
		self.pin.getAccount()
		for request in self.server.requests:
			if not request["path"].startswith("/service"):
				self.assertNotIn("ctok", str(request))


class EmbyMixin:
	KIND = "emby"


class TestSignInEmby(EmbyMixin, TestSignIn):
	pass


class TestTheMenusEmby(EmbyMixin, TestTheMenus):
	pass


class TestTheListsEmby(EmbyMixin, TestTheLists):
	pass


class TestPlaybackEmby(EmbyMixin, TestPlayback):
	pass


class TestTheFinder(unittest.TestCase):

	def test_an_answer(self):
		self.assertEqual(mediaBrowserFinder.read(b'{"Address":"https://10.0.0.5:8920","Id":"1","Name":"Den"}', "192.0.2.5", "emby"), {"kind": "emby", "serverName": "Den", "server": "192.0.2.5", "port": 8920, "isSecure": True})
		self.assertIsNone(mediaBrowserFinder.read(b"[]", "192.0.2.5", "emby"))
		self.assertIsNone(mediaBrowserFinder.read(b"no json", "192.0.2.5", "emby"))


if __name__ == "__main__":
	unittest.main()
