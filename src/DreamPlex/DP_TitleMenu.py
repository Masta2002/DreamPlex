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
from Components.Language import language
from Screens.ChoiceBox import ChoiceBox
from Screens.MessageBox import MessageBox

from . import _
from .DP_Memory import libraryMemory
from .DP_Players import players
from .DPH_Common import runInThread
from .DPH_Singleton import Singleton


class TitleFunctions:
	"""What can be done with a title apart from playing it. Mixed into the screens that show titles."""

	STAR, NO_STAR = "\u2605", "\u2606"
	SUBTITLE_LANGUAGES = ("en", "de", "fr", "es", "it", "nl", "pl", "pt", "ru", "tr", "cs", "da", "sv")

	titleBefore = None
	openQuestions = 0

	def getTitleFunctions(self, entry):
		"""@return: list of (text, callable)"""
		data = entry[1]
		functions = []
		extras = Singleton().getPlexInstance().createExtras()
		if data.get("ratingKey") and data.get("tagType") != "Online":
			if extras.CAN_RATE:
				functions.append((_("Rate"), lambda: self.askForRating(entry)))
			if data.get("tagType") == "Video":
				functions.append((_("Search subtitles online"), lambda: self.searchSubtitles(entry)))
		if extras.getAccountToken() and (extras.getGuid(data) or data.get("tagType") == "Online"):
			functions.append((extras.getListTexts()[1], lambda: self.changeWatchlist(entry)))
		return functions

	def openTitleMenu(self, entry):
		functions = self.getTitleFunctions(entry)
		if functions:
			self.session.openWithCallback(lambda choice: choice[1]() if choice else None, ChoiceBox, title=entry[0], list=functions)

	def showResult(self, text, isError=False):
		self.session.open(MessageBox, text, MessageBox.TYPE_ERROR if isError else MessageBox.TYPE_INFO, timeout=8)

	def askExtras(self, work, onDone):
		"""
		@param work: callable(extras of the library) for the thread
		@param onDone: callable(result), not called after an error or with something else on the screen
		"""
		plexInstance = Singleton().getPlexInstance()
		if not self.openQuestions:  # else the title says "Loading..." already
			self.titleBefore = self.getTitle()
		self.openQuestions += 1

		def onAnswer(result, error):
			self.openQuestions -= 1
			if not self.openQuestions:
				self.setTitle(self.titleBefore)
			if getattr(self, "execing", True):
				if error is not None:
					self.showResult(str(error), True)
				else:
					onDone(result)

		plexInstance.lastError = None
		self.setTitle(_("Loading..."))
		runInThread(lambda: work(plexInstance.createExtras()), onAnswer, screen=self)

	# rating

	def askForRating(self, entry):
		choices = [(self.STAR * x + self.NO_STAR * (5 - x), x) for x in range(5, 0, -1)] + [(_("No rating"), None)]
		try:
			before = round(float(entry[1].get("userRating") or 0) / 2)
		except ValueError:
			before = 0
		self.session.openWithCallback(lambda choice: self.rate(entry, choice[1]) if choice else None, ChoiceBox, title=entry[0], list=choices, selection=5 - before if before else 0)

	def rate(self, entry, stars):
		data = entry[1]

		def onDone(isDone):
			if isDone:
				libraryMemory.forgetSavedLists()
				data["userRating"] = str(stars * 2) if stars else ""
				self.onTitleChanged(entry)
			else:
				self.showResult(Singleton().getPlexInstance().getLastErrorMessage(), True)

		self.askExtras(lambda extras: extras.rate(data["server"], data["ratingKey"], stars), onDone)

	def onTitleChanged(self, entry):
		"""Each screen shows on its own what has changed."""

	# subtitles

	def searchSubtitles(self, entry, code=None):
		code = code or language.getLanguage()[:2].lower()
		data = entry[1]
		self.askExtras(lambda extras: extras.findSubtitles(data["server"], data["ratingKey"], code), lambda found: self.showSubtitles(entry, code, found))

	def showSubtitles(self, entry, code, found):
		if not found and Singleton().getPlexInstance().lastError:
			self.showResult(Singleton().getPlexInstance().lastError, True)
			return
		choices = [(self.getSubtitleName(x), x["key"]) for x in found]
		choices.append((_("Search in another language"), None))
		title = _("Subtitles found: %s") % players.getLanguageName(code) if found else _("No subtitles found: %s") % players.getLanguageName(code)
		self.session.openWithCallback(lambda choice: self.onSubtitleChosen(entry, choice), ChoiceBox, title=title, list=choices)

	def getSubtitleName(self, data):
		more = [data.get("providerTitle"), (data.get("codec") or data.get("format") or "").upper()]
		if data.get("hearingImpaired") == "1":
			more.append(_("for the deaf"))
		return f"{data.get('title') or data.get('displayTitle') or data.get('language') or '?'} ({', '.join(x for x in more if x)})"

	def onSubtitleChosen(self, entry, choice):
		if choice and choice[1] is None:
			languages = [(players.getLanguageName(x), x) for x in self.SUBTITLE_LANGUAGES]
			self.session.openWithCallback(lambda answer: self.searchSubtitles(entry, answer[1]) if answer else None, ChoiceBox, title=_("Search in another language"), list=languages)
		elif choice:
			data = entry[1]
			self.askExtras(lambda extras: extras.loadSubtitle(data["server"], data["ratingKey"], choice[1]), self.onSubtitleLoaded)

	def onSubtitleLoaded(self, isLoaded):
		if isLoaded:
			self.showResult(_("The subtitles are there and chosen for this title."))
		else:
			self.showResult(Singleton().getPlexInstance().lastError or _("The server has not got the subtitles."), True)

	# watchlist

	def changeWatchlist(self, entry):
		texts = Singleton().getPlexInstance().createExtras().getListTexts()

		def work(extras):
			return extras.changeWatchlist(entry[1]["ratingKey"] if entry[1].get("tagType") == "Online" else extras.getGuid(entry[1]))

		def onDone(isOnIt):
			if isOnIt is None:
				self.showResult(Singleton().getPlexInstance().getLastErrorMessage(), True)
			else:
				self.showResult(texts[2] if isOnIt else texts[3])

		self.askExtras(work, onDone)
