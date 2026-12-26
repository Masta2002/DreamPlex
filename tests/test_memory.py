# -*- coding: utf-8 -*-
"""What was used last in a library, and the picture format of the player."""
import os
import shutil
import tempfile
import unittest

try:
	from tests import helpers
except ImportError:  # direct invocation from the tests directory
	import helpers

helpers.setup_environment()

from Components.config import config

from DreamPlex.__common__ import isAtHome
from DreamPlex.DP_Memory import LibraryMemory
from DreamPlex.DP_PlayerExtras import WholePicture

URL = "http://10.0.0.2:32400/library/sections/1/all?type=1&X-Plex-Token=secret"


class _Folder(unittest.TestCase):

	def setUp(self):
		self.folder = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, self.folder)

	def read(self, name):
		with open(os.path.join(self.folder, name)) as handle:
			return handle.read()

	def write(self, name, text):
		with open(os.path.join(self.folder, name), "w") as handle:
			handle.write(text)


class TestTheLibrary(_Folder):

	def setUp(self):
		_Folder.setUp(self)
		settings = config.plugins.dreamplex
		for setting, value in ((settings.configfolderpath, self.folder), (settings.rememberLibrary, True)):
			self.addCleanup(setattr, setting, "value", setting.value)
			setting.value = value

	def open(self, url=URL):
		memory = LibraryMemory()
		memory.openList(url)
		return memory

	def test_it_is_there_after_a_restart_without_the_token(self):
		memory = self.open()
		memory.set("view", "Poster wall")
		memory.setTitle(("B", {"ratingKey": 7}))
		memory.save()
		self.assertNotIn("secret", self.read(LibraryMemory.FILE_NAME))
		memory = self.open(URL.replace("secret", "other"))
		self.assertEqual(memory.get("view"), "Poster wall")
		self.assertEqual(memory.getIndex([("A", {"ratingKey": "1"}), ("B", {"ratingKey": "7"})]), 1)
		self.assertEqual(memory.getIndex([("A", {"ratingKey": "1"})]), 0)

	def test_each_filter_is_a_list_of_its_own(self):
		memory = self.open()
		memory.set("view", "Poster wall")
		memory.openList(URL + "&unwatched=1")
		self.assertIsNone(memory.get("view"))

	def test_a_search_is_not_remembered(self):
		memory = self.open(URL + "&query=alien")
		memory.set("view", "Poster wall")
		self.assertEqual(memory.getLists(), {})

	def test_no_key_is_not_the_open_library(self):
		memory = self.open()
		memory.set("filter", "Unwatched", "")
		self.assertEqual(memory.getLists(), {})

	def test_forget(self):
		memory = self.open()
		memory.set("view", "Poster wall")
		memory.set("view", None)
		self.assertEqual(memory.getLists(), {})

	def test_switched_off(self):
		memory = self.open()
		memory.set("view", "Poster wall")
		config.plugins.dreamplex.rememberLibrary.value = False
		self.assertIsNone(memory.get("view"))

	def test_a_broken_file(self):
		for text in ("{", "[]", '{"%s": 5}' % LibraryMemory().getKey(URL)):
			self.write(LibraryMemory.FILE_NAME, text)
			memory = self.open()
			self.assertIsNone(memory.get("view"))
			memory.set("view", "List")
			self.assertEqual(memory.get("view"), "List")

	def test_the_oldest_goes_first(self):
		memory = self.open()
		for number in range(LibraryMemory.LIMIT + 5):
			memory.set("view", "List", str(number))
		self.assertEqual(len(memory.getLists()), LibraryMemory.LIMIT)
		self.assertNotIn("0", memory.getLists())


class TestThePicture(_Folder):

	def test_there_and_back(self):
		for name, text in (("policy", "bestfit\n"), ("policy2", "panscan\n"), ("policy_choices", "panscan letterbox bestfit nonlinear\n"), ("policy2_choices", "letterbox panscan\n")):
			self.write(name, text)
		picture = WholePicture()
		picture.FOLDER = self.folder
		picture.start()
		self.assertEqual((self.read("policy"), self.read("policy2")), ("panscan", "letterbox"))
		picture.stop()
		self.assertEqual((self.read("policy"), self.read("policy2")), ("bestfit", "panscan"))

	def test_a_receiver_without_them(self):
		picture = WholePicture()
		picture.FOLDER = os.path.join(self.folder, "none")
		picture.start()
		picture.stop()
		self.assertEqual(os.listdir(self.folder), [])


class TestWhereTheServerIs(unittest.TestCase):

	def test_the_address(self):
		for address, expected in (
			("http://192.168.1.2:32400/library", True), ("10.0.0.2:32400", True), ("https://192-168-1-2.0a1b.plex.direct:32400/x", True),
			("https://8-8-8-8.0a1b.plex.direct:32400", False), ("http://[fe80::1]:32400", True),
			("https://2001-4860-4860--8888.0a1b.plex.direct:32400", False), ("http://nas:32400", None), ("", None)):
			self.assertIs(isAtHome(address), expected, address)


if __name__ == "__main__":
	unittest.main()
