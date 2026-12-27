# -*- coding: utf-8 -*-
"""The wall of posters and the page of a title, on a server that answers."""
import gc
import re
import unittest
from xml.etree.ElementTree import fromstring

from unittest import mock
from weakref import ref
from xml.etree import ElementTree

try:
	from tests import helpers, plexmock
except ImportError:  # direct invocation from the tests directory
	import helpers
	import plexmock

helpers.setup_environment()

import DreamPlex.DP_Wall as wall
import DreamPlex.DPH_Common as common
import DreamPlex.DPH_ScreenHelper as screen_helper
from DreamPlex.DPH_Singleton import Singleton

VIDEO = '<Video ratingKey="%s" key="/library/metadata/%s" type="%s" title="%s" thumb="/t/%s" art="/a/%s" %s><Media id="1" videoResolution="1080" audioCodec="ac3"><Part id="2" key="/p/%s.mkv" file="/%s.mkv"/></Media></Video>'


def video(key, title, kind="movie", more=""):
	return VIDEO % (key, key, kind, title, key, key, more, key, key)


def container(*entries):
	return '<MediaContainer size="%d" totalSize="%d">%s</MediaContainer>' % (len(entries), len(entries), "".join(entries))


class _Point(object):
	def __init__(self, x=0, y=0):
		self.where = (x, y)

	def x(self):
		return self.where[0]

	def y(self):
		return self.where[1]


class _Size(object):
	def __init__(self, width=122, height=183):
		self.values = (width, height)

	def width(self):
		return self.values[0]

	def height(self):
		return self.values[1]


class _Instance(object):
	def __init__(self):
		self.where, self.picture = _Point(), None

	def position(self):
		return self.where

	def size(self):
		return _Size()

	def move(self, where):
		self.where = where

	def setPixmap(self, picture):
		self.picture = picture


class _Widget(object):
	def __init__(self, text=""):
		self.text, self.visible, self.instance = text, True, _Instance()
		self.skinAttributes = [("position", "0,0")]

	def setText(self, text):
		self.text = text

	def show(self):
		self.visible = True

	def hide(self):
		self.visible = False


class _List(_Widget):
	def __init__(self, rows):
		_Widget.__init__(self)
		self.rows, self.index, self.onSelectionChanged = rows, 0, []

	def setList(self, rows):
		self.rows = rows

	def moveToIndex(self, index):
		self.index = index
		for changed in self.onSelectionChanged:
			changed()

	def getSelectedIndex(self):
		return self.index

	def up(self):
		self.moveToIndex(max(0, self.index - 1))

	def down(self):
		self.moveToIndex(min(len(self.rows) - 1, self.index + 1))


class _Loader(object):
	"""Loads nothing, notes what is wanted."""

	def __init__(self, screen, onPicture):
		self.wanted, self.closed = [], False

	def add(self, place, data, kind, width, height):
		self.wanted.append((place, data["ratingKey"], kind))

	def clear(self):
		self.wanted = []

	def close(self):
		self.closed = True


class _Session(object):
	def __init__(self):
		self.opened, self.nav = [], self

	def open(self, screen, *args, **kwargs):
		self.opened.append((None, screen, args, kwargs))

	def openWithCallback(self, callback, screen, *args, **kwargs):
		self.opened.append((callback, screen, args, kwargs))

	def stopService(self):
		pass


class _Actions(object):
	def __init__(self, contexts, actions, prio=0):
		self.actions = actions


class _HelpableActions(_Actions):
	def __init__(self, parent, contexts, actions, prio=0):
		_Actions.__init__(self, contexts, {name: action for name, (action, text) in actions.items()}, prio)


def real(screen):
	"""The screen with its own __init__, and with widgets that need no enigma2."""
	class Real(screen):
		renderer = ()

		def __setitem__(self, name, widget):
			self.__dict__.setdefault("widgets", {})[name] = widget

		def __getitem__(self, name):
			return self.widgets[name]

		def __contains__(self, name):
			return name in self.__dict__.get("widgets", {})

		def close(self, *answer):
			self.answer = answer

		def press(self, *keys):
			for key in keys:
				(self["letterActions"] if key.isdigit() else self["actions"]).actions[key]()

	return Real


class _Case(unittest.TestCase):

	def setUp(self):
		self.server = plexmock.MockPMS().start()
		self.addCleanup(self.server.stop)
		self.plex = helpers.make_plex_instance(host=self.server.host, port=self.server.port)
		Singleton().getPlexInstance(self.plex)
		for name, stand_in in (("Label", _Widget), ("Pixmap", _Widget), ("StaticText", _Widget), ("MenuList", _List), ("ActionMap", _Actions), ("HelpableActionMap", _HelpableActions), ("PictureLoader", _Loader), ("ePoint", _Point), ("eSize", _Size), ("fireAndForget", lambda work: work())):
			patch = mock.patch.object(wall, name, stand_in)
			patch.start()
			self.addCleanup(patch.stop)

		for name, stand_in in (("Label", _Widget), ("HelpableActionMap", _HelpableActions)):
			patch = mock.patch.object(screen_helper, name, stand_in)
			patch.start()
			self.addCleanup(patch.stop)

		# without the reactor the answer is there at once
		patch = mock.patch.object(common, "reactor", None)
		patch.start()
		self.addCleanup(patch.stop)

		class Player(object):
			pass

		player = type(wall)("DreamPlex.DP_Player")
		player.DP_Player = self.player = Player
		patch = mock.patch.dict("sys.modules", {"DreamPlex.DP_Player": player})
		patch.start()
		self.addCleanup(patch.stop)

	def load(self, path):
		return self.plex.getMixedContentFromSection("http://%s%s" % (self.server.address, path))

	def open(self, screen, *args):
		opened = real(screen)(_Session(), *args)
		for start in opened.onLayoutFinish:
			start()
		return opened


class TestTheWall(_Case):

	def wall(self, *titles):
		self.server.add_xml("/library/sections/1/all", container(*titles))
		return self.open(wall.DPS_PosterWall, "movies", lambda: self.load("/library/sections/1/all"))

	def many(self, count):
		return self.wall(*[video(str(index), "%s%02d" % ("ABC"[index % 3], index)) for index in range(count)])

	def test_every_way_stays_in_the_list(self):
		screen = self.many(40)
		for keys, index in ((("left",), 39), (("right",), 0), (("up",), 0), (("down",), 9), (("pageDown",), 27), (("pageDown",), 39), (("down",), 39), (("pageUp",), 21), (("up", "up", "up"), 3), (("right", "down"), 13)):
			screen.press(*keys)
			self.assertEqual((keys, screen.index), (keys, index))
			self.assertEqual(screen["position"].text, "%d/40" % (index + 1))
			self.assertEqual(screen.page, index // 18)

	def test_only_the_pictures_of_the_page_are_asked_for(self):
		screen = self.many(20)
		self.assertEqual(len(screen.pictures.wanted), 18)
		screen.press("pageDown")
		self.assertEqual([x[1] for x in screen.pictures.wanted], ["18", "19"])
		self.assertEqual([screen["name%d" % x].visible for x in (0, 1, 2, 17)], [True, True, False, False])

	def test_the_letters(self):
		screen = self.wall(*[video(str(index), title) for index, title in enumerate(("Alien", "Aliens", "Brazil", "Casablanca", "Dune", "Gravity"))])
		for key, title in (("2", "Aliens"), ("2", "Brazil"), ("2", "Casablanca"), ("4", "Gravity"), ("9", "Gravity"), ("3", "Dune"), ("0", "Dune"), ("2", "Alien")):
			screen.press(key)
			self.assertEqual((key, screen["title"].text), (key, title))
		self.assertEqual((screen["number_key_popup"].text, screen["number_key_popup"].visible), ("A", True))
		screen.timeout()
		self.assertFalse(screen["number_key_popup"].visible)

	def test_the_channel_keys_change_the_level(self):
		screen = self.many(3)
		seen = []
		for key in ("levelNext", "levelNext", "levelNext", "levelPrevious"):
			screen.press(key)
			seen.append((screen.currentFunctionLevel, screen["key_red"].text))
		self.assertEqual(seen, [("2", "Other view"), ("3", "Server Settings"), ("1", "playmode 'single'"), ("3", "Server Settings")])

	def test_the_keys_that_do_something(self):
		self.assertEqual(set(self.wall().getFooterKeys()), {"digits", "channel", "scroll", "exit"})
		self.assertLess({"ok", "play", "info", "menu"}, set(self.many(1).getFooterKeys()))

	def test_a_library_with_nothing_in_it_and_every_key(self):
		screen = self.wall()
		screen.press("up", "down", "left", "right", "pageUp", "pageDown", "ok", "green", "yellow", "blue", "levelNext", "green", "yellow", "blue", "levelNext", "yellow", "blue", "4", "2", "blue", "info", "play")
		self.assertTrue(screen["status"].visible)
		self.assertFalse(screen["frame"].visible)
		screen.press("cancel")
		self.assertEqual(screen.answer, (None,))

	def test_a_server_that_fails_says_why(self):
		self.server.add_error("/library/sections/1/all", 401)
		screen = self.open(wall.DPS_PosterWall, "movies", lambda: self.load("/library/sections/1/all"))
		self.assertIn("401", screen["status"].text)

	def test_play_goes_on_where_it_was_left(self):
		screen = self.wall(video("1", "New"), video("2", "Begun", more='viewOffset="60000"'))
		for keys, resume in ((("play",), False), (("right", "play"), True), (("green", "play"), False)):
			screen.press(*keys)
			callback, player, args, kwargs = screen.session.opened[-1]
			self.assertIs(player, self.player)
			self.assertEqual((len(args[0]), kwargs["forceResume"]), (1, resume))

	def test_after_the_player_the_mark_is_the_one_of_the_server(self):
		screen = self.wall(video("1", "New"), video("2", "Other"))
		screen.press("play")
		self.server.add_xml("/library/metadata/1", container(video("1", "New", more='viewCount="1"')))
		screen.session.opened[-1][0]((False,))
		self.assertEqual((screen["state0"].text, screen["state0"].visible, screen["state1"].visible), (u"\u2713", True, False))

	def test_yellow_changes_the_mark_and_tells_the_server(self):
		screen = self.wall(video("1", "New"))
		for path, state in (("/:/scrobble", "seen"), ("/:/unscrobble", "unseen")):
			screen.press("yellow")
			self.assertEqual(self.server.requests[-1]["path"], path)
			self.assertEqual(screen.entries[0][3], state)

	def test_red_is_the_next_view_as_in_the_lists(self):
		screen = self.many(3)
		screen.press("levelNext")
		self.assertEqual(screen["key_red"].text, "Other view")
		screen.press("red")
		self.assertEqual(screen.answer, ((1,),))
		with mock.patch.object(wall.DPS_PosterWall, "firstFunctionLevel", "2"):
			screen = self.many(3)
		screen.press("red")
		self.assertEqual(screen.answer, ((1,),), "again and again")

	def test_the_modes_of_the_lists(self):
		screen = self.wall(video("1", "A", more='viewCount="1"'), video("2", "B", more='viewOffset="60000"'), video("3", "C"))
		def names():
			return [screen[f"key_{x}"].text for x in ("red", "green", "yellow", "blue")]
		self.assertEqual(names(), ["playmode 'single'", "resume 'On'", "set 'Unseen'", "playback mode 'Streamed'"])
		screen.press("right", "red", "green", "blue")
		self.assertEqual(names(), ["playmode 'multi'", "resume 'Off'", "set 'Seen'", "playback mode 'Transcoded'"])
		screen.press("ok")
		entry, library, source = screen.session.opened[-1][2]
		page = self.open(wall.DPS_TitleDetails, entry, library, source)
		page.press("green")
		args, kwargs = page.session.opened[-1][2:]
		self.assertEqual(([x[0] for x in args[0]], args[1], args[3], args[5], kwargs["forceResume"]), (["B", "C"], 0, True, "1", False))

	def test_a_collection_has_no_other_views(self):
		self.server.add_xml("/library/sections/1/all", container(video("1", "Alien"), video("2", "Brazil")))
		with mock.patch.object(wall.DPS_PosterWall, "firstFunctionLevel", "2"):
			screen = self.open(wall.DPS_PosterWall, "movies", lambda: self.load("/library/sections/1/all"), "Bond", False)
		self.assertEqual(screen.currentFunctionLevel, "1")
		screen.press("levelNext")
		self.assertEqual([screen[f"key_{x}"].text for x in ("red", "yellow", "blue")], ["", "", "show 'Details'"])
		screen.press("red", "2", "2")
		self.assertEqual(screen["title"].text, "Brazil")

	def test_new_pictures(self):
		self.server.add_xml("/library/sections/1/all", container(video("1", "Alien"), video("2", "Brazil")))
		asked = []
		screen = self.open(wall.DPS_PosterWall, "movies", lambda **more: asked.append(more) or self.load("/library/sections/1/all"))
		with mock.patch.object(wall, "StoredFiles") as files, mock.patch.object(wall, "runInThread", lambda work, onDone, screen: onDone(work(), None)):
			screen.press("levelNext", "yellow")
			self.assertEqual(files().forgetTitles.call_args[0][1], ["1", "2"])
			self.assertEqual((asked, len(screen.entries)), ([{}, {"forceUpdate": True}], 2))
			screen.press("right", "levelNext", "yellow")
			self.assertEqual(files().forgetTitles.call_args[0][1], ["2"])

	def test_a_collection_opens_another_wall(self):
		self.server.add_xml("/library/sections/1/all", container('<Directory ratingKey="9" key="/library/collections/9/children" type="collection" title="Bond"/>'))
		self.server.add_xml("/library/collections/9/children", container(video("1", "Dr. No")))
		screen = self.open(wall.DPS_PosterWall, "movies", lambda: self.load("/library/sections/1/all"))
		screen.press("ok")
		opened = screen.session.opened[-1]
		self.assertIs(opened[1], wall.DPS_PosterWall)
		self.assertEqual([x[0] for x in opened[2][1]()[0]], ["Dr. No"])


class TestTheSizes(_Case):

	def choose(self, size):
		setting = wall.config.plugins.dreamplex.coverSize
		self.addCleanup(setattr, setting, "value", setting.value)
		setting.value = size

	def check(self, screen, count):
		self.assertEqual(screen.places, count)
		skin = fromstring(screen.skin)
		boxes = {}
		for widget in skin.iter("widget"):
			x, y = [int(v) for v in widget.get("position").split(",")]
			width, height = [int(v) for v in widget.get("size").split(",")]
			boxes[widget.get("name") or widget.get("source")] = (x, y, x + width, y + height)
			self.assertTrue(x >= 0 and y >= 0 and x + width <= 1280 and y + height <= 720 and width > 0 and height > 0, widget.attrib)
		places = [boxes["poster%d" % x] for x in range(count)]
		for index, one in enumerate(places):
			self.assertLessEqual(one[3], boxes["title"][1], "a picture behind the text")
			for other in places[index + 1:]:
				self.assertTrue(one[2] <= other[0] or other[2] <= one[0] or one[3] <= other[1] or other[3] <= one[1])
		below = [boxes[x] for x in ("title", "info", "summary", "key_red") if x in boxes]
		for upper, lower in zip(below, below[1:]):
			self.assertLessEqual(upper[3], lower[1])

	def test_each_fits(self):
		for size, count in (("Small", 39), ("Normal", 18), ("Large", 12)):
			self.choose(size)
			self.check(self.open(wall.DPS_PosterWall, "movies", lambda: self.load("/library/sections/1/all")), count)

	def test_the_banners(self):
		self.server.add_xml("/library/sections/2/all", '<MediaContainer><Directory ratingKey="1" key="/library/metadata/1/children" type="show" title="A" banner="/b/1" thumb="/t/1"/></MediaContainer>')
		screen = self.open(wall.DPS_BannerWall, "shows", lambda: self.plex.getShowsFromSection("http://%s/library/sections/2/all" % self.server.address))
		self.check(screen, 15)
		self.assertEqual(screen.pictures.wanted, [(0, "1", "banner")])


class TestThePage(_Case):

	def show(self):
		self.server.add_xml("/library/sections/2/all", container('<Directory ratingKey="50" key="/library/metadata/50/children" type="show" title="Lost" leafCount="3" viewedLeafCount="1" childCount="2"/>'))
		self.server.add_xml("/library/metadata/50/children", container(
			'<Directory ratingKey="51" key="/library/metadata/51/children" type="season" index="1" title="Season 1" leafCount="1" viewedLeafCount="1"/>',
			'<Directory ratingKey="52" key="/library/metadata/52/children" type="season" index="2" title="Season 2" leafCount="2" viewedLeafCount="1"/>'))
		self.server.add_xml("/library/metadata/51/children", container(video("61", "Pilot", "episode", 'index="1" viewCount="1"')))
		self.server.add_xml("/library/metadata/52/children", container(video("62", "Man", "episode", 'index="1" viewCount="1"'), video("63", "Adrift", "episode", 'index="2" viewOffset="5000"')))
		entry = self.plex.getShowsFromSection("http://%s/library/sections/2/all" % self.server.address)[0][0]
		return self.open(wall.DPS_TitleDetails, entry, "shows")

	def test_a_show_opens_where_one_would_go_on(self):
		screen = self.show()
		self.assertEqual((screen["tab0"].text, screen["tab1"].text, screen["tab2"].text, screen["tab3"].visible), ("Season 1", "Season 2", "Cast", False))
		self.assertEqual((screen["tabSelected"].text, screen["list"].index, screen["tagline"].text), ("Season 2", 1, "2. Adrift"))

	def test_an_episode_that_was_begun_asks(self):
		screen = self.show()
		screen.press("ok")
		callback, asked, args, kwargs = screen.session.opened[-1]
		self.assertIs(asked, wall.ChoiceBox)
		callback(None)
		self.assertEqual(len(screen.session.opened), 1)
		callback(kwargs["list"][0])
		player, args, kwargs = screen.session.opened[-1][1:]
		self.assertIs(player, self.player)
		self.assertEqual((args[1], args[3], kwargs["forceResume"]), (1, True, True))  # the second of the season, and on with the next

	def test_the_other_season(self):
		screen = self.show()
		screen.press("left")
		self.assertEqual((screen["tabSelected"].text, len(screen.rows)), ("Season 1", 1))
		screen.press("left", "left")
		self.assertEqual(screen["tabSelected"].text, "Season 2")

	def test_yellow_is_for_the_episode(self):
		screen = self.show()
		screen.press("yellow")
		self.assertEqual((self.server.requests[-1]["path"], self.server.requests[-1]["query"]["key"]), ("/:/scrobble", ["63"]))
		self.assertTrue(screen["list"].rows[1].startswith(u"\u2713"))
		self.assertEqual(screen["key_yellow"].text, "set 'Unseen'")

	def film(self, more=""):
		self.server.add_xml("/library/sections/1/all", container(video("1", "Alien", more=more)))
		self.server.add_xml("/library/metadata/1", container(video("1", "Alien", more=more)))
		self.server.add_xml("/library/metadata/1/similar", container(video("2", "Aliens", more='year="1986"')))
		return self.open(wall.DPS_TitleDetails, self.load("/library/sections/1/all")[0][0], "movies")

	def test_the_ways_to_play_a_film(self):
		self.assertEqual(self.film()["list"].rows, ["Play from the beginning", "Rating, subtitles, watchlist"])
		screen = self.film('viewOffset="3725000"')
		self.assertEqual(screen["list"].rows, ["Resume at 1:02:05", "Play from the beginning", "Rating, subtitles, watchlist"])
		for keys, resume in ((("ok",), True), (("down", "ok"), False), (("green",), True)):
			screen.press(*keys)
			self.assertEqual(screen.session.opened[-1][3]["forceResume"], resume)

	def test_similar_titles_open_their_own_page(self):
		screen = self.film()
		screen.press("left", "left")
		self.assertEqual(screen["list"].rows, ["Aliens (1986)"])
		screen.press("ok")
		self.assertEqual((screen.session.opened[-1][1], screen.session.opened[-1][2][0][0]), (wall.DPS_TitleDetails, "Aliens"))

	def test_no_extras(self):
		screen = self.film()
		self.server.reset_requests()
		screen.press("right")
		self.assertIn("includeExtras", self.server.requests[0]["raw"])

	def test_the_wall_gets_the_entry_back(self):
		screen = self.film()
		self.assertEqual(screen["key_yellow"].text, "set 'Seen'")
		screen.press("yellow", "cancel")
		self.assertEqual((screen.answer[0][3], screen["key_yellow"].text), ("seen", "set 'Unseen'"))
		opened = self.open(wall.DPS_PosterWall, "movies", lambda: self.load("/library/sections/1/all"))
		opened.onDetailsClosed(screen.answer[0])
		self.assertEqual(opened["key_yellow"].text, "set 'Unseen'")


class TestTheTexts(unittest.TestCase):

	def test_incomplete_answers(self):
		for data in ({}, {"type": "show"}, {"type": "show", "childCount": "x"}, {"type": "movie", "duration": "0", "mediaDataArr": []}):
			self.assertIsInstance(wall.titleTexts.getInfo(data), str)
			self.assertEqual(wall.titleTexts.getPeople(data), "")
		self.assertEqual(wall.titleTexts.getInfo({"year": "1979", "contentRating": "de/16", "duration": "7020000", "mediaDataArr": [{"videoResolution": "4k", "audioCodec": "dca"}]}), "1979   1:57:00   16   4K   DTS")


class TestTheSkins(unittest.TestCase):

	def getSkin(self, screen):
		made = screen.__new__(screen)
		if screen is not wall.DPS_TitleDetails:
			made.columns, made.rows, made.width, made.height, made.areaHeight = screen.getLayout()[1]
		return made.buildSkin()

	def test_every_place_is_on_the_screen_and_none_on_another(self):
		for screen in (wall.DPS_PosterWall, wall.DPS_CoverWall, wall.DPS_StageWall, wall.DPS_TitleDetails):
			root = ElementTree.fromstring(self.getSkin(screen))
			boxes = []
			for widget in root:
				x, y = [int(value) for value in widget.get("position").split(",")]
				width, height = [int(value) for value in widget.get("size").split(",")]
				self.assertTrue(x >= 0 and y >= 0 and x + width <= 1280 and y + height <= 720, widget.attrib)
				if re.match("(poster|tab)[0-9]", widget.get("name") or ""):
					boxes.append((x, y, x + width, y + height))
			for a in boxes:
				for b in boxes:
					self.assertTrue(a is b or a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1], (a, b))


class TestNothingIsLeftForTheGarbageCollector(unittest.TestCase):
	"""It runs in any thread, and enigma2 can crash when a decoder goes in another one than that of the GUI."""

	def test_the_loader_of_pictures(self):
		class Decoder:
			def __init__(self):
				self.calls = []
				self.PictureData = mock.Mock(get=lambda: self.calls)

		class Owner:
			def __init__(self):
				self.pictures = wall.PictureLoader(mock.Mock(), self.show)

			def show(self, place, picture):
				pass

		with mock.patch.object(wall, "ePicLoad", Decoder):
			owner = Owner()
		loader, last = owner.pictures, ref(owner)
		loader.close()
		loader.close()
		loader.add("poster", {"thumb": "/1", "server": "10.0.0.2:32400"}, "poster", 100, 150)  # too late
		self.assertIsNone(loader.picload)
		gc.disable()
		self.addCleanup(gc.enable)
		del owner
		self.assertIsNone(last())


if __name__ == "__main__":
	unittest.main()
