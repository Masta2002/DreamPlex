# -*- coding: utf-8 -*-
"""The skins are drawn for 1920x1080 only, the plugin makes them fit the box."""

import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock
from xml.etree import ElementTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: E402

helpers.setup_environment()

from DreamPlex import DP_SkinScaler  # noqa: E402

SKINS = os.path.join(helpers.REPO_ROOT, "src", "DreamPlex", "skins")
BOX = "/usr/lib/enigma2/python/Plugins/Extensions/DreamPlex/skins"
SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="30" height="40" viewBox="0 0 30 40"><rect width="30" height="40"/></svg>'

try:
	from PIL import Image
except ImportError:
	Image = None


class ScalerTest(unittest.TestCase):
	def setUp(self):
		self.root = tempfile.mkdtemp().replace("\\", "/").partition(":")[2] or tempfile.mkdtemp()  # no colon in a path of a skin
		self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
		patch = mock.patch.object(DP_SkinScaler.SkinScaler, "FOLDER", f"{self.root}/copy")
		patch.start()
		self.addCleanup(patch.stop)
		self.scaler = DP_SkinScaler.SkinScaler()

	def write(self, name, content):
		path = f"{self.root}/{name}"
		os.makedirs(os.path.dirname(path), exist_ok=True)
		with open(path, "w", encoding="utf-8") as handle:
			handle.write(content)
		return path

	def read(self, path):
		with open(path, encoding="utf-8") as handle:
			return handle.read()

	def makeSkin(self, body, params="", resolution="FHD", name="Own"):
		return self.write(f"{name}/skin.xml", f"<skin>{body}</skin>"), self.write(f"{name}/params", f'<xml><skinParams resolution="{resolution}" />{params}</xml>')

	def getScreen(self, files):
		return ElementTree.parse(files[0]).getroot().find("screen")


class TestTheNumbers(ScalerTest):
	def testNothingToDo(self):
		for resolution, box in (("FHD", "FHD"), ("8K", "FHD")):
			files = self.makeSkin("", resolution=resolution)
			self.assertEqual(self.scaler.getFiles(files, box), files)
		self.assertEqual(self.scaler.getFiles(("/gone/skin.xml", "/gone/params"), "HD"), ("/gone/skin.xml", "/gone/params"))

	def testPositionsAndFonts(self):
		files = self.makeSkin("""<screen name="DPS_A" position="0,0" size="1920,1080">
			<widget name="a" position="center,30" size="300,60" font="OpenSans; 30" itemHeight="45" shadowOffset="-3,-3" borderWidth="3" />
			<widget source="b" position="30,center" size="300,60"><convert type="TemplatedMultiContent">{"template": [MultiContentEntryText(pos = (30, 0), size=(300, 60))], "fonts": [gFont("OpenSans", 30)], "itemHeight": 60}</convert></widget>
		</screen>""")
		screen = self.getScreen(self.scaler.getFiles(files, "WQHD"))
		self.assertEqual((screen.get("size"), screen.get("resolution")), ("2560,1440", "2560,1440"))
		self.assertEqual(dict(screen[0].items()), {"name": "a", "position": "center,40", "size": "400,80", "font": "OpenSans; 40", "itemHeight": "60", "shadowOffset": "-4,-4", "borderWidth": "3"})
		self.assertEqual(screen[1].get("position"), "40,center")
		self.assertEqual(screen[1][0].text, '{"template": [MultiContentEntryText(pos = (40, 0), size=(400, 80))], "fonts": [gFont("OpenSans", 40)], "itemHeight": 80}')
		screen = self.getScreen(self.scaler.getFiles(files, "HD"))
		self.assertEqual((screen.get("size"), screen[0].get("size")), ("1280,720", "200,40"))

	def testParams(self):
		files = self.makeSkin("", '<movieView itemsPerPage="15" apiLevel="1" posterHeight="300" backdropWidth="900"><element xCoord="30" yCoord="60" /></movieView>')
		root = ElementTree.parse(self.scaler.getFiles(files, "HD")[1]).getroot()
		self.assertEqual(root[0].get("resolution"), "HD")
		self.assertEqual(dict(root[1].items()), {"itemsPerPage": "15", "apiLevel": "1", "posterHeight": "200", "backdropWidth": "600"})
		self.assertEqual(dict(root[1][0].items()), {"xCoord": "20", "yCoord": "40"})

	def testASkinOfTheBoxWithoutParams(self):
		"""It is drawn for the box, only what it takes from another skin is scaled."""
		skin, x = self.makeSkin('<screen name="DPS_A" size="1280,720" />', name="Metrix")
		files = self.scaler.getFiles((skin, self.makeSkin("", '<a posterHeight="300" />')[1]), "HD")
		self.assertEqual(files[0], skin)
		self.assertIn('posterHeight="200"', self.read(files[1]))

	def testItIsMadeOnce(self):
		files = self.makeSkin('<screen name="DPS_A" size="300,300" />')
		copy = self.scaler.getFiles(files, "HD")
		with mock.patch.object(self.scaler, "scaleSkin", side_effect=AssertionError):
			self.assertEqual(self.scaler.getFiles(files, "HD"), copy)
		self.makeSkin('<screen name="DPS_A" size="600,600" />')
		os.utime(files[0], (1, 1))
		self.assertEqual(self.getScreen(self.scaler.getFiles(files, "HD")).get("size"), "400,400")

	def testOnlyTheLastOneIsKept(self):
		self.scaler.getFiles(self.makeSkin("", name="First"), "HD")
		self.scaler.getFiles(self.makeSkin("", name="Second"), "HD")
		self.assertEqual(os.listdir(f"{self.root}/copy"), ["Second_HD"])

	def testTheMemoryIsFull(self):
		files = self.makeSkin("")
		with mock.patch.object(DP_SkinScaler, "makedirs", side_effect=OSError("full")):
			self.assertEqual(self.scaler.getFiles(files, "HD"), files)


class TestThePictures(ScalerTest):
	def testSvg(self):
		picture = self.write("key.svg", SVG)
		files = self.scaler.getFiles(self.makeSkin(f'<screen name="DPS_A"><ePixmap pixmap="{picture}" /></screen>', f'<guiElement path="{picture}" />'), "WQHD")
		copy = self.getScreen(files)[0].get("pixmap")
		self.assertIn(' width="40" height="53" viewBox="0 0 30 40"><rect width="30" height="40"', self.read(copy))
		self.assertIn(f'path="{copy}"', self.read(files[1]))

	def testABoxSkinThatEnlargesEverySvg(self):
		picture = self.write("key.svg", SVG)
		with mock.patch.object(DP_SkinScaler, "parameters", {"AutoscaleSVG": "1"}):  # enigma2 makes it 1.5 times as large
			files = self.scaler.getFiles(self.makeSkin(f'<screen name="DPS_A"><ePixmap pixmap="{picture}" /></screen>'), "FHD")
		self.assertIn(' width="20" height="26.6667"', self.read(self.getScreen(files)[0].get("pixmap")))

	@unittest.skipIf(Image is None, "without Pillow")
	def testPng(self):
		small, large, dot = (f"{self.root}/{x}.png" for x in ("small", "large", "dot"))
		for path, size in ((small, (30, 60)), (large, (1920, 1080)), (dot, (1, 1))):
			Image.new("P", size).save(path)
		screen = self.getScreen(self.scaler.getFiles(self.makeSkin(f'<screen name="DPS_A"><ePixmap pixmap="{small}" /><ePixmap pixmap="{large}" /><widget pixmaps="{small},{dot}" /><widget selectionPixmap="{small}" /><widget pointer="{small}:30,0" /></screen>'), "HD"))
		copy = screen[0].get("pixmap")
		with Image.open(copy) as image:
			self.assertEqual(image.size, (20, 40))
		self.assertIsNone(screen[0].get("scale"))
		self.assertEqual((screen[1].get("pixmap"), screen[1].get("scale")), (large, "1"))
		names = screen[2].get("pixmaps").split(",")
		self.assertEqual(names[0], copy)
		with Image.open(names[1]) as image:
			self.assertEqual(image.size, (1, 1))
		self.assertEqual(screen[3].get("selectionPixmap"), copy)
		self.assertEqual(screen[4].get("pointer"), f"{copy}:20,0")

	def testWithoutPillow(self):
		picture = self.write("a.png", "x")
		with mock.patch.dict(sys.modules, {"PIL": None}):
			screen = self.getScreen(self.scaler.getFiles(self.makeSkin(f'<screen name="DPS_A"><ePixmap pixmap="{picture}" /><widget selectionPixmap="{picture}" /></screen>'), "HD"))
		self.assertEqual((screen[0].get("pixmap"), screen[0].get("scale")), (picture, "1"))
		self.assertEqual((screen[1].get("selectionPixmap"), screen[1].get("scale")), (picture, None))


class TestTheSkinsOfThePackage(ScalerTest):
	def setUp(self):
		super().setUp()
		real = self.scaler.read

		def isPicture(path):
			return os.path.isfile(path.replace(BOX, SKINS))

		for owner, name, value in ((self.scaler, "read", lambda x: real(x.replace(BOX, SKINS))), (DP_SkinScaler, "isfile", isPicture), (self.scaler, "scalePicture", lambda *x: True)):
			patch = mock.patch.object(owner, name, value)
			patch.start()
			self.addCleanup(patch.stop)

	def testAllSizes(self):
		for name in sorted(os.listdir(SKINS)):
			self.assertTrue(name.endswith("_FHD"), "one size of each is enough")
			files = tuple(os.path.join(SKINS, name, x) for x in ("skin.xml", "params"))
			before = list(ElementTree.parse(files[0]).getroot().iter())
			for resolution, size in (("HD", "1280,720"), ("WQHD", "2560,1440")):
				copy = self.scaler.getFiles(files, resolution)
				self.assertNotEqual(copy, files)
				root = ElementTree.parse(copy[0]).getroot()
				after = list(root.iter())
				self.assertEqual(len(before), len(after))
				for old, new in zip(before, after):
					self.assertEqual("center" in old.get("position", ""), "center" in new.get("position", ""))
					if old.get("size", "").replace(" ", "") == "1920,1080":
						self.assertEqual(new.get("size"), size)
				for screen in root.iter("screen"):
					if screen.get("name").startswith("DPS_"):
						self.assertEqual(screen.get("resolution"), size, "a box skin in another size would have it scaled once more")
				params = self.read(copy[1])
				ElementTree.fromstring(params)
				self.assertIn(f'resolution="{resolution}"', params)
				self.assertEqual(re.findall(r'"(/usr/lib/[^"]*/skins/[^"]*)"', self.read(copy[0]) + params), [], "a picture that kept its size")

	def testTheSvgFilesHaveASize(self):
		"""in the order the scaler looks for, and only what nanosvg draws"""
		for folder, x, names in os.walk(SKINS):
			for name in (x for x in names if x.endswith(".svg")):
				content = self.read(os.path.join(folder, name))
				self.assertIsNotNone(self.scaler.SVG_SIZE.search(content), name)
				self.assertLessEqual({x.tag.rpartition("}")[2] for x in ElementTree.fromstring(content).iter()}, {"svg", "g", "defs", "linearGradient", "stop", "rect", "circle", "polygon", "path"}, name)


if __name__ == "__main__":
	unittest.main()
