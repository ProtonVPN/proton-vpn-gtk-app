@kill_switch
Feature: Kill switch turned on by another user

  The kill switch is machine-wide: once a user turns it on, only that user or an administrator can change it.
  Connecting while another user's kill switch is on fails, and the app offers to disconnect, or to turn the kill
  switch off as an administrator and connect again. "Another user" is root, through passwordless sudo: run these on a
  test VM only.
  No account needed: the real app runs signed in with a made-up session and 3 made-up servers
  (fake_session_app.py), so the tunnel itself never comes up. The desktop's real password prompt is answered with
  real keyboard input (Mutter's remote-desktop interface); the password comes from ADMIN_PASSWORD (.env).

  Background:
    Given another user turned on the kill switch
      And Proton VPN is open with a test session
     When I click on "Connect"
     Then the dialog says "Only an administrator can turn it off."

  Scenario: Disconnect leaves the other user's kill switch on
     When I click on "Disconnect" in the dialog
     Then the dialog is closed
      And "Unprotected" is shown
      And the kill switch is owned by another user

  Scenario: The dialog stays open when the password prompt is cancelled
     When I click on "Turn off kill switch" in the dialog
      And I cancel the administrator password prompt
     Then the dialog says "authentication was cancelled or failed"
      And "Connection error" is shown
      And the kill switch is owned by another user

  # Reconnecting turns on the user's own kill switch first. The connection itself then never comes up: the made-up
  # server isn't reachable, so it ends in an ordinary timeout, before any NetworkManager connection is created.
  Scenario: Turning it off closes the dialog and connects again
    Given I know the administrator password
     When I click on "Turn off kill switch" in the dialog
      And I enter the administrator password
     Then the dialog is closed
      And the kill switch is owned by me
