"""Runs the real Proton VPN app, signed in with a made-up Plus session and a short server list, without the API.

Everything is the production app (App, MainWindow, Controller, ProtonVPNAPI, VPNDataRefresher, VPNConnector...)
except the session it's given: a real VPNSession holding made-up data (a mocked Plus account, 3 servers), whose fetcher
answers from that data instead of calling the API. ProtonVPNAPI takes it through its session parameter.

The servers' addresses are made up (TEST-NET-1): a connection gets as far as the kill switch, and once that's fine,
it times out (the reachability check never gets an answer), before any NetworkManager connection is created.

The user's settings get WireGuard, and crash reports and telemetry switched off, so a test run never reports
anything. The firewall kill switch's feature flag is set, as it's the one that knows who turned it on.
Started by the "Proton VPN is open with a test session" step, in the desktop session.
"""
import os
import sys
import time
from unittest.mock import Mock

# The session isn't stored in the keyring, and the keyring must not be reached: under a desktop's auto-login it's
# locked and would ask for a password.
os.environ.setdefault("PROTON_LOADER_OVERRIDES", "keyring=json")
# The firewall kill switch (the one with an owner) is behind this feature flag; it also needs WireGuard or ProTun,
# see settings below. Without it, the app would use NetworkManager's kill switch, which doesn't see the other user's.
os.environ.setdefault("PROTON_VPN_FEATURE_FLAG_FirewallKillSwitch", "1")

# pylint: disable=wrong-import-position
from gi.repository import GLib  # noqa: E402

from proton.vpn.core.api import ProtonVPNAPI  # noqa: E402
from proton.vpn.core.session_holder import ClientTypeMetadata  # noqa: E402
from proton.vpn.core.settings import SettingsPersistence  # noqa: E402
from proton.vpn.session import ClientConfig, ServerList, VPNSession  # noqa: E402
from proton.vpn.session.account import VPNAccount  # noqa: E402
from proton.vpn.session.dataclasses import VPNLocation  # noqa: E402

from proton.vpn.session.feature_flags_fetcher import DEFAULT as DEFAULT_FEATURE_FLAGS, FeatureFlags  # noqa: E402
from proton.vpn.session.fetcher import VPNSessionFetcher, VPNSessions  # noqa: E402
from proton.vpn.session.location_names_fetcher import LocationTranslations  # noqa: E402
from proton.vpn.session.notifications_fetcher import Notifications  # noqa: E402

from proton.vpn.app.gtk.app import App  # noqa: E402
from proton.vpn.app.gtk.controller import Controller  # noqa: E402
from proton.vpn.app.gtk.utils.exception_handler import ExceptionHandler  # noqa: E402
from proton.vpn.app.gtk.utils.executor import AsyncExecutor  # noqa: E402

PLUS_TIER = 2
IN_A_YEAR = int(time.time()) + 365 * 24 * 60 * 60  # nothing expires, so nothing is refreshed during a test
SERVERS = [("CH#1", "CH", "Zurich"), ("SE#1", "SE", "Stockholm"), ("US-NY#1", "US", "New York")]


def logical_server(index: int, name: str, country: str, city: str) -> dict:
    """A Plus server as the API describes it, with a TEST-NET-1 address (never reached)."""
    return {
        "ID": f"test-server-{index}", "Name": name, "Status": 1, "Load": 20, "Score": 1.0 + index, "Tier": PLUS_TIER,
        "Features": 0, "ExitCountry": country, "EntryCountry": country, "City": city,
        "Servers": [{"ID": f"test-physical-server-{index}", "EntryIP": f"192.0.2.{index + 1}", "Label": "0",
                     "Domain": f"server-{index}.test", "Status": 1, "X25519PublicKey": "A" * 43 + "="}],
    }


def test_account() -> VPNAccount:
    """What the app and api-core read of the account here: the tier, the location, and when to refresh the VPN
    certificate. The certificate itself is never used: the tunnel never comes up."""
    location = VPNLocation.from_dict({"IP": "192.0.2.100", "Country": "CH", "ISP": "Test", "ExpirationTime": IN_A_YEAR})
    account = Mock(spec=VPNAccount, max_tier=PLUS_TIER, location=location,
                   plan_name="vpnplus", plan_title="VPN Plus", max_connections=10)
    account.vpn_credentials.pubkey_credentials.remaining_time_to_next_refresh = IN_A_YEAR - int(time.time())
    return account


class TestSessionData:  # pylint: disable=too-few-public-methods
    """The session's data, as the API would return it."""
    def __init__(self):
        self.account = test_account()
        self.location = self.account.location
        self.server_list = ServerList.from_dict({
            "LogicalServers": [logical_server(index, *server) for index, server in enumerate(SERVERS)],
            "MaxTier": PLUS_TIER, "ExpirationTime": IN_A_YEAR, "LoadsExpirationTime": IN_A_YEAR,
        })
        self.client_config = ClientConfig.default()
        self.feature_flags = FeatureFlags(dict(DEFAULT_FEATURE_FLAGS, ExpirationTime=IN_A_YEAR))
        self.notifications = Notifications({"Notifications": [], "ExpirationTime": IN_A_YEAR})
        self.location_names = LocationTranslations.default()


class OfflineFetcher(VPNSessionFetcher):
    """Answers what VPNSession asks the API for with TestSessionData, without any request."""

    def __init__(self, data: TestSessionData):
        super().__init__(session=None)  # the API fetchers it builds are never used
        self._data = data

    async def fetch_vpn_info(self):
        raise RuntimeError("Not expected during a test: the account is refreshed in a year")

    async def fetch_certificate(self, client_public_key, features=None):
        raise RuntimeError("Not expected during a test: the certificate is refreshed in a year")

    async def fetch_active_sessions(self):
        return VPNSessions.from_dict({"Sessions": []})

    async def fetch_location(self):
        return self._data.location

    def load_server_list_from_cache(self):
        return self._data.server_list

    async def fetch_server_list(self, endpoint_version):
        return self._data.server_list

    async def update_server_loads(self, endpoint_version):
        return self._data.server_list

    def refresh_server_loads_from_cached_status(self):
        return self._data.server_list

    def load_client_config_from_cache(self):
        return self._data.client_config

    async def fetch_client_config(self):
        return self._data.client_config

    def load_feature_flags_from_cache(self):
        return self._data.feature_flags

    async def fetch_feature_flags(self):
        return self._data.feature_flags

    def load_notifications_from_cache(self):
        return self._data.notifications

    async def fetch_notifications(self):
        return self._data.notifications

    def load_location_names_from_cache(self):
        return self._data.location_names

    async def fetch_location_names(self):
        return self._data.location_names

    def set_notification_seen(self, notification_id: str):
        """Nothing to persist."""

    def clear_cache(self):
        """Nothing cached."""


def test_session() -> VPNSession:
    """A signed-in Plus session, built from TestSessionData."""
    data = TestSessionData()
    session = VPNSession(
        appversion="linux-vpn@test", user_agent="ProtonVPN/test",
        fetcher=OfflineFetcher(data), vpn_account=data.account, server_list=data.server_list,
        client_config=data.client_config, feature_flags=data.feature_flags, notifications=data.notifications,
        location_names=data.location_names,
    )
    # proton-core's way of restoring a saved session: made-up tokens, so the session counts as signed in.
    session.__setstate__({"UID": "test", "AccessToken": "test", "RefreshToken": "test", "Scopes": []})
    return session


def save_test_settings():
    """WireGuard (the firewall kill switch supports it), and no crash reports or telemetry from test runs."""
    persistence = SettingsPersistence()
    settings = persistence.get(PLUS_TIER)
    settings.protocol = "wireguard"
    settings.anonymous_crash_reports = False
    settings.telemetry = False
    persistence.save(settings)


def main():
    # The real launcher's name: the app is found by it on the accessibility bus, as in the other scenarios.
    GLib.set_prgname("protonvpn-app")
    save_test_settings()
    metadata = ClientTypeMetadata(type="gui")
    api = ProtonVPNAPI(metadata, session=test_session())
    with AsyncExecutor() as executor, ExceptionHandler() as exception_handler:
        controller = Controller(executor, exception_handler, api=api)
        executor.submit(controller.initialize_vpn_connector).result()
        sys.exit(App(controller).run([sys.argv[0]]))


if __name__ == "__main__":
    main()
