# -*- coding: utf-8 -*-
"""The library views, the wall, the banner and the photos: what went wrong for the user before."""
import os
import shutil
import tempfile
import unittest
from collections import defaultdict
from unittest import mock

try:
	from tests import helpers, test_hero, test_wall
except ImportError:  # direct invocation from the tests directory
	import helpers
	import test_hero
	import test_wall

helpers.setup_environment()

import DreamPlex.DP_Hero as hero
import DreamPlex.DP_LibMain as lib_main
import DreamPlex.DP_LibMusic as lib_music
import DreamPlex.DP_Photos as photos
import DreamPlex.DP_Theme as theme
import DreamPlex.DP_View as view
import DreamPlex.DP_Wall as wall
from DreamPlex.DP_MediaBrowserLibrary import MediaBrowserLibrary
from DreamPlex.DP_Memory import LibraryMemory
from DreamPlex.DP_ViewMixed import DPS_ViewMixed
from DreamPlex.DP_ViewMovies import DPS_ViewMovies
from DreamPlex.DP_ViewMusic import DPS_ViewMusic
from DreamPlex.DP_ViewShows import DPS_ViewShows

config = view.config


class _Widget(object):
	def __init__(self):
		self.text, self.visible, self.position, self.instance = "", True, (10, 20), mock.Mock()
		self.skinAttributes = [("position", "10,20")]
		self.pixmaps = [None] * 12

	def setText(self, text):
		self.text = text

	def getText(self):
		return self.text

	def show(self):
		self.visible = True

	def hide(self):
		self.visible = False

	def getVisible(self):
		return self.visible

	def getPosition(self):
		return self.position

	def setPosition(self, x, y):
		self.position = (x, y)

	def setPixmapNum(self, number):
		pass

	setForegroundColorNum = setPixmapNum

	def setValue(self, value):
		pass

	def finishStillPicture(self):
		pass


class _List(_Widget):
	def __init__(self):
		_Widget.__init__(self)
		self.rows, self.index = [], 0

	def setList(self, rows):
		self.rows, self.index = rows, min(self.index, max(0, len(rows) - 1))

	def setIndex(self, index):
		self.index = index

	def getIndex(self):
		return self.index

	def getCurrent(self):
		return self.rows[self.index] if self.rows else None

	def count(self):
		return len(self.rows)


class _Widgets(defaultdict):
	def __missing__(self, name):
		self[name] = _List() if name == "listview" else _Widget()
		return self[name]


def stand_in(base):
	"""The real methods on widgets that need no enigma2."""
	class View(base):
		skinResolution, mediaPath, startWithFilterMode, liveTvInViews, usePicCache = "HD", "/media/dreamplex/", False, False, True
		itemsPerPage, playbackMode, execing, levels = 10, 0, True, 4
		seenPic, startedPic, unseenPic = "seen", "started", "unseen"

		def __init__(self, viewParams=None):
			self.widgets = _Widgets()
			self.widgets["keys"] = mock.Mock(instance=None)  # as in a skin without them
			view.DPH_MultiColorFunctions.__init__(self)
			self.session = mock.Mock()
			self.viewParams = {"settings": {}, "elements": defaultdict(lambda: {"visible": True}), "subViews": viewParams or {}}
			self.currentViewName, self.currentViewType, self.libraryName = "List", "List", "shows"
			self.currentEntryDataDict, self.currentIndexDict, self.mediaContainers, self.viewChangeStorage = {}, {}, {}, {}
			self.listViewList = self.beforeFilterListViewList = []
			self.plexInstance = mock.Mock()
			self.serverConfig = mock.Mock()
			self.serverConfig.useForcedSubtitles.value = False
			self.EXpicloadPoster = self.EXpicloadBackdrop = mock.Mock()
			self.asked, self.closed = [], []
			self.loadLibrary = lambda entryData, forceUpdate: None

		def nextKey(self):
			pass

		def __getitem__(self, name):
			return self.widgets[name]

		def __contains__(self, name):
			return True

		def close(self, *cause):
			self.closed.append(cause)

		def getBusyWidget(self):
			return None

		def startBusy(self):
			pass

		stopBusy = startBusy

		def showOnDisplay(self, details):
			pass

		def getPictureInformationToLoad(self):
			pass

		def handlePictures(self):
			pass

	return View


def row(key, title, mode="ShowShows", kind="Directory", **more):
	data = {"ratingKey": key, "title": title, "tagType": kind, "type": "show", "currentViewMode": mode, "server": "10.0.0.2:32400"}
	data.update(more)
	return title, data, {"watchedURL": f"seen{key}", "unwatchURL": f"unseen{key}"}, "unseen", f"/children/{key}"


class _View(unittest.TestCase):
	"""The answers of the server come when a test says so."""

	def setUp(self):
		self.waiting = []
		self.memory = mock.Mock()
		self.memory.getIndex.return_value = 0
		self.plex = mock.Mock()
		for name, new in (("runInThread", self.ask), ("fireAndForget", lambda work: None), ("Singleton", lambda: self), ("libraryMemory", self.memory), ("loadPicture", lambda path: path)):
			patch = mock.patch.object(view, name, new)
			patch.start()
			self.addCleanup(patch.stop)

	def getPlexInstance(self):
		return self.plex

	def ask(self, work, onDone, screen=None):
		self.waiting.append((work, onDone))

	def answer(self, rows, container=None):
		self.waiting.pop(0)[1]((rows, container or {}) if rows is not None else (None, None), None)

	def open(self, rows, container=None, base=view.DP_View, params=None):
		screen = stand_in(base)(params)
		screen.playbackModes = [("0", "Streamed"), ("1", "Transcoded"), ("2", "Direct Local")]
		screen.initColorFunctions()
		screen.getViewListData()
		self.answer(rows, container)
		return screen


class TestTheLevels(_View):

	SHOWS = [row("1", "Alien"), row("2", "Bones"), row("3", "Castle")]
	SEASONS = [row("21", "Season 1", "ShowSeasons"), row("22", "Season 2", "ShowSeasons")]

	def titles(self, screen):
		return [x[0] for x in screen["listview"].rows]

	def test_ok_twice_goes_down_one_level(self):
		screen = self.open(self.SHOWS)
		screen.onKeyOk()
		screen.onKeyOk()
		self.assertEqual((len(self.waiting), screen.viewStep), (1, 1))
		self.answer(self.SEASONS)
		screen.onKeyCancel()
		self.assertEqual((self.titles(screen), screen.closed), (["Alien", "Bones", "Castle"], []))

	def test_exit_while_a_level_loads_drops_its_answer(self):
		screen = self.open(self.SHOWS)
		screen["listview"].setIndex(1)
		screen.onKeyOk()
		screen.onKeyCancel()
		self.answer(self.SEASONS)
		self.assertEqual((self.titles(screen), screen["listview"].index, screen.viewStep, screen.closed), (["Alien", "Bones", "Castle"], 1, 0, []))
		screen.onKeyOk()  # and the next one is awaited again
		self.answer(self.SEASONS)
		self.assertEqual(self.titles(screen), ["Season 1", "Season 2"])

	def test_a_level_with_nothing_in_it_does_not_close_the_library(self):
		for nothing in ([], None):
			screen = self.open(self.SHOWS)
			screen["listview"].setIndex(2)
			screen.onKeyOk()
			self.answer(nothing)
			self.assertEqual((self.titles(screen), screen["listview"].index, screen.closed), (["Alien", "Bones", "Castle"], 2, []))
			self.assertEqual(screen.session.open.call_count, 1)
		screen = self.open([])
		self.assertEqual(screen.closed, [()])

	def test_the_cursor_is_on_the_same_title_after_a_filtered_list(self):
		screen = self.open(self.SHOWS)
		screen.onNumberKeyLastChar = "C"
		screen.filter()
		self.assertEqual(self.titles(screen), ["Castle"])
		screen.onKeyOk()
		self.answer(self.SEASONS)
		screen.onKeyCancel()
		self.assertEqual(screen["listview"].getCurrent()[0], "Castle")

	def test_the_filter_finds_small_letters_and_survives_no_title(self):
		nameless = row("9", "x")
		del nameless[1]["title"]
		screen = self.open([row("1", "alien"), nameless])
		screen.onNumberKeyLastChar = "A"
		screen.filter()
		self.assertEqual(self.titles(screen), ["alien"])

	def test_a_refresh_from_below_begins_at_the_top(self):
		params = {"ShowSeasons": {"poster": {"visible": False, "xCoord": "300", "yCoord": "400"}}}
		screen = self.open(self.SHOWS, params=params)
		screen.onKeyOk()
		self.answer(self.SEASONS)
		self.assertEqual((screen["poster"].visible, screen["poster"].position), (False, (300, 400)))
		screen.getViewListData()
		self.assertEqual((screen.viewStep, screen["poster"].visible, screen["poster"].position), (0, True, (10, 20)))

	def test_a_mark_below_does_not_leave_the_picture_at_the_wrong_place(self):
		params = {"ShowSeasons": {"poster": {"visible": False, "xCoord": "300", "yCoord": "400"}}}
		screen = self.open(self.SHOWS, base=DPS_ViewShows, params=params)
		screen.onKeyOk()
		self.answer(self.SEASONS)
		screen.markWatched()
		screen.onKeyCancel()
		self.assertEqual((screen["poster"].visible, screen["poster"].position), (True, (10, 20)))

	def test_an_element_hidden_before_stays_hidden_after(self):
		screen = self.open(self.SHOWS, base=DPS_ViewShows, params={"ShowSeasons": {"cast": {"visible": False}}})
		screen["cast"].hide()
		screen.onKeyOk()
		self.answer(self.SEASONS)
		screen.onKeyCancel()
		self.assertFalse(screen["cast"].visible)

	def test_the_name_of_the_show_after_coming_back_to_the_seasons(self):
		screen = self.open(self.SHOWS, base=DPS_ViewShows)
		screen.onKeyOk()
		self.answer(self.SEASONS, {"title1": "Shows", "title2": "Alien"})
		screen.onKeyOk()
		self.answer([row("31", "Pilot", "ShowEpisodes", "Video")], {"title1": "Alien", "title2": "Season 1"})
		screen["grandparentTitle"].setText("")
		screen.onKeyCancel()
		self.assertEqual(screen["grandparentTitle"].text, "Alien")

	def test_a_whole_season_between_new_episodes(self):
		screen = self.open([row("21", "Season 1", "ShowEpisodesDirect"), row("31", "Pilot", "ShowEpisodesDirect", "Video", grandparentTitle="Lost")], base=DPS_ViewShows)
		self.assertEqual(screen["title"].text, "Season 1")
		screen["listview"].setIndex(1)
		screen.refresh()  # no file: this one crashed too
		self.assertEqual((screen["title"].text, screen["file"].text), ("Lost", " - "))


class TestTitlesTheServerKnowsLittleAbout(_View):
	"""Jellyfin and Emby: a show has no length, a file without data from the internet has nothing but its name."""

	def test_every_view_shows_them(self):
		library = MediaBrowserLibrary.__new__(MediaBrowserLibrary)
		library.g_currentServer, library.userId, library.addPictures = "10.0.0.2:8096", "me", mock.Mock()
		library.getUrl = library.getItemsUrl = lambda *args, **kwargs: "http://10.0.0.2:8096/list"
		for base, mode, kind, tagType in ((DPS_ViewShows, "ShowShows", "Series", "Directory"), (DPS_ViewShows, "ShowSeasons", "Season", "Directory"), (DPS_ViewShows, "ShowEpisodes", "Episode", "Video"), (DPS_ViewMovies, "ShowMovies", "Movie", "Video"), (DPS_ViewMixed, "ShowMixed", "Folder", "Directory"), (DPS_ViewMusic, "ShowArtists", "MusicArtist", "Directory"), (DPS_ViewMusic, "ShowTracks", "Audio", "Track")):
			data = library.getEntryData({"Id": "1", "Name": "Test", "Type": kind})
			data.update(currentViewMode=mode, tagType=tagType, mediaDataArr=[])
			with self.subTest(kind=kind):
				screen = self.open([("Test", data, None, "unseen", "/list")], base=base)
				self.assertIn("Test" if kind != "Audio" else "", [x.text for x in screen.widgets.values() if isinstance(x, _Widget)])
				self.assertIn(screen["duration"].text, (" - ", ""))  # music and folders do not have it


class TestTheLevelOfTheColourKeys(_View):
	"""It went back to 1 with every other list and every other view."""

	FILM = [row("1", "Alien", "ShowMovies", "Video"), row("2", "Bones", "ShowMovies", "Video")]
	SHOWS, SEASONS = TestTheLevels.SHOWS, TestTheLevels.SEASONS

	def test_a_film_is_started(self):
		screen = self.open(self.FILM)
		with mock.patch.object(screen, "startPlayer"):
			for key, level in ((screen.showLevelTwo, "2"), (screen.showLevelThree, "3"), (screen.showLevelOne, "1")):
				key()
				screen.onKeyOk()
				screen.refresh()
				self.assertEqual(screen.currentFunctionLevel, level)

	def test_the_library_is_read_again(self):
		screen = self.open(self.FILM)
		screen.showLevelTwo()
		screen.refreshUrl = "x"
		screen.initiateRefresh()
		self.answer(self.FILM)
		self.assertEqual(screen.currentFunctionLevel, "2")

	def test_the_filter_ends(self):
		screen = self.open(self.FILM)
		screen.showLevelTwo()
		screen.initFilterMode()
		self.assertEqual(screen.currentFunctionLevel, "4")
		screen.leaveFilterMode()
		self.assertEqual(screen.currentFunctionLevel, "2")

	def test_a_folder_stands_in_for_level_1_only(self):
		for chosen, below in (("1", "2"), ("2", "2"), ("3", "3")):
			screen = self.open(self.FILM)
			{"1": screen.showLevelOne, "2": screen.showLevelTwo, "3": screen.showLevelThree}[chosen]()
			screen.hideMediaFunctions()
			self.assertEqual(screen.currentFunctionLevel, below)
			screen.showMediaFunctions()
			self.assertEqual(screen.currentFunctionLevel, chosen)

	def test_the_next_view(self):
		library = lib_main.DP_LibMain.__new__(lib_main.DP_LibMain)
		library.views, library.currentViewIndex, library.defaultViewIndex = [("A", "a", {}), ("B", "b", {})], 0, 0
		self.addCleanup(setattr, view.DP_View, "firstFunctionLevel", "1")
		with mock.patch.object(library, "showView"):
			library.onViewClosed((view.DP_View.ON_CLOSED_CAUSE_CHANGE_VIEW, ))
		self.assertEqual((library.currentViewIndex, view.DP_View.firstFunctionLevel), (1, "2"))


class TestTheKeys(_View):

	def test_the_keys_for_tracks_where_there_are_none(self):
		screen = self.open([row("1", "Alien")])
		screen.onKeyAudio()
		screen.onKeyText()
		self.assertEqual(self.waiting, [])
		screen["listview"].setList([])
		screen.onKeyAudio()
		screen.onKeyText()
		screen.onKeyVideo()
		self.assertEqual(self.waiting, [])

	def test_menu_offers_the_random_order(self):
		"""it was built in, but no key opened the menu it is in"""
		screen = self.open([row("1", "Alien")])
		screen["listview"].getCurrent()[1]["tagType"] = "Video"
		screen.details = {"tagType": "Video"}
		screen.session = mock.Mock()
		screen.onKeyMenu()
		self.assertIn("Play this list in random order", [x[0] for x in screen.session.openWithCallback.call_args[1]["list"]])

	def test_every_key_while_the_first_list_loads(self):
		screen = stand_in(view.DP_View)()
		screen.playbackModes = [("0", "Streamed"), ("1", "Transcoded"), ("2", "Direct Local")]
		screen.initColorFunctions()
		screen.getViewListData()
		screen.onNumberKeyLastChar = "A"
		screen.filter()
		screen.leaveFilterMode()
		for key in (screen.onKeyOk, screen.onKeyInfo, screen.onKeyVideo, screen.onKeyAudio, screen.onKeyText, screen.executeLibraryFunction, screen.onKeyCancel):
			key()
		self.assertEqual(screen.closed, [()])

	def test_the_list_of_tracks_comes_only_if_nothing_else_was_opened(self):
		screen = self.open([row("1", "Alien", "ShowMovies", "Video")])
		for execing, count in ((False, 0), (True, 1)):
			screen.execing = execing
			screen.onKeyAudio()
			self.waiting.pop()[1]([{"language": "English", "selected": "1"}], None)
			self.assertEqual(screen.session.openWithCallback.call_count, count)

	def test_extras_that_are_not_there(self):
		screen = self.open([row("1", "Alien", "ShowMovies", "Video")])
		screen.selectMedia(0, [], "server")
		self.assertEqual(screen.session.open.call_count, 1)
		with mock.patch.object(screen, "setSelectedMedia") as play:
			screen.selectMedia(1, [("/p/1", None, None, None, None, "77")], "server")  # without a name
		self.assertEqual(play.call_args[0][0][3], "77")

	def test_the_green_button_keeps_its_text(self):
		screen = self.open([row("1", "Alien", "ShowMovies", "Video"), row("2", "Bones", "ShowMovies", "Video")])
		text = screen["btn_greenText"].text
		screen["listview"].setIndex(1)
		screen.refresh()
		self.assertEqual(screen["btn_greenText"].text, text)
		self.assertNotIn("fastScroll", text)

	def test_info_is_for_this_title_only(self):
		screen = self.open([row("1", "Alien", "ShowMovies", "Video")])
		screen.fastScroll = True
		seen = []
		with mock.patch.object(screen, "handlePictures", lambda: seen.append(screen.showMedia)):
			screen.onKeyInfo()
			screen.refresh()
		self.assertEqual(seen, [True, False])

	def openPage(self, *rows, fast=False):
		screen = self.open(list(rows))
		screen.fastScroll = fast
		screen.session.nav.getCurrentlyPlayingServiceReference.return_value = "live"
		screen.onKeyInfo()
		return screen, screen.session.openWithCallback

	def test_info_opens_the_page_of_a_film(self):
		screen, opened = self.openPage(row("1", "Alien", "ShowMovies", "Video"))
		self.assertIs(opened.call_args[0][1], view.DPS_TitleDetails)
		entry, modes = opened.call_args[0][2], opened.call_args[0][4]
		self.assertEqual((entry[1]["ratingKey"], entry[3]), ("1", "unseen"))
		self.assertIs(modes.entries, screen.listViewList)
		self.assertEqual(modes.playbackMode, str(screen.playbackMode))

	def test_info_loads_the_details_first_with_fast_scrolling(self):
		screen, opened = self.openPage(row("1", "Alien", "ShowMovies", "Video"), row("2", "Bones", "ShowMovies", "Video"), fast=True)
		self.assertEqual(opened.call_count, 0)
		screen["listview"].setIndex(1)
		screen.refresh()
		screen.onKeyInfo()
		self.assertEqual(opened.call_count, 0)  # another title, its details come first
		screen.onKeyInfo()
		self.assertEqual(opened.call_args[0][2][1]["ratingKey"], "2")

	def test_info_has_no_page_for_a_folder_or_an_album(self):
		for kind in ("Folder", "album"):
			self.assertEqual(self.openPage(row("1", "Any", type=kind))[1].call_count, 0, kind)

	def test_a_mark_made_on_the_page_is_in_the_list(self):
		screen, opened = self.openPage(row("1", "Alien", "ShowMovies", "Video"))
		entry, onClosed = opened.call_args[0][2], opened.call_args[0][0]
		with mock.patch.object(screen, "applyRefreshedViewState") as apply:
			onClosed(entry)
			self.assertEqual(apply.call_count, 0)  # nothing changed, the saved lists stay
			onClosed(entry[:3] + ("seen",) + entry[4:])
		self.assertEqual(apply.call_args[0][1][0][0][3], "seen")

	def test_a_title_played_on_the_page_ends_the_one_of_the_list(self):
		screen, opened = self.openPage(row("1", "Alien", "ShowMovies", "Video"))
		entry, onClosed = opened.call_args[0][2], opened.call_args[0][0]
		screen.sessionData = "going on"
		onClosed(entry)
		self.assertEqual(screen.sessionData, "going on")
		screen.session.nav.getCurrentlyPlayingServiceReference.return_value = None
		onClosed(entry)
		self.assertFalse(screen.sessionData)

	def test_a_title_without_addresses_does_not_mark_the_one_before(self):
		screen = self.open([row("1", "Alien")])
		screen.setMediaFunctions()
		self.assertEqual(screen.seenUrl, "seen1")
		screen.context = None
		screen.setMediaFunctions()
		self.assertEqual((screen.seenUrl, screen.unseenUrl), (None, None))

	def openWithThemes(self, rows, answers, base=DPS_ViewShows):
		"""@param answers: theme: what the server says"""
		for name in ("playTheme", "playThemeMovies", "themeVideos"):
			setting = getattr(config.plugins.dreamplex, name)
			self.addCleanup(setattr, setting, "value", setting.value)
			setting.value = True
		for name, new in (("runInThread", self.ask), ("Singleton", lambda: self), ("eTimer", mock.Mock()), ("eServiceReference", lambda text: mock.Mock(toString=lambda: text)), ("ServiceEventTracker", mock.Mock()), ("iPlayableService", mock.Mock())):
			patch = mock.patch.object(theme, name, new)
			patch.start()
			self.addCleanup(patch.stop)
		self.plex.getTheme.side_effect = lambda data, withVideo: answers[data["theme"]]
		screen = self.open(rows, base=base)
		screen.miniTvInUse = True
		nav = screen.session.nav
		nav.current = None
		nav.getCurrentlyPlayingServiceReference = lambda: nav.current
		nav.playService.side_effect = lambda reference: setattr(nav, "current", reference)
		nav.stopService.side_effect = lambda: setattr(nav, "current", None)
		self.rest(screen, 0)
		return screen, nav

	def rest(self, screen, index):
		"""The cursor stays on a title."""
		screen["listview"].setIndex(index)
		screen.refresh()
		if screen.isThemeWanted(screen.details):
			screen.playTheme()  # the timer
		while self.waiting:
			work, onDone = self.waiting.pop()
			onDone(work(), None)

	def test_the_music_of_a_show_ends_with_the_library(self):
		screen, nav = self.openWithThemes([row("1", "Alien", theme="1"), row("2", "Bones", theme="2"), row("3", "Castle", "ShowSeasons", type="season")], {"1": ("http://server/1", False), "2": ("", False)})
		self.assertIn("server%2F1", nav.current.toString())
		self.rest(screen, 2)
		self.assertIsNotNone(nav.current, "it goes on in the seasons")
		self.rest(screen, 1)
		self.assertIsNone(nav.current, "not the music of another show")
		self.rest(screen, 0)
		screen.onKeyCancel()
		self.assertIsNone(nav.current)

	def test_a_film_that_goes_on_behind_the_list_is_not_stopped(self):
		film = [row(x, x, "ShowMovies", "Video", type="movie", theme=x) for x in ("1", "2")]
		screen, nav = self.openWithThemes(film, {x: (f"http://server/{x}", False) for x in ("1", "2")}, DPS_ViewMovies)
		nav.current = mock.Mock(toString=lambda: "film")
		screen.stopTheme()  # its end is reported to all screens
		screen.sessionData = [None, None, "1", 0]
		theme.eTimer.reset_mock()
		screen.themeTimer.start.reset_mock()
		screen["listview"].setIndex(1)
		screen.refresh()
		screen.themeTimer.start.assert_not_called()
		theme.PlaysThemes.makeRoom()
		screen.leaveTheme()
		self.assertEqual(nav.current.toString(), "film")
		self.assertIsNone(theme.PlaysThemes.playing)

	def test_the_player_ends_the_theme(self):
		"""Its questions were asked in front of the theme video."""
		screen, nav = self.openWithThemes([row("1", "Alien", "ShowMovies", "Video", type="movie", theme="1")], {"1": ("http://server/1", True)}, DPS_ViewMovies)
		self.addCleanup(screen.leaveTheme)
		screen.onThemePicture()
		theme.PlaysThemes.makeRoom()
		self.assertEqual((nav.current, screen["backdrop"].visible), (None, True))

	def test_the_video_is_seen_in_place_of_the_backdrop(self):
		films = [row(x, x, "ShowMovies", "Video", type="movie", theme=x) for x in ("1", "2")]
		screen, nav = self.openWithThemes(films, {"1": ("http://server/1", True), "2": ("http://server/2", False)}, DPS_ViewMovies)
		self.plex.getTheme.assert_called_once_with(films[0][1], True)
		self.assertTrue(screen["backdrop"].visible, "until its picture is there")
		screen.onThemePicture()
		self.assertFalse(screen["backdrop"].visible)
		screen["listview"].setIndex(1)
		screen.refresh()
		self.assertEqual((screen["backdrop"].visible, nav.current), (True, None), "at once, not when the cursor rests")
		self.rest(screen, 1)
		screen.onThemePicture()
		self.assertTrue(screen["backdrop"].visible)

	def test_no_themes_without_the_setting(self):
		screen, nav = self.openWithThemes([row("1", "Alien", "ShowMovies", "Video", type="movie", theme="1")], {"1": ("http://server/1", False)}, DPS_ViewMovies)
		config.plugins.dreamplex.playThemeMovies.value = False
		self.assertFalse(screen.isThemeWanted(screen.details))
		config.plugins.dreamplex.playTheme.value = False
		self.assertFalse(screen.isThemeWanted({"type": "show"}))

	def test_only_downloaded_pictures_are_deleted(self):
		folder = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, folder)
		media = os.path.join(folder, "media") + os.sep
		os.mkdir(media)
		names = [os.path.join(media, "poster.jpg"), os.path.join(folder, "skin.png")]
		for name in names:
			with open(name, "w"):
				pass
		screen = self.open([row("1", "Alien")])
		screen.mediaPath = media
		texts = []
		screen.session.open = lambda screenClass, text, *args, **kwargs: texts.append(text.strip())
		# on a folder with the poster of the skin the backdrop is that of another title. The last time it is gone
		for screen.whatPoster, screen.whatBackdrop in (names[::-1], names, (names[0], None)):
			screen.deleteMedias()
			texts.append(os.path.exists(names[0]))
		nothing = "There are no images to remove."
		self.assertEqual(texts, [nothing, True, "Successfully removed images!", False, nothing, False])
		self.assertTrue(os.path.exists(names[1]))


class TestTheSavedLists(_View):

	def test_a_changed_mark_forgets_them(self):
		screen = self.open([row("1", "Alien", "ShowMovies", "Video")])
		screen.forgetSavedLists()
		self.memory.forgetSavedLists.assert_not_called()
		screen.markWatched()
		self.assertEqual((screen["listview"].rows[0][3], screen["btn_yellowText"].text), ("seen", "set 'Unseen'"))
		screen.forgetSavedLists()
		self.memory.forgetSavedLists.assert_called_once_with()

	def test_which_files_go(self):
		folder = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, folder)
		setting = config.plugins.dreamplex.cachefolderpath
		self.addCleanup(setattr, setting, "value", setting.value)
		setting.value = folder + os.sep
		for name in ("a_movie_all.cache", "b_show_all.cache", "sections.cache"):
			with open(os.path.join(folder, name), "w"):
				pass
		LibraryMemory().forgetSavedLists()
		self.assertEqual(os.listdir(folder), ["sections.cache"])


class TestTheMusicLibrary(unittest.TestCase):

	def test_it_opens(self):
		with mock.patch("DreamPlex.DP_LibMain.getAllViews", return_value=[("List", "DP_ViewMusic", {})]), mock.patch.object(config.plugins.dreamplex, "defaultMusicView", mock.Mock(value="0"), create=True):
			library = lib_music.DP_LibMusic(mock.Mock(), {"contentUrl": "http://10.0.0.2:32400/library/sections/3/all"})
		self.assertEqual(library.initialEntryData["contentUrl"][-4:], "/all")


class TestTheWall(test_wall._Case):

	def test_the_name_of_a_show_is_there_once(self):
		data = {"title": "Pilot", "type": "episode", "grandparentTitle": "Lost", "parentIndex": "1", "index": "1"}
		self.assertLessEqual(wall.titleTexts.getFullName(data).count("Lost"), 1)

	def test_nothing_to_resume_after_the_yellow_button(self):
		page = mock.Mock()
		for offset, asked in (("5000", 1), ("0", 0)):
			page.reset_mock()
			wall.DPS_TitleDetails.playEpisode(page, [("Pilot", {"viewOffset": offset}, None, "started", "")], 0)
			self.assertEqual((page.session.openWithCallback.call_count, page.play.call_count), (asked, 1 - asked))


class TestTheBanner(test_hero.TestTheBanner):
	"""With the titles of another Home user, on top of what is checked there."""

	def test_another_user_gets_other_titles(self):
		user = self.plex.getServerConfig().myplexCurrentHomeUserId
		self.addCleanup(setattr, user, "value", user.value)
		self.load([test_wall.video("1", "A"), test_wall.video("2", "B")])
		user.value = "2"
		self.load([test_wall.video("3", "C")])
		self.assertEqual(self.titles(), ["3"])
		self.banner.select(True)
		user.value = "3"
		self.load()
		self.assertEqual((self.titles(), self.banner.selected, self.screen["heroTitle"].visible), ([], False, False))

	def test_the_answer_for_the_user_of_before_is_dropped(self):
		user = self.plex.getServerConfig().myplexCurrentHomeUserId
		self.addCleanup(setattr, user, "value", user.value)
		answers = []
		with mock.patch.object(hero, "runInThread", lambda work, onDone, screen: answers.append(onDone)):
			self.load()
			user.value = "2"
			self.load()
		answers[1]([], None)
		answers[0]([("New", ("A", {"title": "A"}))], None)
		self.assertEqual(self.banner.entries, [])

	def test_it_does_not_take_turns_behind_a_film(self):
		self.screen.shown = False
		self.load([test_wall.video("1", "A"), test_wall.video("2", "B")])
		self.timer.start.assert_not_called()


class _Decoder(object):
	"""ePicLoad: a second picture while one is on its way is refused."""

	def __init__(self):
		self.PictureData = mock.Mock()
		self.callbacks = []
		self.PictureData.get.return_value = self.callbacks
		self.busy = None

	def setPara(self, values):
		pass

	def startDecode(self, name):
		if self.busy:
			raise AssertionError("a picture is on its way already")
		self.busy = name
		return 0

	def getData(self):
		return self.done

	def finish(self):
		self.done, self.busy = self.busy, None
		self.callbacks[0]("")


class TestThePhotos(unittest.TestCase):

	def setUp(self):
		self.folder = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, self.folder)
		setting = config.plugins.dreamplex.playerTempPath
		self.addCleanup(setattr, setting, "value", setting.value)
		setting.value = self.folder
		self.downloads = []
		self.isClosed = False
		for name, new in (("Label", test_wall._Widget), ("Pixmap", _Widget), ("ActionMap", test_wall._Actions), ("eTimer", mock.Mock), ("ePicLoad", _Decoder), ("getDesktop", mock.MagicMock()), ("downloadToFile", self.download), ("isScreenClosed", lambda screen: self.isClosed)):
			patch = mock.patch.object(photos, name, new)
			patch.start()
			self.addCleanup(patch.stop)

		self.screen = test_wall.real(photos.DPS_Photo)(mock.Mock(), mock.Mock(), [(str(x), None, "/%d" % x) for x in range(20)], 0)
		self.screen.showPhoto()

	def download(self, url, target, headers, onDone, *args):
		self.downloads.append((target, onDone))

	def arrive(self):
		target, onDone = self.downloads.pop(0)
		with open(target, "w"):
			pass
		onDone(target, None)

	def shown(self):
		return self.screen["picture"].instance.setPixmap.call_args[0][0][-5:-4]

	def test_quick_keys_end_with_the_last_photo(self):
		self.arrive()
		self.screen.nextPhoto()
		self.arrive()  # while the first one is decoded
		self.screen.picload.finish()
		self.screen["picture"].instance.setPixmap.assert_not_called()
		self.screen.picload.finish()
		self.assertEqual(self.shown(), "1")

	def test_a_slide_show_keeps_a_few_files(self):
		for _x in range(19):
			self.arrive()
			self.screen.picload.finish()
			self.screen.nextPhoto()
		self.arrive()
		self.assertLessEqual(len(os.listdir(self.folder)), self.screen.KEEP)

	def test_a_file_that_arrives_after_the_screen_was_closed(self):
		self.isClosed = True
		self.screen.cleanUp()
		self.arrive()
		self.assertEqual(os.listdir(self.folder), [])


class TestSigns(unittest.TestCase):
	"""OpenViX knows only the files until the first picture is shown."""

	def test_how_many_there_are(self):
		for attributes, isThere in (({"pixmaps": []}, False), ({"pixmaps": [1, 2]}, True), ({"pixmaps": [], "pixmapfiles": ["a.svg", "b.svg"]}, True), ({"pixmaps": [], "iconGlyphs": ["a", "b"]}, True)):
			widget = mock.Mock(spec=["setPixmapNum", "show", "hide", *attributes], **attributes)
			view.DP_View.showPixmapNum({"sound": widget}, "sound", 1, "AC3")
			self.assertEqual(widget.setPixmapNum.mock_calls, [mock.call(1)] if isThere else [], attributes)
			self.assertEqual((widget.show.called, widget.hide.called), (isThere, not isThere))


class TestRatingStars(unittest.TestCase):
	"""OpenViX refuses the svg of a slider, the picture is set without the skin."""

	def test_the_picture(self):
		stars, seen = view.RatingStars(), []
		stars.instance = mock.Mock()
		stars.instance.size.return_value.width.return_value, stars.instance.size.return_value.height.return_value = 141, 29
		with mock.patch.object(view.ProgressBar, "applySkin", lambda widget, desktop, parent: seen.append(list(widget.skinAttributes)) or True, create=True):
			for picture, isOurs in (("/a/stars.svg", True), ("/a/stars.png", False)):
				stars.instance.setPixmap.reset_mock()
				stars.skinAttributes = [("pixmap", picture), ("size", "141,29")]
				self.assertTrue(stars.applySkin(None, None))
				self.assertEqual(seen.pop(), stars.skinAttributes[1:] if isOurs else stars.skinAttributes)
				self.assertEqual(stars.instance.setPixmap.mock_calls, [mock.call((picture, 141, 29))] if isOurs else [])
			stars.skinAttributes = None  # a skin without it
			with mock.patch.object(view.ProgressBar, "applySkin", lambda *args: False, create=True):
				self.assertFalse(stars.applySkin(None, None))


if __name__ == "__main__":
	unittest.main()
