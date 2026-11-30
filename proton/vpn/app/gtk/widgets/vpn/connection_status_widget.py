"""
This module defines the connection status widget.


Copyright (c) 2023 Proton AG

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
from pathlib import Path
from typing import Callable, Optional, cast
from gi.repository import Gdk, GdkPixbuf
from proton.vpn.app.gtk import Gtk
from proton.vpn.connection import events, states
from proton.vpn.app.gtk.assets import icons
from proton.vpn.app.gtk.controller import Controller
from proton.vpn.app.gtk.translator import C_
from proton.vpn.app.gtk.widgets.vpn.serverlist.icons import DoubleFlagIcon
from proton.vpn.session import FREE_RESCOPE_FLAG
from proton.vpn.session.servers import ServerFeatureEnum, TierEnum
from proton.vpn.app.gtk.widgets.main.notifications import Notifications
from proton.vpn.app.gtk.widgets.vpn.free_countries_summary import FreeCountriesSummary
from proton.vpn.app.gtk.widgets.vpn.port_forward_widget import PortForwardRevealer
from proton.vpn.app.gtk.widgets.vpn.kill_switch_owned_dialog import KillSwitchOwnedDialog
from proton.vpn.app.gtk.widgets.headerbar.menu.settings.split_tunneling.split_tunneling import \
    SPLIT_TUNNELING_TOGGLE_SETTING_NAME
from proton.vpn.app.gtk.widgets.vpn.serverlist.icons import CountryFlagIcon
from proton.vpn.app.gtk.utils.country import get_localized_country_name
from proton.vpn.app.gtk.utils import accessibility
from proton.vpn import logging

logger = logging.getLogger(__name__)

SPLIT_TUNNELING_APP_RESTART_MESSAGE = C_(
    "message",
    "Split tunneling enabled. Remember to restart affected apps."
)

PROTUN_ONLY_FEATURE_FLAG = "LinuxProtunOnly"
PROTUN_ONLY_FREE_USER_MESSAGE = C_(
    "message",
    "Free-tier launches default to a Proton protocol. "
    "Any WireGuard or OpenVPN selection lasts only until the next "
    "application restart."
)


class VPNConnectionStatusWidget(Gtk.Box):  # pylint: disable=too-many-instance-attributes
    """Displays the current connection status."""
    MAXIMUM_SESSIONS_ERROR = C_(
        "error",
        "You've reached your maximum device limit. "
        "To reconnect to VPN, please disconnect from another device."
    )

    def __init__(
        self, controller: Controller,
        notifications: Notifications,
        announce: Callable[[Gtk.Widget, str, bool], None] = accessibility.announce,
        kill_switch_owned_dialog: Optional[KillSwitchOwnedDialog] = None,
    ):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)

        self.set_name("vpn-connection-status-widget")
        self._controller = controller
        self._notifications = notifications
        self._announce = announce
        self._kill_switch_owned_dialog = (
            kill_switch_owned_dialog or KillSwitchOwnedDialog(controller)
        )
        self._last_status: Optional[str] = None
        self._last_details: Optional[str] = None

        self._protected_pixbuf: GdkPixbuf.Pixbuf
        self._unprotected_pixbuf: GdkPixbuf.Pixbuf
        self._fastest_pixbuf: GdkPixbuf.Pixbuf

        self._status_title_row: Gtk.Box
        self._status_icon: Gtk.Image
        self._status_spinner: Gtk.Spinner
        self._status_title_label: Gtk.Label

        self._connection_details_box: Gtk.Grid
        self._connection_details_icon: Gtk.Image
        self._connection_details_title: Gtk.Label
        self._connection_details_subtitle: Gtk.Label
        self._free_countries_summary: FreeCountriesSummary

        self._error_detail_label: Gtk.Label
        self._port_forward_revealer: PortForwardRevealer

        self.append(self._build_status_box())

    def _build_status_box(self) -> Gtk.Box:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.set_name("vpn-status-box")

        self._protected_pixbuf = icons.get(
            Path("connection-status/protected.svg"), width=24, height=24)
        self._unprotected_pixbuf = icons.get(
            Path("connection-status/unprotected.svg"), width=24, height=24)
        self._fastest_pixbuf = icons.get(Path("connection-status/fastest.svg"), width=36, height=24)

        self._status_title_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self._status_title_row.set_name("status-title-row")
        self._status_title_row.set_halign(Gtk.Align.CENTER)
        self._status_title_row.add_css_class("unprotected")

        self._status_icon = Gtk.Image.new_from_paintable(
            Gdk.Texture.new_for_pixbuf(self._unprotected_pixbuf)
        )
        self._status_icon.set_name("status-icon")
        self._status_icon.set_size_request(
            self._unprotected_pixbuf.get_width(), self._unprotected_pixbuf.get_height()
        )
        self._status_icon.set_valign(Gtk.Align.CENTER)

        self._status_spinner = Gtk.Spinner()
        self._status_spinner.set_size_request(
            self._unprotected_pixbuf.get_width(), self._unprotected_pixbuf.get_height()
        )
        self._status_spinner.set_valign(Gtk.Align.CENTER)
        self._status_spinner.set_visible(False)

        self._status_title_label = Gtk.Label(label="")
        self._status_title_label.set_name("status-title-label")
        self._status_title_label.add_css_class("title-4")

        self._status_title_row.append(self._status_icon)
        self._status_title_row.append(self._status_spinner)
        self._status_title_row.append(self._status_title_label)

        self._connection_details_box = self._build_connection_details_box()

        self._error_detail_label = Gtk.Label(label="")
        self._error_detail_label.set_name("error-detail-label")
        self._error_detail_label.set_halign(Gtk.Align.CENTER)

        box.append(self._status_title_row)
        box.append(self._error_detail_label)
        box.append(self._connection_details_box)

        return box

    def _build_connection_details_box(self) -> Gtk.Grid:
        grid = Gtk.Grid()
        grid.set_name("connection-details-box")
        grid.set_column_spacing(8)
        grid.set_halign(Gtk.Align.START)

        self._connection_details_icon = Gtk.Image()
        self._connection_details_icon.set_halign(Gtk.Align.START)
        self._connection_details_icon.set_valign(Gtk.Align.START)
        self._connection_details_icon.set_size_request(36, 24)

        self._connection_details_title = Gtk.Label()
        self._connection_details_title.set_name("connection-details-title")
        self._connection_details_title.add_css_class("title-4")
        self._connection_details_title.set_halign(Gtk.Align.START)

        self._connection_details_subtitle = Gtk.Label()
        self._connection_details_subtitle.set_name("connection-details-subtitle")
        self._connection_details_subtitle.set_halign(Gtk.Align.START)

        self._free_countries_summary = FreeCountriesSummary(self._controller)
        self._free_countries_summary.set_visible(False)

        self._port_forward_revealer = PortForwardRevealer(self._notifications)

        grid.attach(self._connection_details_icon, 0, 0, 1, 1)
        grid.attach(self._connection_details_title, 1, 0, 1, 1)
        grid.attach(self._connection_details_subtitle, 1, 1, 1, 1)
        grid.attach(self._free_countries_summary, 1, 2, 1, 1)
        grid.attach(self._port_forward_revealer, 1, 3, 1, 1)

        return grid

    @property
    def status_message(self) -> str:
        """Returns the connection status message being displayed to the user."""
        return self._status_title_label.get_text()

    @property
    def accessible_details(self) -> str:
        """The detail line as one string: the server, or what would be picked.

        In the error state the error detail replaces it. The subtitle is
        included only while visible.
        """
        error_detail = self._error_detail_label.get_text()
        if error_detail:
            return error_detail

        title = self._connection_details_title.get_text()
        subtitle = self._connection_details_subtitle.get_text() \
            if self._connection_details_subtitle.get_visible() else ""
        if title and subtitle:
            return f"{title}, {subtitle}"
        return title or subtitle

    def connection_status_update(self, connection_state: states.State):
        """Updates the UI and announces the change."""
        self.update_status(connection_state)
        self.announce_state_change(connection_state)

    def update_status(self, connection_state: states.State):
        """Updates the status title, icon, connection details and notifications."""
        disconnected = isinstance(connection_state, states.Disconnected)
        disconnecting = isinstance(connection_state, states.Disconnecting)
        connecting = isinstance(connection_state, states.Connecting)
        connected = isinstance(connection_state, states.Connected)
        error = isinstance(connection_state, states.Error)
        reconnecting = connection_state.context.reconnection

        if not error:
            self._error_detail_label.set_text("")
            self._kill_switch_owned_dialog.close()

        if connecting or (disconnecting and reconnecting):
            self._show_spinner()
            self._set_status_title(C_("status", "Connecting..."), None)
        elif connected:
            self._show_icon(self._protected_pixbuf)
            self._set_status_title(C_("status", "Protected"), "protected")
            if self._split_tunneling_enabled:
                self._notifications.show_info_message(
                    message=SPLIT_TUNNELING_APP_RESTART_MESSAGE
                )
            if self._protun_only_enabled_for_free_user:
                self._notifications.show_info_message(
                    message=PROTUN_ONLY_FREE_USER_MESSAGE
                )
        elif disconnecting and not reconnecting:
            self._show_spinner()
            self._set_status_title(C_("status", "Disconnecting..."), None)
        elif error:
            self._show_icon(None)
            self._set_status_title(C_("status", "Connection error"), None)
            self._on_connection_error(connection_state)
        elif disconnected:
            self._show_icon(self._unprotected_pixbuf)
            self._set_status_title(C_("status", "Unprotected"), "unprotected")

        self._update_connection_details(
            connection_state.context.connection,
            disconnected and not reconnecting
        )

        self._port_forward_revealer.on_new_state(connection_state)

    def _show_spinner(self):
        self._status_icon.set_visible(False)
        self._status_spinner.set_visible(True)
        self._status_spinner.start()

    def _show_icon(self, pixbuf):
        self._status_spinner.stop()
        self._status_spinner.set_visible(False)
        if pixbuf is not None:
            self._status_icon.set_from_paintable(Gdk.Texture.new_for_pixbuf(pixbuf))
            self._status_icon.set_size_request(pixbuf.get_width(), pixbuf.get_height())
            self._status_icon.set_visible(True)
        else:
            self._status_icon.set_visible(False)

    def _set_status_title(self, text: str, css_class: Optional[str]):
        self._status_title_label.set_text(text)
        for cls in ("protected", "unprotected"):
            if cls == css_class:
                self._status_title_row.add_css_class(cls)
            else:
                self._status_title_row.remove_css_class(cls)

    def announce_state_change(self, connection_state: states.State):
        """Announces the status, adding the detail line when it has changed.

        Repeat announcements of an unchanged state are dropped.
        """
        if not self._controller.feature_flags.get(FREE_RESCOPE_FLAG):
            return

        if connection_state.context.reconnection:
            # A new connection is already on its way, so the drop to
            # disconnected is not worth announcing.
            return

        if not self._controller.user_logged_in:
            # An update can arrive via GLib.idle_add after logout, when the
            # labels still hold the previous session's server.
            return

        status = self.status_message
        details = self.accessible_details
        if status == self._last_status and details == self._last_details:
            return

        message = accessibility.for_speech(status)
        if details and (details != self._last_details):
            message = f"{message}. {details}"

        self._last_status = status
        self._last_details = details
        urgent = isinstance(connection_state, states.Error)
        self._announce(self, message, urgent)

    def reset_announcements(self):
        """Forgets the last announced status and restores the window name."""
        if self._last_status is None:
            return

        self._last_status = None
        self._last_details = None
        accessibility.reset_announcements(self)

    def _on_connection_error(self, connection_state: states.Error):
        last_connection_event = connection_state.context.event
        error_detail = None
        if isinstance(last_connection_event, events.TunnelSetupFailed):
            error_detail = C_("error", "Tunnel setup failed")
        elif isinstance(last_connection_event, events.AuthDenied):
            error_detail = C_("error", "Authentication denied")
        elif isinstance(last_connection_event, events.Timeout):
            # Error shown when the VPN connection attempt times out.
            error_detail = C_("error", "Timeout")
        elif isinstance(last_connection_event, events.DeviceDisconnected):
            error_detail = C_("error", "Device disconnected")
        elif isinstance(last_connection_event, events.MaximumSessionsReached):
            error_detail = C_("error", "Session limit reached")
            self._notifications.show_error_dialog(
                message=self.MAXIMUM_SESSIONS_ERROR,
                title=C_("title", "Connection error: session limit reached")
            )
        elif isinstance(last_connection_event, events.KillSwitchPermissionDenied):
            error_detail = C_("error", "Kill switch turned on by another user")
            self._kill_switch_owned_dialog.show(parent=self._parent_window)
        if error_detail:
            self._error_detail_label.set_text(error_detail)

    @property
    def _parent_window(self) -> Optional[Gtk.Window]:
        root = self.get_root()
        return root if isinstance(root, Gtk.Window) else None

    def _update_connection_details(self, connection, disconnected: bool):
        if not self._controller.user_logged_in:
            # State updates can arrive via GLib.idle_add after the user has
            # logged out, at which point session data is already cleared.
            return

        if disconnected:
            pixbuf = self._fastest_pixbuf
            self._connection_details_icon.set_from_paintable(Gdk.Texture.new_for_pixbuf(pixbuf))

            if self._controller.server_selection_requires_upgrade:
                self._show_free_countries_summary()
            # Delete this branch when FreeRescope retires
            elif self._controller.user_tier == TierEnum.FREE:
                self._show_auto_selected_subtitle()
            else:
                self._show_fastest_country_title()
        else:
            self._set_free_countries_summary_visible(False)
            server_name = connection.server_name
            logical_server = self._controller.server_list.get_by_name(server_name)
            is_secure_core = ServerFeatureEnum.SECURE_CORE in logical_server.features

            new_connection_details_icon = self._build_connection_details_icon(
                logical_server, is_secure_core)
            self._connection_details_box.remove(self._connection_details_icon)
            self._connection_details_icon = new_connection_details_icon
            self._connection_details_box.attach(self._connection_details_icon, 0, 0, 1, 1)

            self._connection_details_title.set_text(
                get_localized_country_name(logical_server.exit_country))
            if is_secure_core:
                self._connection_details_subtitle.set_label(
                    C_(
                        "label",
                        # {country} is a country name.
                        "Via {country}"
                    ).format(country=get_localized_country_name(logical_server.entry_country))
                )
            else:
                self._connection_details_subtitle.set_label(
                    f"{logical_server.location} - {server_name}")

    def _show_free_countries_summary(self):
        self._connection_details_title.set_text(C_("title", "Fastest free server"))
        self._free_countries_summary.refresh()
        self._set_free_countries_summary_visible(True)

    def _show_auto_selected_subtitle(self):
        self._connection_details_title.set_text(C_("title", "Fastest free server"))
        self._connection_details_subtitle.set_text(
            C_("label", "Auto-selected from free locations")
        )
        self._set_free_countries_summary_visible(False)

    def _show_fastest_country_title(self):
        self._connection_details_title.set_text(C_("title", "Fastest country"))
        self._connection_details_subtitle.set_text("")
        self._set_free_countries_summary_visible(False)

    def _set_free_countries_summary_visible(self, visible: bool):
        # The subtitle label is still needed for the connected state, and an
        # empty one would claim a full line, so the two swap rather than stack.
        self._free_countries_summary.set_visible(visible)
        self._connection_details_subtitle.set_visible(not visible)

    @property
    def free_countries_summary(self) -> FreeCountriesSummary:
        """The "Auto-selected from" row shown to free-tier users."""
        return self._free_countries_summary

    @property
    def connection_details_title(self) -> Gtk.Label:
        """The connected country, or the one that would be picked."""
        return self._connection_details_title

    @property
    def connection_details_subtitle(self) -> Gtk.Label:
        """The connected server's location, or how a server gets picked."""
        return self._connection_details_subtitle

    def _build_connection_details_icon(self, logical_server, is_secure_core: bool) -> Gtk.Image:
        if is_secure_core:
            return DoubleFlagIcon(
                exit_country_code=logical_server.exit_country,
                entry_country_code=logical_server.entry_country,
            )
        return CountryFlagIcon(logical_server.exit_country)

    @property
    def _split_tunneling_enabled(self) -> bool:
        """Check if split tunneling is enabled."""
        return cast(bool, self._controller.get_setting_attr(SPLIT_TUNNELING_TOGGLE_SETTING_NAME))

    @property
    def _protun_only_enabled_for_free_user(self) -> bool:
        """Whether the free-tier Proton-protocol-only rollout applies to this user."""
        return (
            self._controller.user_tier == TierEnum.FREE
            and bool(self._controller.feature_flags.get(PROTUN_ONLY_FEATURE_FLAG))
        )
