# -*- coding: utf-8 -*-
"""OK in the player: the info bar, then the description, then nothing, if that is wanted.

The player acts on the release of OK, and the screen with the description used
to close when OK is pressed: the release then reached the player, and its info
bar came up again. Read in the keymaps of openATV on 2027-01-01.
"""
import os
import re
import unittest

try:
	from tests import helpers
except ImportError:  # direct invocation from the tests directory
	import helpers

helpers.setup_environment()

import DreamPlex.DP_Wall as wall

from tests.test_main_menu_autostart import _class_node, _compile_methods

SOURCE = os.path.join(helpers.REPO_ROOT, "src", "DreamPlex")


class _InfoBar:
	shown, loading, isOkUsed, playbackType = False, None, False, "2"

	def __init__(self):
		self.opened = []

	def toggleShow(self):
		self.shown = not self.shown

	def hide(self):
		self.shown = False

	def showTitleInfo(self):
		self.opened.append(self.shown)


class TestOk(unittest.TestCase):

	def setUp(self):
		self.wanted = helpers.get_config().plugins.dreamplex.okShowsInfo
		self.addCleanup(setattr, self.wanted, "value", self.wanted.value)
		path = os.path.join(SOURCE, "DP_Player.py")
		with open(path, encoding="utf-8") as handle:
			text = handle.read()
		body = re.search(r"\tdef toggleShow\(self\):\n(?:\t\t.*\n)+", text).group(0)
		scope = {"_InfoBar": _InfoBar, "config": helpers.get_config()}
		exec("class Player(_InfoBar):\n" + body, scope)  # with a class around it, for super()
		self.player = scope["Player"]()

	def press(self, times):
		states = []
		for x in range(times):
			self.player.toggleShow()
			states.append((self.player.shown, len(self.player.opened)))
		return states

	def test_as_before(self):
		self.wanted.value = False
		self.assertEqual(self.press(3), [(True, 0), (False, 0), (True, 0)])

	def test_the_description_comes_second(self):
		self.wanted.value = True
		self.assertEqual(self.press(2), [(True, 0), (False, 1)])
		self.assertEqual(self.player.opened, [False], "the info bar is gone before, or it is back afterwards")

	def test_not_while_a_title_loads(self):
		self.wanted.value, self.player.loading = True, object()
		self.assertEqual(self.press(2), [(True, 0), (False, 0)])

	def test_the_release_after_an_offer_does_nothing(self):
		self.wanted.value, self.player.isOkUsed = True, True
		self.assertEqual(self.press(1), [(False, 0)])


class TestTheDescription(unittest.TestCase):

	def setUp(self):
		methods = _compile_methods(os.path.join(SOURCE, "DP_Wall.py"), _class_node(os.path.join(SOURCE, "DP_Wall.py"), "DPS_TitleInfo"), {})
		self.closed = []
		self.screen = type("Info", (), {"okPressed": methods["okPressed"], "okReleased": methods["okReleased"], "isOkPressed": False, "close": lambda screen: self.closed.append(True)})()

	def test_it_closes_with_the_release(self):
		self.screen.okPressed()
		self.assertEqual(self.closed, [])
		self.screen.okReleased()
		self.assertEqual(self.closed, [True])

	def test_the_release_of_the_ok_that_opened_it_does_not_close_it(self):
		self.screen.okReleased()
		self.assertEqual(self.closed, [])

	def test_the_keymap_has_both(self):
		with open(os.path.join(SOURCE, "keymap.xml"), encoding="utf-8") as handle:
			keys = re.search(r'<map context="DPS_TitleInfo">(.*?)</map>', handle.read(), re.DOTALL).group(1)
		self.assertEqual(re.findall(r'id="KEY_OK" mapto="(\w+)" flags="(\w)"', keys), [("okPressed", "m"), ("okReleased", "b")])
		self.assertTrue(hasattr(wall.DPS_TitleInfo, "okPressed"))


if __name__ == "__main__":
	unittest.main()
