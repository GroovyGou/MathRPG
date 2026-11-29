# Security

MathRPG's check provider (`server/`) runs Lean proofs that people submit, so it runs untrusted code. `AGENTS.md`
section 5 describes the reference setup: an isolated Linux sandbox, an unprivileged user, no access to personal files.

## Reporting a vulnerability

Please report it privately, not in a public issue:

- on GitHub: the repository's **Security** tab › **Report a vulnerability**, or
- by e-mail to privacy@groovestudies.com.

Say what you found, how to reproduce it and what it affects. We answer as soon as we can and tell you what we will do.
Please give us a reasonable time to fix it before you publish.

## Scope

- The check provider and the sandbox scripts (`server/`).
- The local server (`tools/serve.py`) and the game in the browser (`web/`).
- The demo site's build (`tools/demo_site.py`).

Proofs that Lean accepts are not a vulnerability of this project. A wrong proof accepted by Lean's kernel is a matter
for the Lean project.
