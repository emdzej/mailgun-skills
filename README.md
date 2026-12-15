# mailgun-skills

Agent skills for the [Mailgun](https://www.mailgun.com) HTTP API: check a sending domain and its DNS, send email
with a dry run and a human approving every message, and confirm delivery from the event log.

| Skill | What it does |
|---|---|
| [`mailgun-api`](skills/mailgun-api/SKILL.md) | The API: key handling, region detection, `scripts/mailgun.py` (domain, send, events, suppressions, raw GET) |
| [`mailgun-send`](skills/mailgun-send/SKILL.md) | The sending workflow: sender and reply-to, draft and approval, test mode, delivery check |

## Setup

1. Create an API key in Mailgun (a domain sending key is enough for sending and the event log).
2. Store it in the macOS Keychain (it prompts, so the key stays out of your shell history):

   ```bash
   security add-generic-password -a "$USER" -s mailgun-api-key -w
   ```

   On other systems, export `MAILGUN_API_KEY` from a secret manager instead.
3. Install. The skills follow the [Agent Skills](https://agentskills.io/specification) format, so any client that
   reads it can use them; keep both skill folders side by side. For Claude Code:

   ```bash
   ln -s "$PWD/skills/mailgun-api" ~/.claude/skills/mailgun-api
   ln -s "$PWD/skills/mailgun-send" ~/.claude/skills/mailgun-send
   ```

4. Check: `skills/mailgun-api/scripts/mailgun.py domain --domain mail.example.com`

`mailgun.py` needs only python3 and works out whether a domain is in the US or EU region. `send` is a dry run
unless you pass `--yes`.

---

Designed and built in Poland by [Michał Jaskólski](https://emdzej.pl)
