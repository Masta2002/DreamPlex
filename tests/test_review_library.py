# -*- coding: utf-8 -*-
"""What a review of DP_PlexLibrary, __common__ and DPH_WOL found, one test each."""
import io
import os
import shutil
import tempfile
import unittest
from unittest import mock

try:
	from tests import helpers
	from tests.plexmock import MockPMS
	from tests.plextvmock import PlexTv
except ImportError:  # direct invocation from the tests directory
	import helpers
	from plexmock import MockPMS
	from plextvmock import PlexTv

helpers.setup_environment()

import DreamPlex.__common__ as common  # noqa: E402
import DreamPlex.DP_PlexLibrary as library  # noqa: E402
import DreamPlex.DPH_WOL as wol  # noqa: E402

FILM = "/library/metadata/7"
TWO_VERSIONS = """<MediaContainer size="1"><Video ratingKey="7" title="Film">
<Media videoResolution="4k"><Part id="70" key="/library/parts/70/a.mkv" file="/v/a.mkv">
	<Stream id="1" streamType="1"/>
	<Stream id="2" streamType="2" codec="ac3" selected="1" language="Deutsch" languageCode="ger"/>
	<Stream id="3" streamType="3" codec="srt" index="3" selected="1" language="Deutsch" languageCode="ger"/>
	<Stream id="4" streamType="3" codec="pgs" index="4"/>
</Part></Media>
<Media videoResolution="1080"><Part id="71" key="/library/parts/71/b.mkv" file="/v/b.mkv">
	<Stream id="5" streamType="2" codec="aac"/>
	<Stream id="6" streamType="3" codec="srt" format="srt" key="/library/streams/6" language="English" languageCode="eng"/>
</Part></Media></Video></MediaContainer>"""


class _WithServer(unittest.TestCase):

	def setUp(self):
		self.server = MockPMS().start()
		self.addCleanup(self.server.stop)

	def plex(self, **kwargs):
		return helpers.make_plex_instance(self.server, **kwargs)

	def option(self, name, value):
		item = getattr(helpers.get_config().plugins.dreamplex, name)
		self.addCleanup(setattr, item, "value", item.value)
		item.value = value

	def url(self, path):
		return f"http://{self.server.address}{path}"


class TestSections(_WithServer):

	def paths(self, *paths):
		self.server.add_xml("/library/sections", "<MediaContainer>%s</MediaContainer>" % "".join(f'<Directory key="1"><Location path="{x}"/></Directory>' for x in paths))
		return self.plex().getServerSectionPaths()

	def test_folders_of_a_windows_server(self):
		self.assertEqual(self.paths("D:\\Media\\Films", "D:\\Media\\Shows"), ["D:\\Media\\"])
		self.assertEqual(self.paths("D:\\Films", "E:\\Shows"), ["D:\\Films\\", "E:\\Shows\\"])

	def test_a_folder_is_not_lost_for_a_similar_name(self):
		self.assertEqual(self.paths("/media/films", "/media/shows", "/mnt/media/music"), ["/media/", "/mnt/media/music/"])

	def test_a_kind_of_section_nobody_knows_hides_no_other(self):
		self.server.add_xml("/library/sections", '<MediaContainer><Directory key="1" type="clip" title="New"/><Directory key="2" type="movie" title="Films"/></MediaContainer>')
		self.assertIn("Films", [x[0] for x in self.plex().getAllSections()])

	def test_pictures_and_playlists_are_found_with_summarized_sections(self):
		"""This is the default, and there the lists come with a filter."""
		self.server.add_xml("/library/sections", '<MediaContainer><Directory key="1" type="photo" title="Trips"/><Directory key="2" type="movie" title="Films"/></MediaContainer>')
		self.assertIn("pictureEntry", [x[2] for x in self.plex().getSectionTypes()])
		self.assertEqual([x[0] for x in self.plex().getAllSections(myFilter="pictures")], ["Trips"])
		films = [x[0] for x in self.plex().getAllSections(myFilter="movies")]
		self.assertIn("Playlists", films)
		self.assertNotIn("Trips", films)

	def test_a_cache_folder_that_takes_nothing_hides_no_section(self):
		self.server.add_xml("/library/sections", '<MediaContainer><Directory key="2" type="movie" title="Films" uuid="a"/></MediaContainer>')
		self.option("useCache", True)
		self.option("cachefolderpath", os.path.join(tempfile.gettempdir(), "not", "there") + "/")
		self.assertIn("Films", [x[0] for x in self.plex(useCache=True).getAllSections()])

	def test_the_stamps_of_several_servers_are_saved(self):
		folder = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, folder)
		self.option("useCache", True)
		self.option("summerizeServers", False)
		self.option("cachefolderpath", folder + "/")
		plexTv = PlexTv()
		plexTv.answers[("/pms/system/library/sections", "t")] = "<MediaContainer>%s</MediaContainer>" % "".join(
			f'<Directory serverName="{x}" address="{self.server.host}" port="{self.server.port}" accessToken="a" type="movie" title="{x}" path="{x}" uuid="{x}"/>' for x in "ab")
		self.server.add_xml("/library/sections", '<MediaContainer><Directory key="1" uuid="a" updatedAt="1"/><Directory key="2" uuid="b" updatedAt="1"/></MediaContainer>')
		with mock.patch.object(library, "HTTPSConnection", plexTv):
			for expected in ("plex", "cache"):
				plex = self.plex(useCache=True, connectionType="2", myplexToken="t")
				plex.getAllSections()
				self.assertEqual({x["source"] for x in plex.g_sectionCache.values()}, {expected})


class TestRequests(_WithServer):

	def test_a_device_name_in_other_letters(self):
		self.option("boxName", "\u0413\u043e\u0441\u0442\u0438\u043d\u0430\u044f")
		self.server.add_xml("/x", "<MediaContainer/>")
		self.assertTrue(self.plex().doRequest(self.url("/x")))
		sent = self.server.requests_for("/x")[0]["headers"]["x-plex-device-name"]
		self.assertEqual(sent.encode("latin-1").decode("utf-8"), "\u0413\u043e\u0441\u0442\u0438\u043d\u0430\u044f")

	def test_no_token_is_sent_as_none(self):
		self.server.add_xml("/x", "<MediaContainer/>")
		plex = self.plex()
		for token in (None, "", False, "None"):
			self.server.reset_requests()
			plex.setAccessTokenHeader(self.server.address, token)
			plex.doRequest(self.url("/x"))
			self.assertNotIn("x-plex-token", self.server.requests[0]["headers"])
			self.assertEqual(plex.get_aTokenForServer(self.server.address), "")

	def test_an_answer_that_is_not_http_has_a_reason(self):
		plex = self.plex()
		with mock.patch.object(library.HTTPConnection, "getresponse", side_effect=library_error()), mock.patch.object(library.traceback, "print_exc"):
			self.assertEqual(plex.getMoviesFromSection(self.url("/x")), ([], {}))
		self.assertIn("cut short", plex.getLastErrorMessage())

	def test_an_old_error_is_not_the_reason_of_an_empty_list(self):
		plex = self.plex()
		plex.getMoviesFromSection(self.url("/missing"))
		self.assertIn("404", plex.getLastErrorMessage())
		self.server.add_xml("/empty", '<MediaContainer size="0"/>')
		plex.getMoviesFromSection(self.url("/empty"))
		self.assertNotIn("404", plex.getLastErrorMessage())

	def failing(self, plex, times):
		"""The second page fails that often."""
		ask, failures = plex.doRequest, [times]

		def doRequest(url, myType="GET", extraHeaders=None):
			if extraHeaders and extraHeaders["X-Plex-Container-Start"] != "0" and failures[0]:
				failures[0] -= 1
				plex.lastError = "timed out"
				return False
			return ask(url, myType, extraHeaders)

		plex.doRequest = doRequest
		return plex

	def test_half_a_library_is_not_shown_as_all_of_it(self):
		self.server.add_paged("/all", ['<Video ratingKey="%d" key="/k" title="x"><Media/></Video>' % x for x in range(250)])
		plex = self.failing(self.plex(), 1)
		self.assertEqual(len(plex.getMoviesFromSection(self.url("/all"))[0]), 250)
		plex = self.failing(self.plex(), 9)
		self.assertEqual(plex.getMoviesFromSection(self.url("/all")), ([], {}))
		self.assertEqual(plex.getLastErrorMessage(), "timed out")

	def test_the_token_of_the_server_with_exactly_this_address(self):
		plex = self.plex()
		plexTv = PlexTv()
		plexTv.answers[("/pms/servers", "t")] = ('<MediaContainer><Server name="no address" accessToken="x"/><Server localAddresses="192.168.1.10" accessToken="wrong"/>'
			'<Server localAddresses="10.0.0.1,192.168.1.1" accessToken="right"/></MediaContainer>')
		with mock.patch.object(library, "HTTPSConnection", plexTv):
			self.assertEqual(plex.getPlexUserTokenForLocalServerAuthentication("192.168.1.1", "t"), "right")
			self.assertIs(plex.getPlexUserTokenForLocalServerAuthentication("192.168.1.2", "t"), False)

	def test_plex_tv_says_what_is_wrong(self):
		plexTv = PlexTv()
		plexTv.answers[("/pms/system/library/sections", "old")] = "<errors><error>Invalid authentication token.</error></errors>"
		plex = self.plex(connectionType="2", myplexToken="old")
		with mock.patch.object(library, "HTTPSConnection", plexTv):
			self.assertEqual(plex.getAllSections(), [])
		self.assertEqual(plex.getLastErrorMessage(), "Invalid authentication token.")

	def test_refresh_is_asked_of_the_section(self):
		self.server.add_xml("/library/sections/2/all", '<MediaContainer><Directory ratingKey="5" key="/library/metadata/5/children" title="Show"/></MediaContainer>')
		plex = self.plex()
		entry = plex.getShowsFromSection(self.url("/library/sections/2/all?genre=3"))[0][0]
		self.assertEqual(entry[2]["libraryRefreshURL"], self.url("/library/sections/2/refresh"))
		self.assertEqual(plex.buildContextMenu(self.url("/library/sections/2/recentlyAdded"), "5", "s")["libraryRefreshURL"], self.url("/library/sections/2/refresh"))


def library_error():
	from http.client import HTTPException
	return HTTPException("cut short")


class TestStreams(_WithServer):

	def setUp(self):
		super().setUp()
		self.server.add_xml(FILM, TWO_VERSIONS)

	def test_a_stream_is_set_at_its_own_version(self):
		plex = self.plex()
		self.assertEqual([(x["id"], x["partid"]) for x in plex.getAudioById(self.server.address, "7")], [("2", "70"), ("5", "71")])
		subtitles = plex.getSubtitlesById(self.server.address, "7")
		self.assertEqual([(x["id"], x["partid"]) for x in subtitles], [(0, "70"), ("3", "70"), ("4", "70"), ("6", "71")])
		self.assertEqual([x.get("myFormat") for x in subtitles], [None, "srt", "pgs", "srt"])

	def test_a_title_without_subtitles_keeps_the_first_row(self):
		self.server.add_xml(FILM, '<MediaContainer><Video><Media><Part id="9"/></Media></Video></MediaContainer>')
		self.assertEqual([(x["id"], x["partid"]) for x in self.plex().getSubtitlesById(self.server.address, "7")], [(0, "9")])

	def test_the_selected_subtitles_always_have_an_id(self):
		plex = self.plex()
		self.assertEqual(plex.getSelectedSubtitleDataById(self.server.address, "7")["id"], "3")
		self.assertEqual(plex.getSelectedSubtitleDataById(self.server.address, "7", True)["id"], -1)
		self.assertEqual(plex.getSelectedSubtitleDataById(self.server.address, "404")["id"], -1)

	def test_no_answer_has_a_reason(self):
		plex = self.plex()
		self.assertEqual(plex.getMediaOptionsToPlay("404", self.url("/x"))[0], 0)
		self.assertIn("404", plex.getLastResponse())

	def test_another_request_does_not_change_the_title_to_transcode(self):
		self.server.add_raw("/video/:/transcode/universal/start.m3u8", "application/vnd.apple.mpegurl", "#EXTM3U\nsession/a/base/index.m3u8\n")
		plex = self.plex(playbackType="1")
		plex.getMediaOptionsToPlay("7", self.url("/x"))
		address = plex.mediaType({"key": "/library/parts/70/a.mkv", "file": "/v/a.mkv"}, self.server.address)
		plex.doRequest(self.url("/:/timeline"))  # the last report of the title before
		playUrl = plex.playLibraryMedia("7", address)["playUrl"]
		asked = self.server.requests_for("/video/:/transcode/universal/start.m3u8")[0]
		self.assertEqual(asked["query"]["path"], ["http://127.0.0.1:32400/library/metadata/7"])
		self.assertTrue(playUrl.startswith(self.url("/video/:/transcode/universal/session/a/base/index.m3u8")), playUrl)

	def test_the_count_of_seen_episodes(self):
		"""the setting did nothing"""
		plex = self.plex()
		show = {"title": "Dark", "server": "s", "key": "/k", "leafCount": "26", "viewedLeafCount": "3"}
		setting = library.config.plugins.dreamplex.showUnSeenCounts
		self.addCleanup(setattr, setting, "value", setting.value)
		for value, title in ((False, "Dark"), (True, "Dark (3/26)")):
			setting.value = value
			self.assertEqual(plex.getFullListEntry(show, "")[0], title)
		self.assertEqual(plex.getFullListEntry({"title": "Alien", "server": "s", "key": "/k"}, "")[0], "Alien")

	def test_kinds_of_files(self):
		plex = self.plex()
		for name, kind in (("C:/a.mkv", "winfile"), ("C:\\a.mkv", "winfile"), ("\\\\nas\\a.mkv", "UNC"), ("/a.mkv", "unixfile"), (None, "notsure")):
			plex.mediaType({"key": "/k", "file": name}, "s")
			self.assertEqual(plex.currentType, kind, name)

	def test_subtitles_next_to_a_file_with_a_long_extension(self):
		folder = tempfile.mkdtemp().replace("\\", "/")
		self.addCleanup(shutil.rmtree, folder)
		with open(f"{folder}/a.de.srt", "w") as subtitles:
			subtitles.write("x")
		plex = self.plex(playbackType="2", srtRenamingForDirectLocal=True, subtitlesLanguage="de")
		plex.getMediaOptionsToPlay("7", self.url("/x"))
		plex.mediaType({"key": "/k", "file": None}, self.server.address)
		with mock.patch.object(library, "copyfile", shutil.copyfile), mock.patch.object(library, "fileExists", os.path.exists):
			data = plex.playLibraryMedia("7", f"file:{folder}/a.m2ts")
		self.assertEqual(data["subtitleFileTemp"], f"{folder}/a.srt")
		self.assertTrue(os.path.exists(f"{folder}/a.srt"))

	def test_the_subtitles_of_the_user_stay(self):
		folder = tempfile.mkdtemp().replace("\\", "/")
		self.addCleanup(shutil.rmtree, folder)
		for name, text in (("a.de.srt", "de"), ("a.en.srt", "en"), ("a.srt", "own")):
			with open(f"{folder}/{name}", "w") as subtitles:
				subtitles.write(text)
		for before, after in (("own", "own"), ("en", "de")):  # "en" is a copy from another time
			with open(f"{folder}/a.srt", "w") as subtitles:
				subtitles.write(before)
			plex = self.plex(playbackType="2", srtRenamingForDirectLocal=True, subtitlesLanguage="de")
			plex.getMediaOptionsToPlay("7", self.url("/x"))
			plex.mediaType({"key": "/k", "file": None}, self.server.address)
			with mock.patch.object(library, "copyfile", shutil.copyfile), mock.patch.object(library, "fileExists", os.path.exists):
				plex.playLibraryMedia("7", f"file:{folder}/a.mkv")
			with open(f"{folder}/a.srt") as subtitles:
				self.assertEqual(subtitles.read(), after)


class TestCommon(unittest.TestCase):

	def test_the_pin_of_a_home_user_is_not_logged(self):
		self.assertNotIn("1234", common.maskSecrets("url = plex.tv/api/home/users/5/switch?pin=1234"))
		self.assertEqual(common.maskSecrets("mapping: /films"), "mapping: /films")

	def startLog(self, **values):
		folder = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, folder)
		options = helpers.get_config().plugins.dreamplex
		for name, value in dict(values, logPlace="own", logfolderpath=folder + "/", writeDebugFile=True).items():
			item = getattr(options, name)
			self.addCleanup(setattr, item, "value", item.value)
			item.value = value
		log = common.LogFile()
		self.addCleanup(log.close)
		return folder, log, options

	def read(self, folder):
		found = {}
		for name in os.listdir(folder):
			with open(os.path.join(folder, name), encoding="utf-8") as handle:
				found[name] = handle.read()
		return found

	def test_the_log_takes_any_name_and_the_time_is_right(self):
		folder, log, options = self.startLog()
		now = common.datetime.datetime(2026, 1, 2, 3, 4, 5, 12345)
		with mock.patch.object(common, "datetime", mock.Mock(datetime=mock.Mock(now=lambda: now))):
			log.write("D", "K\u00fcche \udce4 \u0413")
		self.assertTrue(options.writeDebugFile.value)
		self.assertEqual(self.read(folder), {"dreamplex.log": "===== 2026-01-02 =====\n03:04:05.012345  >>> D <<<  K\u00fcche ? \u0413\n"})

	def test_a_new_log_at_the_maximum_size(self):
		folder, log, options = self.startLog(logMaxSize="1", logKeep="2")
		for text in "abcd":
			log.write("D", text * 1024 * 1024)
			log.write("D", "after")  # the limit is reached: it opens the next one
		found = self.read(folder)
		self.assertEqual(sorted(found), ["dreamplex.log", "dreamplex_former.log", "dreamplex_former2.log"])
		self.assertEqual((found["dreamplex.log"].count("after"), found["dreamplex_former.log"].count("d"), found["dreamplex_former2.log"].count("c")), (1, 1024 * 1024, 1024 * 1024))

	def test_no_older_log_is_kept(self):
		folder, log, options = self.startLog(logKeep="0")
		for name in ("dreamplex.log", "dreamplex_former.log", "dreamplex_former3.log"):
			with open(os.path.join(folder, name), "w", encoding="utf-8") as handle:
				handle.write("old")
		log.write("D", "new")
		found = self.read(folder)
		self.assertEqual(list(found), ["dreamplex.log"])
		self.assertNotIn("old", found["dreamplex.log"])

	def test_the_folder_of_the_log_can_be_chosen(self):
		folder, log, options = self.startLog()
		self.assertEqual(log.getPath(0), os.path.join(folder + "/", "dreamplex.log"))
		for place, expected in (("/tmp/", "/tmp/"), ("/home/root/logs/", "/home/root/logs/"), ("/hdd/", "/hdd/"), ("enigma2", "/home/root/logs/")):
			options.logPlace.value = place
			self.assertEqual(log.getFolder(), expected)
		options.logPlace.value = "enigma2"
		crash = mock.Mock()
		crash.debug_path.value = "/media/usb/logs/"
		with mock.patch.object(helpers.get_config(), "crash", crash, create=True):
			self.assertEqual(log.getFolder(), "/media/usb/logs/")

	def test_the_log_moves_to_another_folder_at_once(self):
		folder, log, options = self.startLog()
		log.write("D", "first")
		other = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, other)
		options.logfolderpath.value = other + "/"
		log.write("D", "second")
		log.close()
		self.assertIn("first", self.read(folder)["dreamplex.log"])
		self.assertIn("second", self.read(other)["dreamplex.log"])

	def test_a_folder_that_is_gone_ends_the_log(self):
		folder, log, options = self.startLog()
		options.logfolderpath.value = folder + "/gone/"
		log.write("D", "text")
		self.assertFalse(options.writeDebugFile.value)

	def test_the_end_of_a_download_is_not_told_twice(self):
		folder, calls = tempfile.mkdtemp(), []
		self.addCleanup(shutil.rmtree, folder)

		def onDone(target, error):
			calls.append(error)
			raise ValueError("of the caller")

		with mock.patch.object(common, "urlopen", return_value=io.BytesIO(b"x")), self.assertRaises(ValueError):
			common.downloadToFile("http://x/y", os.path.join(folder, "a.jpg"), onDone=onDone, inThread=False)
		self.assertEqual(len(calls), 1)

	def test_closed_screens_are_let_go(self):
		with mock.patch.object(common, "screens", []) as screens:
			first, second = mock.Mock(session=1), mock.Mock(session=1)
			common.addNewScreen(first)
			first.session = None
			common.addNewScreen(second)
			self.assertEqual(screens, [second])

	def test_the_address_of_the_receiver_needs_no_name_server(self):
		with mock.patch("socket.socket") as made:
			made.return_value.__enter__.return_value.getsockname.return_value = ("10.0.0.2", 1)
			self.assertEqual(common.getMyIp(), "10.0.0.2")
			host = made.return_value.__enter__.return_value.connect.call_args[0][0][0]
		self.assertTrue(host.replace(".", "").isdigit())

	def test_wake_on_lan(self):
		with mock.patch.object(wol, "socket") as made:
			for address in ("00:11:32:12:c5:f9", "00-11-32-12-C5-F9", "00113212C5F9"):
				wol.wake_on_lan(address, "10.0.0.255")
				made.return_value.__enter__.return_value.sendto.assert_called_with(b"\xff" * 6 + b"\x00\x11\x32\x12\xc5\xf9" * 20, ("10.0.0.255", 7))
			for address in ("", "00:11", "zz:zz:zz:zz:zz:zz"):
				self.assertRaises(ValueError, wol.wake_on_lan, address, "10.0.0.255")


if __name__ == "__main__":
	unittest.main()
