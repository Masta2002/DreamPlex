# -*- coding: utf-8 -*-
"""The line "Info: press 'Info'" belongs to fast scrolling only.

After the playback and after a mark the list is set again without a refresh.
The params of the skin made the line visible then. DP_View cannot be imported
here, the methods are compiled from the source."""

import ast
import io
import os
import textwrap
import unittest

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "DreamPlex", "DP_View.py")


class Widget:
	visible = False

	def show(self):
		self.visible = True

	def hide(self):
		self.visible = False

	def getVisible(self):
		return self.visible


def getMethods(*names):
	with io.open(SRC, encoding="utf-8") as f:
		source = f.read()
	found = {}
	for node in ast.walk(ast.parse(source)):
		if isinstance(node, ast.FunctionDef) and node.name in names:
			exec(textwrap.dedent("\t" * node.col_offset + ast.get_source_segment(source, node)), found)
	return {x: found[x] for x in names}


class View(dict):
	def __init__(self, fastScroll):
		dict.__init__(self, info=Widget(), infoLabel=Widget(), audio=Widget(), audioLabel=Widget())
		self.fastScroll = fastScroll
		self.viewStep = 1
		self.viewChangeStorage = {}
		self.viewParams = {"subViews": {"ShowEpisodes": {"info": {"visible": True}, "audio": {"visible": True}}}}


for name, method in getMethods("processSubViewElements", "alterGuiElementVisibility").items():
	setattr(View, name, method)


class TestInfoHint(unittest.TestCase):
	def getVisible(self, fastScroll):
		view = View(fastScroll)
		view.processSubViewElements("ShowEpisodes")
		return [view[x].visible for x in ("info", "infoLabel", "audio", "audioLabel")]

	def test_not_without_fast_scrolling(self):
		self.assertEqual(self.getVisible(False), [False, False, True, True])

	def test_with_fast_scrolling(self):
		self.assertEqual(self.getVisible(True), [True, True, True, True])


if __name__ == "__main__":
	unittest.main()
