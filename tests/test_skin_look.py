# -*- coding: utf-8 -*-
"""The screens no skin has (wall, page of a title, photos, menu on the left)
take background, title, clock, font, colour and keys from the chosen skin."""
import os
import sys
import unittest
from unittest import mock
from xml.etree import ElementTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: E402

helpers.setup_environment()

import DreamPlex.DP_LibraryOrder as order  # noqa: E402
import DreamPlex.DP_MenuLeft as menu  # noqa: E402
import DreamPlex.DP_Photos as photos  # noqa: E402
import DreamPlex.DP_SkinLook as look  # noqa: E402
import DreamPlex.DP_Wall as wall  # noqa: E402

SKINS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "DreamPlex", "skins")


def useSkin(case, name):
	"""As the box has it after skinLoader.load()."""
	template = next(x for x in ElementTree.parse(os.path.join(SKINS, name, "skin.xml")).iter("screen") if x.get("name") == "DPS_SystemCheck")
	params = ElementTree.parse(os.path.join(SKINS, name, "params")).getroot()
	pictures = {x.get("name"): x.get("path") for x in params.findall("guiElement")}
	color, selected = [params.find("skinParams").get(x) for x in ("highlighted", "selected")]
	for patch in (
		mock.patch.dict(look.domScreens, {"DPS_SystemCheck": (template, "")}),
		mock.patch.object(look.skinLoader, "isLoaded", lambda: True),
		mock.patch.object(look, "getGuiElements", lambda: pictures),
		mock.patch.object(look, "getSkinHighlightedColor", lambda: color),
		mock.patch.object(look, "getSkinSelectedColor", lambda: selected)
	):
		patch.start()
		case.addCleanup(patch.stop)
	return template, pictures


def getScreens():
	made = wall.DPS_PosterWall.__new__(wall.DPS_PosterWall)
	made.columns, made.rows, made.width, made.height, made.areaHeight = made.getLayout()[1]
	covers = wall.DPS_CoverWall.__new__(wall.DPS_CoverWall)
	covers.columns, covers.rows, covers.width, covers.height, covers.areaHeight = covers.getLayout()[1]
	stage = wall.DPS_StageWall.__new__(wall.DPS_StageWall)
	stage.columns, stage.rows, stage.width, stage.height, stage.areaHeight = stage.getLayout()[1]
	return {
		"stage": stage.buildSkin(),
		"wall": made.buildSkin(),
		"covers": covers.buildSkin(),
		"details": wall.DPS_TitleDetails.__new__(wall.DPS_TitleDetails).buildSkin(),
		"order": order.DPS_LibraryOrder.__new__(order.DPS_LibraryOrder).buildSkin(),
		"photos": photos.DPS_Photos.__new__(photos.DPS_Photos).buildSkin(),
		"menu": menu.menuLeft.getSkin("DPS_ServerMenuLeft", True),
		"menuMain": menu.menuLeft.getSkin("DPS_MainMenuLeft", False)
	}


class TestEachSkin(unittest.TestCase):

	def test_it_is_used(self):
		for name in sorted(os.listdir(SKINS)):
			with self.subTest(name):
				template, pictures = useSkin(self, name)
				width, height = [int(x) for x in template.get("size").split(",")]
				for kind, xml in getScreens().items():
					root = ElementTree.fromstring(xml)
					self.assertEqual((root.get("size"), root.get("resolution")), (f"{width},{height}",) * 2)
					self.assertNotIn("System check", xml)
					hasPanel = any("TemplateBaseScreen" in x.get("name") for x in root.iter("panel"))
					self.assertEqual(len([x for x in root.iter("widget") if x.get("source") == "Title"]), 0 if hasPanel else 1, kind)
					if not kind.startswith("menu"):
						self.assertIn(pictures["key_red"], xml)
					for element in root:
						if element.get("position"):
							x, y = [int(value) for value in element.get("position").split(",")]
							w, h = [int(value) for value in element.get("size").split(",")]
							self.assertTrue(x >= 0 and y >= 0 and x + w <= width and y + h <= height, (kind, element.attrib))
				self.doCleanups()

	def test_font_and_colour(self):
		useSkin(self, "YouPlex-Blue_FHD")
		xml = getScreens()["wall"]
		self.assertIn("youvix", xml)
		self.assertIn("#001176ad", xml)
		self.assertNotIn("#00e69405", xml)
		self.doCleanups()
		useSkin(self, "Glass_FHD")
		self.assertIn("#0040c4d8", getScreens()["wall"])

	def test_the_menu_on_the_left_keeps_the_look_of_the_skin(self):
		own = []
		for name in sorted(os.listdir(SKINS)):
			with self.subTest(name):
				useSkin(self, name)
				screens = {x.get("name"): (x, "") for x in ElementTree.parse(os.path.join(SKINS, name, "skin.xml")).iter("screen")}
				with mock.patch.dict(look.domScreens, screens):
					for hasUser in (False, True):
						screen = menu.menuLeft.getOwnScreen(hasUser)
						if screen is None or menu.menuLeft.hasTv(screen):
							continue
						own.append(name)
						root = ElementTree.fromstring(menu.menuLeft.getSkin("DPS_Left", hasUser))
						names = [x.get("name") or x.get("source") for x in root.iter("widget") if x.get("render") != "Pixmap"]
						self.assertEqual((names.count("menu"), names.count("miniTv"), names.count("help")), (1, 1, 0 if hasUser else 1))
						self.assertEqual("heroTitle" in names and "btn_green" in names, hasUser)
						lists = [next(x for x in y.iter("widget") if x.get("render") == "Listbox") for y in (screen, root)]
						self.assertEqual(lists[0].attrib, lists[1].attrib)
				self.doCleanups()
		self.assertEqual(sorted({x.split("_")[0] for x in own}), ["BlackDon", "Blockbuster", "BlueLine", "Elegance", "Glass", "Modern", "Plexi", "Stream"])

	def test_the_bar_has_the_colour_of_the_skin(self):
		for selected, isGrey in (("#00af6f01", True), ("#00b00010", False), ("#001176ad", False)):
			with mock.patch.object(look.skinLook, "selected", selected):
				self.assertEqual(menu.menuLeft.getBar()[0] == "#0026292c", isGrey, selected)

	def test_a_menu_with_the_tv_starts_it(self):
		for name in sorted(os.listdir(SKINS)):
			skin, params = [ElementTree.parse(os.path.join(SKINS, name, x)).getroot() for x in ("skin.xml", "params")]
			for screen, key in (("DPS_MainMenu", "main_menu"), ("DPS_ServerMenu", "server_menu")):
				widget = next((x for x in skin.iter("screen") if x.get("name") == screen)).find("widget[@name='miniTv']")
				settings = next(x for x in params.iter("screen") if x.get("name") == key)
				self.assertEqual(settings.get("miniTv"), str(widget is not None), (name, key))
				if widget is not None:
					width = int(widget.get("size").split(",")[0])
					self.assertLessEqual(abs(width - int(settings.get("width"))), 2, (name, key))

	def test_no_half_line(self):
		size = mock.Mock()
		size.width.return_value, size.height.return_value = 1220, 100
		widget = mock.Mock()
		widget.instance.size.return_value = size
		for line, expected in ((28, [mock.call(1220, 84)]), (0, []), (120, [])):
			with mock.patch.object(look, "fontRenderClass", create=True) as fonts, mock.patch.object(look, "eSize") as newSize, mock.patch.object(look, "getDesktop") as desktop, mock.patch.object(look, "gFont"):
				desktop.return_value.size.return_value.height.return_value = 1080
				fonts.getInstance.return_value.getLineHeight.return_value = line
				look.skinLook.showWholeLines(widget, 20)
				self.assertEqual(newSize.mock_calls, expected)

	def test_without_a_skin(self):
		for xml in getScreens().values():
			self.assertEqual(ElementTree.fromstring(xml).get("size"), "1280,720")


if __name__ == "__main__":
	unittest.main()
