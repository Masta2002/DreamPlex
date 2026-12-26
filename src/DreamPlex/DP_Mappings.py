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
from Components.config import config
from Components.Pixmap import Pixmap
from Components.Label import Label

from Screens.ChoiceBox import ChoiceBox
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from Screens.VirtualKeyBoard import VirtualKeyBoard

from .__common__ import printl2 as printl, checkXmlFile, getXmlContent, writeXmlContent
from . import _  # _ is translation

from .DP_PathSelector import DPS_PathSelector
from .DPH_ScreenHelper import DPH_RowList
from .DP_ViewFactory import getGuiElements

from xml.etree import ElementTree as etree


class DPS_Mappings(Screen):

	remotePath = None
	localPath = None

	def __init__(self, session, serverID, serverpaths):
		Screen.__init__(self, session)
		self["actions"] = ActionMap(["ColorActions", "SetupActions"],
		{
		"cancel": self.cancel,
		"red": self.redKey,
		"green": self.greenKey,
		}, -1)

		self.guiElements = getGuiElements()
		self.serverpaths = serverpaths
		self.choice = None

		self.location = f"{config.plugins.dreamplex.configfolderpath.value}mountMappings"

		checkXmlFile(self.location)

		tree = getXmlContent(self.location)

		if tree is not None:
			self["content"] = DPS_MappingsEntryList([], serverID, tree)
			self.updateList()
			self.error = False
		else:
			self.error = True

		self["Title"] = Label(_("Mappings"))

		self["btn_red"] = Pixmap()
		self["btn_redText"] = Label()

		self["btn_green"] = Pixmap()
		self["btn_greenText"] = Label()

		self.onShown.append(self.finishLayout)

	def finishLayout(self):
		self["btn_red"].instance.setPixmapFromFile(self.guiElements["key_red"])
		self["btn_redText"].setText(_("Delete Entry"))

		self["btn_green"].instance.setPixmapFromFile(self.guiElements["key_green"])
		self["btn_greenText"].setText(_("Add Entry"))

		if self.error:
			self.session.open(MessageBox, _("Something went wrong while opening mappings xml!"), MessageBox.TYPE_INFO)
			self.close()

	def updateList(self):
		self["content"].buildList()

	def cancel(self):
		self.close(False, self.session)

	def greenKey(self):
		self.choice = None
		indexCount = 0
		functionList = []
		for serverpaths in self.serverpaths:
			functionList.append((serverpaths, serverpaths, indexCount, ))
			indexCount += 1

		self.session.openWithCallback(self.setSelectedRemotePath, ChoiceBox, title=_("Select plex folder"), list=functionList)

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
				self.session.openWithCallback(self.setRemotePathCallback, VirtualKeyBoard, title=(_("Enter your remote path segment here:")), text="C:\\Videos or /volume1/videos or \\\\SERVER\\Videos\\")
		else:
			self.session.open(MessageBox, _("Adding new mapping was not completed"), MessageBox.TYPE_INFO)
			self.close()

	def setRemotePathCallback(self, callback=None):
		if callback is not None and len(callback):
			printl(f"remotePath: {callback}", self, "D")
			self.remotePath = str(callback)

			self["content"].addNewMapping(self.remotePath, self.localPath)
		else:
			self.session.open(MessageBox, _("Adding new mapping was not completed"), MessageBox.TYPE_INFO)

		self.close()

	def redKey(self):
		content = self["content"].getCurrent()
		if content is not None:
			currentId = content[0].get("id")
			printl(f"currentId: {currentId}", self, "D")

			self["content"].deleteSelectedMapping(currentId)
		self.close()


class DPS_MappingsEntryList(DPH_RowList):

	lastMappingId = 0  # we use this to find the next id if we add a new element
	location = None

	def __init__(self, menuList, serverID, tree, enableWrapAround=True):
		self.serverID = serverID
		self.tree = tree
		DPH_RowList.__init__(self, menuList, enableWrapAround)

		self.location = f"{config.plugins.dreamplex.configfolderpath.value}mountMappings"

	def buildList(self):
		self.list = []

		printl(f"serverID: {self.serverID}", self, "D")
		for server in self.tree.findall("server"):
			printl(f"servername: {server.get('id')}", self, "D")
			if str(server.get('id')) == str(self.serverID):

				for mapping in server.findall('mapping'):
					self.lastMappingId = mapping.attrib.get("id")
					remotePathPart = mapping.attrib.get("remotePathPart")
					localPathPart = mapping.attrib.get("localPathPart")
					printl(f"self.lastMappingId: {self.lastMappingId}", self, "D")
					printl(f"remotePathPart: {remotePathPart}", self, "D")
					printl(f"localPathPart: {localPathPart}", self, "D")

					self.list.append(self.getRow(mapping, (5, 80, str(self.lastMappingId)), (90, 520, str(localPathPart)), (620, 560, str(remotePathPart))))

		self.l.setList(self.list)
		self.moveToIndex(0)

	def deleteSelectedMapping(self, mappingId):
		tree = getXmlContent(self.location)
		printl(f"serverID: {self.serverID}", self, "D")
		for server in tree.findall("server"):
			printl(f"servername: {server.get('id')}", self, "D")
			if str(server.get('id')) == str(self.serverID):

				for mapping in server.findall('mapping'):
					printl(f"mapping: {mapping.get('id')}", self, "D")
					if str(mapping.get('id')) == str(mappingId):
						server.remove(mapping)
						writeXmlContent(tree, self.location)

	def addNewMapping(self, remotePath, localPath):
		tree = getXmlContent(self.location)

		newId = int(self.lastMappingId) + 1

		printl(f"newId: {newId}", self, "D")
		printl(f"remotePath: {remotePath}", self, "D")
		printl(f"localPath: {localPath}", self, "D")

		existingServer = False

		for server in tree.findall("server"):
			printl(f"servername: {server.get('id')}", self, "D")
			if str(server.get('id')) == str(self.serverID):
				existingServer = True

				etree.SubElement(server, "mapping", {"id": str(newId), "remotePathPart": remotePath, "localPathPart": localPath})
				writeXmlContent(tree, self.location)

		if not existingServer:  # this server has no node in the xml
			printl("expanding server list", self, "D")
			etree.SubElement(tree, "server", {"id": str(self.serverID)})
			writeXmlContent(tree, self.location)

			# now lets go through the xml again to add the mapping to the server
			self.addNewMapping(remotePath, localPath)
