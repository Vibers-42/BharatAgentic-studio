# Roles and permissions (R4)

BharatAgent Studio has three roles. They map onto the workspace and project roles the app already stores:

| Role | What it is in the app | Who it is for |
|---|---|---|
| **Admin** | Workspace **owner** or **admin**. Has every right in every project of the workspace. | The person who runs the clinic, college or office account |
| **Builder** | Project **contributor** (shown as "Builder"). Adds documents, builds and tests agents. | Staff who set up the assistants |
| **End user** | Project **viewer** (shown as "End user"). Can open the project and ask questions; cannot change anything. | Staff or volunteers who only use the assistants |

People with no access to a project get **404** ("No such project"), so they cannot even learn that it exists.
A signed-in person with the wrong role gets **403** with a plain message. Visitors on a public share link need no
account and can only ask that one agent questions (30 a minute per link).

## What each role can do

Every row is checked by `tests/test_roles_r4_db.py`, which calls the endpoint as each role and expects exactly
this status.

| Action | Admin | Builder | End user | Outsider |
|---|---|---|---|---|
| open the project | 200 | 200 | 200 | 404 |
| ask the agent a question | 200 | 200 | 200 | 404 |
| upload a document | 201 | 201 | **403** | 404 |
| create an agent | 201 | 201 | **403** | 404 |
| edit someone else's agent | 200 | **403** | **403** | 404 |
| publish a version | 201 | **403** | **403** | 404 |
| create a share link | 201 | **403** | **403** | 404 |
| see analytics | 200 | 200 | **403** | 404 |
| change the spend limit | 200 | **403** | **403** | 404 |
| connect a database | 201 | **403** | **403** | 404 |
| invite a member | 201 | **403** | **403** | 404 |
| read the audit log | 200 | **403** | **403** | 404 |

A Builder can edit, publish and share **their own** agents; the rows above use an agent the Admin created.

## Other protections

- **Passwords** are hashed with Argon2; only the hash is stored, and it is never returned by the api.
- **Secrets** (API keys, the database password, the key that encrypts database connections) live only in `.env`,
  which git ignores. Database connection passwords are stored encrypted and never returned.
- **Rate limits** per person: 20 questions, 10 uploads and 60 other changes a minute; 10 failed sign-ins in
  10 minutes. Past a limit the api answers **429** with `Retry-After`.
- **Input validation**: every text field has a maximum length; wrong types or sizes get **422**.
- **Safe errors**: an unexpected error returns "Something went wrong. Please try again." with a reference number;
  the details go only to the server log, where phone, Aadhaar, email and PAN numbers are masked.
- **Audit log**: sign-ins (and failures), member invitations and role changes, documents added or deleted,
  database connections, share links, versions, evaluations, tool approvals and spend-limit changes are recorded
  with who, when, what and whether it was allowed or denied. Only Admins can read it (Audit log page).
