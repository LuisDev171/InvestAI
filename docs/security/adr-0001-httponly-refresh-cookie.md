# ADR-0001: HttpOnly refresh-cookie authentication

- Status: Proposed
- Date: 2026-12-27
- Scope: browser refresh-token transport; access tokens remain short-lived bearer tokens held in JavaScript memory.

## Context

The current browser client receives the rotating refresh token in the JSON token pair and stores it in `sessionStorage`. Any same-origin script execution can read that token. The access token is already kept only in memory. Refresh sessions are persisted server-side as SHA-256 digests and rotated atomically; logout revokes the session.

A frontend-only storage change is insufficient: cookie transport changes browser credential behavior, CORS, CSRF exposure, and the authentication API contract.

## Decision

1. Move only the opaque rotating refresh token to a host-only cookie. Production uses `__Secure-investai_refresh` with `Secure`; local HTTP development uses `investai_refresh` and must explicitly keep `REFRESH_COOKIE_SECURE=false`. Production validation rejects this setting unless it is true.
   - `HttpOnly`, `Secure` in production, `SameSite=Lax`, host-only (no Domain), and restricted to `Path=/api/v1/auth`.
   - Cookie lifetime must not exceed the server-side refresh-session expiry (30 days).
   - In non-production local HTTP tests, Secure may be disabled only through an explicit environment setting whose default is enabled for production.
2. Keep access JWTs in the login/register/refresh response body and in frontend memory only. Never put access tokens in cookies or browser persistent storage.
3. Remove refresh tokens from all JSON response schemas and request bodies. Login and registration set the refresh cookie; refresh reads it; logout revokes the session and clears it.
4. Protect cookie-authenticated refresh with a signed double-submit CSRF token:
   - A random nonce is signed with an HMAC key derived from the server secret using a dedicated domain separator and bound to both the refresh session ID and the current refresh-token digest, so a token from an earlier rotation becomes invalid.
   - The CSRF token is returned in a non-HttpOnly, host-only cookie at `Path=/` so the frontend document can read it, and must be echoed in `X-CSRF-Token`. The refresh cookie remains restricted to `Path=/api/v1/auth`.
   - Compare cookie/header values in constant time and validate the HMAC against the session identified by the refresh cookie and its current refresh-token digest.
   - Validate the request Origin against the explicit configured CORS origin allowlist. Missing or untrusted Origin is rejected for browser refresh.
   - Rotate the CSRF token whenever the refresh token rotates. Clear both cookies on logout and invalid/expired refresh.
5. Enable credentialed CORS only for the existing explicit origin allowlist. Never use wildcard origins with credentials. Continue allowing Authorization and Content-Type; add X-CSRF-Token.
6. Keep API requests using bearer access tokens. Only login, registration, refresh, and logout use credentialed fetch where needed. Do not attach cookies to unrelated paths.
7. Use a same-origin deployment topology for the browser application and API in production (serve the API below the application host through a reverse proxy). This is required because the frontend reads the non-HttpOnly CSRF cookie. Local development may use different ports on the same hostname with the explicit CORS allowlist. Cross-origin subdomain deployments are not supported by this decision unless the CSRF transport is redesigned; do not broaden cookie Domain or silently weaken SameSite to None.

## Required behavior and compatibility

- Registration/login: issue access token in JSON, set refresh and CSRF cookies, return user; no refresh token in JSON.
- Refresh: require refresh cookie, CSRF cookie/header match, valid HMAC and allowed Origin; rotate refresh session and both cookies; return only access token and user.
- Concurrent refresh: frontend single-flight remains; backend atomic compare-and-swap remains. A replayed old refresh cookie is rejected and does not revoke a newer valid session.
- Reload: frontend calls refresh with credentials and CSRF header sourced from the readable CSRF cookie; access token is restored to memory.
- Logout: bearer-authenticated endpoint revokes the server session and expires both cookies. Frontend clears in-memory access token even if the network request fails.
- Legacy JSON refresh-token clients are intentionally not supported after cutover. The release must be coordinated with the frontend and backend in one PR.

## Security and test gates

- Unit/API tests: cookie flags, host-only behavior, path, expiry, absence of refresh token in JSON, missing cookie, missing CSRF header/cookie, mismatched values, forged HMAC, missing/untrusted Origin, rotation, replay, expiry, logout revocation, and cookie clearing.
- CORS tests: exact allowed origin receives credentialed response; disallowed origin receives no credential permission; wildcard is rejected in production configuration.
- Browser E2E: register, login, reload restoration, refresh rotation, concurrent 401 recovery, logout, and second-account isolation; assert refresh token is not present in localStorage/sessionStorage or page-visible JSON.
- Regression: run complete backend suite, migrations, Redis/PostgreSQL recovery checks, frontend build and dependency audit, container smoke tests, and Playwright journeys.
- No merge until all CI jobs pass on the exact PR head SHA and a post-merge CI run passes.

## Operational constraints

- Do not claim this makes the application production-ready. Production still requires the documented same-origin HTTPS reverse-proxy deployment, strong managed secrets, security monitoring, backups, deployment/rollback procedures, and independent review.
- No schema change is expected if the existing refresh-session table remains sufficient; do not add token plaintext to the database.
- The existing 30-day refresh expiry and 15-minute access-token lifetime remain unchanged in this migration.
