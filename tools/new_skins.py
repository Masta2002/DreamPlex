#!/usr/bin/env python3
"""Makes the FHD versions of the skins Carousel and Glass from the default one.

Carousel: the two menus of the skin in the pull request of discovery81 (GPL),
	a list on the left and a banner with suggestions; the rest is the default.
Glass: clear panels above the picture of the TV or of the title, the list on
	the left and large posters. All pictures are drawn here.

Run it after a change of default_FHD, and make_skins.py after it.
"""
from os import makedirs
from os.path import dirname, isfile, join
from re import DOTALL, compile as reCompile

from PIL import Image, ImageDraw

SKINS = join(dirname(dirname(__file__)), "src", "DreamPlex", "skins")
BOX = "/usr/lib/enigma2/python/Plugins/Extensions/DreamPlex/skins"
DEFAULT = f"{BOX}/default_FHD"
FLAGS = 'title=" " flags="wfNoBorder"'


def read(name, part):
	with open(join(SKINS, name, part), encoding="utf-8") as handle:
		return handle.read()


def write(name, part, content):
	makedirs(join(SKINS, name), exist_ok=True)
	with open(join(SKINS, name, part), "w", encoding="utf-8", newline="\n") as handle:
		handle.write(content)


def replaceScreen(skin, name, body, color="transparent"):
	screen = f'<screen name="{name}" position="0,0" size="1920,1080" {FLAGS} backgroundColor="{color}">\n{body}\n  </screen>'
	pattern = reCompile(rf'<screen name="{name}".*?</screen>', DOTALL)
	assert len(pattern.findall(skin)) == 1, name
	return pattern.sub(lambda x: screen, skin)


def element(name, box, more, kind="name"):
	x, y, width, height = box
	return f'    <widget {kind}="{name}" position="{x},{y}" size="{width},{height}" {more} />'


def label(name, box, size, color="foreground", more="", layer=5):
	return element(name, box, f'zPosition="{layer}" font="OpenSans; {size}" foregroundColor="{color}" backgroundColor="background" transparent="1" {more}'.rstrip())


def area(box, color, layer=-1):
	x, y, width, height = box
	return f'    <eLabel position="{x},{y}" size="{width},{height}" zPosition="{layer}" backgroundColor="{color}" />'


def frame(box, color):
	"""Four lines: without live TV nothing covers what is inside."""
	x, y, width, height = box
	return [area(z, color, 0) for z in ((x, y, width, 2), (x, y + height - 2, width, 2), (x, y, 2, height), (x + width - 2, y, 2, height))]


def drawBar(path, size, color, ground):
	"""For the selected row, fades out to the right. Enigma2 leaves out what is half transparent, so it is mixed with the ground here."""
	bar = Image.new("RGB", size)
	for x in range(size[0]):
		ImageDraw.Draw(bar).line((x, 0, x, size[1]), fill=tuple(int(under + (over - under) * (130 - 100 * x / size[0]) / 255) for over, under in zip(color, ground)))
	ImageDraw.Draw(bar).rectangle((0, 0, 5, size[1]), fill=color)
	bar.save(path, optimize=True)


def picture(path, box, more='alphatest="blend"', layer=1):
	x, y, width, height = box
	return f'    <ePixmap pixmap="{path}" position="{x},{y}" size="{width},{height}" zPosition="{layer}" {more} />'


def listbox(source, box, itemHeight, size, template, selection, more=""):
	x, y, width, height = box
	return f"""    <widget source="{source}" render="Listbox" position="{x},{y}" size="{width},{height}" zPosition="6" scrollbarMode="showNever" transparent="1" foregroundColor="grey" foregroundColorSelected="foreground" backgroundColor="background" selectionPixmap="{selection}" {more}>
      <convert type="TemplatedMultiContent">
        {{"template": [ {template} ], "fonts": [gFont("OpenSans", {size})], "itemHeight": {itemHeight}, "scrollbarMode": "showNever"}}
      </convert>
    </widget>"""


def menuPicture(path, kind, box):
	x, y, width, height = box
	return f"""    <widget source="menu" render="Pixmap" pixmap="{path}" zPosition="3" position="{x},{y}" size="{width},{height}" alphatest="blend">
      <convert type="MenuEntryCompare">{kind}</convert>
      <convert type="ConditionalShowHide" />
    </widget>"""


def clock(form, box, size, color="foreground", align="center"):
	x, y, width, height = box
	return f"""    <widget source="global.CurrentTime" render="Label" position="{x},{y}" size="{width},{height}" zPosition="4" font="OpenSans; {size}" halign="{align}" valign="center" foregroundColor="{color}" backgroundColor="background" transparent="1">
      <convert type="ClockToText">{form}</convert>
    </widget>"""


def row(width, height, x=22):
	return f"MultiContentEntryText(pos = ({x}, 0), size = ({width - x - 10}, {height}), flags = RT_HALIGN_LEFT | RT_VALIGN_CENTER, text = 0)"


def user(x, y):
	return [
		label("text_HomeUserLabel", (x, y, 200, 34), 24, "grey", 'valign="center"'),
		label("text_HomeUser", (x + 205, y, 230, 34), 24, "foreground", 'valign="center"'),
		element("btn_green", (x, y + 42, 30, 40), 'zPosition="5" alphatest="blend"'),
		label("btn_greenText", (x + 40, y + 42, 390, 40), 24, "grey", 'valign="center"'),
	]


ENTRIES_MAIN = (("dreamplex", "serverEntry"), ("menu_system", "settingsEntry"), ("menu_system", "systemEntry"), ("menu_tv", "LiveTv"), ("menu_info", "aboutEntry"))
ENTRIES_SERVER = (("menu_movies", "movieEntry"), ("menu_shows", "showEntry"), ("menu_music", "musicEntry"), ("menu_photos", "pictureEntry"), ("dreamplex", "mixedEntry"), ("dreamplex", "serverFilter"))


def getHero(x, y, width, frame):
	"""The banner of DP_Hero in a box of 330 lines."""
	left = x + 250
	return [
		element("heroFrame", (x - 6, y - 6, 232, 342), f'zPosition="1" backgroundColor="{frame}"'),
		element("heroPoster", (x, y, 220, 330), 'zPosition="2" alphatest="blend"'),
		element("heroKind", (left, y, 280, 34), f'zPosition="5" font="OpenSans; 20" halign="center" valign="center" foregroundColor="black" backgroundColor="{frame}"'),
		element("heroProgress", (x + width - 260, y + 13, 260, 8), 'zPosition="5" borderWidth="1" borderColor="grey" foregroundColor="foreground" backgroundColor="background"'),
		label("heroTitle", (left, y + 42, width - 250, 46), 32, "foreground", 'valign="center" noWrap="1"'),
		label("heroMeta", (left, y + 90, width - 250, 36), 23, "bernstein", 'valign="center" noWrap="1"'),
		label("heroSummary", (left, y + 132, width - 250, 150), 23, "grey"),
		element("heroKey", (left, y + 292, 260, 34), 'zPosition="5" font="OpenSans; 22" halign="center" valign="center" noWrap="1" foregroundColor="foreground" backgroundColor="#00224fcf"'),
	]


class Carousel:
	NAME = "Carousel_FHD"
	AMBER = "#00e69405"

	def make(self):
		images = f"{BOX}/{self.NAME}/images"
		skin = read("default_FHD", "skin.xml")
		pictures = (1450, 150, 350, 350)
		side = [picture(f"{DEFAULT}/images/background.png", (0, 0, 1920, 1080), 'transparent="1"', -2), area((0, 64, 500, 1016), "background20"), '    <panel name="clockpanel" />', '    <panel name="Title" />']
		selection = f"{images}/focus_list.png"
		main = side + [
			listbox("menu", (20, 90, 460, 960), 80, 32, row(460, 80), selection, 'enableWrapAround="1"'),
			*frame((538, 116, 704, 398), self.AMBER),
			element("miniTv", (540, 118, 700, 394), 'zPosition="1" backgroundColor="background-pig"'),
			picture(f"{images}/hero_filler.png", (540, 586, 700, 460)),
			clock("Format:%A, %d. %B %Y", (560, 806, 660, 50), 28, "grey"),
			clock("Default", (560, 846, 660, 50), 32)]
		main += [menuPicture(f"{DEFAULT}/picons/{x}.png", y, pictures) for x, y in ENTRIES_MAIN]
		server = side + [
			listbox("menu", (20, 90, 460, 812), 58, 27, row(460, 58), f"{images}/focus_server.png"),
			*frame((538, 126, 704, 398), self.AMBER),
			element("miniTv", (540, 128, 700, 394), 'zPosition="1" backgroundColor="background-pig"')]
		server += [menuPicture(f"{DEFAULT}/picons/{x}.png", y, pictures) for x, y in ENTRIES_SERVER] + getHero(540, 610, 1320, self.AMBER) + user(30, 960)
		skin = replaceScreen(replaceScreen(skin, "DPS_MainMenu", "\n".join(main)), "DPS_ServerMenu", "\n".join(server))
		write(self.NAME, "skin.xml", skin)
		params = read("default_FHD", "params").replace('type="horizontal"', 'type="vertical"')
		for name, size in (("main_menu", (700, 394)), ("server_menu", (700, 394))):
			params = reCompile(rf'(<screen name="{name}" miniTv="True") height="\d+" width="\d+"').sub(rf'\1 height="{size[1]}" width="{size[0]}"', params)
		write(self.NAME, "params", params)
		folder = join(SKINS, self.NAME, "images")
		assert isfile(join(folder, "hero_filler.png")), "the picture from the pull request"
		drawBar(join(folder, "focus_list.png"), (460, 80), (230, 148, 5), (33, 33, 33))
		drawBar(join(folder, "focus_server.png"), (460, 58), (230, 148, 5), (33, 33, 33))


class Glass:
	NAME = "Glass_FHD"
	PANEL, LINE, ACCENT = "#40080c10", "#0050606a", "#0040c4d8"
	SELECTED = "#1d5866"

	def __init__(self):
		self.images = f"{BOX}/{self.NAME}/images"

	def panel(self, box):
		"""A clear area with a fine line around it."""
		return [area(box, self.PANEL, -1)] + frame(box, self.LINE)

	def getClock(self):
		return self.panel((1560, 30, 330, 84)) + [clock("Default", (1570, 34, 140, 76), 46), area((1716, 46, 2, 52), self.ACCENT, 1), clock("Format:%A", (1726, 38, 156, 34), 22, "foreground", "left"), clock("Format:%d.%m.%Y", (1726, 70, 156, 34), 22, "grey", "left")]

	def getHead(self, height):
		title = '    <widget source="Title" render="Label" position="62,40" size="590,60" zPosition="4" font="OpenSans; 34" valign="center" noWrap="1" foregroundColor="bernstein" backgroundColor="background" transparent="1" />'
		return self.panel((40, 30, 640, height)) + [area((40, 30, 6, height), self.ACCENT, 1), title, area((62, 106, 596, 2), self.LINE, 1)]

	def getKeys(self):
		keys = [area((710, 1026, 1180, 48), self.PANEL, 1)]  # the picture behind it can be white
		for x, width, color in ((720, 235, "red"), (995, 200, "green"), (1235, 225, "yellow"), (1500, 373, "blue")):  # the texts of blue are the longest
			keys += [element(f"btn_{color}", (x, 1030, 30, 40), 'zPosition="6" alphatest="blend"'), label(f"btn_{color}Text", (x + 38, 1030, width - 38, 40), 23, "foreground", 'halign="left" valign="center" noWrap="1"', 6)]
		return keys

	def getView(self, old, poster, info, text, step=34):
		"""
		@param old: screen of the default skin, its pictures for codec and so on are taken
		@param poster, info, text: the boxes of the poster, the rows with facts and the summary
		@param step: height of a row
		"""
		icons = f"{DEFAULT}/icons"
		x, y, width = info
		body = self.getHead(1020) + self.getClock()
		body.append(listbox("listview", (46, 120, 628, 850), 50, 28, "MultiContentEntryText(pos = (52, 0), size = (566, 50), flags = RT_HALIGN_LEFT | RT_VALIGN_CENTER, text = 0), MultiContentEntryPixmapAlphaTest(pos = (16, 13), size = (24, 24), png = 3)", f"{self.images}/focus_list.png"))
		for name, left, wide, align in (("totalLabel", 62, 130, "left"), ("total", 196, 80, "left"), ("paginationLabel", 420, 130, "right"), ("pagination", 558, 100, "left")):
			body.append(label(name, (left, 992, wide, 40), 24, "bernstein" if name.endswith("Label") else "foreground", f'halign="{align}" valign="center"', 7))
		body.append(element("poster", poster, 'zPosition="50" alphatest="blend" transparent="1"'))
		body.append(element("threeD", (poster[0], poster[1], 54, 36), 'zPosition="51" font="OpenSans; 26" halign="center" valign="center" foregroundColor="#00ffffff" backgroundColor="#00c04000"'))
		body.append(element("casePic", (poster[0], 1176, 240, 292), 'zPosition="49" alphatest="blend"'))
		body.append(label("title", (x, y, width, 56), 38, "foreground", 'halign="left" valign="center" noWrap="1"'))
		body.append(label("tag", (x, y + 56, width - 160, 34), 23, "grey", 'halign="left" valign="center" noWrap="1"'))
		body.append(picture(f"{icons}/five_stars_dark-fs8.png", (x + width - 141, y + 60, 141, 29), 'alphatest="blend" transparent="1"', 8))
		body.append(element("rating_stars", (x + width - 141, y + 60, 141, 29), f'zPosition="9" transparent="1" orientation="orHorizontal" pixmap="{icons}/five_stars_bright-fs8.png"'))
		place = x
		for name, wide, high in (("resolution", 102, 38), ("sound", 80, 38), ("aspect", 64, 48), ("codec", 100, 48), ("rated", 64, 64)):
			pixmaps = reCompile(rf'<widget name="{name}"[^>]*pixmaps="([^"]*)"').search(old)[1]
			body.append(element(name, (place, y + 100 + (64 - high) // 2, wide, high), f'zPosition="49" transparent="1" alphatest="blend" pixmaps="{pixmaps}"'))
			place += wide + min(24, (width - 410) // 4)
		body.append(label("infoLabel", (720, y - 52, 200, 36), 22, "bernstein", 'valign="center"'))
		body.append(label("info", (925, y - 52, 420, 36), 22, "foreground", 'valign="center" noWrap="1"'))
		# those of a film and those of a show share the lines, one of them is hidden
		lines = (("year",), ("genre",), ("writer",), ("director", "grandparentTitle"), ("cast", "childCount"), ("leafCount",), ("subtitles", "viewedLeafCount"), ("audio", "unviewedLeafCount"), ("studio",), ("duration",))
		for index, names in enumerate(lines):
			top = y + 166 + index * step
			for name in names:
				if name == "grandparentTitle":
					body.append(label(name, (x, top, width, step), step * 2 // 3, "bernstein", 'halign="left" noWrap="1"'))
				else:
					body.append(label(f"{name}Label", (x, top, 140, step), step * 2 // 3, "bernstein", 'halign="left" noWrap="1"'))
					body.append(label(name, (x + 145, top, width - 145, 2 * step if name == "cast" else step), step * 2 // 3, "foreground", 'halign="left"'))
		body.append(label("shortDescription", text, 25, "foreground", 'halign="left"', 10))
		for index, name in enumerate(("videoCodec", "bitrate", "videoFrameRate", "audioChannels", "aspectRatio", "videoResolution", "audioCodec", "file")):
			top = text[1] + index * 34
			body.append(label(f"{name}Label", (text[0], top, 190, 34), 22, "bernstein", 'halign="left" noWrap="1"', 9))
			body.append(label(name, (text[0] + 195, top, text[2] - 195, max(34, text[1] + text[3] - top) if name == "file" else 34), 22, "foreground", 'halign="left"', 9))
		body += [f'    <widget name="{x}" position="0,0" size="1920,1080" zPosition="{y}" backgroundColor="{z}" />' for x, y, z in (("backdrop", -3, "background40"), ("stillPicture", -30, "background-pig"), ("miniTv", -4, "background-pig"))]
		body.append('    <widget name="number_key_popup" position="center,center" size="75,80" zPosition="51" font="OpenSans;70" foregroundColor="bernstein" transparent="1" />')
		body += [label(f"L{x}", (1770 + x * 22, 132, 22, 26), 18, "grey", 'halign="center"', 10) for x in (1, 2, 3, 4)]
		return "\n".join(body + self.getKeys())

	def getPlayer(self):
		gauge = """    <widget source="session.CurrentService" render="Progress" position="280,962" size="1570,8" zPosition="4" foregroundColor="bernstein" backgroundColor="background40" transparent="1">
      <convert type="ServicePosition">Position</convert>
    </widget>"""
		times = "\n".join(f"""    <widget source="session.CurrentService" render="Label" position="{x},980" size="240,44" zPosition="4" font="OpenSans; 30" halign="{align}" valign="center" foregroundColor="foreground" backgroundColor="background" transparent="1">
      <convert type="ServicePosition">{kind}</convert>
    </widget>""" for x, align, kind in ((280, "left", "Position"), (945, "center", "Length"), (1610, "right", "Remaining")))
		title = '    <widget source="mediaTitle" render="Label" position="280,786" size="1180,50" zPosition="4" font="OpenSans; 36" valign="center" noWrap="1" foregroundColor="foreground" backgroundColor="background" transparent="1" />'
		body = self.panel((30, 770, 1860, 280)) + self.getClock() + [area((30, 770, 6, 280), self.ACCENT, 1), area((280, 965, 1570, 2), self.LINE, 3), title, gauge, times]
		body += [element("poster", (54, 776, 195, 268), 'zPosition="49" alphatest="blend" transparent="1"'), label("endingTime", (1470, 786, 380, 50), 28, "bernstein", 'halign="right" valign="center" noWrap="1"'), label("shortDescription", (280, 840, 1570, 114), 26, "grey")]
		body.append(element("bufferslider", (280, 1034, 500, 8), f'zPosition="10" transparent="1" pixmap="{self.images}/progress-fs8.png"'))
		return "\n".join(body)

	def make(self):
		skin = read("default_FHD", "skin.xml")
		old = reCompile(r'<screen name="DPS_ViewBackdrop".*?</screen>', DOTALL).search(skin)[0]
		selection = f"{self.images}/focus_list.png"
		main = self.getHead(1020) + self.getClock() + [listbox("menu", (46, 120, 628, 900), 60, 32, row(628, 60), selection, 'enableWrapAround="1"')]
		server = self.getHead(1020) + self.getClock() + [listbox("menu", (46, 120, 628, 795), 53, 29, row(628, 53), selection)] + user(62, 948)
		server += [element("heroBack", (720, 690, 1170, 360), f'zPosition="0" backgroundColor="{self.PANEL}"')] + getHero(736, 706, 1134, self.ACCENT)
		skin = replaceScreen(replaceScreen(skin, "DPS_MainMenu", "\n".join(main)), "DPS_ServerMenu", "\n".join(server))
		# all of the picture with the facts below it, and one with a large poster
		body = self.panel((710, 540, 1180, 480))
		skin = replaceScreen(skin, "DPS_ViewBackdrop", "\n".join(body) + "\n" + self.getView(old, (730, 574, 274, 412), (1024, 550, 440), (1484, 550, 390, 460), 30), "background-pig")
		body = self.panel((710, 130, 1180, 890))
		skin = replaceScreen(skin, "DPS_ViewList", "\n".join(body) + "\n" + self.getView(old, (1350, 160, 520, 780), (735, 145, 590), (735, 665, 590, 345)), "background-pig")
		for name in ("DPS_VideoPlayer", "DPS_MusicPlayer"):
			skin = replaceScreen(skin, name, self.getPlayer())
		for name in self.drawPictures():
			skin = skin.replace(f"{DEFAULT}/images/{name}.png", f"{self.images}/{name}.png")
		skin = skin.replace('name="bernstein" value="#00f0a30a"', f'name="bernstein" value="{self.ACCENT}"')
		write(self.NAME, "skin.xml", skin)
		params = read("default_FHD", "params").replace('type="horizontal"', 'type="vertical"').replace("#e69405", self.ACCENT[0] + self.ACCENT[3:]).replace("#af6f01", self.SELECTED)
		params = reCompile(r'(<screen name="(?:main|server)_menu") miniTv="True" height="\d+" width="\d+"').sub(r'\1 miniTv="False"', params)
		params = self.makeViews(params)
		write(self.NAME, "params", params)

	def makeViews(self, params):
		"""Nothing moves in the views of this skin, so only what is shown and hidden is taken over."""
		both = {}
		for kind in ("movieView", "showView"):
			view = reCompile(rf'[ \t]*<{kind} name="Backdrop".*?</{kind}>\n', DOTALL).search(params)[0]
			view = reCompile(r'\s*<element name="[^"]*"(?: [xy]Coord="\d+")+\s*/>').sub("", reCompile(r' [xy]Coord="\d+"(?=[^>]*visible)|(?<=")(?: [xy]Coord="\d+")+(?=\s*/>)').sub("", view))
			view = reCompile(r'\s*<element name="[^"]*"\s*/>').sub("", view)
			both[kind] = view
			large = view.replace('name="Backdrop"', 'name="List"').replace('type="Backdrop"', 'type="List"').replace('screen="DPS_ViewBackdrop"', 'screen="DPS_ViewList"')
			params = reCompile(rf'[ \t]*<{kind} name="List".*?</{kind}>\n', DOTALL).sub(lambda x: self.setSizes(large, 520, 780), params)
			params = reCompile(rf'[ \t]*<{kind} name="Backdrop".*?</{kind}>\n', DOTALL).sub(lambda x: self.setSizes(view, 274, 412), params)
		music = reCompile(r'<musicView name="List".*?</musicView>', DOTALL).search(params)[0]
		new = self.setSizes(reCompile(r' [xy]Coord="\d+"').sub("", music), 520, 780)
		new = reCompile(r'backdropVideoHeight="\d+" backdropVideoWidth="\d+"').sub('backdropVideoHeight="1080" backdropVideoWidth="1920"', new)
		new = reCompile(r'backdropHeight="\d+" backdropWidth="\d+"').sub('backdropHeight="1080" backdropWidth="1920"', new)
		return params.replace(music, new)

	def setSizes(self, view, width, height):
		view = reCompile(r'posterHeight="\d+" posterWidth="\d+"').sub(f'posterHeight="{height}" posterWidth="{width}"', view)
		return reCompile(r'itemsPerPage="\d+"').sub('itemsPerPage="17"', view)

	def drawPictures(self):
		"""@return: names of the pictures that take the place of those of the default skin"""
		folder = join(SKINS, self.NAME, "images")
		makedirs(folder, exist_ok=True)
		accent = tuple(int(self.ACCENT[x:x + 2], 16) for x in (3, 5, 7))
		dark = Image.new("RGB", (1, 1080))
		for y in range(1080):
			dark.putpixel((0, y), tuple(int(top + (end - top) * y / 1079) for top, end in zip((20, 30, 38), (6, 9, 12))))
		dark = dark.resize((1920, 1080))
		ImageDraw.Draw(dark).rectangle((0, 56, 1919, 57), fill=(80, 96, 106))
		dark.save(join(folder, "background2.png"), optimize=True)
		box = Image.new("RGB", (1860, 130), (16, 24, 30))
		ImageDraw.Draw(box).rectangle((0, 0, 1859, 129), outline=(80, 96, 106), width=2)
		box.save(join(folder, "hintbox.png"), optimize=True)
		for name, size in (("focus_list", (628, 60)), ("focus_settings", (1840, 40))):
			drawBar(join(folder, f"{name}.png"), size, accent, (16, 24, 30))
		Image.new("RGBA", (500, 8), accent + (255,)).save(join(folder, "progress-fs8.png"), optimize=True)
		return ("background2", "hintbox", "focus_list", "focus_settings", "progress-fs8")


if __name__ == "__main__":
	Carousel().make()
	Glass().make()
