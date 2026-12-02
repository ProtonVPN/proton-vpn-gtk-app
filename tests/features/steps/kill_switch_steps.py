"""Steps of kill_switch_owned.feature."""
import os
from time import monotonic, sleep

from behave import given, then, when
from gui_helpers import (
    click_on,
    copy_to_machine,
    find_node,
    get_application,
    log_path,
    on_machine,
    start_app,
    wait_for_start_screen,
    wait_until,
)
from kill_switch_helpers import (
    TEST_SESSION_APP,
    kill_switch_tables,
    PASSWORD_PROMPT_MESSAGE,
    MutterKeyboard,
    owner_uid,
    turn_on_kill_switch_as_root,
)

ROOT_UID = 0
# The dialog's message (widgets/vpn/kill_switch_owned_dialog.py): its title is also the main window's error detail.
DIALOG_MESSAGE = "Only an administrator can turn it off."
TIMEOUT = 60


def dialog_text_shown(context, text: str) -> bool:
    return find_node(context.application, lambda x: text in (x.name or "") and x.showing) is not None


@given("another user turned on the kill switch")
def step_another_user_turned_on(context):
    context.kill_switch_touched = True
    turn_on_kill_switch_as_root()
    assert owner_uid() == ROOT_UID


def password_prompt(application_name: str = "gnome-shell"):
    """GNOME Shell's password prompt for turning off the kill switch, once it shows (None after TIMEOUT)."""
    root = on_machine("dogtail.tree").root

    def find():
        shell = next((app for app in root.applications() if app.name == application_name), None)
        if shell is None:
            return None
        return find_node(shell, lambda x: x.role_name == "dialog" and x.showing and find_node(
            x, lambda y: (y.name or "").startswith(PASSWORD_PROMPT_MESSAGE)) is not None)

    deadline = monotonic() + TIMEOUT
    while (prompt := find()) is None and monotonic() < deadline:
        sleep(0.5)
    return prompt


def answer_password_prompt(type_password: bool, context) -> None:
    """Answers GNOME Shell's password prompt with the keyboard, as a user does: its password field has the focus."""
    assert password_prompt() is not None, "No password prompt for turning off the kill switch"
    keyboard = MutterKeyboard()
    try:
        if type_password:
            keyboard.type(context.admin_password)
            keyboard.press(MutterKeyboard.RETURN)
        else:
            keyboard.press(MutterKeyboard.ESCAPE)
    finally:
        keyboard.close()


@given("I know the administrator password")
def step_know_admin_password(context):
    context.admin_password = os.environ.get("ADMIN_PASSWORD")
    if not context.admin_password:
        context.scenario.skip("ADMIN_PASSWORD not set (tests/features/.env): the password of an administrator")


@when("I cancel the administrator password prompt")
def step_cancel_password_prompt(context):
    answer_password_prompt(type_password=False, context=context)


@when("I enter the administrator password")
def step_enter_admin_password(context):
    answer_password_prompt(type_password=True, context=context)


@then("the kill switch is owned by another user")
def step_owned_by_another_user(context):
    assert owner_uid() == ROOT_UID, f"owner uid {owner_uid()}"
    assert kill_switch_tables(), "no kill switch tables"


@then("the kill switch is owned by me")
def step_owned_by_me(context):
    uid = on_machine("os").getuid()
    assert wait_until(lambda: owner_uid() == uid, TIMEOUT), f"owner uid {owner_uid()}, not {uid}"


@given("Proton VPN is open with a test session")
def step_open_with_test_session(context):
    # environment.py's after_scenario stops it
    context.app_process = start_app((on_machine("sys").executable, copy_to_machine(TEST_SESSION_APP)))
    context.application = get_application(context.app_process)
    assert wait_for_start_screen(context.application), f"Not signed in, see {log_path()}"


@when('I click on "{label}" in the dialog')
def step_click_in_dialog(context, label):
    # AT-SPI actions ignore modality: look for the button inside the dialog, not in the main window behind it.
    dialog = find_node(context.application, lambda x: x.role_name in {"dialog", "alert"} and x.showing
                       and find_node(x, lambda y: DIALOG_MESSAGE in (y.name or "")) is not None)
    assert dialog is not None, "No dialog"
    click_on(dialog, label)


@then('the dialog says "{text}"')
def step_dialog_says(context, text):
    assert wait_until(lambda: dialog_text_shown(context, text)), f"{text!r} not shown"


@then("the dialog is closed")
def step_dialog_closed(context):
    assert wait_until(lambda: not dialog_text_shown(context, DIALOG_MESSAGE)), "the dialog is still open"
