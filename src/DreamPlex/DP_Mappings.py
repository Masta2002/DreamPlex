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
from Components.Label import Label
from Components.Pixmap import Pixmap
from Screens.ChoiceBox import ChoiceBox
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from Screens.VirtualKeyBoard import VirtualKeyBoard

from . import _
from .DP_KeyStrip import ShowsKeys
from .DP_PathSelector import DPS_PathSelector
from .DP_ViewFactory import getGuiElements
from .DPH_Common import getXmlContent, printl2 as printl
from .DPH_ScreenHelper import DPH_PlexScreen, DPH_StoredRows


class DPS_Mappings(ShowsKeys, Screen, DPH_PlexScreen):

	remotePath = None
	localPath = None

	footerKeys = ("exit", )

	def __init__(self, session, serverID, serverpaths):
		Screen.__init__(self, session)
		self.initKeys()
		self["actions"] = ActionMap(["ColorActions", "SetupActions"],
		{
		"cancel": self.cancel,
		"red": self.redKey,
		"green": self.greenKey,
		}, -1)

		self.guiElements = getGuiElements()
		self.serverpaths = serverpaths
		self.choice = None

		tree = getXmlContent(DPS_MappingsEntryList.getLocation())

		if tree is not None:
			self["content"] = DPS_MappingsEntryList([], serverID, tree)
			self.updateList()
			self.error = False
		else:
			self.error = True

		self.setTitle(_("Mappings"))

		self["btn_red"] = Pixmap()
		self["btn_redText"] = Label()

		self["btn_green"] = Pixmap()
		self["btn_greenText"] = Label()

		self.onLayoutFinish.append(self.finishLayout)
		self.onFirstExecBegin.append(self.leaveAfterError)

	def finishLayout(self):
		self.setColorFunctionIcons()
		self["btn_redText"].setText(_("Delete Entry"))
		self["btn_greenText"].setText(_("Add Entry"))

	def leaveAfterError(self):
		if self.error:
			self.showProblem(_("Something went wrong while opening mappings xml!"))

	def showProblem(self, text):
		self.session.openWithCallback(lambda *x: self.close(), MessageBox, text, MessageBox.TYPE_INFO)

	def updateList(self):
		self["content"].buildList()

	def cancel(self):
		self.close(False, self.session)

	def greenKey(self):
		self.choice = None
		if self.serverpaths:
			self.session.openWithCallback(self.setSelectedRemotePath, ChoiceBox, title=_("Select the folder of the server"), list=[(x, x) for x in self.serverpaths])
		else:  # plex.tv, or nobody answered: it is typed later
			self.setSelectedRemotePath()

	def setSelectedRemotePath(self, choice=None):
		if choice:
			self.choice = choice[1]
		self.session.openWithCallback(self.setLocalPathCallback, DPS_PathSelector, "/", "mapping")

	def setLocalPathCallback(self, callback=None, myType=None):
		printl(f"myType: {myType}", self, "S")
		printl(f"choice: {self.choice}", self, "S")

		if callback is not None and len(callback):
			printl(f"localPath: {callback}", self, "D")
			self.localPath = str(callback)
			if self.choice:
				self.setRemotePathCallback(self.choice)
			else:
				self.session.openWithCallback(self.setRemotePathCallback, VirtualKeyBoard, title=_("Folder on the server, e.g. %s") % "C:\\Videos\\ | /volume1/videos/ | \\\\SERVER\\Videos\\", text="")
		else:
			self.showProblem(_("Adding new mapping was not completed"))

	def setRemotePathCallback(self, callback=None):
		if callback is not None and len(callback):
			printl(f"remotePath: {callback}", self, "D")
			self.remotePath = str(callback)

			self.save(lambda: self["content"].addNewMapping(self.remotePath, self.localPath))
		else:
			self.showProblem(_("Adding new mapping was not completed"))

	def save(self, change):
		try:
			change()
			self.close()
		except OSError as error:  # the disk is full, or missing
			self.showProblem(str(error))

	def redKey(self):
		content = self["content"].getCurrent()
		if content is not None:
			currentId = content[0].get("id")
			printl(f"currentId: {currentId}", self, "D")

			self.save(lambda: self["content"].deleteSelectedMapping(currentId))
		else:
			self.close()


class DPS_MappingsEntryList(DPH_StoredRows):

	FILE, ROW = "mountMappings", "mapping"

	def getColumns(self, element):
		return (5, 80, element.get("id")), (90, 520, element.get("localPathPart")), (620, 560, element.get("remotePathPart"))

	def deleteSelectedMapping(self, mappingId):
		self.change(mappingId)

	def addNewMapping(self, remotePath, localPath):
		self.change(None, {"remotePathPart": remotePath, "localPathPart": localPath})
