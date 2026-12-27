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

## Session storage and XSS

The access token is held in JavaScript memory. The rotating refresh token is currently stored in `sessionStorage` to support session restoration after a page reload within the same tab. Any script that executes in the origin can read it; CSP reduces the attack surface but does not make browser storage safe against a successful same-origin script injection.

A stronger future design is a Secure, HttpOnly, SameSite refresh cookie with a deliberate CSRF strategy and matching backend/CORS changes. That migration must be designed and tested end-to-end rather than changing storage on the frontend alone.

## Current review observations

- React renders user-controlled labels and API error text as ordinary JSX text; no `dangerouslySetInnerHTML` usage was found in the reviewed application component.
- No third-party scripts, fonts, or image hosts are required by the current frontend.
- The production API must use HTTPS. The development Vite workflow is separate and does not receive the Nginx production headers.
- This baseline is defense in depth, not a claim that the application is production-ready.
