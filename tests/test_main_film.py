# -*- coding: utf-8 -*-
"""The main film of a DVD folder as one file: which parts, what times, what shape, and what the server hears of it."""
import os
import struct
import sys
import types
import unittest
import urllib.error
import urllib.request
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: E402

helpers.setup_environment()

import test_discs as folders  # noqa: E402
import test_media_browser as browser  # noqa: E402
import test_review_player as review  # noqa: E402

from DreamPlex.DP_Disc import Discs, discs  # noqa: E402
from DreamPlex.DP_MainFilm import FilmServer, MainFilm  # noqa: E402

SECOND = 90000


def bits(value, prefix):
	return (prefix << 36 | (value >> 30) << 33 | 1 << 32 | (value >> 15 & 0x7FFF) << 17 | 1 << 16 | (value & 0x7FFF) << 1 | 1).to_bytes(5, "big")


def time(data):
	x = int.from_bytes(data, "big")
	return (x >> 33 & 7) << 30 | (x >> 17 & 0x7FFF) << 15 | x >> 1 & 0x7FFF


def sector(clock, content):
	head = 1 << 46 | (clock >> 30) << 43 | 1 << 42 | (clock >> 15 & 0x7FFF) << 27 | 1 << 26 | (clock & 0x7FFF) << 11 | 1 << 10 | 1
	data = b"\0\0\1\xba" + head.to_bytes(6, "big") + b"\x01\x89\xc3\xf8" + content
	return data.ljust(2048, b"\xff")


def navigation(clock, start, end):
	return sector(clock, bytes(24) + b"\0\0\1\xbf\x03\xd4\0" + bytes(12) + struct.pack(">II", start, end))


def picture(clock, pts, dts, shape=3, width=540):
	size = (720 << 12 | 576).to_bytes(3, "big")
	stream = b"\0\0\1\xb3" + size + bytes([shape << 4 | 3]) + bytes(4) + b"\0\0\1\xb5\x14\x8a\0\1\0\0" + b"\0\0\1\xb5\x2b\1\2\3" + (width << 18 | 1 << 17 | 576 << 3).to_bytes(4, "big")
	packet = b"\x80\xc0\x0a" + bits(pts, 3) + bits(dts, 1) + stream
	return sector(clock, b"\0\0\1\xe0" + struct.pack(">H", len(packet)) + packet)


def clockOf(data):
	x = int.from_bytes(data[4:9], "big")
	return (x >> 35 & 7) << 30 | (x >> 19 & 0x7FFF) << 15 | x >> 3 & 0x7FFF


def info(cells, seconds, shape=3, kinds=None, programs=(1, ), units=(), known=(), step=1):
	"""@param cells: list of (first sector, start of the last unit, last sector)"""
	data = bytearray(4096)
	data[:12] = b"DVDVIDEO-VTS"
	data[0xCC:0xD0] = struct.pack(">I", 1)
	data[0x200] = 0x50 | shape << 2
	data[0x203] = 3
	for x, (code, extension) in enumerate(((b"en", 1), (b"de", 1), (b"de", 3))):
		data[0x204 + 8 * x:0x20C + 8 * x] = b"\x04\xc1" + code + bytes([0, extension, 0, 0])
	chain = bytearray(0xEC)
	chain[2], chain[3] = len(programs), len(cells)
	chain[4:8] = bytes([0, 0, seconds // 10 << 4 | seconds % 10, 0x40])
	chain[0x0C:0x12] = b"\x81\0\x80\0\x82\0"
	chain[0xE6:0xE8] = struct.pack(">H", 0xEC + 24 * len(cells))
	chain[0xE8:0xEA] = struct.pack(">H", 0xEC)
	for x, (first, unit, last) in enumerate(cells):
		chain += bytes([kinds[x] if kinds else 0, 0, 0, 0]) + b"\0\0\x10\x40" + struct.pack(">IIII", first, 0, unit, last)
	chain += bytes(programs)
	table = struct.pack(">HHI", 1, 0, 15 + len(chain)) + b"\x81\0\0\0" + struct.pack(">I", 16) + chain
	data[2048:2048 + len(table)] = table
	if units:
		data[0xE4:0xE8] = struct.pack(">I", 2)
		data += struct.pack(f">I{len(units)}I", 4 * len(units) + 3, *units).ljust(2048, b"\0")
	if known:
		data[0xD4:0xD8] = struct.pack(">I", len(data) // 2048)
		data += struct.pack(f">HHIIBBH{len(known)}I", 1, 0, 15 + 4 * len(known), 12, step, 0, len(known), *known).ljust(2048, b"\0")
	return bytes(data)


class _Dvd(folders._Folder):
	"""Two parts of ten seconds, both start at 0.5 s. The second one goes over the end of the first file."""

	def setUp(self):
		super().setUp()
		half = SECOND // 2
		part = navigation(0, half, half + 5 * SECOND) + picture(100, half + 7200, half) + navigation(5 * SECOND, half + 5 * SECOND, half + 10 * SECOND) + picture(10 * SECOND, half + 9 * SECOND, half + 9 * SECOND)
		self.film = part + part
		self.make("d/VIDEO_TS/vts_01_0.ifo", info([(0, 0, 1)], 4))
		self.make("d/VIDEO_TS/VTS_01_1.VOB", part[:4096])
		self.make("d/VIDEO_TS/VTS_02_0.IFO", info([(0, 2, 3), (4, 6, 7)], 20, programs=(1, 2)))
		self.make("d/VIDEO_TS/VTS_02_1.VOB", self.film[:5 * 2048])
		self.make("d/VIDEO_TS/VTS_02_2.VOB", self.film[5 * 2048:])

	def getFilm(self):
		return MainFilm(f"{self.folder}/d")


class TestTheFilm(_Dvd):

	def test_the_longest_title(self):
		film = self.getFilm()
		self.assertEqual((film.duration, film.chapters, len(film.files)), (20, [0, 10], 2))
		self.assertEqual(MainFilm(f"{self.folder}/d/VIDEO_TS").size, film.size)

	def test_languages_by_the_number_of_the_stream(self):
		self.assertEqual(self.getFilm().languages, {0x81: "en", 0x80: "de", 0x82: ""})  # the last one is a comment

	def getSectors(self, film, count=3):
		"""@return: all of the film, and the sectors that come from the disc"""
		data = b""
		while len(data) < film.size:
			data += film.read(len(data) // 2048, count)
		self.assertEqual(len(data), film.size)
		sectors = [data[x:x + 2048] for x in range(0, len(data), 2048)]
		return sectors, [x for x in sectors if x[14:18] != b"\0\0\1\xbe"]

	def test_the_times_go_on(self):
		film = self.getFilm()
		sectors, fromDisc = self.getSectors(film)
		self.assertEqual(len(fromDisc), 8)
		pictures = fromDisc[1::2]
		self.assertEqual([time(x[23:28]) for x in pictures], [SECOND + 7200, 10 * SECOND, 11 * SECOND + 7200, 20 * SECOND])
		self.assertEqual([time(x[28:33]) for x in pictures], [SECOND, 10 * SECOND, 11 * SECOND, 20 * SECOND])
		self.assertTrue(all(x[:4] == b"\0\0\1\xba" and x[4] >> 6 == 1 and x[9] & 1 for x in sectors))
		self.assertEqual([clockOf(x) for x in sectors], [int(x * SECOND / film.rate) for x in range(len(sectors))])

	def test_the_same_in_parts_of_any_size(self):
		film = self.getFilm()
		self.assertEqual(self.getSectors(film, 1), self.getSectors(film, 100))

	def test_each_second_has_the_same_size(self):
		"""Most of the disc is in the first second of twenty: a place in the middle is the middle of the film."""
		units = [0, 40, *range(41, 59)]
		disc = b"".join(navigation(0, x * SECOND, (x + 1) * SECOND) + b"".join(picture(0, x * SECOND, x * SECOND) for y in range(after - unit - 1)) for x, (unit, after) in enumerate(zip(units, units[1:] + [60])))
		self.make("d/VIDEO_TS/VTS_01_0.IFO", b"")
		self.make("d/VIDEO_TS/VTS_02_0.IFO", info([(0, 58, 59)], 20, units=units))
		self.make("d/VIDEO_TS/VTS_02_1.VOB", disc)
		os.remove(f"{self.folder}/d/VIDEO_TS/VTS_02_2.VOB")
		with mock.patch.object(MainFilm, "STEP", SECOND):
			film = self.getFilm()
		sectors, fromDisc = self.getSectors(film)
		self.assertEqual((film.duration, len(film.pieces), len(fromDisc)), (20, 20, 60))
		for place, data in enumerate(sectors):
			if data[38:42] == b"\0\0\1\xbf":
				self.assertAlmostEqual(struct.unpack(">I", data[0x39:0x3D])[0] / SECOND, 20 * place / len(sectors), delta=0.1)

	def getKnown(self, known, step=1):
		"""Two parts of ten seconds with a unit in each second, the first half of each has three times the data. @return: the film, and what was read of the disc"""
		disc, units = [], []
		for x in range(10):
			units.append(len(disc))
			disc += [navigation(0, 7 * SECOND + x * SECOND, 8 * SECOND + x * SECOND)] + [picture(0, 0, 0)] * (5 if x < 5 else 1)
		size = len(disc)
		units += [size + x for x in units]
		self.make("d/VIDEO_TS/VTS_01_0.IFO", b"")
		cells = [(0, units[9], size - 1), (size, units[19], 2 * size - 1)]
		self.make("d/VIDEO_TS/VTS_02_0.IFO", info(cells, 20, units=units, known=known(units), step=step))
		self.make("d/VIDEO_TS/VTS_02_1.VOB", b"".join(disc * 2))
		os.remove(f"{self.folder}/d/VIDEO_TS/VTS_02_2.VOB")
		read = []
		with mock.patch.object(MainFilm, "MAP_STEP", 1), mock.patch.object(MainFilm, "STEP", SECOND), \
				mock.patch.object(MainFilm, "readDisc", autospec=True, side_effect=lambda film, sector, count, real=MainFilm.readDisc: read.append(sector) or real(film, sector, count)):
			film = self.getFilm()
		return film, units, read

	def test_the_times_of_the_ifo(self):
		"""Only the start and the end of each part are read, whoever plays it from the network does not wait for the rest."""
		film, units, read = self.getKnown(lambda units: [x | (y == 9) << 31 for y, x in enumerate(units[1:])])
		self.assertEqual(sorted(read), [units[0], units[9], units[10], units[19]])
		self.assertEqual((film.duration, [x.first for x in film.pieces]), (20, units))
		for piece, second in zip(film.pieces, range(20)):
			self.assertAlmostEqual(piece.start / film.rate, second, delta=0.6)
		self.assertEqual(sum(x.count for x in film.pieces), 2 * units[10])

	def test_times_of_the_ifo_that_do_not_fit(self):
		for name, known, step in (("others", lambda units: units[:0:-1], 1), ("too few", lambda units: units[1:5], 1), ("no step", lambda units: units[1:], 0), ("none", lambda units: (), 1)):
			with self.subTest(name):
				self.make("d/VIDEO_TS/VTS_02_2.VOB", b"")
				film, units, read = self.getKnown(known, step)
				self.assertEqual((film.duration, [x.first for x in film.pieces]), (20, units))
				self.assertGreater(len(read), 15)

	def test_the_whole_picture_has_the_shape(self):
		data = self.getSectors(self.getFilm())[1][1]
		self.assertIn((720 << 18 | 1 << 17 | 576 << 3).to_bytes(4, "big"), data)
		self.assertEqual(data[data.find(b"\0\0\1\xb3") + 7], 0x33)

	def test_the_shape_of_the_ifo_counts(self):
		self.make("d/VIDEO_TS/VTS_02_0.IFO", info([(0, 2, 3), (4, 6, 7)], 20, shape=0))
		data = self.getSectors(self.getFilm())[1][1]
		self.assertEqual(data[data.find(b"\0\0\1\xb3") + 7], 0x23)

	def test_the_copy_of_a_damaged_ifo(self):
		self.make("d/VIDEO_TS/VTS_02_0.BUP", info([(0, 2, 3), (4, 6, 7)], 20))
		self.make("d/VIDEO_TS/VTS_02_0.IFO", b"")
		self.assertEqual(self.getFilm().duration, 20)

	def test_only_the_first_angle(self):
		self.make("d/VIDEO_TS/VTS_02_0.IFO", info([(0, 2, 3), (4, 6, 7)], 20, kinds=(0x50, 0xD0)))
		self.assertEqual(len(self.getSectors(self.getFilm())[1]), 4)

	def test_what_can_not_be_played_like_this(self):
		self.make("d/VIDEO_TS/VTS_01_0.IFO", b"")
		for name, content in (("mixed", info([(0, 2, 3), (4, 6, 7)], 20, kinds=(4, 4))), ("missing", info([(0, 2, 3), (4, 6, 70)], 20)), ("no unit", info([(1, 2, 3)], 20)), ("cut", info([(0, 2, 3)], 20)[:2060])):
			with self.subTest(name):
				self.make("d/VIDEO_TS/VTS_02_0.IFO", content)
				self.assertIsNone(discs.getFilm(f"{self.folder}/d"))
		self.assertIsNone(discs.getFilm(f"{self.folder}/nothing"))


class TestTheServerOfTheFilm(_Dvd):

	def setUp(self):
		super().setUp()
		self.server = FilmServer()
		self.addCleanup(self.server.stop)
		self.film = self.getFilm()
		self.address = self.server.start(self.film)
		self.data = b"".join(self.film.read(x, 1) for x in range(self.film.size // 2048))

	def ask(self, wanted=None, method="GET", address=None):
		request = urllib.request.Request(address or self.address, headers={"Range": wanted} if wanted else {}, method=method)
		with urllib.request.urlopen(request, timeout=5) as answer:
			return answer.status, answer.headers.get("Content-Range"), int(answer.headers["Content-Length"]), answer.read()

	def test_all_of_it_and_parts(self):
		size = len(self.data)
		self.assertEqual(self.ask(), (200, None, size, self.data))
		self.assertEqual(self.ask("bytes=0-"), (206, f"bytes 0-{size - 1}/{size}", size, self.data))
		self.assertEqual(self.ask("bytes=3000-9000"), (206, f"bytes 3000-9000/{size}", 6001, self.data[3000:9001]))
		self.assertEqual(self.ask("bytes=-100")[3], self.data[-100:])
		self.assertEqual(self.ask(method="HEAD"), (200, None, size, b""))

	def test_nothing_else(self):
		for wanted, address, status in ((f"bytes={len(self.data)}-", None, 416), (None, f"{self.address}x", 404)):
			with self.assertRaises(urllib.error.HTTPError) as error:
				self.ask(wanted, address=address)
			self.assertEqual(error.exception.code, status)
			error.exception.close()

	def test_a_pause_goes_on_at_the_right_place(self):
		rate, size = self.film.rate, len(self.data)
		sectors = size // 2048
		behind, place = sectors + 3, int(10 * rate)
		self.server.onPause(10)
		status, area, length, data = self.ask(f"bytes={behind * 2048 + 100}-")
		self.assertEqual((status, length), (206, size - place * 2048 - 100))
		self.assertEqual(data, b"".join(self.film.read(x, 1, behind - place) for x in range(place, sectors))[100:])
		# the picture is that of the tenth second, its times are those of the place that was asked for
		later = int((behind - place) * SECOND / rate)
		moved = [x for x in (data[y - 100:y + 1948] for y in range(2048, len(data), 2048)) if x[14:18] == b"\0\0\1\xe0"]
		real = [x for x in (self.data[y:y + 2048] for y in range((place + 1) * 2048, size, 2048)) if x[14:18] == b"\0\0\1\xe0"]
		self.assertEqual([time(x[23:28]) for x in moved], [time(x[23:28]) + later for x in real])
		self.assertTrue(moved)
		# asked again after a broken connection it is still the same
		self.assertEqual(self.ask(f"bytes={(behind + 1) * 2048}-")[3], data[1948:])
		self.server.onJump()
		self.assertEqual(self.ask("bytes=4096-")[3], self.data[4096:])

	def test_only_the_last_one(self):
		before = self.address
		self.address = self.server.start(self.film)
		self.assertNotEqual(self.address, before)
		self.assertEqual(self.ask()[0], 200)


class TestTheChoice(browser._Case):

	def setUp(self):
		super().setUp()
		change = mock.patch.dict(browser.SOURCE, Path="/films/Heat", Protocol="File", VideoType="Dvd", Container="dvd")
		change.start()
		self.addCleanup(change.stop)

	def playDvd(self, film, mode="0", setting="film"):
		config = sys.modules["DreamPlex.DP_MediaLibrary"].config.plugins.dreamplex
		with mock.patch.object(self.library, "findLocalFile", lambda: "file:/media/net/Heat"), mock.patch.object(discs, "getDisc", lambda path: ("dvd", path)), \
				mock.patch("DreamPlex.DP_MediaLibrary.isdir", lambda path: True), mock.patch.object(Discs, "getFilm", lambda self, path: film), \
				mock.patch.object(discs, "getModule", lambda kind: ("m", "n")), mock.patch.object(config.dvdPlayer, "value", setting):
			return self.play(mode)

	def test_the_film(self):
		film = object()
		data = self.playDvd(film)
		self.assertEqual((data["mainFilm"], data["disc"], data["playbackType"], data["tracks"], data["fallback"]), (film, None, "2", {}, False))

	def test_the_menus(self):
		for film, setting in ((object(), "menu"), (None, "film")):  # the second one can not be read
			data = self.playDvd(film, setting=setting)
			self.assertEqual((data["mainFilm"], data["disc"]), (None, ("dvd", "/media/net/Heat")))

	def test_the_next_title(self):
		self.playDvd(object())
		with mock.patch.dict(browser.SOURCE, Path="/films/Alien.mkv", VideoType="VideoFile", Container="mkv"):
			self.assertIsNone(self.play("0")["mainFilm"])

	def test_a_file_of_the_disc(self):
		self.assertEqual([discs.getKindOfName(x) for x in ("/f/VIDEO_TS/VTS_01_1.VOB", "D:\\f\\video_ts\\VIDEO_TS.IFO", "/f/a.vob")], ["dvd", "dvd", None])


class TestWhatTheServerHears(review.PlayerCase):

	def test_in_its_own_length(self):
		player, reports = self.player, []
		player.videoData = {"duration": 1866000, "title": "Heat"}
		player.setMainFilm(types.SimpleNamespace(duration=5598.0, chapters=[0, 600], languages={}))
		self.assertEqual((player.timeFactor, player.videoData["duration"], player.videoData["title"]), (3, 5598000, "Heat"))
		self.assertEqual([(x["start"], x["end"]) for x in player.videoData["chapters"]], [(0, 600), (600, 5598)])
		player.server, player.id, player.playSessionID = "s", "7", "p"
		player.plexInstance.getReport = lambda *args: reports.append(args)
		player.getReport("stopped", 2799, 5598)
		self.assertEqual(reports, [("stopped", "s", "7", 933, 1866, "p", False)])

	def test_a_length_that_the_server_does_not_know(self):
		player, reports = self.player, []
		player.videoData = {}
		player.setMainFilm(types.SimpleNamespace(duration=900.0, chapters=[], languages={}))
		player.server, player.id, player.playSessionID = "s", "7", "p"
		player.plexInstance.getReport = lambda *args: reports.append((args[0], args[3], args[6]))
		for state, position in (("playing", 300), ("stopped", 300), ("stopped", 900)):
			player.getReport(state, position, 900)
		self.assertEqual(reports, [("playing", 0, False), ("stopped", 0, True), ("stopped", 900, False)])

	def test_others_as_they_are(self):
		self.player.videoData = {"duration": 5000}
		self.player.setMainFilm(None)
		self.assertEqual((self.player.timeFactor, self.player.videoData), (1, {"duration": 5000}))


if __name__ == "__main__":
	unittest.main()
