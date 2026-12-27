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
from Components.config import config
from Components.Label import Label
from Components.ScrollLabel import ScrollLabel
from Screens.Screen import Screen

try:
	from Components.QRCode import QRCode
except ImportError:  # only openATV has it
	QRCode = None

from . import _  # _ is translation
from .DP_KeyStrip import ShowsKeys
from .DP_SystemInfo import systemInfo
from .DPH_Common import getVersion, getSkinAuthors, getSkinResolution, runInThread


class DPS_About(ShowsKeys, Screen):
	"""
	For skinners: "leftText" (plugin and receiver, about 12 lines), "rightText"
	(ScrollLabel, servers and storage, two lines for each server) and, only if the image can draw it,
	"qrcode" (QRCode, a square of at least 150 pixels, conditional="qrcode").
	"""

	REPOSITORY = "https://github.com/oe-alliance/DreamPlex"

	def __init__(self, session):
		Screen.__init__(self, session)
		self.initKeys()

		self["leftText"] = Label()
		self["rightText"] = ScrollLabel()
		if QRCode:
			self["qrcode"] = QRCode(self.REPOSITORY)

		self["setupActions"] = ActionMap(["SetupActions", "ColorActions", "DirectionActions"],
		{
			"cancel": self.close,
			"ok": self.close,
			"up": self["rightText"].pageUp,
			"down": self["rightText"].pageDown,
			"left": self["rightText"].pageUp,
			"right": self["rightText"].pageDown,
		}, -2)

		self.onLayoutFinish.append(self.finishLayout)

	def finishLayout(self):
		self.setTitle(_("About"))
		self["leftText"].setText(self.getLeftText())
		self["rightText"].setText(_("Loading..."))
		servers, folders = systemInfo.getServers(), systemInfo.getFolders()
		runInThread(lambda: self.getRightText(servers, folders), self.onRightText, screen=self)

	def onRightText(self, text, error):
		self["rightText"].setText(_("Error: ") + str(error) if error else text)

	def getBlock(self, title, lines):
		return "\n".join([title] + [f"  {name}: {value}" for name, value in lines])

	def getLeftText(self):
		plugin = [
			(_("Version"), getVersion()),
			("Skin", f"{config.plugins.dreamplex.skin.value} {getSkinResolution()} ({getSkinAuthors().split(';')[0]})"),
			(_("Authors"), "DonDavici, jbleyel"),
			(_("Contributors"), "wezhunter, andyblac, rossi2000")
		]
		if config.plugins.dreamplex.remoteAgent.value:
			from .DP_Remote import isRemoteRunning  # only for those who use it
			plugin.append((_("Remote control"), _("on") if isRemoteRunning() else _("off")))
		return self.getBlock("DreamPlex", plugin) + "\n\n" + self.getBlock(_("Receiver"), systemInfo.getReceiver())

	def getRightText(self, servers, folders):
		blocks = ["\n".join([_("Server")] + [systemInfo.getServerText(x) for x in servers])] if servers else []
		blocks.append(self.getBlock(_("Storage"), systemInfo.getStorage(folders)))
		blocks.append(_("Project page and help") + f"\n  {self.REPOSITORY}")
		return "\n\n".join(blocks)
