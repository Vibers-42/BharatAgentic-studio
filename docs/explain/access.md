# Roles, Rate Limits, and Audit Log

## Roles and 403 checks
`api/app/access.py` enforces three roles:
- **Admin** (workspace `owner` or `admin`): full access (`level 3`) to every project.
- **Builder** (project `contributor`): views projects, adds documents, and creates agents (`level 2`). Can edit only agents and sources they created.
- **End user** (project `viewer`): views projects and asks questions, with no changes allowed (`level 1`).

The **403** checks happen in `require_org`, `require_project`, `require_graph`, and `require_source` when a signed-in user lacks the needed role or ownership. Outsiders get **404** instead, so IDs cannot be probed.

## Rate limits (429)
`RateLimitMiddleware` (`api/app/ratelimit.py`) limits `POST`, `PUT`, `PATCH`, and `DELETE` using an in-memory 60-second sliding window, keyed by a SHA-256 hash of the API token or session cookie (or client IP if signed out):
- **Ask** (`/pipeline/run`, `/pipeline/design`): 20/min
- **Upload** (paths with `/sources`): 10/min
- **Write** (other changes): 60/min

Reads, `/health`, `/public/share/`, `/auth/login`, and `/auth/register` are skipped here (login uses `LoginLimiter` for 10 failures per 10 minutes). Past the limit, the API returns **429** with `Retry-After`.

## Audit log
`AuditMiddleware` (`api/app/audit.py`) logs `ACTIONS` routes (workspace, member, project, document, database, MCP, agent, share, version, eval, password, OAuth, and token changes) as `ok` or `denied` (403). Handlers also call `record()` for sign-ins, failures, approvals, and spend-limit changes. Only IDs, names, actions, and IP are stored. Only workspace owners and admins can view `GET /orgs/{org_id}/audit` (`web/src/Audit.jsx`); others get **403**.

## Passwords and secrets
`api/app/auth.py` hashes passwords with Argon2id (with a dummy check for unknown users). Sessions and API tokens are stored as SHA-256 hashes. Browser cookies are `HttpOnly` and `SameSite=Lax`, and writes need `X-CSRF-Token`. Secrets live in git-ignored `.env`; database passwords are stored encrypted and never returned.

## How to show R4 in the demo
1. Sign in as **Admin** (workspace owner or admin) and, in a second browser window, sign in as **End user** (project viewer).
2. As **End user**, open the project and ask a question (`200`), showing read access works.
3. As **End user**, try a protected action such as deleting a source (`DELETE /sources/{source_id}`) or reading `GET /orgs/{org_id}/audit` to show **403**.
4. Sign out and submit a wrong password on `POST /auth/login` 10 times (`401` each time).
5. Submit an 11th wrong sign-in to trigger **429** (`Too many failed sign-in attempts. Wait 10 minutes and try again.`).
6. Switch back to **Admin**, open the **Audit log** page (`web/src/Audit.jsx`), and show the refused action marked `denied` and the `auth.sign_in_failed` entries.
