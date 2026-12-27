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
from importlib.util import find_spec
from os import access, W_OK
from os.path import exists, getsize, isdir
from platform import python_version
from shutil import disk_usage, which
from time import localtime
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from xml.etree.ElementTree import fromstring, ParseError

from enigma import getGStreamerVersionString

from Components.config import config
from Components.SystemInfo import BoxInfo

from . import _
from .DP_CleanUp import StoredFiles
from .DP_Libraries import libraries
from .DP_Players import players
from .DP_YouTube import youTube
from .DPH_Common import (
	convertSize,
	getIpText,
	getSslContext,
	gstVideoSinkMissing,
	isAtHome,
	logFile,
)


class SystemInfo:
	"""
	What the screens "About" and "System check" show of the receiver and of the
	servers. Nothing here is secret: users post it in forums.

	getServers() and getFolders() read the settings, so call them on the main
	loop. askServer(), askPlexTv(), getStorage() and getChecks() take their
	time: they belong in a thread.
	"""

	TIMEOUT = 5
	MIN_FREE = 100 * 1024 * 1024
	GST_PLUGINS = ("/usr/lib/gstreamer-1.0", "/usr/lib64/gstreamer-1.0")

	def getReceiver(self):
		brand, model = (str(BoxInfo.getItem(x) or "") for x in ("displaybrand", "displaymodel"))
		image, version, build = (str(BoxInfo.getItem(x) or "") for x in ("displaydistro", "imageversion", "imagebuild"))
		return (
			(_("Model"), f"{brand} {model}".strip()),
			(_("Image"), f"{image} {version} ({build})" if build else f"{image} {version}"),
			("Python", python_version()),
			("GStreamer", getGStreamerVersionString().replace("GStreamer ", ""))
		)

	def getServer(self, entry):
		kind = entry.connectionType.value
		host = {"0": getIpText(entry.ip.value), "1": entry.dns.value}.get(kind)
		isPlex = entry.serverKind.value == "plex"
		return {
			"settings": None if isPlex else entry,  # of a Jellyfin or an Emby server
			"name": entry.name.value,
			"host": host,  # None: plex.tv knows where it is
			"port": int(entry.port.value),
			"url": f"{'https' if entry.secureConnection.value else 'http'}://{host}:{entry.port.value}",
			"token": entry.accessToken.value.strip() or entry.myplexLocalToken.value or entry.myplexToken.value,
			"user": (entry.myplexCurrentHomeUser.value or entry.myplexTokenUsername.value) if isPlex else entry.userName.value,
			"usesPlexTv": isPlex and (kind == "2" or entry.localAuth.value),
			"usesYouTube": entry.loadExtraData.value == "2"
		}

	def getServers(self):
		return [self.getServer(x) for x in config.plugins.dreamplex.Entries if x.state.value]

	def getFolders(self):
		plexConfig = config.plugins.dreamplex
		return {"media": plexConfig.mediafolderpath.value, "cache": plexConfig.cachefolderpath.value, "config": plexConfig.configfolderpath.value}

	def ask(self, url, token):
		headers = {"X-Plex-Token": token} if token else {}
		with urlopen(Request(url, headers=headers), timeout=self.TIMEOUT, context=getSslContext(url.split("/")[2])) as response:
			return response.read()

	def askServer(self, server):
		"""@return: version ("" if it does not answer), whether it lets us in, the error"""
		version, isSignedIn, error = "", False, ""
		if server.get("settings"):
			library = libraries.create(server["settings"])
			version = library.read(library.request(library.getContentUrl(None, "/System/Info/Public"), timeout=self.TIMEOUT)[1]).get("Version") or ""
			isSignedIn = bool(version) and library.checkAccount()
			return version and f"{library.getName()} {version}", isSignedIn, library.lastError or ""
		try:
			version = fromstring(self.ask(f"{server['url']}/identity", None)).get("version") or "?"
			self.ask(f"{server['url']}/library/sections", server["token"])
			isSignedIn = True
		except HTTPError as e:
			error = f"HTTP {e.code}"
		except (OSError, ValueError, ParseError) as e:
			error = str(e)
		return version, isSignedIn, error

	def askPlexTv(self, token):
		"""@return: whether plex.tv answers, whether it knows the token, the error"""
		isReachable, isSignedIn, error = False, False, ""
		try:
			self.ask("https://plex.tv/api/v2/user", token)
			isReachable = isSignedIn = True
		except HTTPError as e:
			isReachable, error = True, f"HTTP {e.code}"
		except (OSError, ValueError) as e:
			error = str(e)
		return isReachable, isSignedIn, error

	def getServerText(self, server):
		"""@return: two lines: name, kind and version, then where it is and whether it lets us in"""
		program = "Plex"
		if server["host"] is None:
			isReachable, isSignedIn, error = self.askPlexTv(server["token"])
			place = "plex.tv"
		else:
			version, isSignedIn, error = self.askServer(server)
			isReachable = bool(version)
			if version:  # that of Plex has the number of the build at the end, the others bring their name
				program = version if server.get("settings") else f"Plex {version.partition('-')[0]}"
			elif server.get("settings"):
				program = libraries.NAMES[server["settings"].serverKind.value]
			# a name says nothing about where the server is
			place = {True: _("local network"), False: _("internet")}.get(isAtHome(server["host"]), server["host"])
		state = _("signed in") if isSignedIn else _("sign-in refused") if isReachable else _("not reachable")
		return f"  {server['name']}: {program}\n      {place}, {state}"

	def getStorage(self, folders):
		files = StoredFiles(folders["media"], folders["cache"]).getFiles()
		sizes = [x[1] for kind in files.values() for x in kind]
		lines = [(_("Stored files"), f"{len(sizes)}, {convertSize(sum(sizes))}")]
		if isdir(folders["media"]):
			lines.append((_("Free"), convertSize(disk_usage(folders["media"]).free)))
		path = logFile.getPath(0)
		lines.append((_("Log file"), f"{path}, {convertSize(getsize(path))}" if exists(path) else _("not written")))
		return lines

	def getMissingVideoTools(self):
		"""The program that makes videos of the backdrops."""
		return [x for x in ("ffmpeg", ) if which(x) is None]

	def getChecks(self, servers, folders, playerService):
		"""@return: list of (name, True if it is fine, what to do about it, the package if one brings it)"""
		checks = [(_("Date and time"), localtime().tm_year >= 2026, _("The clock of the receiver is wrong, so secure connections fail. Switch to a channel with a time signal or set up a time server."))]
		for name, folder in ((_("Folder for pictures"), folders["media"]), (_("Folder for settings"), folders["config"]), (_("Folder for the cache"), folders["cache"])):
			isWritable = isdir(folder) and access(folder, W_OK)
			checks.append((name, isWritable, _("DreamPlex cannot write to %s. Choose another folder in the settings.") % folder))
			if folder == folders["media"] and isWritable:
				free = disk_usage(folder).free
				checks.append((_("Free space for pictures"), free >= self.MIN_FREE, _("Only %s are free. Delete stored pictures or choose another folder.") % convertSize(free)))
		hasHls = any(exists(f"{x}/{name}") for x in self.GST_PLUGINS for name in ("libgsthls.so", "libgstadaptivedemux2.so"))
		hasShowiframe = any(exists(f"{x}/libshowiframe.so.0") for x in ("/usr/lib", "/usr/lib64"))
		install = _("Install the package %s from the feed.")
		for name, isFine, effect, package in (
			(_("Picture output of GStreamer"), not gstVideoSinkMissing(), _("Films have no picture without it."), "gstreamer1.0-plugin-dvbmediasink"),
			(_("Converted streams (HLS)"), hasHls, _("Films that the server converts do not play without it."), "gstreamer1.0-plugins-bad-hls"),
			(_("Python library for pictures"), find_spec("PIL") is not None, _("Some pictures in the lists have the wrong size without it."), "python3-pillow"),
			(_("Programs for backdrop videos"), not self.getMissingVideoTools(), _("Backdrop videos cannot be made without it."), "ffmpeg"),
			(_("Library for backdrop videos"), hasShowiframe, _("Backdrop videos cannot be shown without it."), "libshowiframe0")
		):
			checks.append((name, isFine, f"{effect} {install % package}", package))
		for name, isFine, package in players.getChecks(playerService):
			checks.append((name, isFine, _("It is chosen as the player and not installed. Install the package %s from the feed or choose another player in the settings.") % package, package))
		if any(x.get("usesYouTube") for x in servers):
			checks.append((_("Trailers of YouTube"), youTube.isInstalled(), f"{_('They cannot be searched without it.')} {install % youTube.PACKAGE}", youTube.PACKAGE))
		if not servers:
			checks.append((_("Server"), False, _("There is none yet. Add one at System > Server, blue searches for it.")))
		for server in servers:
			if server["usesPlexTv"]:
				isReachable, isSignedIn, error = self.askPlexTv(server["token"])
				checks.append((_("%s: account at plex.tv") % server["name"], isSignedIn, (_("plex.tv does not accept the sign-in any more. Open the settings of the server and sign in again.") if isReachable else _("plex.tv is not reachable. Check the internet connection.")) + f"\n\n{error}"))
			if server["host"] is not None:
				version, isSignedIn, error = self.askServer(server)
				hint = _("The server answers and refuses access. Open its settings and sign in again.") if version else _("The server does not answer. Is it switched on, and are address and port right?")
				checks.append((_("%s: connection to the server") % server["name"], isSignedIn, f"{hint}\n\n{server['url']}\n{error}"))
		return [(*x, "")[:4] for x in checks]


systemInfo = SystemInfo()
