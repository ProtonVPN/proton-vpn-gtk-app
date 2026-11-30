"""Steps of the feature files: what a user does on Proton VPN's window (click on, input, select), and what it
shows.

A widget is found by the name it shows: a button by its label ("Connect"), a text field by its name or its grey
placeholder ("Username").

<user_username> and <user_password> (<plus_user_username>, <free_user_password>...) are the test account's, from
<USER>_USERNAME and <USER>_PASSWORD in the environment or tests/features/.env.
"""

import re
from typing import Optional

import parse
from behave import given, register_type, then, when
from gui_helpers import (
    click_on,
    get_application,
    get_test_account,
    input_text,
    is_shown,
    is_signed_in,
    select_from_menu,
    sign_in,
    sign_out,
    start_app,
    wait_for_start_screen,
    wait_until,
)

ACCOUNT_PLACEHOLDER = re.compile(r"<([a-z]+_user)_(username|password)>")


@parse.with_pattern(r'[^"]*')
def quoted(text: str) -> str:
    return text


register_type(Quoted=quoted)


def skip_without_account(context, user: str) -> None:
    context.scenario.skip(f"no {user}: {user.upper()}_USERNAME and {user.upper()}_PASSWORD not set")


def replace_account_placeholders(context, text: str) -> Optional[str]:
    """Return text with its <user_username> and <user_password> replaced; an account not set: skip the scenario,
    return None."""
    missing = []

    def credential(match: re.Match[str]) -> str:
        account = get_test_account(match.group(1))
        if account is None:
            missing.append(match.group(1))
            return match.group(0)
        return getattr(account, match.group(2))

    replaced = ACCOUNT_PLACEHOLDER.sub(credential, text)
    if missing:
        skip_without_account(context, missing[0])
        return None
    return replaced


@given("I open Proton VPN")
def step_open(context):
    context.config.userdata["app_opened"] = "yes"  # environment.py's after_all signs out
    context.app_process = start_app()
    context.application = get_application(context.app_process)
    wait_for_start_screen(context.application)


@given("I am signed out")
def step_signed_out(context):
    if is_signed_in(context.application):
        sign_out(context.application)
    context.config.userdata.pop("signed_in_as", None)


@given('I am signed in as "{user:Quoted}"')
def step_signed_in(context, user):
    account = get_test_account(user)
    if account is None:
        skip_without_account(context, user)
        return
    # The app does not show who is signed in: sign out and in again unless this step signed in as user before.
    if is_signed_in(context.application) and context.config.userdata.get("signed_in_as") == user:
        return
    if is_signed_in(context.application):
        sign_out(context.application)
    sign_in(context.application, account.username, account.password)
    context.config.userdata["signed_in_as"] = user


@when('I input "{text:Quoted}" in the "{field:Quoted}" field')
def step_input(context, text, field):
    if (text := replace_account_placeholders(context, text)) is not None:
        input_text(context.application, field, text)


@when('I click on "{name:Quoted}"')
def step_click_on(context, name):
    click_on(context.application, name)


@when('I select "{item:Quoted}" from the menu')
def step_select_from_menu(context, item):
    select_from_menu(context.application, item)


@then('"{text:Quoted}" is shown')
def step_shown(context, text):
    assert wait_until(lambda: is_shown(context.application, text)), f"{text!r} not shown"
