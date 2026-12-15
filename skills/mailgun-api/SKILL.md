---
name: mailgun-api
description: Use the Mailgun HTTP API safely from the terminal - check a sending domain and its DNS, send an email (with dry run and test mode), read the delivery event log, and look up bounces, unsubscribes and complaints. Use when the user mentions Mailgun, wants to send a transactional or one-off email through it, asks whether a mail was delivered or bounced, or wants to check a Mailgun key, domain, region or DNS records. Reads the key from the macOS Keychain and never prints it.
compatibility: macOS (Keychain via `security`), python3 standard library only. Other OSes need MAILGUN_API_KEY in the environment.
metadata:
  repo: emdzej/mailgun-skills
  docs: https://documentation.mailgun.com/docs/mailgun/api-reference/
  verified: "2026-12-15 against api.eu.mailgun.net (domain, send, events)"
---

# Mailgun API

Mailgun's HTTP API uses Basic auth with the user `api` and the API key as the password. A domain lives in **one
region**: `https://api.mailgun.net` (US) or `https://api.eu.mailgun.net` (EU). Calling the wrong region gives a
`404 Domain not found`, which looks like a wrong domain but isn't.

Everything goes through `scripts/mailgun.py` (path relative to this skill's folder). It handles the key, finds the
region, builds multipart requests and gates sending behind a dry run. Prefer it over hand-written curl.

## The key

- Keychain service `mailgun-api-key` (override with `MAILGUN_KEYCHAIN_SERVICE`), or `MAILGUN_API_KEY`. The user
  creates it: `security add-generic-password -a "$USER" -s mailgun-api-key -w`.
- **Never** ask for it in chat, print it, put it in a file, a URL, a config or a commit. `curl --user "api:$KEY"`
  in a shown command line also leaks it, which is one more reason to use the script.
- Mailgun has account keys (everything) and domain sending keys (only `/messages` for one domain, sometimes
  events). A 401 on one endpoint but not another usually means a restricted key, not a broken one.
- Verify with `mailgun.py domain --domain D`: it prints the state and whether SPF, DKIM, tracking CNAME and MX
  records are valid.

## Commands

```bash
export MAILGUN_DOMAIN=mail.example.com          # or pass --domain each time
scripts/mailgun.py domain                       # state, type, DNS record validity (read-only)
scripts/mailgun.py events --limit 20            # newest events: accepted, delivered, failed, opened, ...
scripts/mailgun.py events --message-id ID       # one message's history (ID from the send response, <> optional)
scripts/mailgun.py events --event failed        # also --recipient ADDRESS
scripts/mailgun.py suppressions bounces [ADDR]  # unsubscribes | complaints; with ADDR: is it suppressed?
scripts/mailgun.py get /v3/domains              # raw read-only GET
```

Sending (see the `mailgun-send` skill for the approval workflow):

```bash
scripts/mailgun.py send --from "Name <no-reply@mail.example.com>" --to someone@example.org \
  --reply-to contact@example.com --subject "…" --text-file body.txt [--html-file body.html] \
  [--attach file.pdf] [--tag campaign] [--cc …] [--bcc …] [--header "List-Unsubscribe: <…>"]
# prints a DRY RUN preview; add --yes to send, --test-mode to have Mailgun accept but not deliver
```

The send response has an `id` like `<2026…@mail.example.com>`. Poll `events --message-id` for `delivered` or
`failed`. Delivery usually shows up within seconds; give it a minute before calling it lost.

`MAILGUN_REGION=eu|us` skips region detection (detection costs one extra request per call).

## Reading delivery results

| Event | Meaning |
|---|---|
| `accepted` | Mailgun queued it |
| `delivered` | The receiving server said 250. That's not the same as reaching the inbox: it can still land in spam |
| `failed` + `severity: temporary` | Mailgun retries for a while (greylisting, mailbox full) |
| `failed` + `severity: permanent` | Bounce: the address is added to the bounce list and later sends to it are dropped |
| `opened` / `clicked` | Only if tracking is enabled on the domain |
| `complained` | The recipient marked it as spam: stop sending to them |

## Gotchas

- `from` must be on the sending domain (or a domain verified on the account), or the send is rejected.
- `h:Reply-To` sets where replies go. The script's `--reply-to` does it.
- One of `text`, `html` or `template` is required. Send a text part alongside HTML: spam filters like it.
- A sandbox domain (`sandbox….mailgun.org`) only delivers to authorised recipients.
- Test mode (`o:testmode=yes`) is accepted and logged but never delivered.
- Suppressed addresses are skipped silently: the send returns "Queued" and the event log shows `failed`.
- Attachments need multipart: the script does it. Messages over 25 MB are rejected.
