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


class _Image:
	"""The info bar of openATV: InfobarSeekActions has OK for unPauseService when it is pressed, InfobarShowHideActions has it for toggleShow when it is released."""
	SEEK_STATE_PLAY, SEEK_STATE_PAUSE = (0, 0, 0, ">"), (1, 0, 0, "||")
	seekAction, loading, isOkUsed, playbackType = 0, None, False, "2"
	skipToggleShow = shown = False

	def __init__(self):
		self.seekstate, self.opened = self.SEEK_STATE_PLAY, 0

	def hide(self):
		self.shown = False

	def showSpeed(self, state):
		pass

	def showTitleInfo(self):
		self.opened += 1

	def unPauseService(self):
		if self.seekstate == self.SEEK_STATE_PLAY:
			self.seekAction = 0
			return
		self.seekstate = self.SEEK_STATE_PLAY
		self.skipToggleShow = True

	def toggleShow(self):
		if self.skipToggleShow:
			self.skipToggleShow = False
		else:
			self.shown = not self.shown


class _OpenViX(_Image):
	"""Both when it is pressed, the second one only if the first hands the key on."""

	def unPauseService(self):
		if self.seekstate == self.SEEK_STATE_PLAY:
			return 0
		self.seekstate = self.SEEK_STATE_PLAY


class TestTheWholeKey(unittest.TestCase):
	"""The release alone looked right, but the press had hidden the info bar already, so the release brought it back (forum, 2027-01-01)."""

	def setUp(self):
		self.wanted = helpers.get_config().plugins.dreamplex.okShowsInfo
		self.addCleanup(setattr, self.wanted, "value", self.wanted.value)
		self.wanted.value = False

	def getPlayer(self, image):
		with open(os.path.join(SOURCE, "DP_Player.py"), encoding="utf-8") as handle:
			text = handle.read()
		bodies = [re.search(r"\tdef %s\(self\):\n(?:(?:\t\t.*)?\n)+" % x, text).group(0) for x in ("okPressed", "unPauseService", "isPlayingNormally", "toggleShow")]
		scope = {"Image": image, "config": helpers.get_config()}
		exec("class Player(Image):\n" + "".join(bodies), scope)
		return scope["Player"]()

	def press(self, player):
		isHandedOn = not player.okPressed()
		self.assertTrue(isHandedOn)
		result = player.unPauseService()
		if not isinstance(player, _OpenViX) or result == 0:
			player.toggleShow()
		return player.shown

	def test_ok_shows_and_hides(self):
		for image in (_Image, _OpenViX):
			player = self.getPlayer(image)
			self.assertEqual([self.press(player) for x in range(4)], [True, False, True, False], image.__name__)

	def test_with_the_description(self):
		self.wanted.value = True
		for image in (_Image, _OpenViX):
			player = self.getPlayer(image)
			self.assertEqual([(self.press(player), player.opened) for x in range(3)], [(True, 0), (False, 1), (True, 1)], image.__name__)

	def test_in_a_pause_it_goes_on(self):
		for image in (_Image, _OpenViX):
			player = self.getPlayer(image)
			player.seekstate, player.shown = player.SEEK_STATE_PAUSE, True
			self.assertEqual((self.press(player), player.seekstate), (False, player.SEEK_STATE_PLAY), image.__name__)
			self.assertTrue(self.press(player), "the next one opens the info bar")

	def test_it_ends_the_winding_by_jumps(self):
		player = self.getPlayer(_Image)
		player.seekAction, player.shown = 8, True
		self.assertEqual((self.press(player), player.seekAction), (False, 0))

	def test_ok_after_play(self):
		player = self.getPlayer(_Image)
		player.seekstate = player.SEEK_STATE_PAUSE
		player.unPauseService()  # the key PLAY
		self.assertTrue(self.press(player))

	def test_the_keymap_hands_it_to_the_player(self):
		with open(os.path.join(SOURCE, "keymap.xml"), encoding="utf-8") as handle:
			keys = re.search(r'<map context="DPS_Player">(.*?)</map>', handle.read(), re.DOTALL).group(1)
		self.assertEqual(re.findall(r'id="KEY_OK" mapto="(\w+)" flags="(\w)"', keys), [("ok", "m")])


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
