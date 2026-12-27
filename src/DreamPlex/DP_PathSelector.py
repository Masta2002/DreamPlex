"""
DreamPlex Plugin by DonDavici, 2012
and jbleyel 2021

Original -> https://github.com/oe-alliance/DreamPlex
Fork -> https://github.com/oe-alliance/DreamPlex

Some of the code is from other plugins:
all credits to the coders :-)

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
from Components.ActionMap import ActionMap
from Components.FileList import FileList
from Components.Label import Label
from Components.Pixmap import Pixmap
from Screens.Screen import Screen

from . import _
from .DP_KeyStrip import ShowsKeys
from .DP_ViewFactory import getGuiElements
from .DPH_ScreenHelper import DPH_PlexScreen


class DPS_PathSelector(ShowsKeys, Screen, DPH_PlexScreen):
	def __init__(self, session, initDir, myType):
		Screen.__init__(self, session)
		self.initKeys()

		self.guiElements = getGuiElements()

		self.myType = myType
		inhibitDirs = ["/bin", "/boot", "/dev", "/etc", "/lib", "/proc", "/sbin", "/sys", "/usr", "/var"]
		self["filelist"] = FileList(initDir, showFiles=False, inhibitMounts=[], inhibitDirs=inhibitDirs)
		self.target = initDir  # what is shown is what the green key takes
		self["target"] = Label(initDir)
		self["actions"] = ActionMap(["WizardActions", "DirectionActions", "ColorActions", "EPGSelectActions"],
		{
			"back": self.cancel,
			"left": self.left,
			"right": self.right,
			"up": self.up,
			"down": self.down,
			"ok": self.ok,
			"green": self.green,
			"red": self.cancel

		}, -1)

		self["targetText"] = Label()

		self["btn_red"] = Pixmap()
		self["btn_redText"] = Label()

		self["btn_green"] = Pixmap()
		self["btn_greenText"] = Label()

		self.onLayoutFinish.append(self.finishLayout)

	def finishLayout(self):
		# first we set the pics for buttons
		self.setColorFunctionIcons()

		self["btn_redText"].setText(_("Cancel"))

		self["btn_greenText"].setText(_("Ok"))

		self["targetText"].setText(_("Target: "))

		self.setTitle(_("Path selector"))

	def cancel(self):
		self.close(None, self.myType)

	def green(self):
		self.close(self.target, self.myType)

	def up(self):
		self["filelist"].up()
		self.updateTarget()

	def down(self):
		self["filelist"].down()
		self.updateTarget()

	def left(self):
		self["filelist"].pageUp()
		self.updateTarget()

	def right(self):
		self["filelist"].pageDown()
		self.updateTarget()

	def ok(self):
		if self["filelist"].canDescent():
			self["filelist"].descent()
			self.updateTarget()

	def updateTarget(self):
		selection = self["filelist"].getSelection()  # None in an empty list
		self.target = selection[0] if selection else None
		self["target"].setText(_("Invalid Location") if self.target is None else self.target)
