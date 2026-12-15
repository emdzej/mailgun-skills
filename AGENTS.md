# AGENTS.md

Guidance for AI agents working on this repository.

## What this is

Agent skills for the Mailgun HTTP API. Each folder in `skills/` is one skill: a `SKILL.md` with YAML front
matter (`name`, `description`, `compatibility`, `metadata`) and optional `scripts/`.

- `skills/mailgun-api/` covers the API: `scripts/mailgun.py` (python3, standard library only), region detection,
  domain/DNS, send, events, suppressions.
- `skills/mailgun-send/` covers the workflow for drafting, approving, sending and confirming delivery.

## Rules

- **The API key never appears anywhere.** Not in code, docs, examples, output, commit messages or URLs. The script
  reads it from `$MAILGUN_API_KEY` or the macOS Keychain (service `mailgun-api-key`) and sends it only in the
  Basic auth header.
- **No real addresses or domains in the repo.** Use `example.com` / `example.org` in docs and tests.
- **No email goes out without a human.** `send` stays a dry run unless `--yes` is given. Don't weaken that gate
  or add auto-retry on send: a retry after a timeout can deliver twice.
- **Verify against Mailgun's docs**, not memory: https://documentation.mailgun.com/docs/mailgun/api-reference/.
  Domains live in one region (US `api.mailgun.net`, EU `api.eu.mailgun.net`); keep the detection working for
  both. When you change a claim, update `metadata.verified` in that skill's front matter.
- Keep `mailgun.py` dependency-free (python3 stdlib) and its `--help` text in step with the commands.

## Testing

Read-only checks need a key and a domain:

```bash
export MAILGUN_DOMAIN=mail.example.com
skills/mailgun-api/scripts/mailgun.py domain
skills/mailgun-api/scripts/mailgun.py events --limit 5
```

Test sends with `--test-mode` (accepted, not delivered), or to the key owner's own address with their OK.
`python3 -m py_compile skills/mailgun-api/scripts/mailgun.py` must pass.

## Install

Symlink each skill folder into `~/.claude/skills/` (see README.md).
