# -*- coding: utf-8 -*-
"""3D films are found by the name of the file."""
import os
import shutil
import tempfile
import unittest

try:
	from tests import helpers
except ImportError:  # direct invocation from the tests directory
	import helpers

helpers.setup_environment()

from DreamPlex.DP_ThreeD import ThreeD


def film(name):
	return {"mediaDataArr": [{"Parts": [{"file": name}]}]}


class TestTheName(unittest.TestCase):

	def test_the_kind(self):
		for name, mode in (
			("/m/Film.2013.1080p.3D.HSBS.mkv", "sbs"), ("/m/Film (2013) 3D-HSBS.mkv", "sbs"), ("/m/Film.3D.Half-SBS.x264.mkv", "sbs"), ("/m/Film.3D.mkv", "sbs"),
			("/m/Film.2013.3D.HOU.mkv", "tab"), ("/m/Film 3D H-OU.mkv", "tab"), ("/m/Film.3D.Half-OU.mkv", "tab"), ("/m/Film.3D.TAB.mkv", "tab"), ("D:\\m\\Film 3D top and bottom.mkv", "tab"), ("/m/Film.HTAB.mkv", "tab"),
			("/m/Shout.mkv", "off"), ("/m/Fourth.Kind.mkv", "off"), ("/m/Hou.mkv", "off"), ("/m/Table.mkv", "off"), ("/m/Tab.mkv", "off"), ("/m/Running.Man.E10.SBS.mkv", "off"), ("/m/Film.Half-SBS.mkv", "sbs"), ("/m/Film.mkv", "off"), ("/m/3D Filme/Film.mkv", "off"), ("", "off")):
			self.assertEqual(ThreeD().getMode(film(name)), mode, name)

	def test_without_files(self):
		self.assertEqual(ThreeD().getMode({}), "off")
		self.assertEqual(ThreeD().getMode({"mediaDataArr": [{"Parts": []}]}), "off")


class TestTheReceiver(unittest.TestCase):

	def setUp(self):
		folder = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, folder)
		self.path, self.choices = os.path.join(folder, "3dmode"), os.path.join(folder, "3dmode_choices")
		self.threeD = ThreeD()
		self.threeD.PATHS = ((self.path, self.choices),)

	def put(self, path, text):
		with open(path, "w") as handle:
			handle.write(text)

	def test_there_and_back(self):
		self.put(self.path, "off\n")
		self.put(self.choices, "off sbs tab auto\n")
		self.threeD.set("tab")
		self.threeD.set("sbs")
		self.assertEqual(self.threeD.read(self.path), "sbs")
		self.threeD.restore()
		self.assertEqual(self.threeD.read(self.path), "off")

	def test_a_mode_it_does_not_know(self):
		self.put(self.path, "off\n")
		self.put(self.choices, "off sbs\n")
		self.threeD.set("tab")
		self.assertEqual(self.threeD.read(self.path), "off")

	def test_without_3d(self):
		self.assertEqual(self.threeD.getModes(), [])
		self.threeD.set("sbs")
		self.threeD.restore()
		self.assertFalse(os.path.exists(self.path))


if __name__ == "__main__":
	unittest.main()
