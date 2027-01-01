# -*- coding: utf-8 -*-
"""Winding: a pause in the middle of it, the keys while enigma2 jumps, the end of the title."""

import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: E402

helpers.setup_environment()

import test_review_player as review  # noqa: E402
import test_session_reports as reports  # noqa: E402

PTS = 90000


class WindingCase(review.PlayerCase):
	def setUp(self):
		before = review.HANDLERS
		review.HANDLERS = before + ("DoSeekAction", "getEndOfWinding")
		try:
			review.PlayerCase.setUp(self)
		finally:
			review.HANDLERS = before
		number = types.SimpleNamespace
		self.scope["config"].seek = number(withjumps_after_ff_speed=number(value="4"), withjumps_forwards_ms=number(value="700"), withjumps_repeat_ms=number(value="200"))
		self.jumps, self.steps, self.states = [], [], []
		player = self.player
		player.getPlayPosition = lambda: self.position
		player.getPlayLength = lambda: self.length
		player.getMediaDuration = lambda: 6000
		player.doSeek = self.jumps.append
		player.activityTimer = review.Timer()
		player.activityTimer.start(200)
		self.position, self.length = (0, 600 * PTS), (0, 6000 * PTS)
		base = reports._InfoBarSeek
		base.DoSeekAction = lambda x: self.steps.append(x.seekAction)
		self.addCleanup(delattr, base, "DoSeekAction")
		player.onPlayStateChanged.append(self.states.append)


class TestAPause(WindingCase):
	def testWindingEndsBeforeThePause(self):
		for state in ((0, 2, 0, ">> 2x"), (0, 4, 0, ">> 4x"), (0, 0, 2, "/2")):
			del self.states[:]
			self.player.seekstate, self.player.seekAction = state, state[1]
			self.player.pauseService()
			self.assertEqual(self.states, [self.player.SEEK_STATE_PLAY, self.player.SEEK_STATE_PAUSE], state)
			self.assertEqual((self.player.lastseekstate, self.player.seekAction), (self.player.SEEK_STATE_PLAY, 0))

	def testAPauseAtNormalSpeed(self):
		self.player.pauseService()
		self.assertEqual((self.states, self.sound), ([self.player.SEEK_STATE_PAUSE], []))

	def testAPauseWhileEnigma2Jumps(self):
		self.player.seekAction = -8
		self.player.pauseService()
		self.assertEqual((self.states, self.player.seekAction, self.sound), ([self.player.SEEK_STATE_PAUSE], 0, [False]))


class TestTheSpeed(WindingCase):
	def setUp(self):
		super().setUp()
		self.player.loading, self.text = None, None
		self.player.getTitle = lambda: self.title
		self.title = "Heat"
		widget = types.SimpleNamespace(setText=lambda text: setattr(self, "text", text))
		change = mock.patch.object(type(self.player), "__getitem__", lambda player, name: {"mediaTitle": widget}[name])
		change.start()
		self.addCleanup(change.stop)

	def getText(self, state):
		self.player.showSpeed(state)
		return self.text

	def testInFrontOfTheTitle(self):
		for state, text in (((0, 2, 0, ">> 2x"), ">> 2x   Heat"), ((0, -8, 0, "<< 8x"), "<< 8x   Heat"), ((0, 0, 4, "/4"), "> 1/4x   Heat"), (self.player.SEEK_STATE_PAUSE, "Heat"), (self.player.SEEK_STATE_PLAY, "Heat")):
			self.assertEqual(self.getText(state), text)

	def testPlayEndsIt(self):
		"""While enigma2 winds by jumps the state is that of playing all the time, so nobody is told of the end."""
		self.getText((0, 8, 0, ">> 8x"))
		self.player.unPauseService()
		self.assertEqual(self.text, "Heat")

	def testNotWhileATitleLoads(self):
		self.player.loading = object()
		self.assertIsNone(self.getText(self.player.SEEK_STATE_PLAY))
		self.player.loading, self.title = None, ""
		self.assertIsNone(self.getText(self.player.SEEK_STATE_PLAY))


class TestWindingByJumps(WindingCase):
	def testTheNextTickCountsFromTheEndOfTheJump(self):
		for speed in (8, -8):
			self.player.seekAction = speed
			before = len(self.player.activityTimer.started)
			self.player.DoSeekAction()
			self.assertEqual((self.steps.pop(), len(self.player.activityTimer.started)), (speed, before + 1))
		self.assertEqual(self.jumps, [])

	def testATimerThatWasStoppedStaysThat(self):
		self.player.seekAction = 8
		self.player.activityTimer.stop()
		self.player.DoSeekAction()
		self.assertFalse(self.player.activityTimer.isActive())

	def testItStopsBeforeTheEnd(self):
		self.player.seekAction, self.position = 8, (0, 5995 * PTS)
		self.player.DoSeekAction()
		self.assertEqual((self.jumps, self.steps, self.player.seekAction, self.sound), ([5999 * PTS], [], 0, [False]))
		self.assertEqual(self.player.seekstate, self.player.SEEK_STATE_PLAY)

	def testBackwardsNearTheEnd(self):
		self.player.seekAction, self.position = -8, (0, 5999 * PTS)
		self.player.DoSeekAction()
		self.assertEqual((self.jumps, self.steps), ([], [-8]))

	def testALengthThatIsGuessedTooShort(self):
		self.player.seekAction, self.length = 8, (0, 4000 * PTS)
		self.position = 0, 4500 * PTS
		self.assertIsNone(self.player.getEndOfWinding(), "nobody is sent back")
		self.position = 0, 5996 * PTS
		self.assertEqual(self.player.getEndOfWinding(), 5999 * PTS)

	def testAJumpIntoTheLastSecond(self):
		self.player.seekAction, self.length = 8, (0, 4000 * PTS)
		for seconds in (5999, 5999.5, 6000, 6100):
			self.position = 0, int(seconds * PTS)
			self.assertEqual(self.player.getEndOfWinding(), 5999 * PTS, "not back to the guess")

	def testAConvertedTitleThatAddsUpToMore(self):
		self.player.seekAction, self.length = 8, (0, 6003 * PTS)
		for seconds in (5996, 5999.5):
			self.position = 0, int(seconds * PTS)
			self.assertEqual(self.player.getEndOfWinding(), 5999 * PTS)
		self.position = 0, 6001 * PTS
		self.assertEqual(self.player.getEndOfWinding(), 6002 * PTS, "the server was wrong")

	def testTheServerDoesNotKnowTheLength(self):
		self.player.seekAction, self.player.getMediaDuration = 8, lambda: 0
		self.position = 0, 5996 * PTS
		self.assertEqual(self.player.getEndOfWinding(), 5999 * PTS)

	def testWithoutAnAnswerOfTheService(self):
		self.player.seekAction = 8
		for position, length in ((None, (0, 9 * PTS)), ((0, 9 * PTS), None), ((-1, 0), (0, 9 * PTS)), ((0, 9 * PTS), (-1, 0)), ((0, 0), (0, PTS))):
			self.position, self.length = position, length
			self.assertIsNone(self.player.getEndOfWinding())

	def testSpeedsThatEnigma2KnowsTheEndOf(self):
		self.position = 0, 5999 * PTS
		self.player.seekAction = 4
		self.assertIsNone(self.player.getEndOfWinding())
		self.player.seekAction = self.player.seekJumpSpeed = 8
		self.assertIsNone(self.player.getEndOfWinding())


if __name__ == "__main__":
	unittest.main()
