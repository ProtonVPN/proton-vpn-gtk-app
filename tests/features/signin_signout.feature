Feature: Sign in and sign out

  Rule: Signed out

    Background:
      Given I open Proton VPN
        And I am signed out

    Scenario Outline: Sign in with correct credentials
       When I input "<username>" in the "Username" field
        And I input "<password>" in the "Password" field
        And I click on "Sign in"
       Then "Connect" is shown
        And "Unprotected" is shown

      @free_user
      Examples: free
        | username             | password             |
        | <free_user_username> | <free_user_password> |

      @plus_user
      Examples: plus
        | username             | password             |
        | <plus_user_username> | <plus_user_password> |

    @plus_user
    Scenario: Sign in with a wrong password
       When I input "<plus_user_username>" in the "Username" field
        And I input "not-the-password" in the "Password" field
        And I click on "Sign in"
       Then "Incorrect credentials." is shown
        And "Sign in" is shown

    # Not implemented: typing the authenticator app's code needs a TOTP secret.
    @skip
    Scenario: Sign in with 2FA
       When I input "<twofa_user_username>" in the "Username" field
        And I input "<twofa_user_password>" in the "Password" field
        And I click on "Sign in"
       Then "6-digit authentication code" is shown

  @plus_user
  Rule: Signed in as the plus user

    Background:
      Given I open Proton VPN
        And I am signed in as "plus_user"

    Scenario: Sign out
       When I select "Sign out" from the menu
       Then "Sign in" is shown
