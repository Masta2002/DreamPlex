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
from traceback import print_exc

from enigma import getDesktop

from Components.config import config
from Plugins.Plugin import PluginDescriptor

from . import _
from .DP_Config import initPlexServerConfig

# Only the settings are loaded here. enigma2 reads this file at every start, also
# when nobody opens the plugin: the screens are imported when they are opened.


def main(session, **kwargs):
	from Screens.MessageBox import MessageBox
	from Tools.Notifications import AddPopup

	from .DP_Environment import environment
	from .DP_MainMenu import DPS_MainMenu

	problem = environment.open()
	# the settings ask for it when one of them is only read at the start
	session.openWithCallback(lambda isRestart=False: main(session) if isRestart else None, DPS_MainMenu)
	if problem:
		AddPopup(problem, MessageBox.TYPE_WARNING, 15, "DreamPlexSkin")


def menu(menuid, **kwargs):
	return [(_("DreamPlex"), main, "dreamplex", 47)] if menuid == "mainmenu" else []


def autostart(reason, **kwargs):
	# This runs while enigma2 reads the plugin list at boot: a broken plugin must
	# disable itself, not the receiver - so swallow the error and report it.
	try:
		if reason == 0:
			initPlexServerConfig()
		elif config.plugins.dreamplex.remoteAgent.value:
			from .DP_Remote import stopRemoteDeamon
			stopRemoteDeamon()
	except Exception as error:
		print(f"[DreamPlex] autostart failed, plugin disabled for this boot: {error}")
		print_exc()


def sessionStart(reason, session=None, **kwargs):
	# same reasoning as in autostart()
	try:
		if reason == 0 and session is not None and config.plugins.dreamplex.remoteAgent.value:
			from .DP_Remote import startRemoteDeamon
			startRemoteDeamon(session)
	except Exception as error:
		print(f"[DreamPlex] session start failed, plugin disabled for this boot: {error}")
		print_exc()


def Plugins(**kwargs):
	icon = "pluginLogoHD.png" if getDesktop(0).size().width() >= 1920 else "plugin.png"
	settings = config.plugins.dreamplex
	descriptors = [
		PluginDescriptor(where=PluginDescriptor.WHERE_AUTOSTART, fnc=autostart),
		PluginDescriptor(where=PluginDescriptor.WHERE_SESSIONSTART, fnc=sessionStart),
	]
	# with all of them off, also by hand in the file, nobody could open it any more
	if settings.showInPlugins.value or not (settings.showInExtensions.value or settings.showInMainMenu.value):
		descriptors.append(PluginDescriptor(name="DreamPlex", description=_("plex client for enigma2"), where=[PluginDescriptor.WHERE_PLUGINMENU], icon=icon, fnc=main))
	if settings.showInExtensions.value:
		descriptors.append(PluginDescriptor(name="DreamPlex", description=_("plex client for enigma2"), where=[PluginDescriptor.WHERE_EXTENSIONSMENU], fnc=main))
	if settings.showInMainMenu.value:
		descriptors.append(PluginDescriptor(name="DreamPlex", description=_("plex client for enigma2"), where=[PluginDescriptor.WHERE_MENU], fnc=menu))
	return descriptors
