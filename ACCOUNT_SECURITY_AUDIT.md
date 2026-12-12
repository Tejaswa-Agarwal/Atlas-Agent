# Account lifecycle audit

The following table describes the pre-milestone baseline of Atlas v0.9.3 at `a033b5a`, SQLite schema 47. Existing password verifiers use salted scrypt with a two-operation concurrency limit. Owner setup requires a private claim file, invitations are expiring and transactional, browser sessions use hashed opaque tokens and same-origin CSRF checks, and API clients use independent hashed bearer credentials. Keep these contracts and all existing account data.

| Surface | Current implementation and gap |
| --- | --- |
| Identity | `app/core/team.py` uses stable user IDs, a case-insensitive browser login, and role-gated administration. The users table hardcodes one owner whose ID is `owner`. Several privilege checks assume that ID. Ownership transfer requires an inventory and compatible migration of those references. |
| Profile | `frontend/src/main.tsx` exposes preferences and Discord linking on Account Settings. There is no editable profile, verified email, or avatar. Personal settings need section navigation independent of Team. |
| Credentials and sessions | `app/api/browser.py` issues 12-hour revocable sessions and rotates the cookie at sign-in. Only the current cookie can be revoked through the browser. No password-change or recovery flow exists. Credential admission and session issuance need the same database transaction fence before adding credential rotation. |
| Throttling and public access | Setup, invitation acceptance, and sign-in share an in-memory global and per-source throttle. There is no public registration. Any public sign-up or email recovery must use bounded, generic responses and independent abuse controls. |
| Email and additional factors | No SMTP configuration, delivery status, verified addresses, TOTP or recovery codes. The existing vault is the right place for SMTP credentials and factor secrets. Challenges should be purpose-scoped, expiring, stored as digests and consumed transactionally. |
| Administration | Team supports invitations, API-token accounts, role changes, membership and a bounded owner audit. It lacks search, suspension, reactivation, revocation and recovery. Bearer, cookie, Discord, job, and stream eligibility all need review before suspension or deletion. |
| Data lifecycle | Account rows are referenced by project creators, shared transcripts, audit events, jobs and private storage. Deletion needs a durable, access-disabled state, a resumable cleanup step, a storage ownership inventory and tests for shared data. Removing a user row directly would break references or erase shared records. |

Useful reference implementations include [Django's password-change session rotation and password-reset views](https://github.com/django/django/blob/main/django/contrib/auth/views.py) and [its reset token lifecycle](https://github.com/django/django/blob/main/django/contrib/auth/tokens.py). Atlas will keep its opaque database-backed sessions, local SQLite transactions and existing React frontend.

## Delivery order

1. Add profile and password changes, session expiry and Remember Me, and per-device revocation. Establish the settings layout and credential admission fence.
2. Add secure administrative revocation, suspension, search and owner-assisted recovery. Qualify cookie, token, job and messaging access after revocation.
3. Add optional SMTP, verified email, recovery and invitation delivery. Add opt-in public registration, abuse limits, TOTP and recovery codes.
4. Implement data export, resumable deletion, shared-data preservation and ownership transfer. Qualify upgrades and complete desktop and mobile verification.

Document processing stays paused until the account lifecycle gate is complete. Autonomous-agent development remains frozen.


## Schema 55 verification

The account lifecycle now spans app/api/account.py, browser.py, account_admin.py, privacy.py, registration.py and mail.py. The owner is identified by the current database role across API, browser, projects, private agent discovery and existing notification routing. The initial ID remains stable for historical references. Transfer requires both parties and revokes the original deployment credential permanently.

Regression coverage includes legacy database upgrades, current-session checks, cross-account denials, MFA replay and recovery, deleted-account cleanup after restart, and a pending job blocking promotion. The account browser fixture uses a synthetic mailbox. A separate disposable loopback relay accepted a test message through Python smtplib using a temporary trusted certificate on both implicit TLS and STARTTLS. External relay delivery requires a configured deployment.
