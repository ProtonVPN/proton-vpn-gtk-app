"""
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
from types import SimpleNamespace

import dbus

from proton.vpn.app.gtk.widgets.main.tray_icon import (
    SNI_INTERFACE, _StatusNotifierItem
)


def _status_notifier_item():
    # Bypass __init__ so no D-Bus session bus is needed: Get/GetAll only
    # read attributes from the tray icon.
    item = object.__new__(_StatusNotifierItem)
    item.tray = SimpleNamespace(
        status="Active",
        app_id="com.example.app",
        title="Example",
        icon_name="example-icon",
        icon_desc="",
    )
    return item


def test_item_is_menu_is_false_so_left_click_activates_the_app():
    # ItemIsMenu=True tells the desktop environment that a left click
    # should only open the menu, so Activate is never delivered.
    item = _status_notifier_item()

    assert item.Get(SNI_INTERFACE, "ItemIsMenu") == dbus.Boolean(False)
    assert item.GetAll(SNI_INTERFACE)["ItemIsMenu"] == dbus.Boolean(False)
