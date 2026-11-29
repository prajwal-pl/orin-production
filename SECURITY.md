# Security policy

Orin is a local-first agent runtime that can hold provider credentials and
perform approved external actions. Please report suspected vulnerabilities
privately.

## Reporting

- Use **GitHub Security Advisories** for the repository when available:
  Security → Advisories → Report a vulnerability.
- Until the repository has a public advisory channel, contact the maintainer
  privately through the same channel used to receive the preview build.
- Do **not** open a public issue with exploit details, tokens, private email
  content, or database contents.

Include:

- Orin version and build channel.
- Operating system and installation type (source, `.deb`, preview bundle).
- Steps to reproduce and the affected surface (web, desktop, Telegram, API, CLI).
- Relevant logs with tokens, codes, and message content removed.

## Response

- Acknowledge reports within three business days.
- Triage severity and affected releases, then coordinate a fix and disclosure.
- Critical issues involving credential exposure, unauthorized actions, or local
  data loss take priority over feature work.

## Scope

In scope: the local API and setup surface, browser pairing and CSRF, Telegram
authorization, Google OAuth/token handling, policy and approvals, local tools,
MCP trust, secret redaction, backup/restore, and the packaged desktop shell.

Out of scope: a compromised operating system or OS account, a malicious local
administrator, vulnerabilities in Google, Telegram, OpenRouter, Ollama, or MCP
executables you explicitly register, and hosted multi-tenant behavior (not part
of the Stage 1 preview).
