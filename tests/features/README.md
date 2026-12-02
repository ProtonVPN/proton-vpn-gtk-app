# behave, by example

[behave](https://behave.readthedocs.io/) runs tests written as plain-language scenarios (Gherkin). This folder is a
small working example against the Proton VPN GTK app: sign in and sign out. The steps drive the app's window
over the accessibility bus (AT-SPI) with [dogtail](https://gitlab.com/dogtail/dogtail): no mouse, no screenshots.

> **Warning:** the scenarios sign in and out on the machine they run on. Run them on a test machine or
> VM, not on your workstation.

## The files

```
setup.cfg [behave]              behave's settings (repo root: run behave from there)
tests/features/
  signin_signout.feature        scenarios: Rule, Background, Scenario Outline, tagged Examples, tags
  kill_switch_owned.feature     the kill switch turned on by another user (its description says what it needs)
  steps/                        step definitions: the Python behind each step line
  environment.py                hooks: before/after the run, each scenario (cleanup, @skip)
  gui_helpers.py                start_app(), click_on(...), input_text(...), get_test_account(...), ...
  .env.example                  the variables the scenarios read, explained: copy it to .env
```

## How a step line becomes Python

The steps do what a user does on the window, a widget found by the name it shows:

```gherkin
When I click on "Sign in"
```

matches

```python
@when('I click on "{name}"')
def step_click_on(context, name):          # name == 'Sign in'
    click_on(context.application, name)    # the showing widget called 'Sign in', its click action
```

`context.application` is the app's node in the accessibility tree, stored by `Given I open Proton VPN`. A step passes
when its function returns, fails when it raises (a failed `assert`). After a failed step, the rest of the scenario is
skipped.

| Step                                         | Does                                                          |
|----------------------------------------------|---------------------------------------------------------------|
| `I click on "Sign in"`                       | the showing button labelled `Sign in`                         |
| `I input "..." in the "Username" field`      | the text field with that name or grey placeholder             |
| `I select "Sign out" from the menu`          | the headerbar menu's item                                     |
| `"Connect" is shown`                         | a label, banner or button with that text shows (waits 60 s)   |

The app runs in the C locale, so the names are the English strings of `proton/vpn/app/gtk/`: when a string changes
there, change it in the feature. The `Given` steps are setup and do several clicks at once: `I am signed out`,
`I am signed in as "plus_user"`.

## Test accounts in steps

`<user_username>` and `<user_password>` stand for the test account of that user, so no credentials are in the
feature files:

```gherkin
When I input "<plus_user_username>" in the "Username" field
```

An account not set skips the scenario.

## Gherkin in five words

- **Feature**: one `.feature` file, one area of the app.
- **Rule**: a group of scenarios inside a Feature, with its own Background.
- **Background**: steps run before each scenario of its Feature or Rule.
- **Scenario**: one test: Given (start state), When (action), Then (checks). `And` repeats the keyword above.
- **Scenario Outline** + **Examples**: one scenario run once per table row, `<name>` replaced by the row's value.

## Hooks (environment.py)

behave calls functions by name around the run: `before_all`, `before_feature`, `before_scenario`, `before_step`, and
the `after_*` ones. Here they close the app after each scenario and sign out at the end, so each
scenario starts clean.

## Tags

A tag is a word starting with `@` above a Feature, Rule, Scenario or Examples table. Scenarios inherit the tags of the
Rule and Feature around them. Tags select what runs:

```sh
behave --tags=@free_user                   # only the free user's scenarios
behave --tags="not @free_user"             # all but those
behave --tags="@free_user or @plus_user"   # combine with and / or / not
```

A tag means nothing to behave until code gives it a meaning: `@skip` is skipped because `before_scenario` in
`environment.py` checks for it. Without a desktop session, every scenario is skipped: they all drive the app's
windows.

## Running

On a test machine or VM with a desktop session (GNOME), accessibility on
(`gsettings set org.gnome.desktop.interface toolkit-accessibility true`), Proton VPN installed, and the
[virtual environment](../../README.md#virtual-environment) of the repo's README. Copy `.env.example` to `.env`
(gitignored) and fill it in: the scenarios needing a variable that isn't set are skipped. From the repo root:

```sh
behave                                          # everything
behave tests/features/signin_signout.feature:9  # one scenario, by its line
behave -n "Sign out"                            # scenarios whose name contains "Sign out"
behave --dry-run                                # check every step has a definition, run nothing
behave --stop                                   # stop at the first failure
```

## Running on gluon VMs

With gluon installed, each scenario runs on a VM of its own, reset after it, from `-D gluon-provision=NAME` (a GUI one: `gui@debian-13`, the released app; gluon's default, `cli@debian-13`, has no
desktop). Without gluon, they run on this machine. `environment.py` runs the hooks of the installed plugin of the
`behave.machines` entry point group, which puts the scenario's machine in `context.vm`, and connects gluon's GUI bridge
to the VM's GNOME session in `gui_helpers.machine`. The steps and `gui_helpers` run here, the same code as without a
VM: only the app's process and its accessibility tree (dogtail) are the VM's (`on_machine`). The accounts stay here. `-D gluon-record=always` records each scenario's video, the steps drawn on
it. Options and `-D gluon-*` overrides: `python3 -c 'import gluon.behave; help(gluon.behave)'`.

```sh
behave -D gluon-provision=gui@debian-13
```

The app's output goes to `tests/features/results/protonvpn-app.log` (copied from the VM, when it runs there). `--dry-run` lists every step as untested. It can also report a
Rule holding a Scenario Outline as failed: a behave 1.3 reporting quirk, nothing ran.
