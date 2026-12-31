"""The position of the main film of a DVD, about which enigma2 is wrong after a jump."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: E402

helpers.setup_environment()

from DreamPlex import DP_PlayerExtras  # noqa: E402
from DreamPlex.DPH_Common import PlaybackClock  # noqa: E402
import test_session_reports as reports  # noqa: E402


class TestThePosition(unittest.TestCase):
	def setUp(self):
		self.now = 1000.0
		patch = mock.patch.object(DP_PlayerExtras, "monotonic", lambda: self.now)
		patch.start()
		self.addCleanup(patch.stop)
		self.clock = PlaybackClock(lambda: self.now)
		self.clock.start()
		self.position = DP_PlayerExtras.FilmPosition(self.clock, None)

	def jump(self, target):
		self.clock.syncTo(target)
		self.position.onJump()

	def testWithoutAJumpEnigmaIsRight(self):
		self.now += 60
		self.assertEqual(self.position.correct(58), 58)

	def testAfterAJumpTheOwnClockCountsAtFirst(self):
		self.jump(669)
		self.now += 2
		self.assertEqual(self.position.correct(7), 671)

	def testThenTheDifferenceIsTakenOff(self):
		self.jump(669)
		self.now += 5
		self.assertEqual(self.position.correct(12), 674)
		self.now += 100
		self.assertEqual(self.position.correct(110), 772)  # enigma2 stood still for two seconds

	def testEachJumpHasItsOwnDifference(self):
		self.jump(669)
		self.now += 5
		self.position.correct(12)
		self.jump(300)
		self.now += 5
		self.assertEqual(self.position.correct(380), 305)
		self.now += 10
		self.assertEqual(self.position.correct(390), 315)

	def testASmallDifferenceIsTheTimeOfTheJump(self):
		self.jump(300)
		self.now += 5
		self.assertEqual(self.position.correct(304), 304)

	def testInAPauseTheClockStandsStill(self):
		self.jump(300)
		self.now += 5
		self.clock.pause()
		self.now += 500
		self.assertEqual(self.position.correct(9), 305)


class TestThePlayer(reports.PlayerCase):
	def testTheClockGoesOnHoweverOftenItIsAsked(self):
		player = self.player
		with mock.patch.object(DP_PlayerExtras, "monotonic", self.wall):
			player.filmPosition = position = DP_PlayerExtras.FilmPosition(player.playbackClock, mock.Mock())
			type(player).getPlayPosition = lambda player: (0, int(position.correct(7) * 90000))
			position.onJump()
			for x in range(30):
				self.later(0.1)
				player.getPlaybackPosition()
			self.assertAlmostEqual(player.playbackClock.getPosition(), 603)
			player.doSeek(700 * 90000)
			position.server.onJump.assert_called_once_with()


if __name__ == "__main__":
	unittest.main()
