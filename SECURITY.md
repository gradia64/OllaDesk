<p align="center">
  <a href="SECURITY.it.md"><img src="https://img.shields.io/badge/Lang-Italiano-blue?style=for-the-badge" alt="Italiano"></a>
</p>

# Security

## Supported versions

OllaDesk is a personal project: security fixes are released only in the
latest published version. If you use an older one, please update.

| Version                   | Security fixes     |
| ------------------------- | ------------------ |
| [latest release][latest]  | ✅                 |
| older versions            | ❌ (please update) |

[latest]: https://github.com/gradia64/OllaDesk/releases/latest

## How to report a vulnerability

Do not open a public issue. Use GitHub's private reporting: the **Security**
tab of the repository → **Report a vulnerability**
(<https://github.com/gradia64/OllaDesk/security/advisories/new>).

Give the OllaDesk version, the operating system, the steps to reproduce the
problem and the impact you expect. I normally reply within a week; the fix
comes out in a new release, and the report is made public (with your name, if
you like) after that release.

## Scope

In scope, above all:

- the **web companion** (`olladesk/companion.py`, `olladesk/web/`): access
  without pairing, bypassing the 6-digit code or the limit on attempts, theft
  of the session token by means other than listening to the network (see
  below), exposure of data the page must not show (file paths, attachments,
  full web results);
- the **model's tools**: hostile text (an email, event, file or web page) that
  leads to a write, a command, a draft or a calendar change without the user's
  confirmation, or different from what the card showed; access to files other
  than those shared in the chat; private data copied into a web search;
- **mail** and **calendar**: passwords sent to a server other than the
  configured one, or in plain text outside this computer; writes other than
  the confirmed ones; messages, attachments or events that freeze the app;
- the handling of local files: conversations, settings, device tokens,
  passwords and the web search API key;
- the release process: package signatures and update checks.

Out of scope:

- the Ollama API, which has no authentication by choice of the Ollama
  project: exposing it on the network (`OLLAMA_HOST=0.0.0.0`) is the user's
  choice, documented in the README;
- what a **command confirmed by the user** does: by design it runs with the
  user's permissions, network included;
- a model that **rewrites or summarises** private data in a web search: the
  check stops direct copying, not paraphrases;
- the **known limits of the web companion**, already stated in the README and
  in the pairing dialog: the connection is **plain HTTP**, so anyone on the
  same network can intercept the session cookie. It is meant for a protected
  home network (WPA2/WPA3), with the port never opened on the router. HTTPS
  with a self-signed certificate is planned for a later version.
