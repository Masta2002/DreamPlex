# -*- coding: utf-8 -*-
"""
DreamPlex Plugin by DonDavici, 2012
and jbleyel 2021

Original -> https://github.com/oe-alliance/DreamPlex
Fork -> https://github.com/oe-alliance/DreamPlex

DreamPlex Plugin is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 2 of the License, or
(at your option) any later version.

DreamPlex Plugin is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
"""
from xml.etree import ElementTree

from skin import colors, domScreens, loadSkin

from . import _  # _ is translation


class SkinLoader:
	"""Adds the screens of a DreamPlex skin to those of the box. The box keeps
	its own colors and panels: enigma2 has one list for all, and a "background"
	or "clockpanel" from here would show up in every screen of the box."""

	SIZES = {"HD": "1280,720", "FHD": "1920,1080", "WQHD": "2560,1440"}
	OWN_NAMES = ("DPS_", "DreamPlex")

	def __init__(self):
		self.screens = {}

	def isLoaded(self):
		"""False too when the box changed its skin without a restart, that empties the list."""
		return bool(self.screens) and all(domScreens.get(x) is y for x, y in self.screens.items())

	def load(self, path, skinResolution, boxResolution):
		for name, screen in self.screens.items():
			if domScreens.get(name) is screen:
				del domScreens[name]
		screensBefore, colorsBefore = dict(domScreens), dict(colors)
		loadSkin(path)
		self.screens = {x: y for x, y in domScreens.items() if screensBefore.get(x) is not y}
		root = ElementTree.parse(path).getroot()
		ownColors = {x.get("name"): x.get("value") for x in root.iter("color") if x.get("name") in colorsBefore}
		colors.update(colorsBefore)
		self.renamePanels(screensBefore)
		scaled = {x.get("name") for x in root.iter("screen") if x.get("resolution")}
		for name, screen in self.screens.items():
			self.useColors(screen[0], ownColors)
			self.translate(screen[0])
			if skinResolution != boxResolution and name.startswith("DPS_") and name not in scaled and skinResolution in self.SIZES:
				screen[0].set("resolution", self.SIZES[skinResolution])

	def renamePanels(self, screensBefore):
		names = {x: f"DreamPlex_{x}" for x in self.screens if not x.startswith(self.OWN_NAMES)}
		for old, new in names.items():
			screen = self.screens.pop(old)
			self.screens[new] = domScreens[new] = screen
			if old in screensBefore:
				domScreens[old] = screensBefore[old]
			else:
				del domScreens[old]
		for screen in self.screens.values():
			for panel in screen[0].iter("panel"):
				if panel.get("name") in names:
					panel.set("name", names[panel.get("name")])

	def useColors(self, screen, ownColors):
		for element in screen.iter():
			for name, value in element.items():
				if "Color" in name:
					element.set(name, ",".join(ownColors.get(x.strip(), x) for x in value.split(",")))

	def translate(self, screen):
		# enigma2 looks up the texts of a skin in its own catalogue only
		for label in screen.iter("eLabel"):
			text = label.get("text")
			if text:
				label.set("text", _(text))


skinLoader = SkinLoader()
