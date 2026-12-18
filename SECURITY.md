# Security policy

FreeSky controls a real mouse and keyboard, so security reports matter a lot.

## Reporting a vulnerability

Please **do not open a public issue**. Use
[GitHub private vulnerability reporting](https://github.com/hassanrafiquechattha/freesky/security/advisories/new)
instead. Include what you found, how to reproduce it, and the impact you expect.

You'll get a reply within 7 days. Once a fix ships we'll credit you, unless you
prefer otherwise.

## In scope

- Ways for on-screen content (web pages, documents, messages) to make FreeSky
  act without the user's intent (prompt injection that bypasses review)
- Bypasses of the review step for sensitive actions
- Opening URL schemes or files that should be refused
- Leaks of API keys or screenshots

## Supported versions

Only the latest release on `main` gets security fixes.

## Known limitations

- Coordinate-target review uses the Windows UI Automation control list when
  available. On macOS/Linux, or when an app exposes no controls, a coordinate
  click cannot be named before it runs; sensitive-flag and confirm-all modes
  still apply.
- Dry-run is private by default, but `--dry-run --look` (or a cloud provider
  in normal mode) sends screenshots/context to that provider.
- Review reduces prompt-injection risk; it does not eliminate it. Keep
  sensitive work closed while FreeSky acts, and read each Allow prompt.
