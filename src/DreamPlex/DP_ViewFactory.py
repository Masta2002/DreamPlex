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
import copy
from Screens.MessageBox import MessageBox

from Tools import Notifications
from Components.config import config, configfile

from .DPH_Singleton import Singleton

from .__common__ import printl2 as printl, getSkinDebugMode
from . import _  # _ is translation


def getDefaultCineElementsList():
	elementsList = ["pagination", "total", "backdrop", "poster", "writer", "resolution", "cast", "audio", "info",
			"aspect", "codec", "rated", "title", "grandparentTitle", "tag", "shortDescription", "subtitles", "director",
			"genre", "year", "duration", "rating_stars", "sound", "soundchannels", "pagination", "total", "leafCount", "unviewedLeafCount", "viewedLeafCount",
			"videoCodec", "bitrate", "videoFrameRate", "audioChannels", "aspectRatio",
			"videoResolution", "audioCodec", "file", "childCount", "studio"]

	return elementsList


def getDefaultDirectoryElementsList():
	elementsList = ["pagination", "total", "title", "tag", "shortDescription"]

	return elementsList


def getNoneDirectoryElements():
	directoryElementsList = getDefaultDirectoryElementsList()
	cineElementsList = getDefaultCineElementsList()

	noneDirectoryElements = []
	for element in cineElementsList:
		if element not in directoryElementsList:
			noneDirectoryElements.append(element)

	return noneDirectoryElements


def getDefaultSettingsList():
	settingsList = ["itemsPerPage", "apiLevel", "screen", "backdropVideos", "name", "backdropVideoHeight", "backdropVideoWidth", "posterHeight", "posterWidth", "backdropHeight", "backdropWidth", "miniTv", "type"]

	return settingsList


def getViews(libraryName):
	"""
	@return: availableViewList
	"""

	if libraryName == "movies":
		availableViewList = getViewsFromSkinParams("movieView")

	elif libraryName == "mixed":
		availableViewList = getViewsFromSkinParams("mixedView")

	elif libraryName == "shows":
		availableViewList = getViewsFromSkinParams("showView")

	elif libraryName == "music":
		availableViewList = getViewsFromSkinParams("musicView")

	else:
		availableViewList = ()

	return availableViewList


def getAllViews(libraryName):
	"""Those of the skin, and the walls that need nothing of it. Without music, covers are square."""
	views = list(getViews(libraryName))
	if libraryName in ("movies", "shows", "mixed"):
		views.append((_("Poster wall"), "DP_Wall", None))
	if libraryName == "shows":
		views.append((_("Banners"), "DP_BannerWall", None))
	return views


def getViewsFromSkinParams(myType):
	tree = Singleton().getSkinParamsInstance()

	availableViewList = []

	if myType == "movieView":
		myFile = "DP_ViewMovies"
		defaultParams = getMovieViewDefaults()

	elif myType == "mixedView":
		myFile = "DP_ViewMixed"
		defaultParams = getMovieViewDefaults()
		# todo maybe we extend for our own definition
		# we rewrite to movieView because we use it for now as reference
		myType = "movieView"

	elif myType == "showView":
		myFile = "DP_ViewShows"
		defaultParams = getShowViewDefaults()

	elif myType == "musicView":
		myFile = "DP_ViewMusic"
		defaultParams = getMusicViewDefaults()

	else:
		raise Exception

	for view in tree.findall(myType):
		# lets copy params to new alterable variable
		currentParams = copy.deepcopy(defaultParams)

		useMe, subViewDict = getSubViewParams(view)
		if useMe:
			currentParams["subViews"] = subViewDict

		name = str(view.get("name"))
		printl(f"viewMe:{view}", "DP_ViewFactory::getViewsFromSkinParams", "D")

		# settings
		settings = defaultParams["settings"]
		for setting in settings:
			printl(f"setting:{setting}", "DP_ViewFactory::getViewsFromSkinParams", "D")
			#check if there are params that we have to override
			value = view.get(setting, None)
			printl(f"value: {value}", "DP_ViewFactory::getViewsFromSkinParams", "D")

			# check if this value is mandatory
			# if we are mandatory we stop here
			if defaultParams["settings"][setting] == "mandatory" and value is None:
				skinDebugMode = translateValues(getSkinDebugMode())
				if config.plugins.dreamplex.skin.value != "default" and not skinDebugMode:
					config.plugins.dreamplex.skin.value = "default"
					config.plugins.dreamplex.skin.save()
					configfile.save()
					Notifications.AddNotification(MessageBox, "DreamPlex crashed due to a skin error!\nSwitching back to default in settings.\n", type=MessageBox.TYPE_INFO, timeout=10)
				else:
					printl(f"this value: {value}is misssing ....", "DP_ViewFactory::getViewsFromSkinParams", "D")
					raise Exception
			else:
				currentParams["settings"][setting] = translateValues(value)

		view = (name, myFile, currentParams)

		availableViewList.append(view)

	return availableViewList


def getSubViewParams(tree):
	useMe = False
	myDict = {}

	for view in tree.findall("subView"):
		useMe = True
		subViewName = view.get("name", None)
		myDictParams = {}

		if subViewName is not None:  # we do this for compatibility with oe16 with python 2.7
			for element in view.findall("element"):
				name = element.get("name")
				myDictParams[name] = {}

				params = element.attrib

				for key, value in params.items():
					translatedValue = translateValues(value)

					if key != "name":
						myDictParams[name][key] = translatedValue

		myDict[subViewName] = myDictParams

	return useMe, myDict


def getMovieViewDefaults():
	params = {}

	params["settings"] = {}
	settingsList = getDefaultSettingsList()
	# mandatory items have to be defined or a assert error will come
	for setting in settingsList:
		params["settings"][setting] = "mandatory"

	params["elements"] = {}
	elementsList = getDefaultCineElementsList()

	# init elements
	for element in elementsList:
		params["elements"][element] = {}
		params["elements"][element]["visible"] = True

	# override default True
	params["elements"]["grandparentTitle"]["visible"] = False
	params["elements"]["childCount"]["visible"] = False
	params["elements"]["leafCount"]["visible"] = False
	params["elements"]["unviewedLeafCount"]["visible"] = False
	params["elements"]["viewedLeafCount"]["visible"] = False
	params["elements"]["videoCodec"]["visible"] = False
	params["elements"]["bitrate"]["visible"] = False
	params["elements"]["videoFrameRate"]["visible"] = False
	params["elements"]["audioChannels"]["visible"] = False
	params["elements"]["aspectRatio"]["visible"] = False
	params["elements"]["videoResolution"]["visible"] = False
	params["elements"]["audioCodec"]["visible"] = False
	params["elements"]["file"]["visible"] = False

	# add addional params in elements

	return params


def getShowViewDefaults():
	params = {}

	params["settings"] = {}
	settingsList = getDefaultSettingsList()
	# mandatory items have to be defined or a assert error will come
	for setting in settingsList:
		params["settings"][setting] = "mandatory"

	params["elements"] = {}
	elementsList = getDefaultCineElementsList()

	# init elements
	for element in elementsList:
		params["elements"][element] = {}
		params["elements"][element]["visible"] = True

	# override default True
	params["elements"]["subtitles"]["visible"] = False
	params["elements"]["audio"]["visible"] = False
	params["elements"]["videoCodec"]["visible"] = False
	params["elements"]["bitrate"]["visible"] = False
	params["elements"]["videoFrameRate"]["visible"] = False
	params["elements"]["audioChannels"]["visible"] = False
	params["elements"]["aspectRatio"]["visible"] = False
	params["elements"]["videoResolution"]["visible"] = False
	params["elements"]["audioCodec"]["visible"] = False
	params["elements"]["file"]["visible"] = False
	params["elements"]["director"]["visible"] = False
	params["elements"]["writer"]["visible"] = False
	params["elements"]["cast"]["visible"] = False
	params["elements"]["codec"]["visible"] = False
	params["elements"]["aspect"]["visible"] = False
	params["elements"]["resolution"]["visible"] = False
	params["elements"]["rated"]["visible"] = False
	params["elements"]["sound"]["visible"] = False
	params["elements"]["soundchannels"]["visible"] = False

	# add addional params in elements

	return params


def getMusicViewDefaults():
	params = {}

	params["settings"] = {}
	settingsList = getDefaultSettingsList()
	# mandatory items have to be defined or a assert error will come
	for setting in settingsList:
		params["settings"][setting] = "mandatory"

	params["elements"] = {}
	elementsList = getDefaultCineElementsList()

	# init elements
	for element in elementsList:
		params["elements"][element] = {}
		params["elements"][element]["visible"] = True

	# override default True
	params["elements"]["subtitles"]["visible"] = False
	params["elements"]["audio"]["visible"] = False
	params["elements"]["year"]["visible"] = False
	params["elements"]["duration"]["visible"] = False
	params["elements"]["childCount"]["visible"] = False
	params["elements"]["writer"]["visible"] = False
	params["elements"]["director"]["visible"] = False
	params["elements"]["cast"]["visible"] = False
	params["elements"]["leafCount"]["visible"] = False
	params["elements"]["unviewedLeafCount"]["visible"] = False
	params["elements"]["viewedLeafCount"]["visible"] = False
	params["elements"]["videoCodec"]["visible"] = False
	params["elements"]["bitrate"]["visible"] = False
	params["elements"]["videoFrameRate"]["visible"] = False
	params["elements"]["audioChannels"]["visible"] = False
	params["elements"]["aspectRatio"]["visible"] = False
	params["elements"]["videoResolution"]["visible"] = False
	params["elements"]["audioCodec"]["visible"] = False
	params["elements"]["file"]["visible"] = False
	params["elements"]["genre"]["visible"] = False
	params["elements"]["studio"]["visible"] = False

	# add addional params in elements

	return params


def translateValues(value):
	# translate xml value to real true or false
	if value == "true" or value == "True":
		value = True

	if value == "false" or value == "False":
		value = False

	return value


def getGuiElements():
	tree = Singleton().getSkinParamsInstance()

	guiElements = {}
	for guiElement in tree.findall('guiElement'):
		name = str(guiElement.get('name'))
		path = str(guiElement.get('path'))
		guiElements[name] = path

	printl(f"guiElements: {guiElements}", "DP_ViewFactory::getGuiElements", "D")
	return guiElements
