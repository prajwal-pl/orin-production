# Google test-user checklist (preview)

The preview build embeds one shared Orin OAuth client. Google External Testing
allows up to 100 test users, and each tester must be added before they can
authorize Gmail, Drive, or Calendar.

## Add a tester

1. Open Google Cloud Console → **Google Auth Platform** → **Audience**.
2. Under **Test users**, choose **Add users**.
3. Add the tester's Google account email address.
4. Save. The tester can now complete the preview OAuth flow.
5. Tell the tester to expect the **Google hasn't verified this app** warning and
   to continue only after confirming the account matches the one you added.

## Remove a tester

1. Remove the email from **Audience → Test users**.
2. Ask the tester to disconnect Google in Orin, or revoke Orin under
   `myaccount.google.com/connections`.
3. Remove their local keyring entries by running the Google OAuth disconnect
   command for each source.

## Operational notes

- External Testing refresh tokens expire after seven days. Testers reconnect
  through the setup wizard or the Google OAuth commands.
- Keep the list at or below 100 accounts. Prefer a named cohort over a shared
  team mailbox.
- The shared installed-app client secret is extractable. The test-user list,
  not the secret, is the access boundary.
- If the client is abused or the secret is exposed, rotate the OAuth client
  secret in Google Cloud, rebuild the preview, and distribute the new build.
- Record additions and removals in the private tester roster, including the date
  and who approved access.
