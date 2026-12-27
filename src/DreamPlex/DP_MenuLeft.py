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
from os.path import join
from xml.etree.ElementTree import tostring

from enigma import getDesktop

from skin import domScreens
from Components.config import config
from Tools.Directories import resolveFilename, SCOPE_PLUGINS

from .DP_SkinLoader import skinLoader
from .DP_SkinLook import skinLook


class MenuLeft:
	"""
	The two menus as a list on the left, whatever the skin does with them.
	A skin that has a list on the left itself keeps its look, only the TV and
	the big picture are put in. For the others the screens are made here.

	For skinners: the screens are DPS_MainMenuLeft and DPS_ServerMenuLeft with
	the elements of DPS_MainMenu and DPS_ServerMenu, "menu" is a list.
	"help" (DPS_MainMenu only) explains the selected entry.
	With the banner see DP_Hero for its elements.
	"""

	FOLDER = resolveFilename(SCOPE_PLUGINS, "Extensions/DreamPlex")
	TV = (640, 360)  # size of the picture
	TV_ABOVE_BANNER = (480, 270)
	TV_IN_SKIN = (512, 288)
	# the pictures of the entries, for a skin that has none of its own
	SYMBOLS = {
		"serverEntry": "dreamplex",
		"jellyfinEntry": "server-jellyfin",
		"embyEntry": "server-emby",
		"systemEntry": "menu_system",
		"settingsEntry": "menu_system",
		"aboutEntry": "menu_info",
		"LiveTv": "menu_tv",
		"movieEntry": "menu_movies",
		"showEntry": "menu_shows",
		"musicEntry": "menu_music",
		"pictureEntry": "menu_photos",
		"mixedEntry": "dreamplex",
		"serverFilter": "dreamplex"
	}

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

	def getSymbols(self, position, size):
		"""The big picture of the selected entry, the same ones as in the menus of the skin."""
		pictures = {entry: join(self.FOLDER, "skins", "default_FHD", "picons", f"{picture}.png") for entry, picture in self.SYMBOLS.items()}
		if skinLoader.isLoaded():
			for screen in [domScreens[x][0] for x in ("DPS_MainMenu", "DPS_ServerMenu") if x in domScreens]:
				for widget in screen.iter("widget"):
					entry = next((x.text for x in widget.iter("convert") if x.get("type") == "MenuEntryCompare"), None)
					if entry and widget.get("pixmap"):
						pictures[entry.strip()] = widget.get("pixmap")
		return "".join(f"""
		<widget source="menu" render="Pixmap" pixmap="{picture}" position="{position}" size="{size},{size}" alphatest="blend" scale="1" zPosition="2">
			<convert type="MenuEntryCompare">{entry}</convert>
			<convert type="ConditionalShowHide" />
		</widget>""" for entry, picture in pictures.items())

	def getOwnScreen(self, hasUser):
		"""@return: the menu of the skin if it is a list on the left, else None"""
		for name in ("DPS_ServerMenu", ) if hasUser else ("DPS_MainMenu", "DPS_ServerMenu"):
			screen = domScreens[name][0] if skinLoader.isLoaded() and name in domScreens else None
			menu = next((x for x in screen.iter("widget") if x.get("render") == "Listbox"), None) if screen is not None else None
			box = skinLook.getBox(menu) if menu is not None else None
			if box and box[2] > 100 and box[0] * 10 < int(screen.get("size").split(",")[0]):
				return screen
		return None

	def hasTv(self, screen):
		return any(x.get("name") == "miniTv" for x in screen.iter("widget"))

	def isKept(self, element, factor, hasUser):
		"""Whether an element of the skin stays: not what is in the place of the TV and of the picture."""
		name = element.get("name") or ""
		if element.tag == "widget" and element.get("source") == "menu" and element.get("render") == "Pixmap":
			return False
		if not hasUser and name.startswith(("hero", "btn_", "text_HomeUser")):
			return False
		box = skinLook.getBox(element)
		if not box or not element.get("position"):
			return True
		left, top, width, height = [x / factor for x in box]
		isInTheWay = left >= 460 and top < 456 and top + height > 87 and height < 460
		return not isInTheWay or (element.tag == "ePixmap" and width > 660 and height > 330)  # a panel for the whole place

	def fillOwnScreen(self, name, screen, hasUser):
		width, height = [int(x) for x in screen.get("size").split(",")]
		factor = height / 720
		kept = [x for x in screen if self.isKept(x, factor, hasUser)]
		more = f"""<ePixmap pixmap="{join(self.FOLDER, "tv_frame.svg")}" position="478,96" size="554,329" alphatest="blend" scale="1" zPosition="1" />
		<widget name="miniTv" position="499,115" size="{self.TV_IN_SKIN[0]},{self.TV_IN_SKIN[1]}" backgroundColor="#ff000000" zPosition="2" />{self.getSymbols("1046,165", 200)}"""
		if not hasUser and not any(x.get("source") == "help" for x in kept):
			more += f"""
		<widget source="help" render="Label" position="490,460" size="750,140" font="{skinLook.font};19" foregroundColor="{skinLook.grey}" backgroundColor="{skinLook.background}" transparent="1" halign="center" zPosition="3" />"""
		if not any(skinLook.getBox(x) == [0, 0, width, height] for x in kept):  # it shows the TV behind its panels
			more = f'<eLabel position="0,0" size="1280,720" backgroundColor="#30000000" zPosition="-3" />\n		{more}'
		rows = "\n\t\t".join(tostring(x, encoding="unicode").strip() for x in kept)
		return f"""
	<screen name="{name}" position="0,0" size="{width},{height}" flags="wfNoBorder" backgroundColor="{screen.get("backgroundColor", skinLook.background)}" title=" " resolution="{width},{height}">
		{rows}
		{skinLook.scale(more, factor)}
	</screen>"""

	def getBar(self):
		"""Colours of the bar, in the colour of the skin, but not brown: a skin with orange has a grey one."""
		red, green, blue = bytes.fromhex(skinLook.selected[-6:])
		if red > green > blue and green > red * 0.4:
			return "#0026292c", "#000c0e10", "#0044484c"
		return [f"#00{bytes(int(x * y) for x in (red, green, blue)).hex()}" for y in (0.4, 0.12, 0.65)]

	def getRow(self):
		"""One entry of the list: a piece of the bar that the other menu has."""
		selected = skinLook.selected
		start, end, line = self.getBar()
		dark = f"#00{bytes(int(x * 0.6) for x in bytes.fromhex(selected[-6:])).hex()}"
		return f"""{{"template": [
				MultiContentEntryLinearGradient(pos = (0, 0), size = (410, 48), startColor = "{start}", endColor = "{end}", startColorSelected = "{selected}", endColorSelected = "{dark}"),
				MultiContentEntryLinearGradient(pos = (0, 0), size = (410, 1), startColor = "{line}", endColor = "{line}", startColorSelected = "{skinLook.highlight}", endColorSelected = "{skinLook.highlight}"),
				MultiContentEntryLinearGradient(pos = (0, 48), size = (410, 2), startColor = "#00000000", endColor = "#00000000", startColorSelected = "#00000000", endColorSelected = "#00000000"),
				MultiContentEntryText(pos = (16, 0), size = (384, 48), flags = RT_HALIGN_LEFT | RT_VALIGN_CENTER | RT_BLEND, text = 0)
			], "fonts": [gFont("{skinLook.font}", 26)], "itemHeight": 50}}"""

	def getSkin(self, name, hasUser):
		skinLook.read()
		own = self.getOwnScreen(hasUser)
		if own is not None:
			return self.fillOwnScreen(name, own, hasUser)
		font, selected, grey, background = skinLook.font, skinLook.selected, skinLook.grey, skinLook.background
		if self.hasBanner(hasUser):
			width, height = self.TV_ABOVE_BANNER
			frame, left, top = "519,308", 520, 90
			more = self.getUser(385, 27, 500, (680, 960, 990)) + self.getBanner() + self.getSymbols("1045,126", 200)
		else:
			width, height = self.TV
			frame, left, top = "692,411", 526, 96
			more = self.getSymbols("500,500", 150)
			more += self.getUser(530, 35, 670, (860, 670, 700)) if hasUser else f"""
		<widget source="help" render="Label" position="670,505" size="560,140" valign="center" font="{font};20" foregroundColor="{grey}" backgroundColor="{background}" transparent="1" />"""
		if hasUser:
			more += f"""
		<widget name="btn_red" position="30,664" size="20,27" alphatest="blend" scale="1" />
		<widget name="btn_redText" position="60,664" size="380,27" font="{font};18" foregroundColor="#00ffffff" backgroundColor="{background}" transparent="1" valign="center" noWrap="1" />"""
		return skinLook.build(name, f"""<widget source="menu" render="Listbox" position="30,72" size="410,550" foregroundColor="{grey}" backgroundColor="{background}" transparent="1" foregroundColorSelected="#00ffffff" backgroundColorSelected="{selected}" scrollbarMode="showOnDemand" enableWrapAround="1">
			<convert type="TemplatedMultiContent">{self.getRow()}</convert>
		</widget>
		<ePixmap pixmap="{join(self.FOLDER, "tv_frame.svg")}" position="500,72" size="{frame}" alphatest="blend" scale="1" zPosition="-1" />
		<widget name="miniTv" position="{left},{top}" size="{width},{height}" backgroundColor="#ff000000" />{more}""")

	def apply(self, screen, name, hasUser=False):
		"""Before the elements of the screen are made, after the settings of the skin were read."""
		own = self.getOwnScreen(hasUser) if self.isWanted() else None
		if self.isWanted() and not (own is not None and self.hasTv(own)):  # else nothing is missing there
			size = getDesktop(0).size()
			screen.g_horizontal_menu = False
			screen.skinName = [name]
			screen.skin = self.getSkin(name, hasUser)
			screen.miniTv = True
			width, height = self.TV_IN_SKIN if own is not None else self.TV_ABOVE_BANNER if self.hasBanner(hasUser) else self.TV
			screen.width, screen.height = width * size.width() // 1280, height * size.height() // 720


menuLeft = MenuLeft()
