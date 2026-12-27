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
from socket import AF_INET, SO_BROADCAST, SOCK_DGRAM, socket, SOL_SOCKET

from .__common__ import printl2 as printl


def wake_on_lan(macaddress, broadcastIp):
	printl(f"using this mac ... {macaddress}", "DPH_WOL::wake_on_lan", "D")

	# with or without separators between the pairs
	if len(macaddress) == 12 + 5:
		macaddress = macaddress.replace(macaddress[2], '')
	if len(macaddress) != 12:
		printl("Incorrect MAC address format", "DPH_WOL::wake_on_lan", "D")
		raise ValueError('Incorrect MAC address format')

	# six times FF, then the address over and over
	sendData = bytes.fromhex("FF" * 6 + macaddress * 20)

	# Broadcast it to the LAN.
	with socket(AF_INET, SOCK_DGRAM) as sock:
		sock.setsockopt(SOL_SOCKET, SO_BROADCAST, 1)
		sock.sendto(sendData, (broadcastIp, 7))
