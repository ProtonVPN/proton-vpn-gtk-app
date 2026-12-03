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
from concurrent.futures import Future
from unittest.mock import Mock

import pytest
from proton.vpn.connection.states import (
    Connected, Connecting, Disconnected, Disconnecting, Error, StateContext
)
from proton.vpn.core.connection_request import ConnectionRequest
from proton.vpn.core.recents import Recents
from proton.vpn.session.servers import LogicalServer, ServerFeatureEnum

from proton.vpn.app.gtk.controller import Controller
from proton.vpn.app.gtk.utils.country import get_localized_country_name
from proton.vpn.app.gtk.widgets.vpn.serverlist.city_view.recents_section import (
    DISPLAYED_RECENTS_LIMIT, RecentsSection
)
from proton.vpn.app.gtk.widgets.vpn.serverlist.city_view.utils import get_children
from proton.vpn.app.gtk.widgets.vpn.serverlist.icons import (
    CountryFlagIcon, P2PIcon, RecentIcon, SmartRoutingIcon, TORIcon
)
from tests.unit.testing_utils import process_gtk_events


def _country(code: str) -> ConnectionRequest:
    return ConnectionRequest(country=code)


CH_12 = ConnectionRequest(server_name="CH#12")


def _recents(*codes) -> Recents:
    return Recents(tuple(_country(code) for code in codes))


def _ch_12_server(features=0, host_country=None) -> LogicalServer:
    return LogicalServer({
        "ID": "ch-12", "Name": "CH#12", "Status": 1, "Servers": [{"Status": 1}],
        "Tier": 2, "ExitCountry": "CH", "City": "Zurich",
        "Features": features, "HostCountry": host_country,
    })


def _done_future(result=None, error=None) -> Future:
    future = Future()
    if error:
        future.set_exception(error)
    else:
        future.set_result(result)
    return future


def _controller(recents=None, error=None, recents_enabled=True, active=None):
    controller = Mock(spec=Controller)
    controller.recents_enabled = recents_enabled
    controller.active_recent = active
    controller.load_recents.return_value = _done_future(recents, error)
    controller.server_list.get_by_name.return_value = _ch_12_server()
    return controller


def _loaded_section(recents, active=None):
    """A section that loaded the recents, while connected to the active one."""
    controller = _controller(recents, active=active)
    section = RecentsSection(controller)
    section.load()
    process_gtk_events()
    if active:
        section.connection_status_update(Connected())
    return section, controller


def _reload(section, controller, recents):
    controller.load_recents.return_value = _done_future(recents)
    section.connection_status_update(Disconnected())
    process_gtk_events()


def _labels(section):
    return [row.label for row in section.rows]


def test_recents_section_is_hidden_before_loading_recents():
    assert not RecentsSection(_controller()).get_visible()


def test_recents_section_displays_recent_country_elements():
    section, _ = _loaded_section(_recents("DE", "FR"))

    assert section.get_visible()
    assert _labels(section) == [
        get_localized_country_name("DE"), get_localized_country_name("FR")
    ]
    for row in section.rows:
        clock, flag = get_children(row.icon)
        assert isinstance(clock, RecentIcon)
        assert isinstance(flag, CountryFlagIcon)
    assert all(row.action_text == "Connect" for row in section.rows)


@pytest.mark.parametrize("recent", [_country("FR"), CH_12])
def test_clicking_connect_on_a_recent_connects_to_its_request_and_records_it_again(recent):
    section, controller = _loaded_section(Recents((_country("DE"), recent)))

    section.rows[1].click_action_button()

    controller.connect.assert_called_once_with(recent, record_recent=True)


def test_a_recent_server_shows_the_country_and_city_of_the_live_server_and_its_name():
    section, controller = _loaded_section(Recents((CH_12,)))

    row = section.rows[0]
    controller.server_list.get_by_name.assert_called_with("CH#12")
    assert row.label == get_localized_country_name("CH")
    assert row.subtitle == "Zurich - CH#12"
    assert row.connect_button_tooltip == "Connect to CH#12"
    clock, flag = get_children(row.icon)
    assert isinstance(clock, RecentIcon)
    assert isinstance(flag, CountryFlagIcon)


def test_a_recent_country_has_no_subtitle():
    section, _ = _loaded_section(_recents("DE"))

    assert section.rows[0].subtitle is None


def test_a_recent_server_shows_the_same_feature_icons_as_in_the_server_list():
    controller = _controller(Recents((CH_12,)))
    controller.server_list.get_by_name.return_value = _ch_12_server(
        features=ServerFeatureEnum.P2P | ServerFeatureEnum.TOR, host_country="DE"
    )
    section = RecentsSection(controller)

    section.load()
    process_gtk_events()

    icon_types = {type(icon) for icon in section.rows[0].get_feature_icons()}
    assert icon_types == {P2PIcon, TORIcon, SmartRoutingIcon}


def test_rebuild_shows_the_latest_server_data_even_if_the_recents_are_unchanged():
    controller = _controller(Recents((CH_12,)))
    section = RecentsSection(controller)
    section.load()
    process_gtk_events()

    controller.server_list.get_by_name.return_value = _ch_12_server(
        features=ServerFeatureEnum.P2P
    )
    section.rebuild()
    process_gtk_events()

    icon_types = {type(icon) for icon in section.rows[0].get_feature_icons()}
    assert icon_types == {P2PIcon}


def test_the_active_recent_server_is_hidden_but_its_country_is_not():
    section, _ = _loaded_section(Recents((CH_12, _country("CH"))), active=CH_12)

    assert _labels(section) == [get_localized_country_name("CH")]
    assert section.rows[0].subtitle is None


def test_recents_section_is_hidden_when_there_are_no_recents():
    section, _ = _loaded_section(Recents())

    assert not section.get_visible()
    assert section.rows == []


def test_recents_section_does_not_load_recents_when_they_are_disabled():
    controller = _controller(recents_enabled=False)
    section = RecentsSection(controller)

    section.load()
    process_gtk_events()

    controller.load_recents.assert_not_called()
    assert not section.get_visible()


def test_recents_section_is_hidden_when_recents_cannot_be_loaded():
    section, controller = _loaded_section(_recents("DE"))
    controller.load_recents.return_value = _done_future(error=OSError("denied"))

    section.connection_status_update(Disconnected())
    process_gtk_events()

    assert not section.get_visible()
    assert section.rows == []


def test_recents_section_reloads_recents_when_the_vpn_disconnects():
    section, controller = _loaded_section(_recents("DE", "FR"))

    _reload(section, controller, _recents("IT"))

    assert _labels(section) == [get_localized_country_name("IT")]


@pytest.mark.parametrize("connection_state", [
    Connecting(), Connected(), Disconnecting(), Error()
])
def test_recents_section_does_not_reload_recents_on_other_connection_states(
    connection_state
):
    section, controller = _loaded_section(_recents("DE"))
    controller.load_recents.reset_mock()

    section.connection_status_update(connection_state)

    controller.load_recents.assert_not_called()


def test_clear_removes_the_rows_and_hides_the_section():
    section, _ = _loaded_section(_recents("DE"))

    section.clear()

    assert not section.get_visible()
    assert section.rows == []


@pytest.mark.parametrize("connection_state", [Connecting(), Connected(), Error()])
def test_the_recent_of_the_current_connection_is_hidden(connection_state):
    section, controller = _loaded_section(_recents("DE", "FR"))
    controller.active_recent = _country("DE")

    section.connection_status_update(connection_state)

    assert _labels(section) == [get_localized_country_name("FR")]


def test_the_active_recent_stays_hidden_while_switching_servers():
    section, controller = _loaded_section(_recents("DE", "FR"))
    controller.active_recent = _country("FR")

    section.connection_status_update(Disconnected(StateContext(reconnection=Mock())))
    process_gtk_events()

    assert _labels(section) == [get_localized_country_name("DE")]


def test_all_recents_are_shown_once_disconnected_even_if_still_marked_active():
    section, controller = _loaded_section(
        _recents("DE", "FR"), active=_country("DE")
    )

    section.connection_status_update(Disconnected())
    process_gtk_events()

    assert _labels(section) == [
        get_localized_country_name("DE"), get_localized_country_name("FR")
    ]


def test_recents_section_is_hidden_when_the_only_recent_is_the_active_one():
    section, _ = _loaded_section(_recents("DE"), active=_country("DE"))

    assert not section.get_visible()


def test_at_most_the_display_limit_of_recents_is_shown():
    codes = ["AD", "BE", "CA", "DE", "ES", "FR"]

    section, _ = _loaded_section(_recents(*codes))

    assert _labels(section) == [
        get_localized_country_name(code) for code in codes[:DISPLAYED_RECENTS_LIMIT]
    ]


def test_hiding_the_active_recent_reveals_the_one_beyond_the_display_limit():
    codes = ["AD", "BE", "CA", "DE", "ES", "FR"]

    section, _ = _loaded_section(_recents(*codes), active=_country("AD"))

    assert _labels(section) == [get_localized_country_name(code) for code in codes[1:]]


def test_rows_are_not_rebuilt_when_the_displayed_recents_have_not_changed():
    """Rebuilding would reset the rows, e.g. the hovered Connect button."""
    section, controller = _loaded_section(_recents("DE", "FR"))
    icons_before = [row.icon for row in section.rows]

    _reload(section, controller, _recents("DE", "FR"))

    assert [row.icon for row in section.rows] == icons_before


def _arrow(section):
    return section.toggle_button.get_child().get_icon_name()


def test_recents_section_is_expanded_by_default():
    section = RecentsSection(_controller())

    assert section.expanded
    assert _arrow(section) == "pan-up-symbolic"
    assert section.toggle_button.get_tooltip_text() == "Hide recent connections"


def test_clicking_the_arrow_collapses_and_expands_the_recents_section():
    section, _ = _loaded_section(_recents("DE"))

    section.toggle_button.emit("clicked")

    assert not section.expanded
    assert _arrow(section) == "pan-down-symbolic"
    assert section.toggle_button.get_tooltip_text() == "Show recent connections"

    section.toggle_button.emit("clicked")

    assert section.expanded
    assert _arrow(section) == "pan-up-symbolic"


def test_recents_section_stays_collapsed_when_the_recents_are_refreshed():
    section, controller = _loaded_section(_recents("DE"))
    section.toggle_button.emit("clicked")

    _reload(section, controller, _recents("FR", "DE"))
    section.clear()
    section.load()
    process_gtk_events()

    assert not section.expanded
    assert _labels(section) == [get_localized_country_name("FR"), get_localized_country_name("DE")]
