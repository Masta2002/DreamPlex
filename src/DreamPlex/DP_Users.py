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
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from Screens.VirtualKeyBoard import VirtualKeyBoard

from . import _
from .DP_KeyStrip import ShowsKeys
from .DP_ViewFactory import getGuiElements
from .DPH_Common import getXmlContent, printl2 as printl, runInThread
from .DPH_ScreenHelper import DPH_PlexScreen, DPH_StoredRows


class DPS_Users(ShowsKeys, Screen, DPH_PlexScreen):

	editMode = False

	# the user that waits for plex.tv. In the class: a closed screen has no
	# attributes of its own any more, and that answer finds this one
	userRequest = None

	footerKeys = ("exit", )

	def __init__(self, session, serverID, plexInstance):
		Screen.__init__(self, session)
		self.initKeys()
		self["actions"] = ActionMap(["ColorActions", "SetupActions"], {
			"cancel": self.cancel,
			"red": self.redKey,
			"green": self.greenKey,
			"yellow": self.yellowKey,
		}, -1)

		self.guiElements = getGuiElements()
		self.plexInstance = plexInstance

		tree = getXmlContent(DPS_UsersEntryList.getLocation())
		self.error = tree is None
		if tree is not None:
			self["content"] = DPS_UsersEntryList([], serverID, tree)
			self.updateList()

		self.setTitle(_("Home Users"))

		self["btn_red"] = Pixmap()
		self["btn_redText"] = Label(_("Delete User"))
		self["btn_green"] = Pixmap()
		self["btn_greenText"] = Label(_("Add User"))
		self["btn_yellow"] = Pixmap()
		self["btn_yellowText"] = Label(_("Edit User"))

		self.onLayoutFinish.append(self.setColorFunctionIcons)
		self.onFirstExecBegin.append(self.leaveAfterError)

	def leaveAfterError(self):
		if self.error:
			self.session.openWithCallback(lambda *x: self.close(), MessageBox, _("Something went wrong while opening users xml!"), MessageBox.TYPE_INFO)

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

		self.session.openWithCallback(self.setUsernameCallback, VirtualKeyBoard, title=_("Enter the username here:"), text="")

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

		self.session.openWithCallback(self.setUsernameCallback, VirtualKeyBoard, title=_("Enter the username here:"), text=currentName)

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
			self.session.openWithCallback(self.setPinCallback, VirtualKeyBoard, title=_("Enter the pin here:"), text=currentPin)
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

						return (xmlResponse.attrib["authenticationToken"], xmlResponse.attrib["id"]), None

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
			printl(f"error while asking for the user: {error!r}", self, "E")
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
		text = _("Confirmed User from Plex was configured!")
		try:
			if replacedId is not None:
				self["content"].deleteSelectedUser(replacedId)
			self["content"].addNewUser(self.username, self.pin, self.authenticationToken, self.myId)
		except OSError as e:  # the disk is full, or missing
			text = str(e)
		self.session.open(MessageBox, text, MessageBox.TYPE_INFO)
		self["content"].reload()

		self.editMode = False

	def redKey(self):
		content = self["content"].getCurrent()
		if content is not None:
			currentId = content[0].get("id")
			printl(f"currentId: {currentId}", self, "D")

			try:
				self["content"].deleteSelectedUser(currentId)
			except OSError as e:
				self.session.openWithCallback(lambda *x: self.close(), MessageBox, str(e), MessageBox.TYPE_INFO)
				return
		self.close()


class DPS_UsersEntryList(DPH_StoredRows):

	FILE, ROW = "homeUsers", "user"

	def getColumns(self, element):
		return (5, 80, element.get("id")), (90, 520, element.get("username")), (620, 560, "*" * len(element.get("pin") or ""))

	def deleteSelectedUser(self, userId):
		self.change(userId)

	def addNewUser(self, username, pin, authenticationToken, myId):
		self.change(myId, {"username": username, "pin": pin, "token": authenticationToken})
