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
from enigma import getDesktop

from Components.config import config


class MenuLeft:
	"""
	The two menus as a list on the left, whatever the skin does with them.

	For skinners: the screens are DPS_MainMenuLeft and DPS_ServerMenuLeft with
	the elements of DPS_MainMenu and DPS_ServerMenu, "menu" is a list.
	"""

	TV = (720, 405)  # size of the picture

	def isWanted(self):
		return config.plugins.dreamplex.menuLeft.value

	def getSkin(self, name, hasUser):
		width, height = self.TV
		user = """
		<widget name="text_HomeUserLabel" position="500,560" size="180,35" font="Regular;22" foregroundColor="#00b0b0b0" backgroundColor="#00101010" verticalAlignment="center" />
		<widget name="text_HomeUser" position="690,560" size="530,35" font="Regular;22" foregroundColor="#00ffffff" backgroundColor="#00101010" verticalAlignment="center" />
		<widget name="btn_green" position="500,610" size="20,27" alphaTest="blend" scale="1" />
		<widget name="btn_greenText" position="530,605" size="400,35" font="Regular;22" foregroundColor="#00ffffff" backgroundColor="#00101010" verticalAlignment="center" />""" if hasUser else ""
		return f"""
	<screen name="{name}" position="0,0" size="1280,720" flags="wfNoBorder" backgroundColor="#00101010" resolution="1280,720">
		<eLabel position="0,0" size="440,720" backgroundColor="#00252525" zPosition="-1" />
		<widget source="Title" render="Label" position="30,25" size="400,45" font="Regular;30" foregroundColor="#00e69405" backgroundColor="#00252525" verticalAlignment="center" noWrap="1" />
		<widget source="menu" render="Listbox" position="0,90" size="440,600" font="Regular;26" itemHeight="50" foregroundColor="#00ffffff" backgroundColor="#00252525" foregroundColorSelected="#00101010" backgroundColorSelected="#00e69405" scrollbarMode="showOnDemand" enableWrapAround="1">
			<convert type="StringList" />
		</widget>
		<widget source="global.CurrentTime" render="Label" position="1050,25" size="200,45" font="Regular;30" foregroundColor="#00ffffff" backgroundColor="#00101010" horizontalAlignment="right" verticalAlignment="center">
			<convert type="ClockToText">Default</convert>
		</widget>
		<widget name="miniTv" position="500,110" size="{width},{height}" backgroundColor="#ff000000" />{user}
	</screen>"""

	def apply(self, screen, name, hasUser=False):
		"""Before the elements of the screen are made, after the settings of the skin were read."""
		if self.isWanted():
			size = getDesktop(0).size()
			screen.g_horizontal_menu = False
			screen.skinName = [name]
			screen.skin = self.getSkin(name, hasUser)
			screen.miniTv = True
			screen.width, screen.height = self.TV[0] * size.width() // 1280, self.TV[1] * size.height() // 720


menuLeft = MenuLeft()
