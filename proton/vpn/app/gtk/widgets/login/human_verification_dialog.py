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
from typing import Optional

from gi.repository import GLib
from proton.vpn.session.human_verification import BrowserHumanVerification

from proton.vpn.app.gtk import Gtk
from proton.vpn.app.gtk.translator import C_
from proton.vpn.app.gtk.utils.window import register_proton_window


class HumanVerificationDialog(Gtk.MessageDialog):
    """Asks the user to complete a human verification in a browser, a CAPTCHA or a code sent
    to their recovery email or phone, then to select Continue."""
    TITLE = C_("title", "Human verification")
    # Label of the link that opens the verification page in a browser.
    LINK_LABEL = C_("button", "Open the verification page")
    MESSAGE = C_(
        "message",
        # {open_verification} is a link labelled "Open the verification page".
        "To sign in, complete the verification in your browser. "
        "{open_verification}, then select Continue."
    )
    CANCEL_LABEL = C_("button", "Cancel")
    CONTINUE_LABEL = C_("button", "Continue")

    def __init__(self, parent: Optional[Gtk.Window], verification: BrowserHumanVerification):
        super().__init__(
            transient_for=parent,
            message_type=Gtk.MessageType.OTHER,
            buttons=Gtk.ButtonsType.NONE,
            text=self.TITLE,
        )
        register_proton_window(self)
        self.verification = verification
        self.add_button(self.CANCEL_LABEL, Gtk.ResponseType.CANCEL)
        self.add_button(self.CONTINUE_LABEL, Gtk.ResponseType.OK)
        link = (
            f'<a href="{GLib.markup_escape_text(verification.url)}">'
            f'{GLib.markup_escape_text(self.LINK_LABEL)}</a>'
        )
        self.props.secondary_text = GLib.markup_escape_text(self.MESSAGE).format(
            open_verification=link
        )
        self.props.secondary_use_markup = True
        self.set_modal(True)
        self.set_destroy_with_parent(True)
