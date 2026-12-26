# -*- coding: utf-8 -*-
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
#=================================
#IMPORT
#=================================
from os.path import join
from urllib.parse import quote

from Components.ActionMap import HelpableActionMap
from Components.Input import Input
from Components.Sources.List import List
from Components.Sources.StaticText import StaticText
from Components.config import config
from Components.Pixmap import Pixmap, MultiPixmap
from Components.Label import Label

from Screens.MessageBox import MessageBox
from Screens.ChoiceBox import ChoiceBox
from Screens.InputBox import InputBox
from Screens.VirtualKeyBoard import VirtualKeyBoard

from .DPH_Singleton import Singleton
from .DPH_MovingLabel import DPH_HorizontalMenu
from .DP_Syncer import DPS_Syncer
from .DPH_ScreenHelper import DPH_ScreenHelper, DPH_Screen, DPH_Filter, DPH_PlexScreen
from .DP_Hero import HeroBanner
from .DP_Memory import libraryMemory
from .DP_MenuLeft import menuLeft
from .DP_NewTitles import newTitles
from .DP_ViewFactory import getGuiElements

from .__common__ import printl2 as printl, getLiveTv, getXmlContent, revokeCacheFiles, runInThread, encodeThat, isAtHome
from .__plugin__ import Plugin
from . import _  # _ is translation

#===============================================================================
#
#===============================================================================

# Subclass of List to support horizontal menu


class DPS_List(List):
	def __init__(self):
		List.__init__(self)

	def selectPrevious(self):
		if self.getIndex() - 1 < 0:
			self.index = self.count() - 1
		else:
			self.index -= 1
		self.setIndex(self.index)

	def selectNext(self):
		if self.getIndex() + 1 >= self.count():
			self.index = 0
		else:
			self.index += 1
		self.setIndex(self.index)


class DPS_ServerMenu(DPH_Screen, DPH_HorizontalMenu, DPH_ScreenHelper, DPH_Filter, DPH_PlexScreen):
	userWasAsked = False
	userIsRequired = False  # the server closes without a choice

	g_horizontal_menu = False

	selectedEntry = None
	g_serverConfig = None

	# rows, also before the first answer and when none comes: the keys work on it
	g_serverDataMenu = beforeFilterListViewList = []
	currentService = None
	plexInstance = None
	selectionOverride = None
	secondRun = False
	menuStep = 0  # vaule how many steps we made to restore navigation data
	currentMenuDataDict = {}
	currentIndexDict = {}
	isHomeUser = False
	hero = None

	# the switch of user that is under way. The image empties a screen when it
	# closes it, so an answer that comes after that finds this None
	userSwitch = None

	# the list on its way after an OK, until it is shown or EXIT drops it. The
	# same here: an answer for a screen already closed finds this None
	pendingLoad = None

	#===========================================================================
	#
	#===========================================================================
	def __init__(self, session, g_serverConfig):
		printl("", self, "S")
		DPH_Screen.__init__(self, session)
		DPH_ScreenHelper.__init__(self)
		DPH_Filter.__init__(self)
		DPH_PlexScreen.__init__(self)

		self.filterKeys = {}  # menuStep: the library whose menu is shown there, see LibraryMemory
		self.selectionOverride = None
		printl(f"selectionOverride:{self.selectionOverride}", self, "D")
		self.session = session

		self.g_serverConfig = g_serverConfig
		self.plexInstance = Singleton().getPlexInstance()
		self.guiElements = getGuiElements()

		self.initScreen("server_menu")
		self.initMenu()
		menuLeft.apply(self, "DPS_ServerMenuLeft", hasUser=True)

		if self.g_horizontal_menu:
			self.setHorMenuElements(depth=2)
			self.translateNames()

		self["title"] = StaticText()

		self["menu"] = DPS_List()

		self["actions"] = HelpableActionMap(self, "DP_MainMenuActions",
			{
				"ok": (self.okbuttonClick, ""),
				"left": (self.left, ""),
				"right": (self.right, ""),
				"up": (self.up, ""),
				"down": (self.down, ""),
				"cancel": (self.cancel, ""),
				"red": (self.onKeyRed, ""),
				"green": (self.onKeyGreen, ""),
				"blue": (self.onKeyBlue, ""),
			}, -2)
		self.hero = HeroBanner(self)

		self["btn_green"] = Pixmap()
		self["btn_green"].hide()
		self["btn_greenText"] = Label()

		# rotating busy spinner, shown while sections/filters load in the
		# background (see startBusy/stopBusy in DPH_ScreenHelper)
		self["busy"] = MultiPixmap()
		self["busy"].hide()

		self["text_HomeUserLabel"] = Label()
		self["text_HomeUser"] = Label()

		# stop the busy spinner timer if the screen is closed mid-load
		self.onClose.append(self.stopBusy)

		self.onLayoutFinish.append(self.finishLayout)
		# getInitialData loads asynchronously now; the steps that need the
		# data (menu_main_list, selection override) run in its callback
		self.onLayoutFinish.append(self.getInitialData)

		printl("", self, "C")

	#===============================================================================
	#
	#===============================================================================
	def finishLayout(self):
		printl("", self, "S")

		self.setTitle(_("Server Menu"))

		# first we set the pics for buttons
		self.setColorFunctionIcons()

		if self.miniTv:
			self.initMiniTv()

		if self.g_serverConfig.myplexHomeUsers.value:
			self["btn_green"].show()
			self["btn_greenText"].setText(_("Switch User"))
			self["text_HomeUserLabel"].setText(_("Current User:"))
			currentHomeUser = self.g_serverConfig.myplexCurrentHomeUser.value
			if currentHomeUser != "":
				self["text_HomeUser"].setText(self.g_serverConfig.myplexCurrentHomeUser.value)
				self.plexInstance.setAccessTokenHeader(self.plexInstance.g_currentServer, self.g_serverConfig.myplexCurrentHomeUserAccessToken.value)
			else:
				self["text_HomeUser"].setText(self.g_serverConfig.myplexTokenUsername.value)

		printl("", self, "C")

	#===============================================================================
	#
	#===============================================================================
	def getInitialData(self):
		printl("", self, "S")

		# the follow-up steps need the data, so they run in the callback
		self.getServerData(initialLoad=True)

		printl("", self, "C")

	#===============================================================================
	#
	#===============================================================================
	def finishInitialData(self):
		printl("", self, "S")

		# save the mainMenuList for later usage
		self.menu_main_list = self["menu"].list

		if self.g_horizontal_menu:
			# init horizontal menu
			self.refreshOrientationHorMenu(0)

		if self.g_serverConfig.myplexHomeUsers.value and self.g_serverConfig.askForUser.value and not self.userWasAsked:
			self.userWasAsked = True
			self.userIsRequired = True  # nobody gets in as the last user by pressing EXIT
			self.displayOptionsMenu()
		else:
			self.checkSelectionOverride()

		printl("", self, "C")

	#===============================================================================
	#
	#===============================================================================
	def checkSelectionOverride(self):
		printl("", self, "S")
		printl(f"self.selectionOverride: {self.selectionOverride}", self, "D")

		if self.selectionOverride is not None:
			self.okbuttonClick()

		printl("", self, "C")

#===============================================================================
# KEYSTROKES
#===============================================================================

	#===============================================================
	#
	#===============================================================
	def onKeyRed(self):
		printl("", self, "S")

		self.session.open(DPS_Syncer, "sync", self.g_serverConfig,)

		printl("", self, "C")

	#===============================================================
	#
	#===============================================================
	def onKeyGreen(self):
		printl("", self, "S")

		self.displayOptionsMenu()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onKeyBlue(self):
		self.hero.open()

	#===========================================================================
	#
	#===========================================================================
	def displayOptionsMenu(self):
		printl("", self, "S")

		functionList = []

		# add plex.tv User as first one
		functionList.append((self.g_serverConfig.myplexTokenUsername.value, self.g_serverConfig.myplexPin.value, self.g_serverConfig.myplexToken.value, False, self.g_serverConfig.myplexId.value))

		# now add all home users
		homeUsers = getXmlContent(join(config.plugins.dreamplex.configfolderpath.value, "homeUsers"))

		for server in homeUsers.findall("server") if homeUsers is not None else ():
			for user in server.findall("user") if server.get("id") == str(self.g_serverConfig.id.value) else ():
				self.lastUserId = user.attrib.get("id")
				self.currentHomeUsername = user.attrib.get("username")
				self.currentPin = user.attrib.get("pin")
				self.currentHomeUserToken = user.attrib.get("token")

				functionList.append((self.currentHomeUsername, self.currentPin, self.currentHomeUserToken, True, self.lastUserId))

		self.session.openWithCallback(self.displayOptionsMenuCallback, ChoiceBox, title=_("Home Users"), list=functionList)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def leaveWithoutUser(self):
		if self.userIsRequired:
			self.exit()

	#===========================================================================
	#
	#===========================================================================
	def displayOptionsMenuCallback(self, choice):
		printl("", self, "S")

		if choice is None or choice[1] is None:
			printl("choice: None - we pressed exit", self, "D")
			self.leaveWithoutUser()
			return

		printl(f"choice: {choice}", self, "D")
		self.isHomeUser = choice[3]
		self.currentHomeUserId = choice[4]
		self.currentHomeUserPin = choice[1]

		if self.isHomeUser:
			if choice[1] != "":
				printl(choice[1], self, "D")
				# compare against the pin of the CHOSEN user, not the last listed one
				self.currentPin = choice[1]
				self.session.openWithCallback(self.askForPin, InputBox, title=_("Please enter the pincode!"), type=Input.PIN)
			else:
				self.switchUser()
		else:
			if self.g_serverConfig.myplexPinProtect.value:
				self.session.openWithCallback(self.askForPin, InputBox, title=_("Please enter the pincode!"), type=Input.PIN)
				self.currentPin = self.g_serverConfig.myplexPin.value
			else:
				self.switchUser()

		printl("", self, "C")

	#===============================================================
	#
	#===============================================================
	def switchUser(self):
		printl("", self, "S")

		# TODO add use saved values if we have no internet connection

		plexInstance = self.plexInstance
		userId, pin = self.currentHomeUserId, self.currentHomeUserPin
		self.userSwitch = request = object()

		# two requests to plex.tv, which may be out of reach: off the main loop
		def work():
			xmlResponse = plexInstance.switchHomeUser(userId, pin)
			if xmlResponse is False:
				return None, plexInstance.getLastErrorMessage()

			entryData = (dict(xmlResponse.items()))
			myId = entryData['id']
			token = entryData['authenticationToken']
			title = entryData['title']

			# asked as the new user. The library itself goes on as the old one
			# until everything is here
			accessToken = plexInstance.getPlexUserTokenForLocalServerAuthentication(plexInstance.g_host, token)
			if not accessToken:
				return None, None

			return (myId, title, token, accessToken), None

		def onDone(result, error):
			self.onUserSwitched(request, result, error)

		self.startBusy()
		runInThread(work, onDone, screen=self)

		printl("", self, "C")

	#===============================================================
	#
	#===============================================================
	def onUserSwitched(self, request, result, error):
		printl("", self, "S")

		if request is not self.userSwitch:
			printl("screen closed or another user picked, leaving ...", self, "D")
			printl("", self, "C")
			return

		self.userSwitch = None
		self.stopBusy()

		if error is not None:
			# one of these: an answer of plex.tv without a user in it
			printl(f"error while switching user: {repr(error)}", self, "E")

		user, message = result or (None, None)

		if user is None:
			# we get all the restriction data from plex and not from the local server this means that if we ar not connected no data is coming to check, means no restction
			self.session.openWithCallback(lambda *x: self.leaveWithoutUser(), MessageBox, message or "No accessToken! Check plex.tv connection and plexPass status.", MessageBox.TYPE_INFO)
		else:
			myId, title, token, accessToken = user

			self.plexInstance.serverConfig_myplexToken = token
			self.g_serverConfig.myplexCurrentHomeUser.value = title
			self.g_serverConfig.myplexCurrentHomeUserAccessToken.value = accessToken
			self.g_serverConfig.myplexCurrentHomeUserId.value = myId
			self.g_serverConfig.save()

			self.plexInstance.setAccessTokenHeader(self.plexInstance.g_currentServer, accessToken)

			self["text_HomeUser"].setText(title)
			self.userIsRequired = False

			# another user, other libraries, and the saved lists hold what the last one has seen
			revokeCacheFiles()
			self.plexInstance.g_sectionCache = {}
			if self.menuStep == 0:
				self.getServerData(initialLoad=True)

		printl("", self, "C")

	#===============================================================
	#
	#===============================================================
	def askForPin(self, enteredPin):
		printl("", self, "S")

		if enteredPin is None:
			self.leaveWithoutUser()
		else:
			try:
				isCorrect = int(enteredPin) == int(self.currentPin)
			except ValueError:  # OK with nothing typed, or with letters
				isCorrect = False

			if isCorrect:
				self.switchUser()
			else:
				self.session.openWithCallback(lambda *x: self.leaveWithoutUser(), MessageBox, _("The pin was wrong! Aborting user switch."), MessageBox.TYPE_INFO)

		printl("", self, "C")

	#===============================================================
	#
	#===============================================================
	def okbuttonClick(self):
		printl("", self, "S")

		if self.hero is not None and self.hero.selected:
			self.hero.open()
			return

		if self.pendingLoad is not None:
			# the answer to the last OK is still on its way: a second request
			# would count one more level, and one more EXIT to leave
			printl("still loading, OK ignored", self, "D")
			printl("", self, "C")
			return

		self.currentMenuDataDict[self.menuStep] = self.g_serverDataMenu
		printl(f"currentMenuDataDict: {self.currentMenuDataDict}", self, "D")

		# first of all we save the data from the current step
		self.currentIndexDict[self.menuStep] = self["menu"].getIndex()

		# now we increase the step value because we go to the next step
		self.menuStep += 1
		printl(f"menuStep: {self.menuStep}", self, "D")

		# this is used to step in directly into a server when there is only one entry in the serverlist
		if self.selectionOverride is not None:
			selection = self.selectionOverride

			# because we change the screen we have to unset the information to be able to return to main menu
			self.selectionOverride = None
		else:
			selection = self["menu"].getCurrent()

		printl(f"selection = {selection}", self, "D")

		if selection is not None and selection:

			self.selectedEntry = selection[1]
			printl(f"selected entry {self.selectedEntry}", self, "D")

			if type(self.selectedEntry) is int:
				printl("selected entry is int", self, "D")

				if self.selectedEntry == Plugin.MENU_MOVIES:
					printl("found Plugin.MENU_MOVIES", self, "D")
					self.getServerData("movies")

				elif self.selectedEntry == Plugin.MENU_TVSHOWS:
					printl("found Plugin.MENU_TVSHOWS", self, "D")
					self.getServerData("tvshow")

				elif self.selectedEntry == Plugin.MENU_MUSIC:
					printl("found Plugin.MENU_MUSIC", self, "D")
					self.getServerData("music")

				elif self.selectedEntry == Plugin.MENU_FILTER:
					printl("found Plugin.MENU_FILTER", self, "D")
					self.getFilterData(selection[3])

				elif self.selectedEntry == Plugin.MENU_SERVERFILTER:
					self.getServerData(filterBy=selection[3]['myCurrentFilterData'], serverFilterActive=selection[3]['serverName'])

			else:
				printl("selected entry is executable", self, "D")
				self.mediaType = selection[2]
				printl(f"mediaType: {self.mediaType}", self, "D")

				entryData = selection[3]
				printl(f"entryData: {entryData}", self, "D")

				hasPromptTag = entryData.get('hasPromptTag', False)
				printl(f"hasPromptTag: {hasPromptTag}", self, "D")
				self.menuStep -= 1  # a list or the search box, and back from it to this menu
				libraryMemory.set("filter", str(selection[0]), self.filterKeys.get(self.menuStep, ""))
				if hasPromptTag:
					self.session.openWithCallback(lambda text=None: self.addSearchString(entryData, text), VirtualKeyBoard, title=_("Please enter your search string: "), text="")
				else:
					self.executeSelectedEntry(entryData)

			self.refreshMenu()
		else:
			printl("no data, leaving ...", self, "D")
			self.cancel()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def addSearchString(self, entryData, searchString=None):
		printl("", self, "S")
		printl(f"entryData: {entryData}", self, "D")

		# nothing on EXIT
		searchString = encodeThat(searchString or "").strip()

		if not searchString:
			printl("nothing to search for, staying in the menu", self, "D")
			printl("", self, "C")
			return

		# a copy: the row of the menu is there for the next search
		searchEntry = dict(entryData)
		# an address with a blank or an accent in it is not even sent
		searchEntry["contentUrl"] += f"&query={quote(searchString, safe='')}"
		printl(f"searchUrl: {searchEntry['contentUrl']}", self, "D")

		self.executeSelectedEntry(searchEntry)

		printl("", self, "C")

	#===========================================================================
	# this function starts DP_Lib...
	#===========================================================================
	def executeSelectedEntry(self, entryData):
		printl("", self, "S")

		if self.selectedEntry.start is not None:
			printl("we are startable ...", self, "D")
			self.session.openWithCallback(self.myCallback, self.selectedEntry.start, entryData)

		elif self.selectedEntry.fnc is not None:
			printl("we are a function ...", self, "D")
			self.selectedEntry.fnc(self.session)

		if config.plugins.dreamplex.showFilter.value:
			self.selectedEntry = Plugin.MENU_FILTER  # we overwrite this now to handle correct menu jumps with exit/cancel button

		printl("", self, "C")

	#==========================================================================
	#
	#==========================================================================
	def myCallback(self):
		printl("", self, "S")

		if not config.plugins.dreamplex.stopLiveTvOnStartup.value:
			self.session.nav.playService(getLiveTv(), forceRestart=True)

		printl("", self, "C")

	#==========================================================================
	#
	#==========================================================================
	def up(self):
		printl("", self, "S")

		if self.hero is not None and self.hero.select(False):
			pass  # back in the list, on its last row
		elif self.g_horizontal_menu:
			self.left()
		else:
			self["menu"].selectPrevious()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def down(self):
		printl("", self, "S")

		if self.g_horizontal_menu:
			self.right()
		elif self.hero is not None and self.hero.selected:
			self.hero.select(False)
			self["menu"].top()
		elif self.hero is not None and self["menu"].getIndex() >= self["menu"].count() - 1 and self.hero.select(True):
			pass  # below the last row is the banner
		else:
			self["menu"].selectNext()

		printl("", self, "C")

	#===============================================================================
	#
	#===============================================================================
	def right(self):
		printl("", self, "S")

		try:
			if self.hero is not None and self.hero.move(1):
				pass
			elif self.g_horizontal_menu:
				self.refreshOrientationHorMenu(+1)
			else:
				self["menu"].pageDown()
		except Exception as ex:
			printl(f"Exception({type(ex)}): {ex}", self, "W")
			self["menu"].selectNext()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def left(self):
		printl("", self, "S")

		try:
			if self.hero is not None and self.hero.move(-1):
				pass
			elif self.g_horizontal_menu:
				self.refreshOrientationHorMenu(-1)
			else:
				self["menu"].pageUp()
		except Exception as ex:
			printl(f"Exception({type(ex)}): {ex}", self, "W")
			self["menu"].selectPrevious()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def exit(self):
		printl("", self, "S")

		self.close((True,))

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def cancel(self):
		printl("", self, "S")

		if self.hero is not None and self.hero.select(False):
			return

		if self.pendingLoad is not None:
			# EXIT before the answer came: the screen still shows the list the
			# request started from, and goes back from it as if OK had not been
			# pressed. The answer is dropped when it comes: shown, it would
			# change the list under a level count that no longer matches it
			self.pendingLoad = None
			self.stopBusy()
			self.setTitle(_("Server Menu"))

		self.menuStep -= 1
		printl(f"menuStep: {self.menuStep}", self, "D")

		if self.menuStep >= 0:
			self.g_serverDataMenu = self.currentMenuDataDict[self.menuStep]
			self["menu"].setList(self.g_serverDataMenu)
			self.beforeFilterListViewList = self.g_serverDataMenu
			self["menu"].setIndex(self.currentIndexDict[self.menuStep])
			self.refreshMenu()
		else:
			self.exit()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def refreshMenu(self):
		printl("", self, "S")

		if self.g_horizontal_menu:
			self.refreshOrientationHorMenu(0)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def getServerData(self, filterBy=None, serverFilterActive=False, initialLoad=False):
		printl("", self, "S")

		# the request can take seconds (or hang on an unreachable plex.tv):
		# do it off the main loop so the GUI stays alive
		def work():
			if config.plugins.dreamplex.summerizeSections.value and filterBy is None:
				# no request in this one, and the Home users want the account
				self.plexInstance.signIn()
				return self.plexInstance.getSectionTypes()
			return self.plexInstance.getAllSections(myFilter=filterBy, serverFilterActive=serverFilterActive)

		self.filterKeys.pop(self.menuStep, None)
		load = self.pendingLoad = object()

		def onDone(serverData, error):
			if self.pendingLoad is not load:
				printl("EXIT dropped this request, its answer is ignored", self, "D")
				return
			self.pendingLoad = None  # before: the first list may press OK by itself
			self.onServerDataReady(serverData, error, initialLoad)

		self.startBusy()
		self.setTitle(_("Loading..."))  # no skin has the busy widget here
		runInThread(work, onDone, screen=self)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onServerDataReady(self, serverData, error, initialLoad=False):
		printl("", self, "S")

		if self.plexInstance is None:  # the image empties a screen when it closes it
			printl("screen closed meanwhile, leaving ...", self, "D")
			printl("", self, "C")
			return

		self.stopBusy()
		self.setTitle(self.getMenuTitle(serverData or []))

		if self.g_serverConfig.myplexHomeUsers.value and self.g_serverConfig.myplexCurrentHomeUser.value == "":
			# known since the first sign-in, which can have been this one
			self["text_HomeUser"].setText(self.g_serverConfig.myplexTokenUsername.value)

		if error is not None:
			printl(f"error while loading server data: {error}", self, "E")

		if not serverData:
			self.showNoDataMessage()
			if self.menuStep > 0:
				# the list on the screen is still the one OK was pressed on
				self.menuStep -= 1
		else:
			self.g_serverDataMenu = serverData  # lets save the menu to call it when cancel is pressed

			self["menu"].setList(serverData)
			newTitles.start(self.plexInstance, serverData)
			if self.hero is not None:
				self.hero.load(self.plexInstance, serverData)
			self.beforeFilterListViewList = self.g_serverDataMenu
			self.refreshMenu()
			try:
				self["menu"].top()
			except Exception:
				try:
					self["menu"].setIndex(0)
				except Exception:
					pass

		if initialLoad:
			self.finishInitialData()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def getMenuTitle(self, entries):
		"""Says how the server is reached, if all entries are of the same kind."""
		title = _("Server Menu")
		addresses = {str(x[3]["contentUrl"]) for x in entries if len(x) > 3 and isinstance(x[3], dict) and x[3].get("contentUrl")}
		places = {isAtHome(x) for x in addresses}
		if places == {True}:
			title = _("Server Menu (local network)")
		elif places == {False}:
			title = _("Server Menu (internet)")
		return title

	#===========================================================================
	#
	#===========================================================================
	def getFilterData(self, entryData):
		printl("", self, "S")

		load = self.pendingLoad = object()

		def onDone(menuData, error):
			if self.pendingLoad is not load:
				printl("EXIT dropped this request, its answer is ignored", self, "D")
				return
			self.pendingLoad = None
			self.onFilterDataReady(menuData, error)

		self.startBusy()
		self.setTitle(_("Loading..."))  # no skin has the busy widget here
		# "More filters..." has the address of its library
		self.filterKeys[self.menuStep] = "" if entryData.get("localMenu") else libraryMemory.getKey(entryData.get("contentUrl"))
		runInThread(lambda: self.plexInstance.getSectionFilter(entryData), onDone, screen=self)

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def onFilterDataReady(self, menuData, error):
		printl("", self, "S")

		self.stopBusy()
		self.setTitle(self.getMenuTitle(menuData or []))

		if error is not None:
			printl(f"error while loading filter data: {error}", self, "E")

		if not menuData:
			self.showNoDataMessage()
			self.menuStep -= 1
			printl(f"menuStep: {self.menuStep}", self, "D")

		else:
			self["menu"].setList(menuData)
			names = [str(x[0]) for x in menuData]
			lastUsed = libraryMemory.get("filter", self.filterKeys.get(self.menuStep, ""))
			self["menu"].setIndex(names.index(lastUsed) if lastUsed in names else 0)
			self.g_serverDataMenu = menuData  # lets save the menu to call it when cancel is pressed
			self.beforeFilterListViewList = self.g_serverDataMenu
			self.refreshMenu()

		printl("", self, "C")

	#===========================================================================
	#
	#===========================================================================
	def showNoDataMessage(self):
		printl("", self, "S")

		text = self.plexInstance.getLastErrorMessage()
		self.session.open(MessageBox, _("\n%s") % text, MessageBox.TYPE_INFO)

		printl("", self, "C")
