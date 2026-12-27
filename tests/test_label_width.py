# -*- coding: utf-8 -*-
"""A label that is wider than its place gets smaller letters.

"Длительность:" ran into the value beside it. DP_View cannot be imported here,
the method is compiled from the source; a letter is as wide as half its size."""

import ast
import io
import os
import textwrap
import types
import unittest

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "DreamPlex", "DP_View.py")


class Size:
	def __init__(self, width, height):
		self.width, self.height = lambda: width, lambda: height


class Widget:
	def __init__(self, left, width, text="", font="OpenSans; 20", top=0):
		self.instance = types.SimpleNamespace(size=lambda: Size(width, 30), setFont=lambda x: setattr(self, "size", x.pointSize))
		self.skinAttributes = [("font", font)]
		self.getPosition, self.getText = lambda: (left, top), lambda: text
		self.size = None


class Font:
	def __init__(self, family, pointSize):
		self.family, self.pointSize = family, pointSize


def getMethod(name):
	with io.open(SRC, encoding="utf-8") as f:
		source = f.read()
	node = next(x for x in ast.walk(ast.parse(source)) if isinstance(x, ast.FunctionDef) and x.name == name)
	found = {
		"gFont": Font, "eSize": Size,
		"parseFont": lambda text, scale: Font(text.split(";")[0], int(text.split(";")[1]) * scale[1][0] // scale[1][1]),
		"getTextBoundarySize": lambda instance, font, size, text, nowrap: Size(len(text) * font.pointSize // 2, font.pointSize)
	}
	exec(textwrap.dedent("\t" * node.col_offset + ast.get_source_segment(source, node)), found)
	return found[name]


class View(dict):
	scale = ((1, 1), (1, 1))
	fitLabels = getMethod("fitLabels")


class TestLabelWidth(unittest.TestCase):
	def fit(self, label, value, scale=1):
		view = View(durationLabel=label, duration=value)
		view.scale = ((scale, 1), (scale, 1))
		view.fitLabels()
		return label.size

	def test_a_short_one_stays(self):
		self.assertIsNone(self.fit(Widget(0, 100, "x" * 10), Widget(105, 200)))

	def test_a_long_one_gets_smaller(self):
		self.assertEqual(self.fit(Widget(0, 100, "x" * 12), Widget(105, 200)), 16)

	def test_the_value_begins_inside_of_the_label(self):
		self.assertEqual(self.fit(Widget(0, 100, "x" * 10), Widget(80, 200)), 16)

	def test_a_value_below_does_not_count(self):
		self.assertIsNone(self.fit(Widget(0, 100, "x" * 10), Widget(80, 200, top=30)))

	def test_still_readable(self):
		self.assertEqual(self.fit(Widget(0, 100, "x" * 90), Widget(105, 200)), 13)

	def test_a_skin_for_another_resolution(self):
		self.assertEqual(self.fit(Widget(0, 200, "x" * 12), Widget(205, 200), scale=2), 33)

	def test_not_in_the_skin(self):
		label = Widget(0, 100, "x" * 90)
		label.instance = None
		self.assertIsNone(self.fit(label, Widget(105, 200)))


if __name__ == "__main__":
	unittest.main()
