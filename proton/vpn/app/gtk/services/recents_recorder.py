"""
Records the places the user successfully connected to.


Copyright (c) 2026 Proton AG

This file is part of Proton VPN.

Proton VPN is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

Proton VPN is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with ProtonVPN.  If not, see <https://www.gnu.org/licenses/>.
"""
from typing import Optional, Tuple

from proton.vpn import logging
from proton.vpn.connection import states
from proton.vpn.core.api import ProtonVPNAPI
from proton.vpn.core.recents import RecentConnection

logger = logging.getLogger(__name__)


class RecentsRecorder:
    """
    Saves a recent connection once the connection the user asked for succeeds.

    The intent is captured when the user connects and kept in memory only.
    It is saved when a `Connected` state is published for the same server,
    and dropped if the connection is cancelled.
    """

    def __init__(self, api: ProtonVPNAPI):
        self._api = api
        # The server ID the intent was captured for, and the intent itself.
        self._pending: Optional[Tuple[str, RecentConnection]] = None

    def capture(self, server_id: str, recent: Optional[RecentConnection]):
        """Replaces the pending intent with the one for a new connection.

        :param server_id: ID of the server being connected to.
        :param recent: the place to record, or None if this connection
            should not be recorded.
        """
        self._pending = (server_id, recent) if recent else None

    async def status_update(self, connection_status):
        """This method is called by the VPN connection state machine whenever
        the connection state changes."""
        if isinstance(connection_status, states.Connected):
            await self._on_connected(connection_status)
        elif (
            # Switching servers and reconnector retries go through Disconnected
            # with a reconnection, and an Error can recover to Connected
            # (e.g. after a certificate refresh): the intent has to survive them.
            isinstance(connection_status, states.Disconnected)
            and not connection_status.context.reconnection
        ):
            self._pending = None

    async def _on_connected(self, connection_status: states.Connected):
        if self._pending is None:
            return

        server_id, recent = self._pending
        connection = connection_status.context.connection
        # The connection may belong to an earlier attempt that succeeded
        # right after the user started a new one.
        if connection is None or connection.server_id != server_id:
            return

        self._pending = None
        try:
            await self._api.add_recent(recent)
        except OSError:
            logger.exception(
                "Unable to save recent connection.",
                category="app", subcategory="recents", event="save"
            )
