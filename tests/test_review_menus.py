# -*- coding: utf-8 -*-
"""The menus, the settings and the sync: what went wrong for the user and was
found by reading the code on 2026-12-26. Nothing here was seen on a receiver."""
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

try:
	from tests import helpers, test_main_menu_autostart as main_menu
except ImportError:  # direct invocation from the tests directory
	import helpers
	import test_main_menu_autostart as main_menu

helpers.setup_environment()

import DreamPlex.DPH_Common as common  # noqa: E402
import DreamPlex.DP_Config as plugin_config  # noqa: E402
import DreamPlex.DP_Mappings as mappings  # noqa: E402
import DreamPlex.DP_PathSelector as selector  # noqa: E402
import DreamPlex.DP_Server as server  # noqa: E402
import DreamPlex.DP_ServerMenu as server_menu  # noqa: E402
import DreamPlex.DP_Settings as settings  # noqa: E402
import DreamPlex.DP_Syncer as syncer  # noqa: E402
from DreamPlex import _  # noqa: E402
from DreamPlex.DPH_MovingLabel import DPH_HorizontalMenu  # noqa: E402
from DreamPlex.DPH_ScreenHelper import DPH_LetterJump  # noqa: E402

PLEX = helpers.get_config().plugins.dreamplex


class _Widget(object):

	def __init__(self, current=None):
		self.current, self.text, self.visible, self.list, self.index = current, "", True, [], 0

	def getCurrent(self):
		return self.current

	def setText(self, text):
		self.text = text

	appendText = setText

	def lastPage(self):
		pass

	def show(self):
		self.visible = True

	def hide(self):
		self.visible = False

	def setList(self, rows):
		self.list = rows

	def setIndex(self, index):
		self.index = index

	def getIndex(self):
		return self.index

	def count(self):
		return len(self.list)

	def setForegroundColorNum(self, number):
		pass


class _Session(object):

	def __init__(self):
		self.opened = []

	def open(self, screen, *args, **kwargs):
		self.opened.append((screen, args, kwargs, None))

	def openWithCallback(self, callback, screen, *args, **kwargs):
		self.opened.append((screen, args, kwargs, callback))


def _bare(cls, **values):
	"""The real screen without the __init__ of the image's one."""
	class Bare(cls):
		def __init__(self):
			self.widgets = {}
			self.session, self.closed = _Session(), []
			self.__dict__.update(values)

		def __getitem__(self, name):
			return self.widgets.setdefault(name, _Widget())

		def close(self, *args):
			self.closed.append(args)

		def setTitle(self, title):
			self.title = title

	return Bare()


class _Case(unittest.TestCase):

	def keep(self, *names):
		for name in names:
			item = getattr(PLEX, name)
			self.addCleanup(setattr, item, "value", item.value)

	def noServers(self):
		before = list(PLEX.Entries)
		self.addCleanup(PLEX.Entries.__setitem__, slice(None), before)
		self.keep("entriescount")
		del PLEX.Entries[:]


class TestTheServers(_Case):

	def test_each_has_its_own_id(self):
		"""The second of two was left alone on place 0 and kept its id 1, and the next one got 1 too."""
		self.noServers()
		first, second = plugin_config.initServerEntryConfig(), plugin_config.initServerEntryConfig()
		self.assertEqual((first.id.value, second.id.value), (0, 1))
		self.assertTrue(second.id.save_forced, "on place 0 it is 0 after a restart")
		PLEX.Entries.remove(first)
		self.assertEqual(plugin_config.initServerEntryConfig().id.value, 2)

	def test_a_new_one_gets_nothing_of_a_deleted_one(self):
		"""The image gives a new entry what was stored for its place."""
		self.noServers()
		PLEX.Entries.stored_values = {"0": {"name": "Home"}, "1": {"name": "Cabin"}}
		PLEX.entriescount.value = 2
		plugin_config.initPlexServerConfig()
		self.assertEqual(PLEX.Entries.stored_values, {})

	def test_the_drives_and_users_of_a_deleted_one_go_with_it(self):
		self.noServers()
		self.keep("configfolderpath")
		folder = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, folder)
		PLEX.configfolderpath.value = folder + "/"
		for name in ("mountMappings", "homeUsers"):
			with open(os.path.join(folder, name), "w") as handle:
				handle.write('<xml><server id="0"><a/></server><server id="1"><b/></server></xml>')
		first, second = plugin_config.initServerEntryConfig(), plugin_config.initServerEntryConfig()
		PLEX.entriescount.value = 2
		screen = _bare(server.DPS_Server)
		screen.widgets["entryList"] = _Widget(("name", "", "", "", second))
		screen.deleteConfirm(True)
		self.assertEqual((list(PLEX.Entries), PLEX.entriescount.value), ([first], 1))
		for name in ("mountMappings", "homeUsers"):
			tree = common.getXmlContent(os.path.join(folder, name))
			self.assertEqual([x.get("id") for x in tree.findall("server")], ["0"])

	def test_the_list_shows_the_name_of_one_set_up_by_name(self):
		self.noServers()
		helpers.make_server_config(name="Home", host="192.0.2.7", port=32400)
		entry = helpers.make_server_config(name="Cabin", port=32400)
		entry.connectionType.value, entry.dns.value, entry.state.value = "1", "plex.example", False
		rows = _bare(server.DPS_Server).buildEntryList()
		self.assertRegex(rows[0][0], r"\\c[0-9a-f]{8}\u25cf\\C Home$")
		self.assertEqual([(x[0].rpartition(" ")[2], *x[1:4]) for x in rows], [("Home", "192.0.2.7", "32400", _("yes")), ("Cabin", "plex.example", "32400", _("no"))])

	def test_the_keys_on_an_empty_list(self):
		screen = _bare(server.DPS_Server)
		for key in (screen.keyRed, screen.keyOk, screen.keyYellow):
			key()
		self.assertEqual(screen.session.opened, [])

	def test_an_edit_that_is_left_takes_back_the_hidden_rows_too(self):
		entry = helpers.make_server_config()
		taken = []
		entry.dict = lambda: {"dns": types.SimpleNamespace(cancel=lambda: taken.append("dns"))}
		with mock.patch.object(server.ConfigListScreen, "cancelConfirm", lambda *args: None, create=True):
			_bare(server.DPS_ServerConfig, current=entry, newmode=0).keyCancel()
		self.assertEqual(taken, ["dns"])

	def test_blue_signs_in_at_a_new_server_at_home(self):
		"""The key had its name there and did nothing."""
		entry = helpers.make_server_config(name="Home", host="192.0.2.7", port=32400, localAuth=False)
		screen = _bare(server.DPS_ServerConfig, current=entry, newmode=1)
		with mock.patch.object(server.DPS_ServerConfig, "askForWay") as ask:
			screen.keyBlue()
		self.assertTrue(ask.called)
		screen.storeAccount({"token": "made up", "username": "Ann", "id": "7"})
		self.assertTrue(entry.localAuth.value)

	def test_the_hidden_keys_of_a_new_one(self):
		"""It has no id yet: the folders and the users ended in an AttributeError."""
		entry = helpers.make_server_config(playbackType="2", localAuth=False)
		screen = _bare(server.DPS_ServerConfig, current=entry, newmode=1, useMappings=True, useHomeUsers=True)
		screen.keyYellow()
		screen.keyRed()
		entry.localAuth.value = True
		screen.keyRed()
		self.assertEqual((screen.session.opened, screen.request), ([], None))


class TestTheSearch(_Case):

	def search(self, answers, complete=True, others=()):
		client = mock.Mock(discovery_complete=complete)
		client.getServerList.return_value = answers
		screen = _bare(server.DPS_Server, gdmTimer=mock.Mock())
		atOnce = lambda work, onDone, screen=None: onDone(work(), None)  # noqa: E731
		with mock.patch.object(server, "PlexGdm", lambda: client), mock.patch.object(server.mediaBrowserFinder, "search", lambda: list(others)), mock.patch.object(server, "runInThread", atOnce):
			screen.keyBlue()
			screen.keyBlue()  # the second one does not start another
		self.assertEqual(client.start_discovery.call_count, 1)
		return screen, client

	def test_nobody_there_is_said(self):
		"""An empty menu came up, as the search does end by itself."""
		screen, client = self.search([])
		screen.checkDiscovery()
		self.assertIs(screen.session.opened[0][0], server.MessageBox)
		client.stop_discovery.assert_called_once_with()

	def test_the_servers_are_shown(self):
		screen, client = self.search([{"serverName": "Home", "server": "192.0.2.7", "port": "32400"}], others=[{"kind": "emby", "serverName": "Den", "server": "192.0.2.8", "port": 8096}])
		screen.checkDiscovery()
		self.assertIs(screen.session.opened[0][0], server.ChoiceBox)
		self.assertEqual([x[0] for x in screen.session.opened[0][2]["list"]], ["Plex: Home (192.0.2.7:32400)", "Emby: Den (192.0.2.8:8096)"])

	def test_it_ends_with_the_screen(self):
		screen, client = self.search([], complete=False)
		screen.stopDiscovery()
		screen.stopDiscovery()
		client.stop_discovery.assert_called_once_with()
		self.assertTrue(screen.gdmTimer.stop.called)


class TestTheMainMenu(_Case):

	def test_a_new_server_is_there_after_the_system_menu(self):
		screen = main_menu._make_menu([main_menu._ServerConfig("Home", False)])
		screen["menu"].moveTo("System")
		screen.okbuttonClick()
		main_menu._Config.plugins.dreamplex.Entries.append(main_menu._ServerConfig("Cabin", False))
		screen.cancel()
		self.assertEqual([x[0] for x in screen["menu"].list], ["Home", "Cabin", "Live TV", "System"])
		self.assertEqual(screen["menu"].getCurrent()[0], "System")

	def test_back_from_the_system_menu_its_line_is_selected(self):
		screen = main_menu._make_menu([main_menu._ServerConfig("Home", False)])
		screen["menu"].moveTo("System")
		screen.okbuttonClick()
		screen["menu"].setIndex(2)
		screen.cancel()
		self.assertEqual(screen["menu"].getCurrent()[0], "System")

	def test_what_is_chosen_next_ends_the_wait_for_a_server(self):
		screen = main_menu._make_menu([main_menu._ServerConfig("Home", False)])
		screen.wolTimer, screen.serverCheck = mock.Mock(), object()
		screen["menu"].moveTo("System")
		screen.okbuttonClick()
		self.assertTrue(screen.wolTimer.stop.called)
		self.assertIsNone(screen.serverCheck)


class TestTheHorizontalMenu(unittest.TestCase):

	def test_a_short_menu_stands_there_once(self):
		class Menu(dict, DPH_HorizontalMenu):
			depth = 2

		menu = Menu({x: _Widget() for x in ("0", "-1", "-2", "+1", "+2", "menu")})
		for count, shown in ((0, ""), (1, ""), (2, "+1"), (3, "-1 +1"), (4, "-1 +1 +2"), (5, "-2 -1 +1 +2"), (9, "-2 -1 +1 +2")):
			menu["menu"].list = [(str(x),) for x in range(count)]
			menu.refreshOrientationHorMenu(0)
			self.assertEqual(" ".join(x for x in ("-2", "-1", "+1", "+2") if menu[x].visible), shown, count)
			self.assertEqual(menu["0"].text, "0" if count else "no Data")
			if count:
				self.assertEqual(menu["-1"].text, str(count - 1))


class TestTheServerMenu(_Case):

	def menu(self, homeUsers=True):
		entry = helpers.make_server_config(myplexHomeUsers=homeUsers)
		return _bare(server_menu.DPS_ServerMenu, g_serverConfig=entry, plexInstance=mock.Mock(), currentMenuDataDict={}, currentIndexDict={}, filterKeys={}, libraryRows={})

	def test_no_two_share_their_lists(self):
		for name in ("currentMenuDataDict", "currentIndexDict"):
			self.assertFalse(hasattr(server_menu.DPS_ServerMenu, name))

	def closing(self, closesPlugin, rows):
		menu, closed = self.menu(), []
		menu.close = lambda *answer: closed.append(answer)
		menu.refreshMenu = lambda: None
		menu.closesPlugin = closesPlugin
		widget = mock.Mock(setList=lambda rows: setattr(menu, "shown", rows), getCurrent=lambda: menu.shown[-1])
		patcher = mock.patch.object(type(menu), "__getitem__", lambda self, name: widget, create=True)
		patcher.start()
		self.addCleanup(patcher.stop)
		with mock.patch.object(server_menu.newTitles, "start"):
			if rows:
				menu.showLibraries(rows)
		return menu, closed

	def test_exit_closes_the_plugin_if_that_is_wanted(self):
		films = ("Films", 1, "movieEntry", {})
		for closesPlugin, rows, names, expected in ((False, [films], ["Films"], False), (True, [films], ["Films", "Main Menu"], True), (True, [], [], False)):
			menu, closed = self.closing(closesPlugin, rows)
			self.assertEqual([x[0] for x in menu.g_serverDataMenu], names)
			menu.cancel()
			self.assertEqual(closed, [(expected, )])

	def test_the_main_menu_is_an_entry_then(self):
		menu, closed = self.closing(True, [("Films", 1, "movieEntry", {})])
		menu.okbuttonClick()
		self.assertEqual((closed, menu.menuStep), ([(False, )], 0))

	def test_but_only_in_the_first_list(self):
		menu, closed = self.closing(True, [])
		menu.menuStep = 1
		with mock.patch.object(server_menu.newTitles, "start"):
			menu.showLibraries([("Films", 1, "movieEntry", {})])
		self.assertEqual([x[0] for x in menu.shown], ["Films"])

	def test_the_green_key_without_home_users(self):
		menu = self.menu(homeUsers=False)
		menu.onKeyGreen()
		self.assertEqual(menu.session.opened, [])

	def test_another_user_begins_at_the_first_list(self):
		menu = self.menu()
		menu.menuStep, loads = 2, []
		menu.stopBusy = lambda: None
		menu.getServerData = lambda **kwargs: loads.append(kwargs)
		menu.userSwitch = request = object()
		with mock.patch.object(server_menu, "revokeCacheFiles"):
			menu.onUserSwitched(request, (("7", "kid", "token", "local"), None), None)
		self.assertEqual((menu.menuStep, loads), (0, [{"initialLoad": True}]))

	def test_neither_pin_nor_token_in_the_log(self):
		menu, lines = self.menu(), []
		with mock.patch.object(server_menu, "printl", lambda text, *args: lines.append(str(text))):
			menu.displayOptionsMenuCallback(("kid", "4321", "very-secret", True, "7"))
		self.assertEqual([x for x in lines if "4321" in x or "very-secret" in x], [])

	def test_the_steps_of_the_list(self):
		class Rows(server_menu.DPS_List):
			def __init__(self, rows):
				self.rows, self.position = rows, 0

			def count(self):
				return self.rows

			def getIndex(self):
				return self.position

			def setIndex(self, index):
				self.position = index

		rows = Rows(3)
		seen = []
		for step in (rows.selectPrevious, rows.selectNext, rows.selectNext):
			step()
			seen.append(rows.position)
		self.assertEqual(seen, [2, 0, 1])
		rows = Rows(0)
		rows.selectNext()
		rows.selectPrevious()
		self.assertEqual(rows.position, 0)

	def test_a_letter_finds_small_ones_too(self):
		screen = mock.MagicMock()
		menu = mock.Mock(list=[("iPhone films",), ("Movies",), ("",), ("Internet",)])
		menu.getIndex.return_value = 0
		screen.__getitem__.side_effect = {"menu": menu, "number_key_popup": mock.Mock()}.__getitem__
		screen.findLetter = lambda *args: DPH_LetterJump.findLetter(screen, *args)
		screen.getKey.return_value = "i"
		DPH_LetterJump.jumpToLetter(screen, 4)
		menu.setIndex.assert_called_once_with(3)
		menu.getIndex.return_value = 3
		DPH_LetterJump.jumpToLetter(screen, 4)
		menu.setIndex.assert_called_with(0)
		screen.getKey.return_value = "x"
		DPH_LetterJump.jumpToLetter(screen, 9)
		menu.list = []
		DPH_LetterJump.jumpToLetter(screen, 9)
		self.assertEqual(menu.setIndex.call_count, 2, "a letter no entry begins with")


class TestTheSettings(_Case):

	def screen(self, row):
		self.keep("mediafolderpath", "playTheme")
		screen = _bare(settings.DPS_Settings, valuesBefore=[(PLEX.mediafolderpath, PLEX.mediafolderpath.value), (PLEX.playTheme, PLEX.playTheme.value)])
		screen.widgets["config"] = _Widget(("name", row, "help"))
		screen.built = []
		screen.createSetup = lambda: screen.built.append(1)
		screen.keyOK = lambda: screen.built.append("image")
		return screen

	def test_a_folder_is_not_saved_before_the_green_key(self):
		"""Everything was saved on the way back, also after EXIT in there."""
		screen = self.screen(PLEX.mediafolderpath)
		with mock.patch.object(type(PLEX), "save", mock.Mock()) as save:
			screen.ok()
			callback = screen.session.opened[0][3]
			callback(None, "media")
			self.assertEqual(screen.built, [])
			callback("/media/usb/", "media")
			save.assert_not_called()
		self.assertEqual((PLEX.mediafolderpath.value, screen["btn_greenText"].text), ("/media/usb/", _("Save")))

	def test_exit_takes_everything_back(self):
		screen = self.screen(PLEX.mediafolderpath)
		before = PLEX.mediafolderpath.value, PLEX.playTheme.value
		PLEX.mediafolderpath.value, PLEX.playTheme.value = "/elsewhere/", not before[1]
		with mock.patch.object(settings.ConfigListScreen, "cancelConfirm", lambda *args: None, create=True):
			screen.cancelConfirm(False)
			self.assertEqual(PLEX.mediafolderpath.value, "/elsewhere/")
			screen.cancelConfirm(True)
		self.assertEqual((PLEX.mediafolderpath.value, PLEX.playTheme.value), before)

	def test_ok_on_the_other_rows(self):
		self.setSkin()
		for row, expected in ((PLEX.boxName, ["image"]), (PLEX.about, [])):
			screen = self.screen(row)
			screen.showGroup = lambda group: None
			screen.ok()
			self.assertEqual((screen.built, screen.session.opened), (expected, []))

	def setSkin(self):
		"""Made when the plugin is opened, see DP_Environment.py."""
		skin = types.SimpleNamespace(value="default", choices=["default", "Glass"], description={"default": "Default", "Glass": "Glass"})
		mock.patch.object(PLEX, "skin", skin, create=True).start()
		self.addCleanup(mock.patch.stopall)
		return skin

	def test_the_skin_is_chosen_with_a_preview(self):
		skin = self.setSkin()
		screen = self.screen(skin)
		screen.ok()
		opened = screen.session.opened[0]
		self.assertIn([("default", "Default"), ("Glass", "Glass")], opened[1])
		for answer, built in ((None, []), ("default", []), ("Glass", [1])):
			screen.saveSkin(answer)
			self.assertEqual(screen.built, built)
		self.assertEqual((skin.value, screen["btn_greenText"].text), ("Glass", _("Save")))

	def test_the_rows_follow_a_change(self):
		for row, expected in ((PLEX.debugMode, [1]), (PLEX.boxName, [])):
			screen = self.screen(row)
			screen._changed()
			self.assertEqual(screen.built, expected)


class TestTheGroups(unittest.TestCase):

	def screen(self):
		class Settings(settings.DPS_Settings):
			def createSetup(self):
				self.cfglist = [("First", PLEX.about, ""), ("> Name", PLEX.boxName, "help"), (">> Port", PLEX.remotePort, ""), ("Second", PLEX.about, ""), ("> Skin", PLEX.debugMode, "")]
				self.showSettings()

		screen = _bare(Settings, settingsTitle="All", titles=[], valuesBefore=[(PLEX.boxName, PLEX.boxName.value)])
		screen.setTitle = screen.titles.append
		widget = screen.widgets["config"] = _Widget()
		widget.l = types.SimpleNamespace(setList=lambda rows: None)
		widget.setCurrentIndex = lambda index: setattr(widget, "index", index)
		widget.getCurrent = lambda: widget.list[widget.index]
		screen.closed = []
		screen.close = lambda *args: screen.closed.append(args)
		screen.createSetup()
		return screen, widget

	def names(self, widget):
		return [x[0] for x in widget.list]

	def test_each_setting_is_in_the_group_it_belongs_to(self):
		names = [x for x in ("skin", "defaultMovieView", "defaultShowView", "defaultMusicView", "defaultMixedView") if x not in PLEX.dict()]
		for name in names:  # they exist only while the plugin is open
			setattr(PLEX, name, settings.ConfigSelection(choices=["x"]))
			self.addCleanup(delattr, PLEX, name)
		screen = _bare(settings.DPS_Settings)
		screen.showSettings = lambda: None
		screen.createSetup()
		groups, place = [], {}
		for row in screen.cfglist:
			if row[1] is PLEX.about:
				groups.append(row[0])
			else:
				self.assertNotIn(row[1], place, row[0])
				place[row[1]] = groups[-1]
		self.assertEqual(groups, [_(x) for x in ("General Settings", "User Interface Settings", "Servers and Libraries", "View Settings", "Player Settings", "Display Settings", "Path Settings", "Remote Settings", "Debug Settings")])
		self.assertEqual([place[x] for x in (PLEX.skin, PLEX.useRelay, PLEX.useBackdropVideos, PLEX.exitFunction)], [groups[x] for x in (1, 2, 3, 4)])

	def test_ok_opens_a_group_and_exit_goes_back(self):
		screen, widget = self.screen()
		self.assertEqual(self.names(widget), ["First", "Second"])
		screen.keyLeft()  # no value to change here
		screen.ok()
		self.assertEqual((self.names(widget), widget.list[0][2], screen.titles[-1]), (["Name", "    Port"], "help", "First   < 1/2 >"))
		screen.nextGroup()
		self.assertEqual(self.names(widget), ["Skin"])
		screen.nextGroup()
		self.assertEqual(self.names(widget), ["Name", "    Port"])
		screen.previousGroup()
		screen.keyCancel()
		self.assertEqual((self.names(widget), widget.index, screen.titles[-1], screen.closed), (["First", "Second"], 1, "All", []))
		screen.keyCancel()
		self.assertEqual((screen.closed, screen.session.opened), ([()], []))

	def test_a_change_in_a_group_is_asked_about_in_the_list(self):
		screen, widget = self.screen()
		self.addCleanup(setattr, PLEX.boxName, "value", PLEX.boxName.value)
		PLEX.boxName.value += "x"
		screen.keyCancel()
		self.assertEqual((screen.closed, len(screen.session.opened)), ([], 1))

	def test_a_restart_is_offered_when_a_setting_needs_one(self):
		"""Changed, what the message names, the answer, how it goes on."""
		for changes, named, answer, opened, closed in (
			({"boxName": "y"}, None, None, 0, [(None,)]),  # nobody looks for the receiver
			({"remoteAgent": True, "boxName": "x"}, ["Remote", "Name"], True, 2, []),
			({"remoteAgent": True}, ["Remote"], False, 1, [(None,)]),
			({"mainMenuStyle": "wide"}, ["List"], True, 1, [("restart",)]),
			({"mainMenuStyle": "wide"}, ["List"], False, 1, [(None,)]),
		):
			screen, widget = self.screen()
			before = {x: getattr(PLEX, x).value for x in ("boxName", "remoteAgent", "mainMenuStyle", "remotePort")}
			before.update(remoteAgent=False, mainMenuStyle="skin")
			for name, value in before.items():
				self.addCleanup(setattr, getattr(PLEX, name), "value", getattr(PLEX, name).value)
				getattr(PLEX, name).value = value
			screen.valuesBefore = [(getattr(PLEX, x), y) for x, y in before.items()]
			screen.cfglist = [("Group", PLEX.about, ""), ("> Name", PLEX.boxName, ""), ("> Remote", PLEX.remoteAgent, ""), (">> Port", PLEX.remotePort, ""), ("> List", PLEX.mainMenuStyle, "")]
			for name, value in changes.items():
				getattr(PLEX, name).value = value
			with mock.patch.object(PLEX, "skin", mock.Mock(), create=True):  # made when the plugin is opened
				screen.askForRestart()
			if named:
				question = str(screen.session.opened[0])
				self.assertEqual([x for x in ("Name", "Remote", "Port", "List") if x in question.split("settings:")[1]], sorted(named))
				screen.onRestartAnswer(answer, "remoteAgent" in changes)
			self.assertEqual((len(screen.session.opened), screen.closed), (opened, closed), changes)

	def test_one_place_to_open_the_plugin_stays(self):
		places = (PLEX.showInPlugins, PLEX.showInExtensions, PLEX.showInMainMenu)
		for place in places + (PLEX.mainMenuStyle,):
			self.addCleanup(setattr, place, "value", place.value)
		screen, widget = self.screen()
		for last in places:
			for place in places:
				place.value = False
			screen.keepOneEntry(PLEX.mainMenuStyle)  # has nothing to do with it
			self.assertFalse(last.value)
			screen.keepOneEntry(last)
			self.assertEqual([x.value for x in places], [x is last for x in places])
		self.assertEqual(len(screen.session.opened), 3)
		places[0].value = places[1].value = True
		places[1].value = False
		screen.keepOneEntry(places[1])
		self.assertEqual((places[1].value, len(screen.session.opened)), (False, 3))

	def test_a_group_that_is_gone(self):
		screen, widget = self.screen()
		screen.showGroup("Third")
		self.assertEqual((self.names(widget), screen.group), (["First", "Second"], None))


class TestTheFolders(unittest.TestCase):

	def test_the_green_key_takes_what_is_shown(self):
		screen = _bare(selector.DPS_PathSelector, target="/media/hdd/", myType="media")
		screen.green()
		for selection, shown in ((("/media/usb/", True), "/media/usb/"), ((None, True), _("Invalid Location")), (None, _("Invalid Location"))):
			screen.widgets["filelist"] = types.SimpleNamespace(getSelection=lambda selection=selection: selection)
			screen.updateTarget()
			self.assertEqual(screen["target"].text, shown)
			screen.green()
		self.assertEqual(screen.closed, [("/media/hdd/", "media"), ("/media/usb/", "media"), (None, "media"), (None, "media")])

	def test_a_drive_without_folders_of_the_server(self):
		for paths, expected in (([], mappings.DPS_PathSelector), (["/films/"], mappings.ChoiceBox)):
			screen = _bare(mappings.DPS_Mappings, serverpaths=paths)
			screen.greenKey()
			self.assertIs(screen.session.opened[0][0], expected)


class _Pump(object):
	"""It calls when the main loop runs, one time for each message."""

	def __init__(self):
		self.handlers, self.waiting = [], 0
		self.recv_msg = types.SimpleNamespace(get=lambda: self.handlers)

	def send(self, value):
		self.waiting += 1

	def deliver(self):
		while self.waiting:
			self.waiting -= 1
			for handler in self.handlers[:]:
				handler(0)


class TestTheSync(_Case):

	def setUp(self):
		for name, value in (("ePythonMessagePump", _Pump), ("sleep", lambda seconds: None)):
			patcher = mock.patch.object(syncer, name, value)
			patcher.start()
			self.addCleanup(patcher.stop)
		patcher = mock.patch.object(syncer.Notifications, "AddNotification", create=True)
		self.announced = patcher.start()
		self.addCleanup(patcher.stop)
		self.info = syncer.MediaSyncerInfo()
		patcher = mock.patch.object(syncer, "mediaSyncerInfo", self.info)
		patcher.start()
		self.addCleanup(patcher.stop)
		self.said = []

	def start(self, run=lambda thread: None, mode="sync"):
		self.info.setCallbacks(self.said.append, lambda: self.said.append("callback"), self.said.append)
		with mock.patch.object(syncer.BackgroundMediaSyncer, "start", lambda thread: None):
			self.info.startSyncing(mode)
		thread = self.info.thread
		run(thread)
		return thread

	def test_the_messages_come_in_their_order(self):
		"""The last one came first, and what was left at the end never."""
		def run(thread):
			for number, text in enumerate(("one", "two", "end")):
				thread.tell(text, syncer.THREAD_FINISHED if number == 2 else syncer.THREAD_WORKING)

		self.start(run).messagePump.deliver()
		self.assertEqual(self.said, ["one", "two", "end", "callback"])
		self.assertEqual((self.info.isRunning(), self.announced.call_count), (False, 1))

	def test_a_second_one_waits_for_the_end_of_an_aborted_one(self):
		first = self.start()
		self.info.cancel()
		self.assertEqual((first.cancel, self.info.isRunning(), self.info.isCancelled()), (True, True, True))
		self.assertIs(self.start(), first)
		first.tell("aborted", syncer.THREAD_FINISHED)
		first.messagePump.deliver()
		self.assertFalse(self.info.isRunning())
		self.announced.assert_not_called()  # "Mediasync finished!"
		self.start()
		self.assertEqual((self.info.isRunning(), self.info.isCancelled()), (True, False))

	def test_an_abort_before_the_thread_runs_counts(self):
		thread = self.start()
		thread.plexInstance = mock.Mock(getAllSections=lambda **kwargs: [("Films", 1, "movieEntry", {})], getServerName=lambda: "Home")
		self.info.cancel()
		thread.run()
		self.assertEqual(thread.messages[-1][0], syncer.THREAD_FINISHED)
		thread.plexInstance.getMoviesFromSection.assert_not_called()

	def test_a_run_that_cannot_begin_ends(self):
		"""It counted as running until the restart of the receiver."""
		def noAnswer(**kwargs):
			raise OSError("no answer")

		thread = self.start()
		thread.plexInstance = mock.Mock(getAllSections=noAnswer)
		thread.run()
		thread.messagePump.deliver()
		self.assertFalse(self.info.isRunning())
		self.assertIn("no answer", self.said[-2])

	def test_the_servers_of_plex_tv(self):
		"""With one row for each server nothing was synced, and it said "We did it"."""
		films, shows, music = ("Films", 1, "movieEntry", {}), ("Shows", 1, "showEntry", {}), ("Music", 1, "musicEntry", {})

		def getAllSections(myFilter=None, serverFilterActive=False):
			if serverFilterActive:
				return {"one": [films], "two": [shows, music]}[serverFilterActive]
			return [(x, 11, "serverFilter", {"serverName": x}) for x in ("one", "two")]

		thread = syncer.BackgroundMediaSyncer("sync")
		thread.plexInstance = types.SimpleNamespace(getAllSections=getAllSections)
		self.assertEqual(thread.getSections(), [films, shows, music])

	def test_each_server_gets_its_own_token(self):
		thread = syncer.BackgroundMediaSyncer("sync")
		thread.serverConfig = helpers.make_server_config()
		thread.serverConfig.connectionType.value = "2"
		thread.plexInstance = types.SimpleNamespace(getServerFromURL=lambda url: url.split("/")[2], get_hTokenForServer=lambda address: {"X-Plex-Token": "of " + address})
		self.assertEqual([thread.getDownloadHeaders("http://%s/a" % x)["X-Plex-Token"] for x in ("one:1", "two:2", "one:1")], ["of one:1", "of two:2", "of one:1"])

	def test_half_a_picture_does_not_stay(self):
		"""An empty file was left, and it counted as the picture from then on."""
		folder = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, folder)
		answer = mock.MagicMock()
		answer.__enter__.return_value.read.side_effect = [b"half", OSError("timed out")]
		thread = syncer.BackgroundMediaSyncer("sync")
		thread.serverConfig = helpers.make_server_config()
		thread.plexInstance = types.SimpleNamespace(getServerFromURL=lambda url: url)
		with mock.patch.object(common, "urlopen", lambda *args, **kwargs: answer):
			self.assertFalse(thread.downloadMedia("http://192.0.2.7:32400/a.jpg", os.path.join(folder, "a.jpg")))
		self.assertEqual(os.listdir(folder), [])

	def test_one_that_can_not_be_made_does_not_end_the_run(self):
		folder = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, folder)
		names = [f"home_{x}_backdrop_1920x1080_v2" for x in range(4)]
		for name in names:
			open(os.path.join(folder, f"{name}.jpg"), "w").close()
		open(os.path.join(folder, f"{names[3]}.m1v"), "w").close()  # is there already
		asked = []

		def render(source, target, width, height):
			asked.append(os.path.basename(target))
			if len(asked) == 1:
				raise OSError("damaged")

		setting = helpers.get_config().plugins.dreamplex.mediafolderpath
		self.addCleanup(setattr, setting, "value", setting.value)
		setting.value = folder
		thread = syncer.BackgroundMediaSyncer("render")
		thread.renderVideo = render
		with mock.patch.object(syncer.systemInfo, "getMissingVideoTools", lambda: []), mock.patch.object(syncer, "getSkinResolution", lambda: "WQHD"):
			thread.run()
			self.assertEqual(asked, [f"{x}.m1v" for x in names[:3]])
			self.assertEqual(thread.messages[-1], (syncer.THREAD_FINISHED, _("Finished: %d new videos, %d failed.") % (2, 1)))
			thread.MAX_FAILURES = 1  # nothing works at all: not one after the other for hours
			del asked[:]
			thread.run()
			self.assertEqual(len(asked), 1)

	def test_nothing_is_left_of_a_video_that_failed(self):
		folder = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, folder)
		source, target = os.path.join(folder, "a.jpg"), os.path.join(folder, "a.m1v")
		with open(source, "wb") as handle:
			handle.write(b"picture")
		with mock.patch.object(syncer, "which", lambda name: name), mock.patch.object(syncer, "run", lambda command, **options: subprocess.run((sys.executable, "-c", "import sys; sys.exit('no disk space')"), **options)):
			with self.assertRaisesRegex(RuntimeError, "no disk space"):
				syncer.BackgroundMediaSyncer("render").renderVideo(source, target, 1920, 1080)
		self.assertEqual(os.listdir(folder), ["a.jpg"])

	def test_a_video_with_the_codec_that_is_there(self):
		folder = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, folder)
		asked = []

		def run(command, **options):
			asked.append(command[command.index("-c:v") + 1])
			isThere = asked[-1] == "mpeg1video"
			if isThere:
				with open(command[-1], "wb") as handle:
					handle.write(b"video")
			return mock.Mock(returncode=0 if isThere else 1, stderr=b"Unknown encoder")

		with mock.patch.object(syncer, "which", lambda name: name), mock.patch.object(syncer, "run", run):
			syncer.BackgroundMediaSyncer("render").renderVideo(os.path.join(folder, "a.jpg"), os.path.join(folder, "a.m1v"), 1920, 1080)
		self.assertEqual((asked, os.listdir(folder)), (["mpeg2video", "mpeg1video"], ["a.m1v"]))

	def test_the_buttons(self):
		screen = _bare(syncer.DPS_Syncer, lineCount=0)

		def shown():
			screen.updateButtons()
			return [x for x in ("btn_red", "btn_green", "btn_blue") if screen[x].visible and screen[x + "Text"].visible]

		self.assertEqual(shown(), ["btn_green"])
		self.start()
		self.assertEqual(shown(), ["btn_red", "btn_blue"])
		screen.keyRed()
		self.assertEqual(shown(), [])
		screen.exit()  # no question whether the aborted one is to go on
		self.assertEqual((screen.closed, screen.session.opened), ([()], []))


if __name__ == "__main__":
	unittest.main()
