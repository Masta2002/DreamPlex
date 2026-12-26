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
from os import W_OK, access, listdir
from os.path import exists, isdir, isfile, ismount, join, realpath
from xml.etree import ElementTree

from Components.config import ConfigSelection, config
from Tools.Directories import SCOPE_CURRENT_SKIN, SCOPE_PLUGINS, SCOPE_SKIN, resolveFilename

from . import _, __version__  # _ is translation
from .__common__ import checkDirectory, getBoxInformation, getBoxResolution, getSkinResolution, loadSkinParams, logFile, printl2 as printl, registerPlexFonts
from .__plugin__ import Plugin, registerPlugin
from .DP_Config import defaultCacheFolderPath, defaultConfigFolderPath, defaultMediaFolderPath, defaultPlayerTempPath, initPlexServerConfig
from .DP_SkinLoader import skinLoader
from .DP_ViewFactory import getAllViews
from .DPH_Singleton import Singleton


class Environment:
	"""Everything the screens need, set up when somebody opens the plugin and
	not at the start of enigma2. A changed skin is loaded at the next opening."""

	# a skin can have a folder for each, <name>_FHD: it changes with the skin of the box
	RESOLUTIONS = ("HD", "FHD", "WQHD")

	def __init__(self):
		self.prepared = False
		self.loadedSkin = None
		self.skinProblem = None

	def open(self):
		"""@return: what is wrong with the chosen skin, or None"""
		self.skinProblem = None
		if not self.prepared:
			initPlexServerConfig()
			self.initFolders()
			self.logSettings()
			self.registerLibraries()
		self.initSkinChoices()
		self.loadSkin()
		self.initViewChoices()
		self.prepared = True
		return self.skinProblem

	# folders

	def initFolders(self):
		"""A receiver without a hard disk has no /hdd: use a USB stick, or the
		memory for what can be loaded again."""
		plexConfig = config.plugins.dreamplex
		storage = next((x for x in ("/media/hdd", "/media/usb") if ismount(realpath(x))), None)
		for item, default, fallback in (
			(plexConfig.playerTempPath, defaultPlayerTempPath, "/tmp/dreamplex/"),
			(plexConfig.mediafolderpath, defaultMediaFolderPath, "/tmp/dreamplex/media/"),
			(plexConfig.cachefolderpath, defaultCacheFolderPath, "/tmp/dreamplex/cache/"),
			(plexConfig.configfolderpath, defaultConfigFolderPath, "/etc/enigma2/dreamplex/"),
		):
			checkDirectory(item.value)
			if item.value == default and not (isdir(default) and access(default, W_OK)):
				item.value = default.replace("/hdd/", f"{storage}/") if storage else fallback
				printl(f"{default} cannot be used, taking {item.value}", self, "W")
				checkDirectory(item.value)
		checkDirectory(logFile.getFolder())

	# skin

	def initSkinChoices(self):
		choices = []
		folder = config.plugins.dreamplex.skinfolderpath.value
		if isdir(folder):
			choices = sorted({self.getSkinName(x) for x in listdir(folder) if isdir(join(folder, x))})
		if "default" not in choices:
			choices.append("default")
		# skins of the box that bring screens for this plugin
		boxSkins = resolveFilename(SCOPE_SKIN)
		if isdir(boxSkins):
			choices += sorted(f"~{x}" for x in listdir(boxSkins) if isfile(join(boxSkins, x, "skin_dreamplex.xml")))
		if self.prepared:
			config.plugins.dreamplex.skin.setChoices(choices, default="default")
		else:
			config.plugins.dreamplex.skin = ConfigSelection(default="default", choices=choices)

	def getSkinName(self, folder):
		name, x, resolution = folder.rpartition("_")
		return name if resolution in self.RESOLUTIONS else folder

	def getSkinFiles(self, name):
		"""@return: skin file, params file"""
		skins = resolveFilename(SCOPE_PLUGINS, "Extensions/DreamPlex/skins")
		if name.startswith("~"):
			folder = join(resolveFilename(SCOPE_SKIN), name[1:])
			params = join(folder, "skin_dreamplex_params.xml")
			return join(folder, "skin_dreamplex.xml"), params if isfile(params) else self.getSkinFiles("default")[1]
		resolution = getBoxResolution()
		# without an own version the FHD one, enigma2 scales it; the HD one can be without a resolution
		versions = [f"{name}_{resolution}", name] if resolution == "HD" else [f"{name}_{resolution}", f"{name}_FHD", name]
		folders = [join(x, y) for y in versions for x in (config.plugins.dreamplex.skinfolderpath.value, skins)]
		folder = next((x for x in folders if isdir(x)), join(skins, name))
		return join(folder, "skin.xml"), join(folder, "params")

	def checkSkin(self, name):
		"""A skin with an error used to end in a crash of enigma2 while it opened
		a screen, or at every start. @return: what is wrong with it, or None"""
		problem = None
		for path in self.getSkinFiles(name):
			try:
				tree = ElementTree.parse(path).getroot()
			except (OSError, ElementTree.ParseError) as error:
				problem = str(error)
				break
			pictures = {z.strip() for x in tree.iter() for y in ("pixmap", "pixmaps", "path") if x.get(y) for z in x.get(y).split(",")}
			missing = sorted(x for x in pictures if x.startswith("/") and x.endswith((".png", ".jpg", ".svg", ".ttf")) and not exists(x))
			if missing:
				problem = missing[0] if len(missing) == 1 else f"{missing[0]} (+{len(missing) - 1})"
				break
		return problem

	def loadSkin(self):
		name = str(config.plugins.dreamplex.skin.value)
		files = self.getSkinFiles(name)
		if files != self.loadedSkin or not skinLoader.isLoaded():
			problem = None if name == "default" else self.checkSkin(name)
			if problem is None:
				self.useSkin(files)
				if getBoxResolution() == "HD" and getSkinResolution() != "HD":
					problem = _("It is made for a higher resolution than the skin of the receiver.")
			if problem is not None:
				printl(f"skin {name} cannot be used: {problem}", self, "W")
				self.skinProblem = _("The DreamPlex skin '%s' cannot be used, the default skin is shown instead.") % name + f"\n\n{problem}"
				files = self.getSkinFiles("default")
				self.useSkin(files)
			skinLoader.load(files[0], getSkinResolution(), getBoxResolution())
			registerPlexFonts()
			self.loadedSkin = files if problem is None else None

	def useSkin(self, files):
		Singleton().getSkinParamsInstance(ElementTree.parse(files[1]))
		loadSkinParams()

	def initViewChoices(self):
		for name, viewType in (("defaultMovieView", "movies"), ("defaultShowView", "shows"), ("defaultMusicView", "music"), ("defaultMixedView", "mixed")):
			choices = [(str(index), str(view[0])) for index, view in enumerate(getAllViews(viewType))]
			item = getattr(config.plugins.dreamplex, name, None)
			if item is None:
				setattr(config.plugins.dreamplex, name, ConfigSelection(default="0", choices=choices))
			else:
				item.setChoices(choices, default="0")

	# libraries

	def registerLibraries(self):
		from .DP_LibMixed import DP_LibMixed
		from .DP_LibMovies import DP_LibMovies
		from .DP_LibMusic import DP_LibMusic
		from .DP_LibShows import DP_LibShows
		from .DP_Photos import DPS_Photos

		registerPlugin(Plugin(pid="movies", name=_("Movies"), start=DP_LibMovies, where=Plugin.MENU_MOVIES))
		registerPlugin(Plugin(pid="tvshows", name=_("TV Shows"), start=DP_LibShows, where=Plugin.MENU_TVSHOWS))
		registerPlugin(Plugin(pid="music", name=_("Music"), start=DP_LibMusic, where=Plugin.MENU_MUSIC))
		registerPlugin(Plugin(pid="pictures", name=_("Pictures"), start=DPS_Photos, where=Plugin.MENU_PICTURES))
		registerPlugin(Plugin(pid="mixed", name=_("Mixed"), start=DP_LibMixed, where=Plugin.MENU_MIXED))

	# log

	def logSettings(self):
		printl(f"version: {__version__}", self, "I")
		printl(f"box: {getBoxInformation()}", self, "I")
		printl(f"resolution: {getBoxResolution()} skin of the box: {resolveFilename(SCOPE_CURRENT_SKIN)}", self, "I")
		for name in ("boxName", "logPlace", "logfolderpath", "mediafolderpath", "cachefolderpath", "configfolderpath", "playerTempPath", "showFilter", "autoLanguage", "stopLiveTvOnStartup", "playTheme", "fastScroll", "summerizeSections", "summerizeServers", "useCache", "usePicCache"):
			printl(f"{name}: {getattr(config.plugins.dreamplex, name).value}", self, "I")


environment = Environment()
