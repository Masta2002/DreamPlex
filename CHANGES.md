DreamPlex
=========

V 3.0
==========
* repairs for current Plex servers (libraries, transcoding, plex.tv, Plex Home), taken from the fork of jrodzar
* new folder structure as in the other oe-alliance-plugins, built with setuptools
* Python 3 only
* an installed plugin that is not used loads only its settings at the start of enigma2
* works without a hard disk, a broken skin falls back to the default one, another skin needs no restart
* the skins YouPlex (four colors) and Plex Experience by rossi2000 and stein17 are part of the plugin
* the skin Carousel by discovery81: menus as a list on the left, a banner with suggestions (continue watching, new) in the menu of a server
* the skin Glass: clear panels above the picture, list on the left, large posters, also with the banner
* the skins Plexi and BlackDon (after the ones by DonDavici) and Blockbuster (after the one by IamWar) for the screens of today
* system check: names missing packages and installs them from the feed
* trailers of YouTube with yt-dlp (video button, page of a title); replaces the plugin YTTrailer, which no longer works
* the menu of a server can be arranged: hide libraries, change the order (menu key, to be switched on in the settings)
* the log can be written to /tmp, /home/root/logs, /hdd, the folder for the logs of enigma2 or an own folder
* display of the receiver: large pictures, times in a column, font size, scrolling titles, colors of the bar; the times are right for converted titles as well
* every skin fits HD, FHD and WQHD: it is in the package once and scaled when it is loaded, simple pictures are SVG
* readable lists, pictures for TrueHD, DTS-HD, FLAC, PCM and 2.20
* player: cover of the current title, last title of a list, audio track in the language of the receiver, subtitles when streaming, standby and sleep timer, start and watched position
* player: skip intro and credits, countdown to the next title, chapters, choice of the player (gstreamer or exteplayer3)
* sign in to plex.tv with a code instead of the password, https connections to the own server
* search with the virtual keyboard, Home users can be asked for at the start
* plex.tv is only used with a valid certificate, no tokens in the log
* poster wall as a view for movies and shows, title page with seasons, extras and similar titles
* collections, playlists, sorting, more filters, play a list in random order
* photo libraries with slide show
* external subtitles without transcoding, conversion of the sound only
* remote control by the Plex app works again, also with live TV before and after
* folder mappings: suggestions, umlauts, repair of broken files
* stored pictures and lists can be deleted in the system menu
* a library opens with the view, the filter and the title used last
* option for the player: always show the whole picture (black bars)
* covers of the poster wall in three sizes, shows with their banners
* menu key in the player: jump to a time, chapters, picture format, menus in 3D
* the media sync reads a library once instead of twice and goes on after a damaged picture
* 3D films: marked in the lists, the menus are drawn in 3D (recognized by the name of the file)
* option: main menu and server menu as a list on the left
* option: pictures of new titles are loaded in the background when a server is opened
* option: selected title and what is playing on the display of the receiver, with poster on large displays
* the menu of a server says if it is reached in the local network or by internet
* two complete reviews of the code: well over 100 bugs fixed, 7000 lines of unused code and empty log calls removed
* another skin of the receiver, also with another resolution, needs no restart; its colors and panels are not changed any more
* menu key in the lists: mark as watched, refresh, play in random order
* number of watched episodes in the lists of shows, the setting had no effect before
* texts of the skins can be translated
* pictures a third smaller, unused ones removed

V 2.2.0
==========
* PEP8
* Python3 compat fixes
* remove update
* remove dreambox specific functions
* rename myplex to plex.tv
