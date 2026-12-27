# Frontend security baseline

## Content Security Policy

The unprivileged Nginx runtime sends an enforcing `Content-Security-Policy` on the SPA document and immutable assets. The baseline:

- restricts scripts to same-origin resources and blocks inline script attributes;
- blocks plugins/objects and framing;
- restricts document base URLs and form submissions to the same origin;
- allows same-origin resources and HTTPS API connections;
- permits inline style attributes because the current chart uses React-generated inline bar heights. This does **not** permit inline JavaScript.

`connect-src 'self' https:` is a compatibility baseline while the final API hostname is not fixed. Before production deployment, replace the broad HTTPS source with the exact API origin (for example, `connect-src 'self' https://api.example.com`) and validate every required connection. Do not add wildcard hosts or localhost to a production policy.

The policy is repeated in Nginx locations that set their own `add_header` directives because Nginx does not inherit parent `add_header` values when a child location defines any of its own.

## Session storage and XSS

The access token is held in JavaScript memory. The rotating refresh token is currently stored in `sessionStorage` to support session restoration after a page reload within the same tab. Any script that executes in the origin can read it; CSP reduces the attack surface but does not make browser storage safe against a successful same-origin script injection.

A stronger future design is a Secure, HttpOnly, SameSite refresh cookie with a deliberate CSRF strategy and matching backend/CORS changes. That migration must be designed and tested end-to-end rather than changing storage on the frontend alone.

## Current review observations

- React renders user-controlled labels and API error text as ordinary JSX text; no `dangerouslySetInnerHTML` usage was found in the reviewed application component.
- No third-party scripts, fonts, or image hosts are required by the current frontend.
- The production API must use HTTPS. The development Vite workflow is separate and does not receive the Nginx production headers.
- This baseline is defense in depth, not a claim that the application is production-ready.
