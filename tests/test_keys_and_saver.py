# -*- coding: utf-8 -*-
"""The pictures of the keys in the bottom line, the letters of the number keys in a list, and the screen saver."""
import re
import unittest
from unittest import mock
from xml.etree.ElementTree import fromstring

try:
	from tests import helpers
except ImportError:  # direct invocation from the tests directory
	import helpers

helpers.setup_environment()

import DreamPlex.DP_KeyStrip as key_strip
import DreamPlex.DP_ScreenSaver as screen_saver
from Components.config import config
from DreamPlex.DPH_ScreenHelper import DPH_Filter


class TestTheKeys(unittest.TestCase):

	def setUp(self):
		folder = f"{helpers.REPO_ROOT}/src/DreamPlex/skins/default_FHD/icons"
		patch = mock.patch.object(key_strip.KeyStrip, "FOLDER", folder)
		patch.start()
		self.addCleanup(patch.stop)
		self.strip = key_strip.KeyStrip()

	def places(self, names, width=600, height=30):
		root = fromstring(self.strip.getSvg(names, width, height))
		places = []
		for part in root:
			left, top, factor = (float(x) for x in re.findall(r"[\d.]+", part.get("transform")))
			places.append((left, top, factor))
		return places

	def test_every_key_has_a_picture(self):
		for name in key_strip.KeyStrip.ORDER:
			width, shapes = self.strip.getPicture(name)
			self.assertGreater(width, 40)
			self.assertIn("<rect", shapes)

	def test_they_end_at_the_right_edge(self):
		(left, top, factor), = self.places(("exit", ))
		self.assertAlmostEqual(left + self.strip.getPicture("exit")[0] * factor, 600, 1)
		self.assertEqual((top, factor), (0, 0.75))

	def test_too_many_get_smaller(self):
		places = self.places(key_strip.KeyStrip.ORDER, 400)
		self.assertAlmostEqual(places[0][0], 0, 1)
		self.assertLess(places[0][2], 0.75)
		self.assertEqual(places, sorted(places))

	def test_none(self):
		self.assertEqual(self.places(()), [])

	def test_drawn_only_if_something_changes(self):
		screen = key_strip.ShowsKeys()
		size = mock.Mock(**{"width.return_value": 600, "height.return_value": 30})
		instance = mock.Mock(**{"size.return_value": size})
		type(screen).__getitem__ = lambda self, name: mock.Mock(instance=instance)
		self.addCleanup(delattr, key_strip.ShowsKeys, "__getitem__")
		with mock.patch.object(key_strip.keyStrip, "load", return_value="picture") as load:
			screen.showKeys()
			screen.showKeys()
			screen.footerKeys = ("ok", )
			screen.showKeys()
		self.assertEqual([x[0][0] for x in load.call_args_list], [("ok", "exit"), ("ok", )])


class TestTheLettersOfAList(unittest.TestCase):

	def setUp(self):
		self.view = mock.MagicMock()
		self.list = mock.Mock(list=[("The Alien", {"titleSort": "Alien"}), ("Bones", {}), ("1917", {})])
		self.list.getIndex.return_value = 0
		self.view.__getitem__.side_effect = lambda name: self.list if name == "listview" else mock.Mock()
		self.view.findLetter = lambda *args: DPH_Filter.findLetter(self.view, *args)

	def press(self, letter):
		self.view.getKey.return_value = letter
		DPH_Filter.jumpToLetter(self.view, 2)

	def test_it_goes_to_the_next_one(self):
		for letter, index in (("b", 1), ("1", 2), ("a", 0)):
			self.press(letter)
			self.list.setIndex.assert_called_with(index)
		self.list.setIndex.reset_mock()
		self.press("t")  # sorted under "Alien"
		self.list.setIndex.assert_not_called()

	def test_an_empty_list(self):
		self.list.list = []
		self.press("a")
		self.list.setIndex.assert_not_called()

	def test_the_filter_has_the_keys_in_its_mode(self):
		self.view.filterMode = True
		DPH_Filter.onDigit(self.view, 2)
		self.view.onNumberKey.assert_called_once_with(2)
		self.view.filterMode = False
		DPH_Filter.onDigit(self.view, 3)
		self.view.jumpToLetter.assert_called_once_with(3)


class _Screen(object):
	def __init__(self):
		self.shown, self.onClose = True, []

	def show(self):
		self.shown = True

	def hide(self):
		self.shown = False


class DP_Player(_Screen):
	pass


class TestTheScreenSaver(unittest.TestCase):

	def setUp(self):
		patch = mock.patch.multiple(screen_saver, eTimer=mock.Mock, eActionMap=mock.MagicMock(), Standby=mock.Mock(inStandby=None))
		patch.start()
		self.addCleanup(patch.stop)
		self.settings = config.plugins.dreamplex
		self.set("screenSaver", "5")
		self.set("screenSaverMode", "hide")
		self.menu, self.view = _Screen(), _Screen()
		self.menu.shown = False
		self.other = _Screen()  # of enigma2, below DreamPlex
		self.session = self.menu.session = mock.Mock(dialog_stack=[(self.other, True), (self.menu, False)], current_dialog=self.view)
		self.play("1:0:1:1:1:1:1:0:0:0:")
		self.saver = screen_saver.ScreenSaver(self.menu)

	def set(self, name, value):
		entry = getattr(self.settings, name)
		self.addCleanup(setattr, entry, "value", entry.value)
		entry.value = value

	def play(self, service):
		self.session.nav.getCurrentlyPlayingServiceReference.return_value = service and mock.Mock(**{"toString.return_value": service})

	def test_live_tv_is_seen(self):
		self.saver.onTimeout()
		self.assertEqual((self.view.shown, self.other.shown, self.saver.isActive()), (False, True, True))
		self.session.instantiateDialog.assert_not_called()
		self.assertEqual([self.saver.onKey(1, 0), self.view.shown], [1, True])
		self.assertEqual([self.saver.onKey(1, 2), self.saver.onKey(1, 1)], [1, 1], "the rest of the same key")
		self.assertEqual(self.saver.onKey(1, 0), 0, "the next one counts")

	def test_black(self):
		for service, mode in (("1:0:1:", "black"), (None, "hide"), ("4097:0:1:", "hide")):
			self.session.instantiateDialog.reset_mock()
			self.play(service)
			self.settings.screenSaverMode.value = mode
			self.saver.onTimeout()
			self.session.instantiateDialog.assert_called_once_with(screen_saver.DPS_ScreenSaver)
			self.assertTrue(self.view.shown)
			self.saver.onKey(1, 0)
			self.session.deleteDialog.assert_called_with(self.session.instantiateDialog.return_value)
			self.saver.onKey(1, 1)
			self.assertFalse(self.saver.isActive())

	def test_not_wanted(self):
		player = DP_Player()
		for change in (lambda: self.set("screenSaver", "0"), lambda: setattr(self.session, "current_dialog", player), lambda: setattr(self.session, "dialog_stack", []), lambda: setattr(screen_saver.Standby, "inStandby", object())):
			before = self.session.current_dialog, self.session.dialog_stack
			change()
			self.saver.onTimeout()
			self.assertFalse(self.saver.isActive())
			self.session.current_dialog, self.session.dialog_stack = before
			self.settings.screenSaver.value = "5"

	def test_something_opens_meanwhile(self):
		self.saver.onTimeout()
		self.saver.watch()
		self.assertTrue(self.saver.isActive())
		self.session.dialog_stack.append((self.view, False))
		self.session.current_dialog = message = _Screen()
		self.saver.watch()
		self.assertFalse(self.saver.isActive())
		self.assertEqual((self.session.dialog_stack[-1], message.shown), ((self.view, True), True), "it is shown when the message is gone")

	def test_the_plugin_is_closed(self):
		self.saver.onTimeout()
		self.menu.onClose[0]()
		self.assertTrue(self.view.shown)
		screen_saver.eActionMap.getInstance().unbindAction.assert_called_once()

	def test_the_block_stays_on_the_screen(self):
		screen = screen_saver.DPS_ScreenSaver.__new__(screen_saver.DPS_ScreenSaver)
		screen.limits, screen.place, screen.steps = [(20, 100), (20, 60)], [96, 24], [7, -7]
		with mock.patch.object(screen_saver.DPS_ScreenSaver, "showAll"):
			for x in range(200):
				screen.moveOn()
				self.assertTrue(20 <= screen.place[0] <= 100 and 20 <= screen.place[1] <= 60)


if __name__ == "__main__":
	unittest.main()
