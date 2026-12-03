"""
Section of the server list showing the user's recent connections.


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
from __future__ import annotations

from concurrent.futures import Future
from typing import Callable, List, Optional

from gi.repository import GLib

from proton.vpn import logging as proton_logging
from proton.vpn.connection import states
from proton.vpn.core.connection_request import ConnectionRequest
from proton.vpn.core.recents import Recents, STORED_RECENTS_LIMIT

from proton.vpn.app.gtk import Gtk
from proton.vpn.app.gtk.controller import Controller
from proton.vpn.app.gtk.translator import C_
from proton.vpn.app.gtk.utils.country import get_localized_country_name
from proton.vpn.app.gtk.utils.glib import add_done_callback
from proton.vpn.app.gtk.utils.safe_signal_connect import safe_signal_connect
from proton.vpn.app.gtk.widgets.vpn.serverlist.city_view.row_content import RowContent
from proton.vpn.app.gtk.widgets.vpn.serverlist.city_view.row_view_model import RowViewModel
from proton.vpn.app.gtk.widgets.vpn.serverlist.city_view.utils import (
    sync_rows_with_model_items,
)
from proton.vpn.app.gtk.widgets.vpn.serverlist.icons import CountryFlagIcon, RecentIcon

logger = proton_logging.getLogger(__name__)

# One recent is stored on top of the displayed ones, for the active connection.
DISPLAYED_RECENTS_LIMIT = STORED_RECENTS_LIMIT - 1


class RecentsSection(Gtk.Box):  # pylint: disable=too-many-instance-attributes
    """Recent connections, shown above all countries.

    The section loads the recents and reloads them when the VPN
    disconnects. It is hidden while it has no rows to show. It can be collapsed,
    and stays collapsed while the recents are refreshed.
    """

    def __init__(self, controller: Controller):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.set_name("recents-section")
        self._controller = controller
        self._recents: Optional[Recents] = None
        self._connection_state: Optional[states.State] = None

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        header.set_name("recents-section-header")

        title = Gtk.Label(label=C_("label", "Recents"))
        title.set_halign(Gtk.Align.START)
        title.set_hexpand(True)
        title.add_css_class("dim-label")
        title.set_name("recents-section-title")
        header.append(title)

        # Same style as the button expanding a country row.
        self.toggle_button = Gtk.Button()
        self.toggle_button.add_css_class("toggle-button")
        self.toggle_button.add_css_class("flat")
        safe_signal_connect(self.toggle_button, "clicked", self._on_toggle_button_clicked)
        header.append(self.toggle_button)
        self.append(header)

        self._rows_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self._rows_container.set_spacing(5)
        # A margin instead of the section's spacing, so no gap is left when collapsed.
        self._rows_container.set_margin_top(5)
        self._revealer = Gtk.Revealer()
        self._revealer.set_child(self._rows_container)
        self.append(self._revealer)

        self._rows: List[RowContent] = []
        self._displayed: List[ConnectionRequest] = []
        self.expanded = True
        self.set_visible(False)

    @property
    def expanded(self) -> bool:
        """Returns whether the rows are shown, or the section is collapsed."""
        return self._revealer.get_reveal_child()

    @expanded.setter
    def expanded(self, value: bool):
        self._revealer.set_reveal_child(value)
        # Same arrows as the button expanding a country row.
        self.toggle_button.set_child(Gtk.Image.new_from_icon_name(
            "pan-up-symbolic" if value else "pan-down-symbolic"
        ))
        self.toggle_button.set_tooltip_text(
            C_("tooltip", "Hide recent connections") if value
            else C_("tooltip", "Show recent connections")
        )

    def _on_toggle_button_clicked(self, _button: Gtk.Button):
        self.expanded = not self.expanded

    def load(self):
        """Loads the recents and displays them, or hides the section if
        recents are disabled."""
        if not self._controller.recents_enabled:
            self.clear()
            return

        add_done_callback(self._controller.load_recents(), self._on_recents_loaded)

    def rebuild(self):
        """Loads the recents and rebuilds every row, even if the recents are unchanged.

        Server rows read the server (city, features) from serverlist when they are built,
        so they are rebuilt whenever the serverlist is.
        """
        self._displayed = []
        self.load()

    def connection_status_update(self, connection_state: states.State):
        """Updates the section when the VPN connection state changes."""
        # Recents are only saved once a connection succeeds, so the place the
        # user just left is stored by the time they disconnect.
        # Disconnected is also published while switching servers.
        self._connection_state = connection_state
        if isinstance(connection_state, states.Disconnected):
            self.load()
        else:
            # The stored recents don't change here, only which one is active.
            self._display()

    def clear(self):
        """Removes all rows and hides the section."""
        self._recents = None
        self._show([])

    def _on_recents_loaded(self, future: Future):
        try:
            recents = future.result()
        except OSError:
            # Recents are a convenience: failing to read them must not break the server list.
            logger.exception(
                "Unable to load recent connections.",
                category="app", subcategory="recents", event="load"
            )
            self.clear()
            return

        self._recents = recents
        self._display()

    def _display(self):
        """Displays the loaded recents.

        The active one is hidden, since the connection card already shows it.
        """
        if self._recents is None:
            return

        active = self._active_recent()
        items = [item for item in self._recents.items if item != active][:DISPLAYED_RECENTS_LIMIT]

        # Rebuilding the rows resets them, e.g. the hovered Connect button,
        # so they are only rebuilt when the displayed recents have changed.
        if items == self._displayed:
            return
        self._show(items)

    def _active_recent(self) -> Optional[ConnectionRequest]:
        state = self._connection_state
        # Checked here and not left to the controller: the recorder forgets the
        # active recent on its own thread.
        if state is None or (
            isinstance(state, states.Disconnected) and not state.context.reconnection
        ):
            return None
        return self._controller.active_recent

    def _show(self, items: List[ConnectionRequest]):
        self._displayed = items
        sync_rows_with_model_items(
            items,
            self._rows,
            self._rows_container,
            RowContent,
            lambda row, recent: row.display(_row_view_model(self._controller, recent)),
        )
        self.set_visible(bool(items))

    @property
    def rows(self) -> List[RowContent]:
        """Returns the rows currently displayed."""
        return list(self._rows)


def _row_view_model(controller: Controller, recent: ConnectionRequest) -> RowViewModel:
    # Core skips items with unknown fields, so every
    # recent is either a server or a country.
    if recent.server_name:
        return _server_row_view_model(controller, recent)
    return _country_row_view_model(controller, recent)


def _country_row_view_model(controller: Controller, recent: ConnectionRequest) -> RowViewModel:
    country_code = recent.country
    country_name = get_localized_country_name(country_code)
    return RowViewModel(
        name=country_name,
        on_connect=_connect_callback(controller, recent),
        # Recents are only shown to paid users, so every row is connectable.
        free=True,
        under_maintenance=False,
        features=set(),
        smart_routing=False,
        toggable=False,
        icon_factory=lambda: _recent_icon(CountryFlagIcon(country_code)),
        connect_button_tooltip=C_("tooltip", "Connect to {country_name}").format(
            country_name=country_name
        ),
    )


def _server_row_view_model(controller: Controller, recent: ConnectionRequest) -> RowViewModel:
    server_name = recent.server_name
    # No country is stored on server recents: it is read from the the serverlist.
    server = controller.server_list.get_by_name(server_name)
    return RowViewModel(
        name=get_localized_country_name(server.exit_country),
        subtitle=f"{server.city} - {server_name}",
        on_connect=_connect_callback(controller, recent),
        # Recents are only shown to paid users, so every row is connectable.
        free=True,
        under_maintenance=False,
        # The same feature icons as the server's row in the server list.
        features=server.features,
        smart_routing=server.smart_routing,
        toggable=False,
        icon_factory=lambda: _recent_icon(CountryFlagIcon(server.exit_country)),
        connect_button_tooltip=C_("tooltip", "Connect to {name}").format(name=server_name),
    )


def _connect_callback(controller: Controller, recent: ConnectionRequest) -> Callable[[], None]:
    """Returns a callback that connects to the recent and records it again."""
    def on_connect():
        future = controller.connect(recent, record_recent=True)
        future.add_done_callback(lambda f: GLib.idle_add(f.result))
    return on_connect


def _recent_icon(place_icon: Gtk.Widget) -> Gtk.Box:
    """The clock marking the row as recent, followed by the icon of the place."""
    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    box.append(RecentIcon())
    box.append(place_icon)
    return box
