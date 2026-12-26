# -*- coding: utf-8 -*-
"""enigma2 hands all that is no method in some of its lists to exec(): a lambda there is a crash when the screen opens."""
import ast
import glob
import os
import unittest

SOURCES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "DreamPlex")
LISTS = ("onLayoutFinish", "onContentChanged", "onFirstExecBegin", "onExecBegin")


class TestTheLists(unittest.TestCase):

	def test_only_methods_are_added(self):
		added, wrong = 0, []
		for name in glob.glob(os.path.join(SOURCES, "*.py")):
			with open(name, encoding="utf-8") as handle:
				tree = ast.parse(handle.read())
			for call in ast.walk(tree):
				if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "append" and isinstance(call.func.value, ast.Attribute) and call.func.value.attr in LISTS:
					added += 1
					if not isinstance(call.args[0], ast.Attribute):
						wrong.append("%s:%d" % (os.path.basename(name), call.lineno))
		self.assertGreater(added, 10)
		self.assertEqual(wrong, [])


if __name__ == "__main__":
	unittest.main()
