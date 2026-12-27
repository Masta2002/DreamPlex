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
from os.path import exists

from Components.config import config
from Components.Language import language
from Tools.ISO639 import LanguageCodes

from . import _
from .DPH_Common import isServiceAppInstalled, printl2 as printl


class Players:
	"""
	Which player a title gets, and what the players of ServiceApp are told at
	the start. They take their options from the end of the url (sapp_...).
	"""

	DEFAULT, GSTPLAYER, EXTEPLAYER3 = 4097, 5001, 5002
	ONLY_DTS = "5002dts"  # value of the setting: exteplayer3 for DTS and TrueHD, the rest with the default
	PROGRAMS = {GSTPLAYER: ("/usr/bin/gstplayer2", "/usr/bin/gstplayer"), EXTEPLAYER3: ("/usr/bin/exteplayer3",)}  # the newer one first
	SOUND_TO_CONVERT = ("dca", "dca-ma", "dts", "truehd", "mlp")
	XCODE_AC3 = 1  # what exteplayer3 reports when it can make AC3 of them

	def getInstalled(self):
		"""@return: list of (name, number), the default first"""
		players = [(_("Default"), self.DEFAULT)]
		if isServiceAppInstalled():
			players += [(f"ServiceApp {self.getProgram(x)}", x) for x in self.PROGRAMS if self.getProgram(x)]
		return players

	def getProgram(self, number):
		"""@return: name of the program behind a player of ServiceApp, empty if it is not installed"""
		return next((x.rsplit("/", 1)[-1] for x in self.PROGRAMS[number] if exists(x)), "")

	def getChecks(self, setting):
		"""
		For the system check: the player that is chosen has to be there, any other is only named.
		@return: list of (name, True if it is fine, name of the package)
		"""
		wanted = {str(self.GSTPLAYER): self.GSTPLAYER, str(self.EXTEPLAYER3): self.EXTEPLAYER3, self.ONLY_DTS: self.EXTEPLAYER3}.get(setting)
		checks = [("ServiceApp", True, "")] if isServiceAppInstalled() else []
		if wanted and not checks:
			checks.append(("ServiceApp", False, "enigma2-plugin-systemplugins-serviceapp"))
		for number, paths in self.PROGRAMS.items():
			name = self.getProgram(number)
			if name or number == wanted:
				checks.append((name or paths[0].rsplit("/", 1)[-1], bool(name), paths[0].rsplit("/", 1)[-1]))
		return checks

	def isConvertible(self, codec):
		return (codec or "").lower() in self.SOUND_TO_CONVERT

	def getServiceId(self, codec="", wanted=None):
		"""
		@param codec: of the sound
		@param wanted: number of the player chosen for this title only
		"""
		setting = config.plugins.dreamplex.playerService.value
		if wanted:
			number = wanted
		elif setting == self.ONLY_DTS:
			number = self.EXTEPLAYER3 if self.isConvertible(codec) else self.DEFAULT
		else:
			number = int(setting)
		return number if number == self.DEFAULT or (isServiceAppInstalled() and self.getProgram(number)) else self.DEFAULT

	def canConvertSound(self, serviceId):
		"""Whether this player makes AC3 of DTS and TrueHD itself."""
		result = False
		if serviceId == self.EXTEPLAYER3:
			try:
				from Plugins.SystemPlugins.ServiceApp.plugin import exteplayer3_xcode  # not on every receiver
				result = bool(exteplayer3_xcode() & self.XCODE_AC3)
			except Exception as e:  # an older one, the server converts then
				printl(f"ServiceApp says nothing about converting: {e}", self, "D")
		return result

	def getOptions(self, serviceId, audioPosition=None, convertSound=False):
		"""@return: what goes behind the url, "" for the default player"""
		options = []
		if serviceId != self.DEFAULT:
			if audioPosition is not None:
				options.append(f"sapp_audio_id={audioPosition}")
			if convertSound and self.canConvertSound(serviceId):
				settings = config.plugins.serviceapp.exteplayer3["serviceexteplayer3"]
				# what is set in ServiceApp itself counts, it may be Dolby Digital +
				options += [f"sapp_{x}_ac3=1" for x in ("dts", "truehd") if getattr(settings, f"{x}_transcoding").value == "no"]
		return f"#{'&'.join(options)}" if options else ""

	def getLanguageName(self, code):
		"""the name of a language given as "de", "ger", "deu", "de-DE" or "German\""""
		code = str(code).strip()
		entry = LanguageCodes.get(code.lower()) or LanguageCodes.get(code.lower().split("-")[0].split("_")[0])
		return entry[0] if entry else code.capitalize()

	def getAudioPosition(self, tracks):
		"""
		@param tracks: the sound tracks of the file as the server lists them
		@return: position of the one to start with, None if there is no choice
		"""
		position = None
		if len(tracks) > 1:
			position = next((x for x, track in enumerate(tracks) if track.get("selected") == "1"), None)
			if config.plugins.dreamplex.autoLanguage.value:
				wanted = self.getLanguageName(language.getLanguage()[:2])
				matching = [x for x, track in enumerate(tracks) if self.getLanguageName(track.get("languageCode") or track.get("languageTag") or "") == wanted]
				if matching and position not in matching:
					position = matching[0]
		return position


players = Players()
