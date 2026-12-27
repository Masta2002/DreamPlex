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
from copy import deepcopy
from os.path import join
from re import search
from xml.etree.ElementTree import tostring

from enigma import getDesktop

from skin import domScreens
from Components.config import config
from Tools.Directories import resolveFilename, SCOPE_PLUGINS

from .DP_SkinLoader import skinLoader
from .DP_SkinLook import skinLook


class MenuStyle:
	"""
	The main menu and the menu of a server in the style of the settings and
	not of the skin: a list on the left, in the middle or on the right, a list
	that moves through a fixed line in the middle, or a bar. A skin that has a
	list on the left itself keeps the look of it, also at another place. For the
	others the list is made here, in the colours of the skin.

	For skinners: the screens are DPS_MainMenuLeft, DPS_ServerMenuWide and so
	on with the elements of DPS_MainMenu and DPS_ServerMenu. "menu" is a list,
	for Scroll and Wide the entries are the labels "-2" to "+2".
	"help" (DPS_MainMenu only) explains the selected entry.
	With the banner see DP_Hero for its elements.

	All places are those of a screen with 1280x720.
	"""

	FOLDER = resolveFilename(SCOPE_PLUGINS, "Extensions/DreamPlex")
	SKIN, LEFT, MIDDLE, RIGHT, SCROLL, WIDE = "skin", "left", "middle", "right", "scroll", "wide"
	COLUMN = 480  # what ends before belongs to the list on the left of a skin
	HEADER = 82  # what ends before is title and clock
	ROWS = 5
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

	def getStyle(self, hasUser):
		plexConfig = config.plugins.dreamplex
		return (plexConfig.serverMenuStyle if hasUser else plexConfig.mainMenuStyle).value

	def hasBanner(self, hasUser):
		return hasUser and config.plugins.dreamplex.heroBanner.value

	def getTv(self, left, top, width):
		"""@param width: with the frame. The size of the picture is left in self.tv"""
		factor = width / 692
		self.tv = round(640 * factor), round(360 * factor)
		return f"""
		<ePixmap pixmap="{join(self.FOLDER, "tv_frame.svg")}" position="{left},{top}" size="{width},{round(411 * factor)}" alphatest="blend" scale="1" zPosition="1" />
		<widget name="miniTv" position="{left + round(26 * factor)},{top + round(24 * factor)}" size="{self.tv[0]},{self.tv[1]}" backgroundColor="#ff000000" zPosition="2" />"""

	def getHelp(self, left, top, width, height, more=""):
		return f"""
		<widget source="help" render="Label" position="{left},{top}" size="{width},{height}" font="{skinLook.font};20" foregroundColor="{skinLook.grey}" backgroundColor="{skinLook.background}" transparent="1" zPosition="3" {more}/>"""

	def getSyncKey(self, left):
		return f"""
		<widget name="btn_red" position="{left},664" size="20,27" alphatest="blend" scale="1" zPosition="3" />
		<widget name="btn_redText" position="{left + 30},664" size="240,27" font="{skinLook.font};18" foregroundColor="#00ffffff" backgroundColor="{skinLook.background}" transparent="1" valign="center" noWrap="1" zPosition="3" />"""

	def getUser(self, top, lineHeight, left, positions):
		"""@param positions: x of the name, of the green key and of its text"""
		font, grey, background = skinLook.font, skinLook.grey, skinLook.background
		name, key, text = positions
		keyTop = top if key > name else top + 50
		size = 22 if lineHeight > 30 else 18
		return f"""
		<widget name="text_HomeUserLabel" position="{left},{top}" size="{name - left - 10},{lineHeight}" font="{font};{size}" foregroundColor="{grey}" backgroundColor="{background}" transparent="1" valign="center" noWrap="1" />
		<widget name="text_HomeUser" position="{name},{top}" size="{(key if key > name else name + 200) - name - 10},{lineHeight}" font="{font};{size}" foregroundColor="#00ffffff" backgroundColor="{background}" transparent="1" valign="center" noWrap="1" />
		<widget name="btn_green" position="{key},{keyTop}" size="20,27" alphatest="blend" scale="1" />
		<widget name="btn_greenText" position="{text},{keyTop}" size="260,{lineHeight}" font="{font};{size}" foregroundColor="#00ffffff" backgroundColor="{background}" transparent="1" valign="center" noWrap="1" />"""

	def getBanner(self, left=500, right=1250):
		"""Below the TV."""
		return self.getBannerAt((left, 430, 150, 225), (left + 170, 430), (right - 160, 439), (left + 170, 629), (left + 170, 458, right - left - 170, 100))

	def getBannerColumn(self, left, width):
		"""On its own beside the list."""
		return self.getBannerAt((left, 92, 150, 225), (left + 170, 92), (left + 170, 131), (left + 170, 290), (left, 336, width, 250))

	def getBannerAt(self, poster, kind, progress, key, texts):
		font, highlight, grey, background = skinLook.font, skinLook.highlight, skinLook.grey, skinLook.background
		look = f'backgroundColor="{background}" transparent="1" zPosition="3"'
		left, top, width, height = poster
		x, y, wide, high = texts
		return f"""
		<widget name="heroFrame" position="{left - 4},{top - 4}" size="{width + 8},{height + 8}" backgroundColor="{highlight}" zPosition="1" />
		<widget name="heroPoster" position="{left},{top}" size="{width},{height}" zPosition="2" />
		<widget name="heroKind" position="{kind[0]},{kind[1]}" size="200,24" font="{font};16" foregroundColor="#00ffffff" backgroundColor="{self.getDarkColor()}" halign="center" valign="center" zPosition="3" />
		<widget name="heroProgress" position="{progress[0]},{progress[1]}" size="160,6" foregroundColor="{highlight}" backgroundColor="#00303030" zPosition="3" />
		<widget name="heroTitle" position="{x},{y}" size="{wide},32" font="{font};24" foregroundColor="{highlight}" {look} valign="center" noWrap="1" />
		<widget name="heroMeta" position="{x},{y + 33}" size="{wide},26" font="Regular;18" foregroundColor="#00ffffff" {look} valign="center" noWrap="1" />
		<widget name="heroSummary" position="{x},{y + 62}" size="{wide},{high}" font="{font};17" foregroundColor="{grey}" {look} />
		<widget name="heroKey" position="{key[0]},{key[1]}" size="200,26" font="{font};17" foregroundColor="#00ffffff" backgroundColor="#00224fcf" halign="center" valign="center" zPosition="3" />"""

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
		more = self.getTv(478, 96, 554) + self.getSymbols("1046,165", 200)
		if not hasUser and not any(x.get("source") == "help" for x in kept):
			more += self.getHelp(490, 460, 750, 140, 'halign="center" ')
		return self.getScreen(name, screen, kept, more)

	def getScreen(self, name, screen, elements, more):
		"""@param elements: what is taken from the screen of the skin"""
		width, height = [int(x) for x in screen.get("size").split(",")]
		if not any(skinLook.getBox(x) == [0, 0, width, height] for x in elements):  # it shows the TV behind its panels
			more = f'<eLabel position="0,0" size="1280,720" backgroundColor="#30000000" zPosition="-3" />{more}'
		rows = "\n\t\t".join(tostring(x, encoding="unicode").strip() for x in elements)
		return f"""
	<screen name="{name}" position="0,0" size="{width},{height}" flags="wfNoBorder" backgroundColor="{screen.get("backgroundColor", skinLook.background)}" title=" " resolution="{width},{height}">
		{rows}
		{skinLook.scale(more, height / 720)}
	</screen>"""

	def moveColumn(self, screen, hasUser, style):
		"""
		The column of the skin at another place.

		@return: the elements that stay, the place of the list, and its row: height, picture and colour of the selected one
		"""
		width, height = [int(x) for x in screen.get("size").split(",")]
		factor = height / 720
		listBox = skinLook.getBox(next(x for x in screen.iter("widget") if x.get("render") == "Listbox"))
		listEnd = (listBox[0] + listBox[2]) / factor
		column, others = [], []
		for x in screen:
			element, name = deepcopy(x), x.get("name") or ""
			box = skinLook.getBox(element)
			isSymbol = element.get("source") in ("menu", "help") and element.get("render") != "Listbox"
			isTvLine = bool(box) and box[3] <= 3 * factor and box[1] > 76 * factor and box[0] > width // 4
			if isSymbol or isTvLine or name == "miniTv" or name.startswith("hero") or (not hasUser and name.startswith(("btn_", "text_HomeUser"))):
				continue
			if not box or not element.get("position"):
				others.append(element)
				continue
			left, top, right, bottom = [x / factor for x in (box[0], box[1], box[0] + box[2], box[1] + box[3])]
			if right <= self.COLUMN and left < listEnd + 30 and (bottom > self.HEADER or left < 60):
				column.append((element, box))
			elif left < 1 and right > 1270 and (bottom <= self.HEADER or bottom - top > 700):
				others.append(element)
			elif bottom - top > 700:  # the ground beside the column
				if style == self.RIGHT:
					element.set("position", f"{width - box[0] - box[2]},{box[1]}")
				else:
					element.set("position", f"0,{box[1]}")
					element.set("size", f"{width},{box[3]}")
					element.set("scale", "1")
				others.append(element)
			elif bottom <= self.HEADER:
				others.append(element)
		edges = [x[1] for x in column if not (x[0].get("name") or "").startswith(("btn_", "text_"))]  # these may be wider than what is seen
		start, end = min(x[0] for x in edges), max(x[0] + x[2] for x in edges)
		if style == self.RIGHT:
			shift = width - start - end
			if any(x[1] < 40 * factor for x in edges):  # it reaches up to the clock
				clock = [x for x in others if skinLook.getBox(x) and skinLook.getBox(x)[0] > width // 2]
				first = min((skinLook.getBox(x)[0] for x in clock), default=0)
				for x in clock:
					box = skinLook.getBox(x)
					x.set("position", f"{box[0] - first + round(30 * factor)},{box[1]}")
		else:
			shift = width // 2 - (start + end) // 2
		place = row = None
		for element, box in column:
			isLine = box[2] <= 6 * factor and box[3] > 400 * factor
			left = width - box[0] - box[2] if isLine and style == self.RIGHT else box[0] + shift
			element.set("position", f"{left},{box[1]}")
			if left + box[2] > width:  # a text with more room than it needs
				element.set("size", f"{width - left},{box[3]}")
			if element.get("render") == "Listbox":
				rowHeight = int(search(r'"itemHeight": *([0-9]+)', element.find("convert").text)[1])
				place = [round(x / factor) for x in (left, box[1], box[2], box[3])]
				row = round(rowHeight / factor), element.get("selectionPixmap"), element.get("foregroundColorSelected", "#00ffffff")
				if style == self.SCROLL:
					continue
			others.append(element)
		return others, place, row

	def getMovedScreen(self, name, screen, hasUser, style):
		elements, (left, top, width, height), row = self.moveColumn(screen, hasUser, style)
		more = self.getSide(hasUser, True) if style == self.RIGHT else self.getSides(hasUser, True)
		if style == self.SCROLL:
			more = self.getLines(left, 360 - self.ROWS * row[0] // 2, width, row) + more  # the list before the pictures, see getSkin()
		return self.getScreen(name, screen, elements, more)

	def getBar(self):
		"""Colours of the bar, in the colour of the skin, but not brown: a skin with orange has a grey one."""
		red, green, blue = bytes.fromhex(skinLook.selected[-6:])
		if red > green > blue and green > red * 0.4 or min(red, green, blue) > 200:
			return "#0026292c", "#000c0e10", "#0044484c"
		return [f"#00{bytes(int(x * y) for x in (red, green, blue)).hex()}" for y in (0.4, 0.12, 0.65)]

	def getDarkColor(self):
		"""The one of what is selected, white letters are in front of it."""
		color = bytes.fromhex(skinLook.selected[-6:])
		return f"#00{bytes(x * 90 // max(color) if min(color) > 150 else x for x in color).hex()}"

	def getGround(self, left, top, width, height, start, end, line, layer):
		"""A surface that gets darker, from strips: a picture would have one colour only."""
		colors = [bytes.fromhex(x[-6:]) for x in (start, end)]
		parts, count = [], 12
		for x in range(count):  # each one reaches down to the end, so there is no gap between them
			color = bytes((a * (count - 1 - x) + b * x) // (count - 1) for a, b in zip(*colors)).hex()
			offset = height * x // count
			parts.append(f'<eLabel position="{left},{top + offset}" size="{width},{height - offset}" backgroundColor="#00{color}" zPosition="{layer}" />')
		parts.append(f'<eLabel position="{left},{top}" size="{width},1" backgroundColor="{line}" zPosition="{layer}" />')
		return "\n\t\t" + "\n\t\t".join(parts)

	def getLabel(self, position, box, size, color):
		return f"""
		<widget name="{f"{position:+d}" if position else "0"}" position="{box[0]},{box[1]}" size="{box[2]},{box[3]}" font="{skinLook.font};{size}" foregroundColor="{color}" backgroundColor="{skinLook.background}" transparent="1" halign="center" valign="center" noWrap="1" zPosition="8" />"""

	def getHiddenList(self):
		"""It holds the selection for the labels."""
		return """
		<widget source="menu" render="Listbox" position="0,0" size="1,0" zPosition="-1">
			<convert type="StringList" />
		</widget>"""

	def getLines(self, left, top, width, row=None):
		"""The entries move, the selected one is always the one in the middle."""
		height, picture, self.selectedColor = row or (56, None, "#00ffffff")
		middle = top + self.ROWS // 2 * height
		if picture:
			ground = f"""
		<ePixmap pixmap="{picture}" position="{left},{middle}" size="{width},{height}" alphatest="blend" scale="1" zPosition="7" />"""
		else:
			start, end, line = self.getBar()
			ground = self.getGround(left, top, width, self.ROWS * height, start, end, line, 6) + self.getGround(left, middle, width, height, skinLook.selected, self.getShade(), skinLook.highlight, 7)
		labels = [self.getLabel(x, (left + 8, middle + x * height, width - 16, height), 24 if x else 28, "#00ffffff") for x in range(-2, 3)]
		return self.getHiddenList() + ground + "".join(labels)

	def getWide(self, top, height):
		start, end, line = self.getBar()
		self.selectedColor = skinLook.highlight
		labels = [self.getLabel(x, (512 + x * 256 + 8, top, 240, height), 24, "#00ffffff") for x in range(-2, 3)]
		return self.getGround(0, top, 1280, height, start, end, line, 6) + self.getGround(512, top + height - 4, 256, 4, skinLook.highlight, skinLook.highlight, skinLook.highlight, 7) + "".join(labels)

	def getShade(self):
		return f"#00{bytes(int(x * 0.6) for x in bytes.fromhex(skinLook.selected[-6:])).hex()}"

	def getRow(self):
		"""One entry of the list: a piece of the bar that the other menu has."""
		selected = skinLook.selected
		start, end, line = self.getBar()
		dark = self.getShade()
		return f"""{{"template": [
				MultiContentEntryLinearGradient(pos = (0, 0), size = (410, 48), startColor = "{start}", endColor = "{end}", startColorSelected = "{selected}", endColorSelected = "{dark}"),
				MultiContentEntryLinearGradient(pos = (0, 0), size = (410, 1), startColor = "{line}", endColor = "{line}", startColorSelected = "{skinLook.highlight}", endColorSelected = "{skinLook.highlight}"),
				MultiContentEntryLinearGradient(pos = (0, 48), size = (410, 2), startColor = "#00000000", endColor = "#00000000", startColorSelected = "#00000000", endColorSelected = "#00000000"),
				MultiContentEntryText(pos = (16, 0), size = (384, 48), flags = RT_HALIGN_LEFT | RT_VALIGN_CENTER | RT_BLEND, text = 0)
			], "fonts": [gFont("{skinLook.font}", 26)], "itemHeight": 50}}"""

	def getList(self, left):
		return f"""
		<widget source="menu" render="Listbox" position="{left},72" size="410,550" foregroundColor="{skinLook.grey}" backgroundColor="{skinLook.background}" transparent="1" foregroundColorSelected="#00ffffff" backgroundColorSelected="{skinLook.selected}" scrollbarMode="showOnDemand" enableWrapAround="1">
			<convert type="TemplatedMultiContent">{self.getRow()}</convert>
		</widget>"""

	def getSide(self, hasUser, hasUserAlready=False, left=30):
		"""TV and picture in the wide place beside a list."""
		top = 84 if hasUserAlready else 72  # in the screen of a skin the clock can be above
		if self.hasBanner(hasUser):
			more = self.getTv(left, top, 519) + self.getSymbols(f"{left + 545},126", 200) + self.getBanner(left, left + 750)
			user = 385, 27, left, (left + 180, left + 460, left + 490)
		else:
			more = self.getTv(left, top, 692) + self.getSymbols(f"{left},500", 150)
			user = 530, 35, left + 170, (left + 360, left + 170, left + 200)
			if not hasUser:
				more += self.getHelp(left + 170, 505, 560, 140, 'valign="center" ')
		return more + (self.getUser(*user) if hasUser and not hasUserAlready else "")

	def getSides(self, hasUser, hasUserAlready=False):
		"""The same on both sides of a list in the middle."""
		more = self.getTv(30, 72, 380)
		if self.hasBanner(hasUser):
			more += self.getSymbols("120,330", 200) + self.getBannerColumn(880, 370)
		else:
			more += self.getSymbols("965,90", 200)
			if not hasUser:
				more += self.getHelp(880, 320, 370, 260, 'halign="center" ')
		return more + (self.getUser(560, 35, 30, (210, 30, 60)) if hasUser and not hasUserAlready else "")

	def getAbove(self, hasUser):
		"""And above the bar."""
		if self.hasBanner(hasUser):
			more = self.getTv(30, 64, 430) + self.getSymbols("1010,90", 200) + self.getWide(336, 74) + self.getBanner(34, 1250)
			user = 170, 35, 500, (680, 500, 530)
		else:
			more = self.getTv(30, 64, 598) + self.getSymbols("820,130", 230) + self.getWide(440, 100)
			user = 570, 35, 40, (220, 40, 70)
			if not hasUser:
				more += self.getHelp(40, 560, 1200, 90)
		return more + (self.getUser(*user) if hasUser else "")

	def getSkin(self, name, hasUser, style):
		skinLook.read()
		own = self.getOwnScreen(hasUser) if style != self.WIDE else None
		if own is not None:
			return self.fillOwnScreen(name, own, hasUser) if style == self.LEFT else self.getMovedScreen(name, own, hasUser, style)
		if style == self.WIDE:
			body = self.getHiddenList() + self.getAbove(hasUser)  # the first one at the menu holds the selection, and that is no picture
		elif style == self.LEFT:
			body = self.getList(30) + self.getSide(hasUser, left=500)
		elif style == self.RIGHT:
			body = self.getList(840) + self.getSide(hasUser)
		else:
			body = (self.getList(435) if style == self.MIDDLE else self.getLines(435, 220, 410)) + self.getSides(hasUser)
		if hasUser:
			body += self.getSyncKey(840 if style == self.RIGHT else 30)
		return skinLook.build(name, body.strip())

	def apply(self, screen, name, hasUser=False):
		"""Before the elements of the screen are made, after the settings of the skin were read."""
		style = self.getStyle(hasUser)
		own = self.getOwnScreen(hasUser) if style == self.LEFT else None
		if style != self.SKIN and not (own is not None and self.hasTv(own)):  # else nothing is missing there
			size = getDesktop(0).size()
			name = f"{name}{style.capitalize()}"
			screen.skinName = [name]
			screen.skin = self.getSkin(name, hasUser, style)
			screen.g_horizontal_menu = style in (self.SCROLL, self.WIDE)
			if screen.g_horizontal_menu:
				screen.highlightedColor, screen.normalColor = self.selectedColor, "#00ffffff"
			screen.miniTv = True
			screen.width, screen.height = self.tv[0] * size.width() // 1280, self.tv[1] * size.height() // 720


menuStyle = MenuStyle()
