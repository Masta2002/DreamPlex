# -*- coding: utf-8 -*-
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
import gettext

from Tools.Directories import SCOPE_PLUGINS, resolveFilename

PluginLanguageDomain = "DreamPlex"
__version__ = "3.0"


# enigma2 calls Plugins() to read the plugin list before anything else of the
# plugin runs, and that needs the catalogue already: bind on first use.
_localeBindTried = False


def bindOwnCatalogue():
	"""Point gettext at our .mo files, once, whenever _() is first needed.

	Everything this needs is already loaded and proven at that moment: the
	module-level code above resolves SCOPE_PLUGINS the same way while enigma2
	is reading the plugin list. If it fails anyway dgettext returns the msgid.
	"""
	global _localeBindTried

	if _localeBindTried:
		return

	_localeBindTried = True  # set first: never retry on every single lookup

	try:
		gettext.bindtextdomain(PluginLanguageDomain, resolveFilename(SCOPE_PLUGINS, "Extensions/DreamPlex/locale/"))
	except Exception as e:
		print(f"[DreamPlex] could not bind the translation catalogue: {e}")


def _(txt):
	if len(txt) == 0:
		return ""

	bindOwnCatalogue()

	text = gettext.dgettext(PluginLanguageDomain, txt)
	if text == txt:
		text = gettext.gettext(txt)

	return text


def ngettext(singular, plural, number):
	bindOwnCatalogue()
	return gettext.dngettext(PluginLanguageDomain, singular, plural, number)
