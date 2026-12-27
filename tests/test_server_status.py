# -*- coding: utf-8 -*-
"""The point beside a server: online, not signed in or offline."""
import os
import sys
import unittest
from glob import glob
from unittest import mock
from xml.etree import ElementTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: E402

helpers.setup_environment()

import plexmock  # noqa: E402

from Components.config import config  # noqa: E402
import DreamPlex.DP_MainMenu as mainmenu  # noqa: E402
import DreamPlex.DP_ServerStatus as module  # noqa: E402
import DreamPlex.DPH_Common as common  # noqa: E402

PLEX = config.plugins.dreamplex
TOKEN = "made-up-secret"


class _Screen:
	"""One that is open."""
	session = object()

	def __init__(self):
		self.count = 0

	def onServerStatus(self):
		self.count += 1


class _Case(unittest.TestCase):

	def setUp(self):
		self.status = module.ServerStatus()
		self.pms = plexmock.MockPMS().start()
		self.addCleanup(self.pms.stop)
		self.pms.add_xml("/identity", '<MediaContainer version="1.43.6"/>')
		self.entry = helpers.make_server_config(name="Home", host="127.0.0.1", port=self.pms.port)
		self.entry.accessToken.value = TOKEN
		for item, value in ((PLEX.serverStatus, True), (self.entry.wol, False)):
			self.addCleanup(setattr, item, "value", item.value)
			item.value = value
		for patch in (mock.patch.object(PLEX, "Entries", [self.entry]), mock.patch.object(common, "reactor", None)):  # without a reactor nothing runs beside
			patch.start()
			self.addCleanup(patch.stop)

	def getState(self):
		return self.status.getState(module.systemInfo.getServer(self.entry))

	def getPaths(self):
		return [x["path"].partition("?")[0] for x in self.pms.requests]


class TestTheAnswers(_Case):

	def test_it_is_checked_first(self):
		self.assertEqual((self.getState(), self.status.getText(self.entry)), (self.status.CHECKING, "Is being checked ..."))

	def test_online(self):
		self.pms.add_xml("/library/sections", "<MediaContainer/>")
		self.status.check()
		self.assertEqual((self.getState(), self.status.getText(self.entry)), (self.status.ONLINE, "Online."))
		self.entry.myplexTokenUsername.value = "Ann"
		self.addCleanup(setattr, self.entry.myplexTokenUsername, "value", "")
		self.status.check()
		self.assertEqual(self.status.getText(self.entry), "Online, signed in as Ann.")

	def test_it_does_not_let_us_in(self):
		self.status.check()
		self.assertEqual((self.getState(), self.status.getText(self.entry)), (self.status.REFUSED, "Online, please sign in."))

	def test_offline(self):
		self.pms.stop()
		self.status.check()
		self.assertEqual((self.getState(), self.status.getText(self.entry, True)), (self.status.OFFLINE, "Offline."))
		self.entry.wol.value = True
		self.assertIn("Wake on LAN", self.status.getText(self.entry, True))
		self.assertEqual(self.status.getText(self.entry), "Offline.")  # OK does something else there

	def test_plex_tv(self):
		self.entry.connectionType.value = "2"
		self.addCleanup(setattr, self.entry.connectionType, "value", "0")
		for answer, state in (((True, True, ""), 1), ((True, False, "HTTP 401"), 2), ((False, False, "timed out"), 3)):
			with mock.patch.object(module.systemInfo, "askPlexTv", return_value=answer):
				self.status.check()
			self.assertEqual(self.getState(), state)
		self.assertIn("plex.tv", self.status.getText(self.entry, True))

	def test_a_broken_question_leaves_nothing_behind(self):
		with mock.patch.object(module.systemInfo, "askServer", side_effect=KeyError("x")):
			self.status.check()
		self.assertEqual((self.getState(), self.status.asked), (self.status.OFFLINE, set()))


class TestTheRepetition(_Case):

	def test_one_that_let_us_in_is_not_asked_for_its_libraries_each_minute(self):
		self.pms.add_xml("/library/sections", "<MediaContainer/>")
		self.status.check()
		self.assertEqual(self.getPaths(), ["/identity", "/library/sections"])
		self.status.check()
		self.assertEqual((len(self.getPaths()), self.getState()), (2, self.status.ONLINE))
		with mock.patch.object(module, "monotonic", return_value=10 ** 9):
			self.status.check()
		self.assertEqual(len(self.getPaths()), 4)

	def test_who_is_told(self):
		self.pms.add_xml("/library/sections", "<MediaContainer/>")
		here, gone = _Screen(), _Screen()
		gone.session = None
		self.status.screens = [here, gone]
		self.status.check()
		self.status.check()  # nothing new
		self.assertEqual((here.count, gone.count, self.status.screens), (1, 0, [here]))

	def test_one_whose_answer_is_on_its_way_is_not_asked_again(self):
		with mock.patch.object(module, "runInThread") as run:
			self.status.check()
			self.status.check()
		self.assertEqual(run.call_count, 1)

	def test_only_while_the_screen_is_seen(self):
		class Screen(module.ShowsServerStatus, _Screen):
			def __init__(self):
				_Screen.__init__(self)
				self.onShow, self.onHide, self.onClose = [], [], []

		screen = Screen()
		with mock.patch.object(module, "serverStatus", self.status), mock.patch.object(module, "eTimer") as timer, mock.patch.object(self.status, "check") as check:
			screen.initServerStatus()
			self.assertFalse(timer().start.called)
			screen.onShow[0]()
			self.assertEqual((self.status.screens, check.call_count, timer().start.call_args[0]), ([screen], 1, (60000, False)))
			screen.onHide[0]()
			screen.onClose[0]()
			self.assertEqual((self.status.screens, timer().stop.called), ([], True))


class TestTheName(_Case):

	def test_the_point(self):
		for distro, version, expected in (("openatv", "8.1", "\\c009e9e9e\u25cf\\C Home"), ("openatv", "7.6", "Home \\c009e9e9e\u25cf"), ("openvix", "6.8", "\\c009e9e9e\u25cf\\C Home")):
			with mock.patch.object(module.BoxInfo, "getItem", {"distro": distro, "imageversion": version}.get):
				self.assertEqual(self.status.getName(self.entry, "Home"), expected)

	def test_none_for_one_that_is_off_and_without_the_setting(self):
		self.entry.state.value = False
		self.assertEqual((self.status.getName(self.entry, "Home"), self.status.getText(self.entry)), ("Home", ""))
		self.entry.state.value = True
		PLEX.serverStatus.value = False
		self.status.check()
		self.assertEqual((self.status.getName(self.entry, "Home"), self.status.getText(self.entry), self.pms.requests), ("Home", "", []))

	def test_the_digits_find_the_name(self):
		screen = mainmenu.DPS_MainMenu.__new__(mainmenu.DPS_MainMenu)
		menu = mock.Mock(list=[("\\c0000c853\u25cf\\C Home",), ("System",)], getIndex=lambda: 1)
		with mock.patch.object(mainmenu.DPS_MainMenu, "__getitem__", lambda self, name: menu, create=True), mock.patch.object(mainmenu.DPS_MainMenu, "refreshMenu"):
			with mock.patch.object(mainmenu.DPS_MainMenu, "getKey", return_value="h"):
				screen.jumpToLetter(4)
		menu.setIndex.assert_called_with(0)

	def test_the_fonts_have_the_point(self):
		"""Each font of the menus, else there is a box in its place."""
		try:
			from fontTools.ttLib import TTFont
		except ImportError:
			self.skipTest("needs fontTools")
		source = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "DreamPlex")
		names = {os.path.basename(x.get("path")) for params in glob(os.path.join(source, "skins", "*", "params")) for x in ElementTree.parse(params).iter("font")}
		self.assertGreater(len(names), 2)
		for x in names:
			self.assertIn(ord(self.status.POINT), TTFont(os.path.join(source, "fonts", x)).getBestCmap(), x)


class TestTheMainMenu(_Case):

	def test_an_answer_leaves_the_system_menu_alone(self):
		screen = mainmenu.DPS_MainMenu.__new__(mainmenu.DPS_MainMenu)
		menu = mock.Mock()
		with mock.patch.object(mainmenu.DPS_MainMenu, "__getitem__", lambda self, name: menu, create=True), mock.patch.object(mainmenu.DPS_MainMenu, "refreshMenu"):
			screen.nextExitIsQuit = False
			screen.onServerStatus()
			self.assertFalse(menu.updateList.called)
			screen.nextExitIsQuit = True
			screen.onServerStatus()
			self.assertTrue(menu.updateList.called)


if __name__ == "__main__":
	unittest.main()
