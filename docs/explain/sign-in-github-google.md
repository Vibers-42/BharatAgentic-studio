# Sign in with GitHub and Google: how it works and how to check it

This feature is complete and tested. It needs **keys from GitHub and Google** (OAuth client ID and secret) that
only the person who runs the server can create, so a fresh copy of the repository shows the buttons but answers
*"This sign-in option is not set up on this server."* That message is the designed behaviour, not a failure.
Email and password sign-in always works without any keys.

## The flow in the code

| Step | Where | What happens |
|---|---|---|
| 1. Buttons | `web/src/AuthPages.jsx` → `ProviderButtons()` | "Continue with GitHub / Google" are links to `/api/auth/oauth/{github\|google}/start`. They are always shown. |
| 2. Start | `api/app/routes/oauth.py` → `start()`, `api/app/oauth.py` → `start()` | Makes a random one-time **state**, stores only its hash in `oauth_states` (10 minutes), puts the state in the `ba_oauth_state` cookie, and redirects to GitHub/Google with `client_id`, `scope`, `state` and `redirect_uri`. Without keys it returns to the sign-in page with `oauth_error=not_configured`. |
| 3. Callback address | `api/app/oauth.py` → `Provider.redirect_uri` | `{PUBLIC_URL}/api/auth/oauth/{name}/callback`. `PUBLIC_URL` comes from `.env` (`api/app/config.py`). GitHub and Google only accept a callback that is registered in their app settings. |
| 4. Back from the provider | `api/app/routes/oauth.py` → `callback()`, `api/app/oauth.py` → `take_state()` | The returned state must equal the cookie (`hmac.compare_digest`) and match an unexpired stored hash, which is then deleted (one use only). This blocks forged sign-in links. Cancel at the provider gives "Sign-in was cancelled." |
| 5. Profile | `api/app/oauth.py` → `exchange()`, `_github_profile()`, `_google_profile()` | The one-time code is swapped for a token server to server (with the client secret). Only a **verified** email is used. |
| 6. Account | `api/app/oauth.py` → `sign_in()` | Same GitHub/Google account as before → same user. Else an existing user with that verified email → linked. Else → a new account with its own personal workspace. A user already linked to a different GitHub/Google account is refused. |
| 7. Session | `api/app/routes/oauth.py` → `callback()` | A normal session cookie is created and `auth.sign_in` (or `auth.sign_in_failed` with the reason) is written to the audit log. |

**Private GitHub repositories:** Settings → Connected accounts → *Allow private repositories* runs the same flow
with `purpose="connect"` and the extra `repo` scope. The token is stored encrypted (`_keep_token`,
`oauth_accounts.token`) and never shown or logged; Knowledge then reads the private repositories that person can open.

## Messages a reviewer may see, and what they mean

| Message | Meaning |
|---|---|
| "This sign-in option is not set up on this server." | No client ID/secret for that provider in `.env`. Expected on a fresh copy. |
| "That sign-in link expired or was opened in another browser." | The state check (step 4) refused it: started on one address (for example `localhost`) and finished on another, or after 10 minutes. A security check working. |
| "Your account there has no verified email address…" | The provider gave no verified email, so no account is created or linked. |
| Google: "Access blocked" / app not verified | Google's own rule while the Google app is in **Testing**: only listed test users may sign in. Publishing needs Google's review. |

## How to turn it on (owner of the server)

1. **GitHub:** github.com → Settings → Developer settings → OAuth Apps → New OAuth App. Homepage = your app
   address; redirect URI = `{PUBLIC_URL}/api/auth/oauth/github/callback`. Leave "Expire user access tokens" off.
2. **Google:** console.cloud.google.com → OAuth consent screen (External, add test users) → Credentials → OAuth
   client ID → Web application; redirect URI = `{PUBLIC_URL}/api/auth/oauth/google/callback`.
3. In `.env`: `PUBLIC_URL`, `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`,
   then `docker compose up -d api`.
4. Start sign-in from the same address as `PUBLIC_URL` (the state cookie belongs to that address).

## Tests

`tests/test_oauth_db.py` runs the whole flow against a fake GitHub and Google (no real accounts needed): a new
GitHub user gets an account and a session; the state must match and works only once; Cancel is reported; an existing
account is linked only by a verified email; private-repository connect keeps an encrypted token and needs a session;
the only way to sign in cannot be disconnected; a GitHub token is never sent to another host on a redirect; repository
downloads use the person's own token. Run it with
`powershell -ExecutionPolicy Bypass -File scripts\test-all.ps1`.

## Status in our deployment

The demo server has GitHub keys set with `PUBLIC_URL` pointing at the public link. Google keys are added by the
team when available; until then its button shows the "not set up" message above.
