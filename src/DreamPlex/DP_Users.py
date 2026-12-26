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

from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from Screens.VirtualKeyBoard import VirtualKeyBoard

from .__common__ import printl2 as printl, runInThread, checkXmlFile, getXmlContent, writeXmlContent
from . import _  # _ is translation

from .DPH_ScreenHelper import DPH_RowList
from .DP_ViewFactory import getGuiElements

from xml.etree import ElementTree as etree


class DPS_Users(Screen):

	editMode = False

	# the user that waits for plex.tv. In the class: a closed screen has no
	# attributes of its own any more, and that answer finds this one
	userRequest = None

	def __init__(self, session, serverID, plexInstance):
		Screen.__init__(self, session)
		self["actions"] = ActionMap(["ColorActions", "SetupActions"],
		{
		"cancel": self.cancel,
		"red": self.redKey,
		"green": self.greenKey,
		"yellow": self.yellowKey,
		}, -1)

		self.guiElements = getGuiElements()
		self.plexInstance = plexInstance

		self.location = f"{config.plugins.dreamplex.configfolderpath.value}homeUsers"

		checkXmlFile(self.location)

		tree = getXmlContent(self.location)

		if tree is not None:
			self["content"] = DPS_UsersEntryList([], serverID, tree)
			self.updateList()
			self.error = False
		else:
			self.error = True

		self["Title"] = Label(_("Home Users"))

		self["btn_red"] = Pixmap()
		self["btn_redText"] = Label()

		self["btn_green"] = Pixmap()
		self["btn_greenText"] = Label()

		self["btn_yellow"] = Pixmap()
		self["btn_yellowText"] = Label()

		self.onShown.append(self.finishLayout)

	def finishLayout(self):
		self["btn_red"].instance.setPixmapFromFile(self.guiElements["key_red"])
		self["btn_redText"].setText(_("Delete User"))

		self["btn_green"].instance.setPixmapFromFile(self.guiElements["key_green"])
		self["btn_greenText"].setText(_("Add User"))

		self["btn_yellow"].instance.setPixmapFromFile(self.guiElements["key_yellow"])
		self["btn_yellowText"].setText(_("Edit User"))

		if self.error:
			self.session.open(MessageBox, _("Something went wrong while opening users xml!"), MessageBox.TYPE_INFO)
			self.close()

	def updateList(self):
		self["content"].buildList()

	def cancel(self):
		self.close(False, self.session)

	def greenKey(self):
		if self.userRequest is not None:
			printl("still asking for the last one, leaving ...", self, "D")
			return

		# an edit that came to nothing leaves this on, and the user that is
		# selected would go when the new one comes
		self.editMode = False

		self.session.openWithCallback(self.setUsernameCallback, VirtualKeyBoard, title=(_("Enter the username here:")), text="")

	def yellowKey(self):
		if self.userRequest is not None:
			printl("still asking for the last one, leaving ...", self, "D")
			return

		content = self["content"].getCurrent()
		if content is None:
			# nobody in the list, and the selection of an empty one is None
			printl("nobody to edit, leaving ...", self, "D")
			return

		currentName = content[0].get("username")
		self.editMode = True

		self.session.openWithCallback(self.setUsernameCallback, VirtualKeyBoard, title=(_("Enter the username here:")), text=currentName)

	def setUsernameCallback(self, callback=None, myType=None):
		printl(f"myType: {myType}", self, "S")

		if callback is not None and len(callback):
			printl(f"username: {callback}", self, "D")
			self.username = str(callback)

			if self.editMode:
				content = self["content"].getCurrent()
				currentPin = content[0].get("pin") or ""
			else:
				currentPin = ""
			self.session.openWithCallback(self.setPinCallback, VirtualKeyBoard, title=(_("Enter the pin here:")), text=currentPin)
		else:
			self.abortUserConfiguration()

	def setPinCallback(self, callback=None):
		if callback is not None:
			self.pin = str(callback)

			plexInstance, username, pin = self.plexInstance, self.username, self.pin

			# the one to replace. The selection can move while we wait
			replacedId = self["content"].getCurrent()[0].get("id") if self.editMode else None
			self.userRequest = request = object()

			# two requests to plex.tv, which may be out of reach: off the main
			# loop
			def work():
				xmlResponse = plexInstance.getHomeUsersFromPlex()
				if xmlResponse is False:
					return None, plexInstance.getLastErrorMessage()

				for user in xmlResponse.findall('User'):
					if user.get("title") == username:
						xmlResponse = plexInstance.switchHomeUser(user.get("id"), pin)
						if xmlResponse is False:
							return None, plexInstance.getLastErrorMessage()

						entryData = (dict(xmlResponse.items()))
						return (entryData["authenticationToken"], entryData["id"]), None

				return None, _("The user was not found!")

			def onDone(result, error):
				self.onUserAsked(request, replacedId, result, error)

			self["btn_greenText"].setText(_("Loading..."))
			runInThread(work, onDone, screen=self)

		else:
			self.abortUserConfiguration()

	def onUserAsked(self, request, replacedId, result, error):
		if request is not self.userRequest:
			printl("screen closed meanwhile, leaving ...", self, "D")
			return

		self.userRequest = None
		self["btn_greenText"].setText(_("Add User"))

		if error is not None:
			# one of these: an answer of plex.tv without a user in it
			printl(f"error while asking for the user: {repr(error)}", self, "E")
			self.abortUserConfiguration()
		else:
			user, message = result

			if user is None:
				self.session.open(MessageBox, message, MessageBox.TYPE_INFO)
			else:
				self.authenticationToken, self.myId = user
				self.finishUserEntry(replacedId)

	def abortUserConfiguration(self):
		self.session.open(MessageBox, _("Adding new user was not completed"), MessageBox.TYPE_INFO)

	def finishUserEntry(self, replacedId):
		self.session.open(MessageBox, _("Confirmed User from Plex was configured!"), MessageBox.TYPE_INFO)

		if replacedId is not None:
			self["content"].deleteSelectedUser(replacedId)

		self["content"].addNewUser(self.username, self.pin, self.authenticationToken, self.myId)
		self["content"].reload()

		self.editMode = False

	def redKey(self):
		content = self["content"].getCurrent()
		if content is not None:
			currentId = content[0].get("id")
			printl(f"currentId: {currentId}", self, "D")

			self["content"].deleteSelectedUser(currentId)
		self.close()


class DPS_UsersEntryList(DPH_RowList):

	lastMappingId = 0  # we use this to find the next id if we add a new element
	location = None

	def __init__(self, menuList, serverID, tree, enableWrapAround=True):
		self.serverID = serverID
		self.tree = tree

		DPH_RowList.__init__(self, menuList, enableWrapAround)

		self.location = f"{config.plugins.dreamplex.configfolderpath.value}homeUsers"

	def buildList(self):
		self.list = []

		homeUsersFromServer = self.getHomeUsersFromServer()
		if homeUsersFromServer is not None:
			for user in homeUsersFromServer.findall('user'):
				self.lastUserId = user.attrib.get("id")
				username = user.attrib.get("username")
				pin = user.attrib.get("pin")
				printl(f"self.lastUserId: {self.lastUserId}", self, "D")
				printl(f"username: {username}", self, "D")

				self.list.append(self.getRow(user, (5, 80, str(self.lastUserId)), (90, 520, str(username)), (620, 560, "*" * len(pin or ""))))

			self.l.setList(self.list)
			self.moveToIndex(0)
		else:
			pass

	def reload(self):
		self.tree = getXmlContent(self.location)
		self.buildList()

	def getHomeUsersFromServer(self):
		printl(f"serverID: {self.serverID}", self, "D")
		for server in self.tree.findall("server"):
			printl(f"servername: {server.get('id')}", self, "D")
			if str(server.get('id')) == str(self.serverID):
				return server

		return None

	def deleteSelectedUser(self, userId):
		tree = getXmlContent(self.location)
		printl(f"serverID: {self.serverID}", self, "D")
		for server in tree.findall("server"):
			printl(f"servername: {server.get('id')}", self, "D")
			if str(server.get('id')) == str(self.serverID):

				for user in server.findall('user'):
					printl(f"user: {user.get('id')}", self, "D")
					if str(user.get('id')) == str(userId):
						server.remove(user)
						writeXmlContent(tree, self.location)

	def addNewUser(self, username, pin, authenticationToken, myId):
		tree = getXmlContent(self.location)

		newId = myId  # int(self.lastMappingId) + 1

		printl(f"newId: {newId}", self, "D")
		printl(f"username: {username}", self, "D")

		existingServer = False

		for server in tree.findall("server"):
			printl(f"servername: {server.get('id')}", self, "D")
			if str(server.get('id')) == str(self.serverID):
				existingServer = True

				etree.SubElement(server, "user", {"id": str(newId), "username": username, "pin": pin, "token": authenticationToken})
				writeXmlContent(tree, self.location)

		if not existingServer:  # this server has no node in the xml
			printl("expanding server list", self, "D")
			etree.SubElement(tree, "server", {"id": str(self.serverID)})
			writeXmlContent(tree, self.location)

			# now lets go through the xml again to add the mapping to the server
			self.addNewUser(username, pin, authenticationToken, newId)
