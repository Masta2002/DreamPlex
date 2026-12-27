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

from .DP_SkinLook import skinLook


class MenuLeft:
	"""
	The two menus as a list on the left, whatever the skin does with them.

	For skinners: the screens are DPS_MainMenuLeft and DPS_ServerMenuLeft with
	the elements of DPS_MainMenu and DPS_ServerMenu, "menu" is a list.
	With the banner see DP_Hero for its elements.
	"""

	TV = (720, 405)  # size of the picture
	TV_ABOVE_BANNER = (544, 306)

	def isWanted(self):
		return config.plugins.dreamplex.menuLeft.value

	def hasBanner(self, hasUser):
		return hasUser and config.plugins.dreamplex.heroBanner.value

	def getUser(self, top, lineHeight, left, positions):
		"""@param positions: x of the name, of the green key and of its text"""
		font, grey, background = skinLook.font, skinLook.grey, skinLook.background
		name, key, text = positions
		keyTop = top if key > name else top + 50
		size = 22 if lineHeight > 30 else 18
		return f"""
		<widget name="text_HomeUserLabel" position="{left},{top}" size="{name - left - 10},{lineHeight}" font="{font};{size}" foregroundColor="{grey}" backgroundColor="{background}" transparent="1" valign="center" noWrap="1" />
		<widget name="text_HomeUser" position="{name},{top}" size="{(key if key > name else 1220) - name - 10},{lineHeight}" font="{font};{size}" foregroundColor="#00ffffff" backgroundColor="{background}" transparent="1" valign="center" noWrap="1" />
		<widget name="btn_green" position="{key},{keyTop}" size="20,27" alphatest="blend" scale="1" />
		<widget name="btn_greenText" position="{text},{keyTop}" size="{1250 - text},{lineHeight}" font="{font};{size}" foregroundColor="#00ffffff" backgroundColor="{background}" transparent="1" valign="center" noWrap="1" />"""

	def getBanner(self):
		font, highlight, grey, background = skinLook.font, skinLook.highlight, skinLook.grey, skinLook.background
		look = f'backgroundColor="{background}" transparent="1" zPosition="3"'
		return f"""
		<widget name="heroFrame" position="496,426" size="158,233" backgroundColor="{highlight}" zPosition="1" />
		<widget name="heroPoster" position="500,430" size="150,225" zPosition="2" />
		<widget name="heroKind" position="670,430" size="200,24" font="{font};16" foregroundColor="#00ffffff" backgroundColor="{skinLook.selected}" halign="center" valign="center" zPosition="3" />
		<widget name="heroProgress" position="1090,439" size="160,6" foregroundColor="{highlight}" backgroundColor="#00303030" zPosition="3" />
		<widget name="heroTitle" position="670,458" size="580,32" font="{font};24" foregroundColor="{highlight}" {look} valign="center" noWrap="1" />
		<widget name="heroMeta" position="670,491" size="580,26" font="Regular;18" foregroundColor="#00ffffff" {look} valign="center" noWrap="1" />
		<widget name="heroSummary" position="670,520" size="580,100" font="{font};17" foregroundColor="{grey}" {look} />
		<widget name="heroKey" position="670,629" size="200,26" font="{font};17" foregroundColor="#00ffffff" backgroundColor="#00224fcf" halign="center" valign="center" zPosition="3" />"""

	def getSkin(self, name, hasUser):
		skinLook.read()
		font, selected, grey, background = skinLook.font, skinLook.selected, skinLook.grey, skinLook.background
		if self.hasBanner(hasUser):
			listTop, top, (width, height) = 70, 70, self.TV_ABOVE_BANNER
			more = self.getUser(385, 27, 500, (680, 960, 990)) + self.getBanner()
		else:
			listTop, top, (width, height) = 100, 110, self.TV
			more = self.getUser(560, 35, 500, (690, 500, 530)) if hasUser else ""
		if hasUser:
			more += f"""
		<widget name="btn_red" position="30,664" size="20,27" alphatest="blend" scale="1" />
		<widget name="btn_redText" position="60,664" size="380,27" font="{font};18" foregroundColor="#00ffffff" backgroundColor="{background}" transparent="1" valign="center" noWrap="1" />"""
		return skinLook.build(name, f"""<widget source="menu" render="Listbox" position="30,{listTop}" size="410,550" font="{font};26" itemHeight="50" valign="center" foregroundColor="{grey}" backgroundColor="{background}" transparent="1" foregroundColorSelected="#00ffffff" backgroundColorSelected="{selected}" scrollbarMode="showOnDemand" enableWrapAround="1">
			<convert type="StringList" />
		</widget>
		<widget name="miniTv" position="500,{top}" size="{width},{height}" backgroundColor="#ff000000" />{more}""")

	def apply(self, screen, name, hasUser=False):
		"""Before the elements of the screen are made, after the settings of the skin were read."""
		if self.isWanted():
			size = getDesktop(0).size()
			screen.g_horizontal_menu = False
			screen.skinName = [name]
			screen.skin = self.getSkin(name, hasUser)
			screen.miniTv = True
			width, height = self.TV_ABOVE_BANNER if self.hasBanner(hasUser) else self.TV
			screen.width, screen.height = width * size.width() // 1280, height * size.height() // 720


menuLeft = MenuLeft()
