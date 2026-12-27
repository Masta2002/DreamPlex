# -*- coding: utf-8 -*-
"""A coloured key without a function leaves no gap, the next ones move up."""

import types
import unittest
from unittest import mock

try:
	from tests import helpers
except ImportError:  # direct invocation from the tests directory
	import helpers

helpers.setup_environment()

import DreamPlex.DP_KeyStrip as DP_KeyStrip


class Size:
	def __init__(self, width, height):
		self.width, self.height = lambda: width, lambda: height


class Widget:
	def __init__(self, left, top, width=30):
		self.place, self.width, self.shown, self.onVisibilityChange = (left, top), width, True, []
		self.instance = types.SimpleNamespace(size=lambda: Size(self.width, 40), move=lambda x: setattr(self, "place", x), resize=lambda x: setattr(self, "width", x[0]))

	def getPosition(self):
		return self.place

	def getVisible(self):
		return self.shown

	def setVisible(self, shown):
		self.shown = shown
		for x in self.onVisibilityChange:
			x(shown)


class Screen(DP_KeyStrip.ShowsKeys, dict):
	pass


def getScreen(places, hidden=()):
	"""@param places: color: left, top, left of the text"""
	screen = Screen()
	for color, (left, top, textLeft) in places.items():
		screen[f"btn_{color}"], screen[f"btn_{color}Text"] = Widget(left, top), Widget(textLeft, top, 100 + left)
		screen[f"btn_{color}"].shown = color not in hidden
	screen.findButtons()
	return screen


ROW = {"red": (0, 9, 40), "green": (300, 9, 340), "yellow": (600, 9, 640), "blue": (900, 9, 940)}
COLUMNS = {"red": (0, 0, 40), "green": (0, 50, 40), "yellow": (600, 0, 300), "blue": (600, 50, 300)}


@mock.patch.object(DP_KeyStrip, "ePoint", lambda x, y: (x, y))
@mock.patch.object(DP_KeyStrip, "eSize", lambda x, y: (x, y))
class TestButtonPlaces(unittest.TestCase):
	def test_all_are_shown(self):
		screen = getScreen(ROW)
		self.assertEqual([screen[f"btn_{x}"].place for x in ROW], [(0, 9), (300, 9), (600, 9), (900, 9)])

	def test_green_is_missing(self):
		screen = getScreen(ROW, ("green",))
		self.assertEqual([screen[f"btn_{x}"].place[0] for x in ("red", "yellow", "blue")], [0, 300, 600])
		self.assertEqual([screen[f"btn_{x}Text"].place[0] for x in ("red", "yellow", "blue")], [40, 340, 640])
		self.assertEqual(screen["btn_yellowText"].width, 400)

	def test_it_comes_back(self):
		screen = getScreen(ROW, ("green",))
		screen["btn_green"].setVisible(True)
		self.assertEqual([screen[f"btn_{x}"].place[0] for x in ROW], [0, 300, 600, 900])
		screen["btn_red"].setVisible(False)
		self.assertEqual([screen[f"btn_{x}"].place[0] for x in ("green", "yellow", "blue")], [0, 300, 600])

	def test_two_columns_stay_apart(self):
		screen = getScreen(COLUMNS, ("green", "yellow"))
		self.assertEqual((screen["btn_red"].place, screen["btn_blue"].place), ((0, 0), (600, 0)))

	def test_the_order_of_the_skin(self):
		screen = getScreen({"red": (900, 9, 940), "green": (500, 9, 540)}, ("green",))
		self.assertEqual(screen["btn_red"].place, (500, 9))

	def test_drawn_from_a_source(self):
		"""The walls: a picture with a converter that hides it, and the text."""
		screen, screen.renderer = Screen(), []
		for color, (left, top, textLeft) in ROW.items():
			source = screen[f"key_{color}"] = types.SimpleNamespace(source=None)
			picture, text = Widget(left, top), Widget(textLeft, top, 200)
			picture.source, text.source = types.SimpleNamespace(source=source), source
			screen.renderer += [picture, text]
		screen.findButtons()
		screen.renderer[2].setVisible(False)
		self.assertEqual([screen.renderer[x].place[0] for x in (0, 1, 4, 5, 6, 7)], [0, 40, 300, 340, 600, 640])

	def test_not_in_the_skin(self):
		screen = getScreen(ROW)
		screen["btn_green"].instance = None
		screen["btn_red"].onVisibilityChange.clear()
		screen.findButtons()
		self.assertEqual([x[1] for x in screen.buttonGroups[0]], ["red", "yellow", "blue"])


if __name__ == "__main__":
	unittest.main()
