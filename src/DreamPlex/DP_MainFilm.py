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
from bisect import bisect_right
from collections import namedtuple
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from os import listdir
from os.path import getsize, isdir, join
from re import match
from struct import error as StructError, unpack_from
from threading import Thread

from .DPH_Common import newPlaybackId, printl2 as printl

Cell = namedtuple("Cell", "first last start time shift floor")  # sectors on the disc, place in the film as sector and as time, what is added to its times, and the lowest value of its clock


class MainFilm:
	"""
	The longest title of the folder of a DVD as one file. On the disc it is cut
	into several VOB files, its times start again in the middle, and it may have
	a note for old televisions by which some receivers draw it too flat. The
	sectors get the right times and the right shape while they are read.
	"""
	SECTOR = 2048
	CLOCK = 90000
	LEAD = 90000  # the clock of a DVD runs ahead of the picture, and nothing may be before 0
	WRAP = 1 << 33
	PACK, SEQUENCE, EXTENSION = b"\0\0\1\xba", b"\0\0\1\xb3", b"\0\0\1\xb5"
	NAVIGATION = b"\0\0\1\xbf"
	SHAPES = {0: 2, 3: 3}  # number in the IFO: number in the picture, 4:3 and 16:9
	TIMED = {0xBD, *range(0xC0, 0xF0)}  # kinds of packets with a time

	def __init__(self, path):
		"""Reads from the mounts of the network, so not on the main loop. ValueError or OSError if it can not be played like this."""
		folder = path if self.hasInfo(path) else next((join(path, x) for x in listdir(path) if x.upper() == "VIDEO_TS" and isdir(join(path, x))), path)
		self.names = {x.upper(): join(folder, x) for x in listdir(folder)}
		titles = []
		for number in sorted(int(x[4:6]) for x in self.names if match(r"VTS_\d\d_0\.IFO$", x)):
			try:
				titles += self.getTitles(number)
			except (IndexError, OSError, ValueError, StructError) as e:
				printl(f"title set {number} can not be read: {e}", self, "W")
		if not titles:
			raise ValueError("no title found")

		self.duration, number, cells, self.shape, self.languages, programs = max(titles, key=lambda x: x[0])
		self.files, begin = [], 0
		for part in range(1, 10):
			name = self.names.get(f"VTS_{number:02d}_{part}.VOB")
			if name is None:
				break
			self.files.append((begin, name))
			begin += getsize(name) // self.SECTOR
		self.sectors = begin
		self.cells = self.getCells([x[1:] for x in cells])
		numbers = [x[0] for x in cells]
		self.chapters = [(self.cells[numbers.index(x)].time - self.LEAD) // self.CLOCK for x in programs if x in numbers]
		self.starts = [x.start for x in self.cells]
		self.size = (self.starts[-1] + self.cells[-1].last - self.cells[-1].first + 1) * self.SECTOR
		printl(f"main film of {folder}: title set {number}, {len(self.files)} files, {len(self.cells)} parts, {self.duration:.0f} s, sound: {self.languages}", self, "I")

	def hasInfo(self, path):
		return any(match(r"VTS_\d\d_0\.IFO$", x.upper()) for x in listdir(path))

	def getTitles(self, number):
		"""@return: list of (length in seconds, number of the title set, its cells, shape, languages of the sound, first cell of each chapter)"""
		info = b""
		for ending in ("IFO", "BUP"):  # the second one is the copy of the first
			name = self.names.get(f"VTS_{number:02d}_0.{ending}")
			if name and not info.startswith(b"DVDVIDEO-VTS"):
				with open(name, "rb") as fd:
					info = fd.read()
		if not info.startswith(b"DVDVIDEO-VTS"):
			raise ValueError("no information about the titles")

		titles = []
		shape = self.SHAPES.get(info[0x200] >> 2 & 3)
		sounds = [info[0x204 + 8 * x:0x20C + 8 * x] for x in range(min(8, info[0x203]))]
		table = unpack_from(">I", info, 0xCC)[0] * self.SECTOR
		for x in range(unpack_from(">H", info, table)[0]):
			chain = table + unpack_from(">I", info, table + 8 + 8 * x + 4)[0]
			cells = self.readCells(info, chain)
			if cells:
				titles.append((self.getSeconds(info[chain + 4:chain + 8]), number, cells, shape, self.getLanguages(info, chain, sounds), self.getPrograms(info, chain)))
		return titles

	def getPrograms(self, info, chain):
		offset = unpack_from(">H", info, chain + 0xE6)[0]
		return list(info[chain + offset:chain + offset + info[chain + 2]]) if offset else []

	def readCells(self, info, chain):
		"""@return: list of (number, first sector, start of its last unit, last sector, seconds), with one of several angles"""
		cells = []
		offset = unpack_from(">H", info, chain + 0xE8)[0]
		for x in range(info[chain + 3] if offset else 0):
			place = chain + offset + 24 * x
			kind, first, unit, last = info[place], *unpack_from(">I4xII", info, place + 8)
			if kind & 4:
				raise ValueError("the parts of several versions are mixed")
			if not (kind >> 4 & 3 == 1 and kind >> 6 > 1):  # the first angle only
				cells.append((x + 1, first, unit, last, self.getSeconds(info[place + 4:place + 8])))
		return cells

	def getLanguages(self, info, chain, sounds):
		"""@return: {number of the stream: language}, without the comments of the director where the disc says so"""
		languages = {}
		for x, sound in enumerate(sounds):
			control = info[chain + 0x0C + 2 * x]
			if control & 0x80:
				base = {0: 0x80, 2: 0xC0, 3: 0xC0, 4: 0xA0, 6: 0x88}.get(sound[0] >> 5)
				if base is not None:
					code = sound[2:4].decode("ascii", "ignore") if sound[0] >> 2 & 3 == 1 and sound[5] not in (3, 4) else ""
					languages[base + (control & 7)] = code
		return languages

	def getSeconds(self, value):
		"""@param value: hours, minutes, seconds, pictures, each digit has its own four bits"""
		hours, minutes, seconds, pictures = (10 * (x >> 4) + (x & 15) for x in (*value[:3], value[3] & 0x3F))
		return 3600 * hours + 60 * minutes + seconds + pictures / (30 if value[3] >> 6 == 3 else 25)

	def getCells(self, found):
		cells, place, time, floor = [], 0, self.LEAD, 0
		for first, unit, last, seconds in found:
			if not first <= unit <= last < self.sectors:
				raise ValueError("a part of the film is missing")
			begin, end = self.getTimes(first)[0], self.getTimes(unit)[1]
			length = end - begin
			if not 0 < length < 2 * self.CLOCK * (seconds + 1):
				length = int(seconds * self.CLOCK)
			shift = time - begin
			cells.append(Cell(first, last, place, time, shift, floor))
			floor = max(floor, self.getClock(self.readDisc(last, 1)) + shift)
			place += last - first + 1
			time += length
		self.duration = (time - self.LEAD) / self.CLOCK
		return cells

	def getTimes(self, sector):
		"""@return: when the first picture of a unit is due, and when the last one is over"""
		data = self.readDisc(sector, 1)
		if data[:4] != self.PACK or data[0x26:0x2A] != self.NAVIGATION:
			raise ValueError("a part does not start where it should")
		return unpack_from(">II", data, 0x39)

	def getClock(self, data):
		"""@return: the clock in the head of a sector"""
		x = int.from_bytes(data[4:9], "big")
		return (x >> 35 & 7) << 30 | (x >> 19 & 0x7FFF) << 15 | x >> 3 & 0x7FFF

	def readDisc(self, sector, count):
		"""@return: sectors, also over the end of a file"""
		data = b""
		while count > 0:
			begin, name = self.files[bisect_right(self.files, sector, key=lambda x: x[0]) - 1]
			with open(name, "rb") as fd:
				fd.seek((sector - begin) * self.SECTOR)
				part = fd.read(count * self.SECTOR)
			part = part[:len(part) // self.SECTOR * self.SECTOR]
			if not part:
				raise OSError(f"{name} ends too early")
			data += part
			sector += len(part) // self.SECTOR
			count -= len(part) // self.SECTOR
		return data

	def read(self, sector, count):
		"""@param sector: of the film. @return: up to count sectors with the right times"""
		cell = self.cells[bisect_right(self.starts, sector) - 1]
		place = cell.first + sector - cell.start
		data = bytearray(self.readDisc(place, min(count, cell.last - place + 1)))
		for offset in range(0, len(data), self.SECTOR):
			if data[offset:offset + 4] == self.PACK:
				self.setTimes(data, offset, cell)
		self.setShape(data)
		return data

	def setTimes(self, data, offset, cell):
		head = int.from_bytes(data[offset + 4:offset + 10], "big")
		clock = max(self.getClock(data[offset:offset + 10]) + cell.shift, cell.floor) % self.WRAP
		head = head & 0x3FF | 1 << 46 | (clock >> 30) << 43 | 1 << 42 | (clock >> 15 & 0x7FFF) << 27 | 1 << 26 | (clock & 0x7FFF) << 11 | 1 << 10
		data[offset + 4:offset + 10] = head.to_bytes(6, "big")

		end = offset + self.SECTOR
		offset += 14 + (data[offset + 13] & 7)
		while offset + 9 <= end and data[offset:offset + 3] == b"\0\0\1":
			if data[offset + 3] in self.TIMED and data[offset + 6] >> 6 == 2:
				for x in range(data[offset + 7] >> 6 and (data[offset + 7] >> 6) - 1):  # when to show it, and when to decode it
					place = offset + 9 + 5 * x
					value = int.from_bytes(data[place:place + 5], "big")
					time = ((value >> 33 & 7) << 30 | (value >> 17 & 0x7FFF) << 15 | value >> 1 & 0x7FFF) + cell.shift
					time %= self.WRAP
					value = value >> 36 << 36 | (time >> 30) << 33 | 1 << 32 | (time >> 15 & 0x7FFF) << 17 | 1 << 16 | (time & 0x7FFF) << 1 | 1
					data[place:place + 5] = value.to_bytes(5, "big")
			offset += 6 + (data[offset + 4] << 8 | data[offset + 5])

	def setShape(self, data):
		"""
		A player for discs takes the shape from the IFO. The picture itself may name only its middle for a
		television with 4:3, and receivers that take the shape for the one of this part draw all of it too flat.
		"""
		place = data.find(self.SEQUENCE) if self.shape else -1
		while place >= 0:
			end = place // self.SECTOR * self.SECTOR + self.SECTOR
			if place + 12 <= end:
				size = int.from_bytes(data[place + 4:place + 7], "big")
				data[place + 7] = self.shape << 4 | data[place + 7] & 15
				extension = data.find(self.EXTENSION, place, end)
				while extension >= 0 and extension + 12 <= end:
					if data[extension + 4] >> 4 == 2:
						start = extension + (8 if data[extension + 4] & 1 else 5)
						value = (size >> 12) << 18 | 1 << 17 | (size & 0xFFF) << 3 | data[start + 3] & 7
						data[start:start + 4] = value.to_bytes(4, "big")
						break
					extension = data.find(self.EXTENSION, extension + 4, end)
			place = data.find(self.SEQUENCE, place + 4)


class FilmHandler(BaseHTTPRequestHandler):
	protocol_version = "HTTP/1.1"
	COUNT = 64  # sectors at a time

	def do_HEAD(self):
		self.sendFilm(False)

	def do_GET(self):
		self.sendFilm(True)

	def sendFilm(self, withData):
		film = self.server.film
		if self.path != self.server.path:
			self.send_error(404)
			return

		wanted = match(r"bytes=(\d*)-(\d*)$", self.headers.get("Range") or "")
		start, end = 0, film.size - 1
		if wanted and wanted[1]:
			start, end = int(wanted[1]), min(end, int(wanted[2] or end))
		elif wanted and wanted[2]:
			start = max(0, film.size - int(wanted[2]))
		if start > end:
			self.send_response(416)
			self.send_header("Content-Range", f"bytes */{film.size}")
			self.send_header("Content-Length", "0")
			self.end_headers()
			return

		self.send_response(206 if wanted else 200)
		self.send_header("Content-Type", "video/mpeg")
		self.send_header("Accept-Ranges", "bytes")
		self.send_header("Content-Length", str(end - start + 1))
		if wanted:
			self.send_header("Content-Range", f"bytes {start}-{end}/{film.size}")
		self.end_headers()
		if withData:
			self.sendSectors(film, start, end + 1)

	def sendSectors(self, film, start, end):
		try:
			while start < end:
				sector, skip = divmod(start, film.SECTOR)
				data = film.read(sector, self.COUNT)[skip:skip + end - start]
				self.wfile.write(data)
				start += len(data)
		except (BrokenPipeError, ConnectionResetError):  # the player jumps or is closed
			self.close_connection = True
		except OSError as e:
			printl(f"the film can not be read any more: {e}", self, "W")
			self.close_connection = True

	def log_message(self, text, *values):
		printl(f"{text % values} {self.headers.get('Range') or ''}" if hasattr(self, "headers") else text % values, self, "D")


class FilmServer:
	"""Gives a film to the player on this receiver, to nobody else."""

	def __init__(self):
		self.server = None

	def start(self, film):
		"""@return: address for the player"""
		self.stop()
		server = ThreadingHTTPServer(("127.0.0.1", 0), FilmHandler)
		server.daemon_threads = True
		server.film, server.path = film, f"/{newPlaybackId()}.mpg"
		self.server = server
		Thread(target=server.serve_forever, name="DreamPlexFilm", daemon=True).start()
		return f"http://127.0.0.1:{server.server_address[1]}{server.path}"

	def stop(self):
		"""What a player still reads goes on until it hangs up."""
		server, self.server = self.server, None
		if server is not None:
			Thread(target=lambda: (server.shutdown(), server.server_close()), daemon=True).start()


filmServer = FilmServer()
