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
from re import compile as reCompile, IGNORECASE


class MediaFacts:
	"""
	What a version of a title offers, for the signs in the lists and for the
	line below the title. The numbers are places in "pixmaps" of the skin, in
	the order of SIGNS in tools/make_badges.py.

	A server puts HDR and Atmos only on the streams, and those are not in its
	lists. The name of the file tells it there: Film.2021.2160p.DV.HDR10+.Atmos.mkv
	"""

	CODECS = {
		"VC1": 0, "H264": 1, "MPEG4": 2, "MPEG2VIDEO": 3, "HEVC": 4, "H265": 4, "AV1": 5, "VP9": 6, "MPEG1VIDEO": 7, "VP8": 8, "VVC": 9, "H266": 9,
		"WMV1": 10, "WMV2": 10, "WMV3": 10, "MSMPEG4": 11, "MSMPEG4V1": 11, "MSMPEG4V2": 11, "MSMPEG4V3": 11
	}
	SOUNDS = {
		"DCA": 0, "DTS": 0, "AC3": 1, "MP2": 2, "MP3": 3, "EAC3": 4, "AAC": 5, "OPUS": 6, "TRUEHD": 7, "DCA-HRA": 8, "FLAC": 9, "PCM": 10,
		"EAC3-ATMOS": 11, "TRUEHD-ATMOS": 12, "DCA-X": 13, "VORBIS": 14, "WMAV1": 15, "WMAV2": 15, "WMAPRO": 15, "ALAC": 16, "DCA-MA": 17
	}
	RESOLUTIONS = {
		"1080": 0, "720": 1, "SD": 2, "2160": 3, "4K": 3, "480": 4, "576": 5, "1440": 6, "2K": 6, "4320": 7, "8K": 7,
		"4K-HDR": 8, "4K-HDR10+": 9, "4K-DV": 10, "4K-HLG": 11, "1080-HDR": 12, "1080-HDR10+": 13, "1080-DV": 14, "1080-HLG": 15
	}
	ASPECTS = ((1.5, 0), (1.72, 4), (1.81, 1), (2.1, 5), (2.28, 3), (99, 2))  # up to this ratio: 4:3, 1.66, 16:9, 1.85, 2.20, 21:9
	RATINGS = {
		"PG-13": 0, "PG": 1, "R": 2, "NC-17": 3, "0": 4, "NOT RATED": 5, "NR": 5, "UNRATED": 5, "6": 6, "12": 7, "16": 8, "18": 9,
		"G": 10, "TV-Y": 11, "TV-Y7": 12, "TV-G": 13, "TV-PG": 14, "TV-14": 15, "TV-MA": 16,
		"U": 17, "12A": 18, "7": 19, "9": 20, "10": 21, "11": 22, "13": 23, "14": 24, "14A": 24, "15": 25, "17": 26
	}
	WORDS = (("DV", "dv|dovi|dolby[\\s._-]?vision"), ("HDR10+", "hdr10(?:\\+|plus|p)"), ("HLG", "hlg"), ("HDR", "hdr(?:10)?|uhd[\\s._-]?hdr"))

	def __init__(self):
		self.ranges = [(name, self.getPattern(words)) for name, words in self.WORDS]
		self.atmos, self.dtsX = self.getPattern("atmos|ddpa"), self.getPattern("dts[\\s._:-]?x")

	def getPattern(self, words):
		return reCompile(rf"(?:^|[\s._\-\[(])(?:{words})(?:\d\.\d)?(?=$|[\s._\-\])])", IGNORECASE)

	def getName(self, media):
		"""@return: the name of the file without its folder, which may hold other titles too"""
		name = (media.get("Parts") or [{}])[0].get("file", "")
		return name.replace("\\", "/").rpartition("/")[2].rpartition(".")[0]

	def getRange(self, media):
		"""@return: "DV", "HDR10+", "HLG", "HDR", or "" """
		name = self.getName(media)
		return next((x for x, y in self.ranges if y.search(name)), "")

	def getSound(self, media):
		"""@return: key of SOUNDS, or the name of the codec if there is no sign for it"""
		sound, profile, name = media.get("audioCodec", "").upper(), media.get("audioProfile", "").lower(), self.getName(media)
		if sound in ("EAC3", "TRUEHD") and ("atmos" in profile or self.atmos.search(name)):
			sound += "-ATMOS"
		elif sound == "DCA" and ("x" in profile or self.dtsX.search(name)):
			sound = "DCA-X"
		elif sound == "DCA" and profile in ("ma", "hra"):
			sound = f"DCA-{profile.upper()}"
		elif sound.startswith("PCM"):
			sound = "PCM"
		return sound

	def getResolution(self, media):
		"""@return: key of RESOLUTIONS, with the range if there is a sign for both"""
		resolution = media.get("videoResolution", "").upper()
		both = f"{resolution.replace('2160', '4K')}-{self.getRange(media)}"
		return both if both in self.RESOLUTIONS else resolution

	def getAspect(self, media):
		"""The server rounds to 1.33, 1.66, 1.78, 1.85, 2.20 and 2.35"""
		try:
			ratio = float(media.get("aspectRatio", ""))
			return next((y for x, y in self.ASPECTS if ratio < x), None)
		except ValueError:
			return None

	def getRating(self, text):
		"""@param text: "PG-13", for other countries "de/12", "DE/FSK 12", "gb/15", or just "12" """
		return text.upper().rpartition("/")[2].replace("FSK", "").strip(" -")

	def getText(self, media):
		"""@return: resolution, range and sound as words"""
		resolution, sound = media.get("videoResolution", ""), self.getSound(media)
		words = {"DCA": "DTS", "DCA-MA": "DTS-HD MA", "DCA-HRA": "DTS-HD", "DCA-X": "DTS:X", "EAC3": "DD+", "EAC3-ATMOS": "DD+ Atmos", "TRUEHD": "TrueHD", "TRUEHD-ATMOS": "TrueHD Atmos"}
		return [f"{resolution}p" if resolution.isdigit() else resolution.upper(), self.getRange(media), words.get(sound, sound)]


mediaFacts = MediaFacts()
