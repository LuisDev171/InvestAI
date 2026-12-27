# Frontend security baseline

## Content Security Policy

The unprivileged Nginx runtime sends an enforcing `Content-Security-Policy` on the SPA document and immutable assets. The API origin is derived from the required `VITE_API_BASE_URL` Docker build argument and inserted into `connect-src` as one exact HTTPS origin. The image build rejects non-HTTPS URLs, credentials, query strings, fragments, IP literals, localhost-style hosts, and malformed hostnames. The CI smoke test verifies that the broad `https:` source is absent and that only the configured API origin is allowed.

The policy:

- restricts scripts to same-origin resources and blocks inline script attributes;
- blocks plugins/objects and framing;
- restricts document base URLs and form submissions to the same origin;
- permits same-origin requests plus the exact API origin;
- permits inline style attributes because the current chart uses React-generated inline bar heights. This does **not** permit inline JavaScript.

The policy is repeated in Nginx locations that set their own `add_header` directives because Nginx does not inherit parent `add_header` values when a child location defines any of its own.

## Refresh-cookie session transport

The browser no longer receives the refresh token in JSON or stores it in `sessionStorage` / `localStorage`. The short-lived access token remains in JavaScript memory. The opaque rotating refresh token is issued only as a host-only cookie with `HttpOnly`, `SameSite=Lax`, and a restricted `Path=/api/v1/auth`.

In production, `REFRESH_COOKIE_SECURE=true` is mandatory and the cookie uses the `__Secure-` prefix. Local HTTP development and CI explicitly use `REFRESH_COOKIE_SECURE=false` and a development-only cookie name; this setting is rejected when `APP_ENV=production`. No `Domain` attribute is set.

A separate readable CSRF cookie is scoped to `Path=/` so the SPA can echo its value in `X-CSRF-Token`. The token is HMAC-signed with a domain-separated key and bound to both the server-side session ID and the digest of the current refresh token; each refresh rotation invalidates the previous CSRF value. The API checks cookie/header equality in constant time, verifies the signature, and requires an exact configured `Origin` for refresh. The CSRF cookie does not contain the refresh credential.

Credentialed CORS is enabled only for the explicit configured origin allowlist; wildcard origins are not permitted. The frontend sends credentials only for login, registration, refresh, and logout. Production must deploy the SPA and API under the same origin over HTTPS, serving API routes beneath the frontend host through a reverse proxy. This same-origin requirement is necessary because the SPA reads the host-only CSRF cookie. Cross-origin subdomain deployment is not supported by this design; do not broaden the cookie Domain or relax to `SameSite=None` to compensate.

HttpOnly prevents JavaScript from reading the refresh credential, but it does not prevent an XSS payload from performing authenticated actions through the victim's browser. CSP remains defense in depth, not a substitute for output safety and dependency review.

## Current review observations

- React renders user-controlled labels and API error text as ordinary JSX text; no `dangerouslySetInnerHTML` usage was found in the reviewed application component.
- No third-party scripts, fonts, or image hosts are required by the current frontend.
- The production API must use HTTPS. The development Vite workflow is separate and does not receive the Nginx production headers.
- This baseline is defense in depth, not a claim that the application is production-ready.
