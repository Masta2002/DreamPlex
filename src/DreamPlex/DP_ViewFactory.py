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
from . import _
from .__common__ import printl2 as printl
from .DPH_Singleton import Singleton

# only shown with "show 'Details'"
MEDIA_DETAILS = ("videoCodec", "bitrate", "videoFrameRate", "audioChannels", "aspectRatio", "videoResolution", "audioCodec", "file")

DIRECTORY_ELEMENTS = ("pagination", "total", "title", "tag", "shortDescription")

# what a folder does not have
TITLE_ELEMENTS = (
	"backdrop", "poster", "writer", "resolution", "cast", "audio", "info", "aspect", "codec", "rated", "grandparentTitle", "subtitles", "director",
	"genre", "year", "duration", "rating_stars", "sound", "soundchannels", "leafCount", "unviewedLeafCount", "viewedLeafCount", "childCount", "studio"
) + MEDIA_DETAILS

# each view in the params of a skin needs them
SETTINGS = (
	"itemsPerPage", "screen", "backdropVideos", "name", "backdropVideoHeight", "backdropVideoWidth",
	"posterHeight", "posterWidth", "backdropHeight", "backdropWidth", "miniTv", "type"
)

MOVIE_HIDDEN = ("grandparentTitle", "childCount", "leafCount", "unviewedLeafCount", "viewedLeafCount") + MEDIA_DETAILS
SHOW_HIDDEN = ("subtitles", "audio", "director", "writer", "cast", "codec", "aspect", "resolution", "rated", "sound", "soundchannels") + MEDIA_DETAILS
MUSIC_HIDDEN = (
	"subtitles", "audio", "year", "duration", "childCount", "writer", "director", "cast", "leafCount", "unviewedLeafCount", "viewedLeafCount",
	"genre", "studio"
) + MEDIA_DETAILS

# library: name in the params of the skin, module, what is hidden at first
VIEWS = {
	"movies": ("movieView", "DP_ViewMovies", MOVIE_HIDDEN),
	"mixed": ("movieView", "DP_ViewMixed", MOVIE_HIDDEN),
	"shows": ("showView", "DP_ViewShows", SHOW_HIDDEN),
	"music": ("musicView", "DP_ViewMusic", MUSIC_HIDDEN)
}


def getViews(libraryName):
	"""@return: list of (name, module, params) of the views in the skin"""
	viewName, module, hidden = VIEWS[libraryName]
	views = []
	for view in Singleton().getSkinParamsInstance().findall(viewName):
		params = {
			"settings": {x: translateValues(view.get(x)) for x in SETTINGS},
			"elements": {x: {"visible": x not in hidden} for x in DIRECTORY_ELEMENTS + TITLE_ELEMENTS},
			"subViews": {x.get("name"): getSubViewElements(x) for x in view.findall("subView")}
		}
		views.append((str(view.get("name")), module, params))
	return views


def getSubViewElements(subView):
	return {x.get("name"): {key: translateValues(value) for key, value in x.items() if key != "name"} for x in subView.findall("element")}


def getAllViews(libraryName):
	"""Those of the skin, and the walls that need nothing of it. Without music, covers are square."""
	views = getViews(libraryName)
	if libraryName != "music":
		views.append((_("Poster wall"), "DP_Wall", None))
	if libraryName == "shows":
		views.append((_("Banners"), "DP_BannerWall", None))
	if libraryName != "music":  # at the end, the settings hold the number of a view
		views.append((_("Details with covers"), "DP_CoverWall", None))
		views.append((_("Large picture with covers"), "DP_StageWall", None))
	return views


def getMissingSetting(params):
	"""@return: what a view in the params of a skin lacks, or None"""
	for viewName in dict.fromkeys(x[0] for x in VIEWS.values()):
		for view in params.findall(viewName):
			missing = [x for x in SETTINGS if view.get(x) is None]
			if missing:
				return f"{viewName} {view.get('name')}: {', '.join(missing)}"
	return None


def translateValues(value):
	"""The values of the xml are texts."""
	return {"true": True, "True": True, "false": False, "False": False}.get(value, value)


def getGuiElements():
	guiElements = {str(x.get("name")): str(x.get("path")) for x in Singleton().getSkinParamsInstance().findall("guiElement")}
	printl(f"guiElements: {guiElements}", "DP_ViewFactory::getGuiElements", "D")
	return guiElements
