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
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.config import config

from Screens.Screen import Screen

from .__common__ import getVersion, getSkinAuthors
from . import _  # _ is translation


class DPS_About(Screen):
	def __init__(self, session):
		Screen.__init__(self, session)

		self["leftText"] = Label()
		self["rightText"] = Label()

		self["setupActions"] = ActionMap(["SetupActions", "ColorActions"],
		{
			"cancel": self.keyCancel,
		}, -2)

		self.onLayoutFinish.append(self.finishLayout)

	def finishLayout(self):
		self.setTitle(_("About"))

		self["leftText"].setText(self.getLeftText())
		self["rightText"].setText(self.getRightText())

	def keyCancel(self):
		self.close()

	def getLeftText(self):
		content = _("Information") + "\n\n"
		content += _("DreamPlex - a plex client for Enigma2") + "\n"
		content += _("Version:") + f" \t{getVersion()}\n\n"
		content += _("Author:") + " \t DonDavici, jbleyel\n"
		content += "\n"
		content += _("Skin:") + f" \t{getSkinAuthors()}\n"
		content += "\n"
		content += _("Contributors:") + " \t wezhunter\n"
		content += "\t andyblac \n"
		content += "\t rossi2000 \n"
		content += "\t jbleyel \n"
		content += "\n\n" + _("If you like my work you can buy me a beer :-)") + "\n\ndondavici@gmail.com"

		if config.plugins.dreamplex.remoteAgent.value:
			from .DP_Remote import getHttpDeamonInformation
			content += "\n\n" + _("RemotePlayer: %s") % (_("on") if getHttpDeamonInformation()[1] else _("off"))

		return content

	def getRightText(self):
		content = _("Visit the DreamPlex Wiki!")
		content += "\n\n https://github.com/DonDavici/DreamPlex/wiki"
		content += "\n\n\n" + _("Find the git repository here!")
		content += "\n\n   https://github.com/oe-alliance/DreamPlex"

		return content
