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
from . import _
from .DP_Players import players
from .DPH_Common import printl2 as printl


class MediaBrowserPlayback:
	"""
	What there is to play of a title of Jellyfin or Emby, how the player gets
	it, and what the server hears of it. A part of MediaBrowserLibrary.
	"""
	DRAWS_TEXT_SUBTITLES = False  # that takes minutes to start, the player gets the file

	TEXT_SUBTITLES = {"srt": "srt", "subrip": "srt", "ass": "ass", "ssa": "ssa", "vtt": "vtt", "webvtt": "vtt", "mov_text": "srt", "text": "srt"}  # codec: the file to ask for
	KIND_OF_EXTRA = {
		"Trailer": "trailer", "BehindTheScenes": "behindTheScenes", "DeletedScene": "deletedScene", "Featurette": "featurette",
		"Interview": "interview", "Scene": "sceneOrSample", "Sample": "sceneOrSample", "Short": "short"
	}
	SECOND = 10000000  # the servers count in 100 ns

	SUBTITLE_TIMEOUT = 5  # seconds. A server reads a whole film to find the subtitles in it, which can take minutes. Jellyfin goes on with that, so they are there the next time, Emby stops

	versions = ()  # of the title that is chosen, as the server describes them
	isTrack = False

	# tracks

	def getTrack(self, itemId, source, stream):
		"""@return: dict as Plex describes a track. The number is one more than at the server, as 0 stands for no subtitles"""
		kind = {"Audio": "2", "Subtitle": "3"}.get(stream.get("Type"), "1")
		index = stream.get("Index", 0)
		chosen = self.chosenTracks.get(itemId, {}).get(kind, source.get("DefaultAudioStreamIndex" if kind == "2" else "DefaultSubtitleStreamIndex"))
		codec = (stream.get("Codec") or "").lower()
		return {
			"id": str(index + 1), "index": str(index), "streamType": kind, "partid": itemId,
			"codec": self.TEXT_SUBTITLES.get(codec, codec) if kind == "3" else self.getCodec(stream),
			"language": stream.get("DisplayTitle") or stream.get("DisplayLanguage") or stream.get("Language") or _("<unknown>"),
			"languageCode": stream.get("Language") or "",
			"selected": "1" if index == chosen else "0",
			"default": "1" if stream.get("IsDefault") else "0",
			"forced": "1" if stream.get("IsForced") else "0",
			"isExternal": bool(stream.get("IsExternal")),
			"isText": codec in self.TEXT_SUBTITLES
		}

	def getTracksOf(self, itemId, source, kind):
		return [x for x in (self.getTrack(itemId, source, y) for y in source.get("MediaStreams") or []) if x["streamType"] == kind]

	def getTracksById(self, myId, kind):
		sources = self.getItem(myId).get("MediaSources") or []
		return [x for y in sources for x in self.getTracksOf(myId, y, kind)]

	def getAudioById(self, server, myId):
		return [{**x, "format": x["codec"]} for x in self.getTracksById(myId, "2")]

	def getSubtitlesById(self, server, myId):
		tracks = self.getTracksById(myId, "3")
		return [{"id": 0, "language": _("None"), "partid": myId, "forced": False}] + [{**x, "myFormat": x["codec"], "selected": x["selected"] == "1", "default": x["default"] == "1", "forced": x["forced"] == "1"} for x in tracks]

	def getSelectedSubtitleDataById(self, server, myId, forcedOnly=False):
		tracks = [x for x in self.getTracksById(myId, "3") if not forcedOnly or x["forced"] == "1"]
		track = next((x for x in tracks if x["selected"] == "1"), None)
		return {**track, "format": track["codec"]} if track else {"id": -1, "index": -1, "language": "Disabled", "languageCode": "NA", "format": "Disabled", "partid": None}

	def setSubtitleById(self, server, sub_id, part_id):
		self.g_setSubtitleById_None = int(sub_id) == 0
		self.chosenTracks.setdefault(part_id, {})["3"] = int(sub_id) - 1

	def setAudioById(self, server, audio_id, part_id):
		self.chosenTracks.setdefault(part_id, {})["2"] = int(audio_id) - 1

	# versions

	def getStreamUrl(self, itemId, source, isTrack=False):
		"""@return: address of the file as it is. The players of some receivers look at the ending"""
		container = (source.get("Container") or "").split(",")[0]
		ending = f".{ {'mpegts': 'ts', 'matroska': 'mkv', 'mov': 'mp4'}.get(container, container)}" if container.isalnum() else ""
		return f"/{'Audio' if isTrack else 'Videos'}/{itemId}/stream{ending}?static=true&MediaSourceId={source.get('Id') or itemId}"

	def getVideoRange(self, source):
		"""@return: "DV", "HDR10+", "HDR10", "HLG", or "" """
		video = next((x for x in source.get("MediaStreams") or [] if x.get("Type") == "Video"), {})
		name = " ".join(str(video.get(x) or "") for x in ("VideoRangeType", "ExtendedVideoType", "ExtendedVideoSubType", "VideoRange")).upper().replace(" ", "")
		return next((y for x, y in (("DOVI", "DV"), ("DOLBYVISION", "DV"), ("HDR10PLUS", "HDR10+"), ("HDR10+", "HDR10+"), ("HDR10", "HDR10"), ("HLG", "HLG"), ("HYPERLOG", "HLG"), ("HDR", "HDR10")) if x in name), "")

	def getAudioSubtitlesMedia(self, server, myId, myType, loadExtraData):
		"""@return: see PlexLibrary.getAudioSubtitlesMedia()"""
		data = {"parts": [], "external": {}, "videoData": {}, "audioCodecs": []}
		self.g_forcedSubtitles, self.g_tracks, self.versions = {}, {}, []
		self.isTrack = myType == "Track"

		if loadExtraData:
			data["parts"] = self.getExtras(myId)
			return data

		item = self.getItem(myId)
		if item:
			user = item.get("UserData") or {}
			markers, chapters = self.getTimes(item)
			data["videoData"] = {
				"title": item.get("Name") or "", "summary": item.get("Overview") or "",
				"viewOffset": (user.get("PlaybackPositionTicks") or 0) // self.TICKS, "duration": (item.get("RunTimeTicks") or 0) // self.TICKS,
				"markers": markers, "chapters": chapters
			}
			self.versions = item.get("MediaSources") or []
			for number, source in enumerate(self.versions):
				self.addVersion(myId, number, source, data)
		return data

	def addVersion(self, myId, number, source, data):
		media = self.getMediaData({"MediaSources": [source]})[0]
		printl("version at the server: " + ", ".join(f"{x} {media[x]}" for x in ("container", "videoCodec", "width", "height", "videoFrameRate", "bitrate", "audioCodec", "audioChannels") if media[x]), self, "I")
		data["parts"].append((
			self.getStreamUrl(myId, source, self.isTrack), source.get("Path"), media["container"], source.get("Size"), (source.get("RunTimeTicks") or 0) // self.TICKS,
			media["videoResolution"], media["videoCodec"], number, self.getVideoRange(source)
		))
		tracks = {x: self.getTracksOf(myId, source, x) for x in ("2", "3")}
		chosen = next((x for x in tracks["2"] if x["selected"] == "1"), None)
		data["audioCodecs"].append(chosen["codec"] if chosen else media["audioCodec"])

		# the players count the tracks inside the file, a file next to it is none
		self.g_tracks[number] = {x: [z for z in y if not z["isExternal"]] for x, y in tracks.items()}

		files = [x for x in tracks["3"] if x["isExternal"] and x["isText"]]
		if files:
			data["external"][number] = self.getSubtitleFile(myId, source, next((x for x in files if x["selected"] == "1"), files[0]))
		forced = next((x for x in self.g_tracks[number]["3"] if x["forced"] == "1" and "1" in (x["selected"], x["default"])), None)
		if forced is not None and self.g_serverConfig.useForcedSubtitles.value:
			self.g_forcedSubtitles[number] = {**forced, "format": forced["codec"]}

	def getSubtitleFile(self, myId, source, track):
		"""@return: the track with the address of its text, also of one inside the video"""
		return {**track, "key": self.getContentUrl(None, f"/Videos/{myId}/{source.get('Id')}/Subtitles/{track['index']}/Stream.{track['codec']}")}

	def getTimes(self, item):
		"""@return: the intro and the credits of a title, and its chapters, all in seconds"""
		markers, chapters = [], []
		found = item.get("Chapters") or []
		duration = (item.get("RunTimeTicks") or 0) // self.SECOND
		if self.isEmby:  # the marks are among the chapters
			places = {x["MarkerType"]: (x.get("StartPositionTicks") or 0) // self.SECOND for x in found if x.get("MarkerType")}
			if "IntroStart" in places and places.get("IntroEnd", 0) > places["IntroStart"]:
				markers.append({"type": "intro", "start": places["IntroStart"], "end": places["IntroEnd"]})
			if places.get("CreditsStart") and duration > places["CreditsStart"]:
				markers.append({"type": "credits", "start": places["CreditsStart"], "end": duration})
			found = [x for x in found if x.get("MarkerType") in (None, "", "Chapter")]
		elif not self.isTrack:
			error = self.lastError
			answer = self.ask(f"/MediaSegments/{item['Id']}?includeSegmentTypes=Intro&includeSegmentTypes=Outro")
			self.lastError = error  # a server without them is none that fails
			for segment in sorted(answer.get("Items") or [], key=lambda x: x.get("StartTicks") or 0):
				start, end = (segment.get("StartTicks") or 0) // self.SECOND, (segment.get("EndTicks") or 0) // self.SECOND
				if end > start:
					markers.append({"type": "intro" if segment.get("Type") == "Intro" else "credits", "start": start, "end": end})

		starts = [(x.get("StartPositionTicks") or 0) // self.SECOND for x in found]
		for place, chapter in enumerate(found):
			chapters.append({"title": chapter.get("Name") or "", "start": starts[place], "end": starts[place + 1] if place + 1 < len(starts) else duration})
		return markers, chapters

	def getExtras(self, myId):
		"""@return: list of (key, name for the choice, container, type, duration, ratingKey)"""
		parts = []
		for name in ("LocalTrailers", "SpecialFeatures"):
			for item in self.read(self.doRequest(self.getUrl(self.getUserPath(f"/Items/{myId}/{name}"))), []):
				kind = self.getNameOfExtra("trailer" if name == "LocalTrailers" else self.KIND_OF_EXTRA.get(item.get("ExtraType")))
				label = f"{kind}: {item.get('Name') or ''}" if kind else item.get("Name") or ""
				for source in item.get("MediaSources") or [{}]:
					video = next((x for x in source.get("MediaStreams") or [] if x.get("Type") == "Video"), {})
					size = f" ({video['Width']}x{video['Height']})" if video.get("Width") and video.get("Height") else ""
					parts.append((self.getStreamUrl(item["Id"], source), f"{label}{size}", source.get("Container") or "", "clip", (item.get("RunTimeTicks") or 0) // self.TICKS, item["Id"]))
		return parts

	def getExtrasOfTitle(self, data):
		return self.getMediaOptionsToPlay(data["ratingKey"], self.g_currentServer, myType="Video", loadExtraData=True)[1]

	def getThemeUrl(self, data):
		answer = self.ask(f"/Items/{data['ratingKey']}/ThemeMedia", UserId=self.userId, InheritFromParent="true")
		song = next(iter((answer.get("ThemeSongsResult") or {}).get("Items") or []), None)
		return self.appendTokenToUrl(self.getContentUrl(None, self.getStreamUrl(song["Id"], next(iter(song.get("MediaSources") or []), {}), isTrack=True))) if song else ""

	# what the player gets

	def appendTokenToUrl(self, url, server=None):
		"""The players send no headers."""
		if url and url.startswith(f"{self.http}://{self.g_currentServer}/") and "apikey=" not in url.lower():
			url = self.appendToUrl(url, "api_key" if self.isEmby else "ApiKey", self.token)
		return url

	def appendSessionToUrl(self, url):
		return url  # the reports have the number of the session

	def getProfile(self, soundOnly):
		"""What the server is told of the receiver, when it has to convert."""
		codec = self.getTranscodeVideoCodec()
		x, resolution, kbps = self.getUniversalTranscoderSettings()
		width, height = resolution.split("x")
		if soundOnly:
			bitrate, videoCodecs, limits = 200000000, "h264,hevc,mpeg2video", []
		else:
			bitrate, videoCodecs = int(kbps) * 1000, "hevc,h264" if codec == "hevc" else "h264"
			size = [{"Condition": "LessThanEqual", "Property": name, "Value": value, "IsRequired": False} for name, value in (("Width", width), ("Height", height))]
			depth = [{"Condition": "LessThanEqual", "Property": "VideoBitDepth", "Value": "8", "IsRequired": False}]
			limits = [{"Type": "Video", "Codec": "h264", "Conditions": size + depth}, {"Type": "Video", "Codec": "hevc", "Conditions": size}]
		return {
			"Name": self.CLIENT, "MaxStreamingBitrate": bitrate, "MaxStaticBitrate": bitrate,
			"DirectPlayProfiles": [], "ContainerProfiles": [], "CodecProfiles": limits, "SubtitleProfiles": [],
			"TranscodingProfiles": [{
				"Type": "Video", "Context": "Streaming", "Protocol": "hls", "Container": "ts", "VideoCodec": videoCodecs,
				"AudioCodec": "ac3,eac3,aac,mp3" if soundOnly else "ac3,aac,mp3", "MaxAudioChannels": "6", "MinSegments": 1, "BreakOnNonKeyFrames": False
			}]
		}

	def transcode(self, myId, url, soundOnly=False):
		"""@return: address of the stream that the server makes of the title"""
		number = self.g_selectedMediaIndex or 0
		source = self.versions[number] if number < len(self.versions) else {}
		if self.isTrack or not source:
			return self.appendTokenToUrl(url)

		sound = next((x for x in self.getTracksOf(myId, source, "2") if x["selected"] == "1"), None)
		subtitle = next((x for x in self.getTracksOf(myId, source, "3") if x["selected"] == "1"), None)
		if subtitle is not None and (subtitle["isText"] or soundOnly):
			# the player shows a text. Pictures are drawn into the film, but not if it is only about the sound
			if subtitle["isText"]:
				self.streams["external"][number] = self.getSubtitleFile(myId, source, subtitle)
			subtitle = None
		body = {
			"UserId": self.userId, "MediaSourceId": source.get("Id"), "StartTimeTicks": 0, "IsPlayback": True, "AutoOpenLiveStream": True,
			"EnableDirectPlay": False, "EnableDirectStream": True, "EnableTranscoding": True, "AllowVideoStreamCopy": True, "AllowAudioStreamCopy": True,
			"SubtitleStreamIndex": int(subtitle["index"]) if subtitle else -1,
			"DeviceProfile": self.getProfile(soundOnly)
		}
		body["MaxStreamingBitrate"] = body["DeviceProfile"]["MaxStreamingBitrate"]
		if sound is not None:
			body["AudioStreamIndex"] = int(sound["index"])
		answer = self.read(self.send(("POST", f"/Items/{myId}/PlaybackInfo?UserId={self.userId}", body)))
		stream = next(iter(answer.get("MediaSources") or []), {}).get("TranscodingUrl")
		if stream:
			self.g_playSessionID = answer.get("PlaySessionId") or self.g_playSessionID
			url = stream if "://" in stream else self.getContentUrl(None, stream.removeprefix(self.basePath))
			# the list of the only version, not the list of versions: ServiceApp takes the address out of that one, and the
			# subtitles for the player come back from the server with their path in another writing
			url = url.replace("/master.m3u8?", "/main.m3u8?", 1)
		else:
			printl(f"the server does not convert it: {answer.get('ErrorCode')} {self.lastError}, it comes as it is", self, "W")
		printl(f"address of the stream: {url}", self, "I")
		return self.appendTokenToUrl(url)

	def getPlayerForConverted(self, serviceId):
		"""The times in these streams start at ten seconds. enigma2 is some seconds ahead of the picture with them and shows
		the first subtitles not at all, exteplayer3 is right."""
		return players.getServiceId(wanted=players.EXTEPLAYER3) if serviceId == players.DEFAULT and not self.wantedPlayer else serviceId

	def readSubtitles(self, stream):
		error = self.lastError
		answer = self.request(stream["key"], timeout=self.SUBTITLE_TIMEOUT)[1]
		self.lastError = error  # the film comes without them then
		return answer

	def playLibraryMedia(self, myId, url, isExtraData=False):
		data = super().playLibraryMedia(myId, url, isExtraData)
		if data:
			number = self.g_selectedMediaIndex or 0
			source = self.versions[number] if not isExtraData and number < len(self.versions) else {}
			self.playing = data["playSessionID"], source.get("Id") or myId, "Transcode" if data["playbackType"] == "1" else "DirectPlay"
		return data

	# what the server hears

	def getReport(self, state, server, ratingKey, position, duration, playSessionId=None):
		session, sourceId, method = getattr(self, "playing", (None, None, None))
		body = {
			"ItemId": ratingKey, "PlaySessionId": playSessionId, "PositionTicks": position * self.SECOND,
			"MediaSourceId": sourceId if session == playSessionId and sourceId else ratingKey,
			"PlayMethod": method if session == playSessionId and method else "DirectPlay",
			"IsPaused": state == "paused", "CanSeek": True
		}
		if state == "stopped":
			self.reported.discard(playSessionId)
			path = "/Sessions/Playing/Stopped"
		elif playSessionId in self.reported:
			body["EventName"] = "timeupdate"
			path = "/Sessions/Playing/Progress"
		else:
			self.reported.add(playSessionId)
			path = "/Sessions/Playing"
		return "POST", path, body

	def getPing(self, server, transcodingSession):
		return "POST", f"/Sessions/Playing/Ping?PlaySessionId={transcodingSession}", None

	def getTranscodingStop(self, server, transcodingSession, isUniversal=True):
		return "DELETE", f"/Videos/ActiveEncodings?DeviceId={self.g_sessionID}&PlaySessionId={transcodingSession}", None
