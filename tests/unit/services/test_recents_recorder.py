"""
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
import asyncio
from unittest.mock import AsyncMock, Mock

import pytest

from proton.vpn.connection.states import Connected, Connecting, Disconnected, Error, StateContext
from proton.vpn.core.recents import CountryRecent

from proton.vpn.app.gtk.services.recents_recorder import RecentsRecorder

DE = CountryRecent(exit_country="DE")
FR = CountryRecent(exit_country="FR")


def _recorder():
    api_mock = Mock()
    api_mock.add_recent = AsyncMock()
    return RecentsRecorder(api_mock), api_mock


def _connected(server_id):
    return Connected(StateContext(connection=Mock(server_id=server_id)))


def _send(recorder, *connection_states):
    async def run():
        for state in connection_states:
            await recorder.status_update(state)
    asyncio.run(run())


def test_recent_is_saved_when_the_connection_to_the_same_server_succeeds():
    recorder, api_mock = _recorder()
    recorder.capture("server-de", DE)

    _send(recorder, Connecting(), _connected("server-de"))

    api_mock.add_recent.assert_awaited_once_with(DE)


def test_recent_is_saved_only_once_when_connected_is_published_again():
    recorder, api_mock = _recorder()
    recorder.capture("server-de", DE)

    _send(recorder, _connected("server-de"), _connected("server-de"))

    api_mock.add_recent.assert_awaited_once_with(DE)


@pytest.mark.parametrize("states_before_disconnecting", [(), (Error(),)])
def test_recent_is_not_saved_when_the_user_disconnects_before_it_succeeds(
    states_before_disconnecting
):
    recorder, api_mock = _recorder()
    recorder.capture("server-de", DE)

    _send(
        recorder, Connecting(), *states_before_disconnecting,
        Disconnected(), _connected("server-de")
    )

    api_mock.add_recent.assert_not_awaited()


def test_recent_is_saved_when_an_error_recovers_to_connected():
    """E.g. an expired certificate is refreshed on the same connection."""
    recorder, api_mock = _recorder()
    recorder.capture("server-de", DE)

    _send(recorder, Connecting(), Error(), _connected("server-de"))

    api_mock.add_recent.assert_awaited_once_with(DE)


def test_recent_is_saved_when_the_reconnector_retries_the_same_server_after_an_error():
    recorder, api_mock = _recorder()
    recorder.capture("server-de", DE)

    retrying = Disconnected(StateContext(reconnection=Mock()))
    _send(recorder, Connecting(), Error(), retrying, Connecting(), _connected("server-de"))

    api_mock.add_recent.assert_awaited_once_with(DE)


def test_recent_is_not_saved_when_another_server_connects():
    recorder, api_mock = _recorder()
    recorder.capture("server-fr", FR)

    _send(recorder, _connected("server-de"))

    api_mock.add_recent.assert_not_awaited()


def test_only_the_latest_intent_is_saved_when_the_user_connects_again_before_the_first_succeeds():
    recorder, api_mock = _recorder()
    recorder.capture("server-de", DE)
    recorder.capture("server-fr", FR)

    _send(recorder, _connected("server-de"), _connected("server-fr"))

    api_mock.add_recent.assert_awaited_once_with(FR)


def test_intent_survives_the_disconnection_while_switching_servers():
    recorder, api_mock = _recorder()
    recorder.capture("server-fr", FR)

    switching = Disconnected(StateContext(reconnection=Mock()))
    _send(recorder, switching, Connecting(), _connected("server-fr"))

    api_mock.add_recent.assert_awaited_once_with(FR)


def test_nothing_is_saved_when_the_connection_should_not_be_recorded():
    recorder, api_mock = _recorder()
    recorder.capture("server-de", DE)
    recorder.capture("server-de", None)

    _send(recorder, _connected("server-de"))

    api_mock.add_recent.assert_not_awaited()


def test_failing_to_save_the_recent_is_not_raised():
    recorder, api_mock = _recorder()
    api_mock.add_recent.side_effect = OSError("disk full")
    recorder.capture("server-de", DE)

    _send(recorder, _connected("server-de"))

    api_mock.add_recent.assert_awaited_once_with(DE)
