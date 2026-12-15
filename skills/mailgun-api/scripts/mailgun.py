#!/usr/bin/env python3
"""Mailgun HTTP API helper. Reads the API key from $MAILGUN_API_KEY or the macOS Keychain and never prints it.

  mailgun.py domain [--domain D]                       domain state, type and DNS records' status
  mailgun.py send --from F --to T --subject S (--text T | --text-file P) [--html-file P]
             [--reply-to R] [--cc C] [--bcc B] [--attach FILE] [--tag T] [--test-mode] [--yes]
                                                       send; WITHOUT --yes only prints what would be sent
  mailgun.py events [--message-id ID] [--event E] [--recipient R] [--limit N]
                                                       delivery log (accepted, delivered, failed, opened, ...)
  mailgun.py suppressions bounces|unsubscribes|complaints [ADDRESS]
                                                       list a suppression table, or check one address
  mailgun.py get PATH                                  raw GET, e.g. /v3/domains (read-only)

Domain: --domain, else $MAILGUN_DOMAIN. Region: $MAILGUN_REGION = eu | us, else detected per domain
(US first, then EU) and the API base printed to stderr. Key: $MAILGUN_API_KEY, else
`security find-generic-password -s $MAILGUN_KEYCHAIN_SERVICE -w` (service defaults to mailgun-api-key).
"""
import argparse, base64, json, mimetypes, os, subprocess, sys, urllib.error, urllib.parse, urllib.request, uuid

BASES = {"us": "https://api.mailgun.net", "eu": "https://api.eu.mailgun.net"}
UA = "mailgun-skills/1.0"
_key = None


def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def api_key():
    global _key
    if _key:
        return _key
    k = os.environ.get("MAILGUN_API_KEY", "").strip()
    if not k:
        svc = os.environ.get("MAILGUN_KEYCHAIN_SERVICE", "mailgun-api-key")
        try:
            k = subprocess.run(["security", "find-generic-password", "-s", svc, "-w"],
                               capture_output=True, text=True, check=True).stdout.strip()
        except (FileNotFoundError, subprocess.CalledProcessError):
            die(f"no API key: set MAILGUN_API_KEY or add a Keychain item with service '{svc}' "
                f"(security add-generic-password -a \"$USER\" -s {svc} -w)")
        if not k or any(c.isspace() for c in k):
            die(f"the Keychain item '{svc}' is empty or contains whitespace; recreate it")
    _key = k
    return k


def request(url, data=None, headers=None, method=None):
    auth = base64.b64encode(f"api:{api_key()}".encode()).decode()
    req = urllib.request.Request(url, data=data, method=method or ("POST" if data else "GET"),
                                 headers={"Authorization": f"Basic {auth}", "User-Agent": UA, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        try:
            body = json.loads(body).get("message", body)
        except ValueError:
            pass
        return e.code, {"message": body[:500]}
    except urllib.error.URLError as e:
        die(f"network error: {e.reason}")


def base_for(domain):
    reg = os.environ.get("MAILGUN_REGION", "").lower()
    if reg:
        if reg not in BASES: die("MAILGUN_REGION must be eu or us")
        return BASES[reg]
    for reg in ("us", "eu"):
        code, _ = request(f"{BASES[reg]}/v3/domains/{urllib.parse.quote(domain)}")
        if code == 200:
            print(f"[region] {reg} ({BASES[reg]})", file=sys.stderr)
            return BASES[reg]
        if code == 401:
            die("401 Unauthorized: the key is wrong, revoked, or a sending key for another domain")
    die(f"domain {domain} not found in the US or EU region for this key")


def check(code, d):
    if code >= 400:
        hint = {401: " (bad key)", 403: " (key lacks permission, or the domain is not allowed to send)",
                404: " (not found)", 429: " (rate limited: wait and retry)"}.get(code, "")
        die(f"HTTP {code}{hint}: {d.get('message')}")
    return d


def out(o):
    print(json.dumps(o, indent=2, ensure_ascii=False))


def multipart(fields, files):
    b = uuid.uuid4().hex
    parts = []
    for k, v in fields:
        parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n'.encode() + v.encode() + b"\r\n")
    for k, path in files:
        ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
        with open(path, "rb") as f:
            data = f.read()
        head = (f'--{b}\r\nContent-Disposition: form-data; name="{k}"; filename="{os.path.basename(path)}"\r\n'
                f"Content-Type: {ctype}\r\n\r\n").encode()
        parts.append(head + data + b"\r\n")
    return b"".join(parts) + f"--{b}--\r\n".encode(), f"multipart/form-data; boundary={b}"


def domain_arg(a):
    d = a.domain or os.environ.get("MAILGUN_DOMAIN")
    if not d: die("no domain: pass --domain or set MAILGUN_DOMAIN")
    return d


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--domain")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("domain")
    s = sub.add_parser("send")
    s.add_argument("--from", dest="from_", required=True); s.add_argument("--to", action="append", required=True)
    s.add_argument("--cc", action="append", default=[]); s.add_argument("--bcc", action="append", default=[])
    s.add_argument("--subject", required=True); s.add_argument("--text"); s.add_argument("--text-file")
    s.add_argument("--html-file"); s.add_argument("--reply-to"); s.add_argument("--attach", action="append", default=[])
    s.add_argument("--tag", action="append", default=[]); s.add_argument("--header", action="append", default=[],
                                                                          help="extra header, 'Name: value'")
    s.add_argument("--test-mode", action="store_true", help="Mailgun accepts but does not deliver")
    s.add_argument("--yes", action="store_true")
    e = sub.add_parser("events"); e.add_argument("--message-id"); e.add_argument("--event")
    e.add_argument("--recipient"); e.add_argument("--limit", type=int, default=25)
    p = sub.add_parser("suppressions"); p.add_argument("table", choices=["bounces", "unsubscribes", "complaints"])
    p.add_argument("address", nargs="?")
    g = sub.add_parser("get"); g.add_argument("path")
    # allow --domain after the subcommand too
    for sp in (s, e, p, sub.choices["domain"], g):
        sp.add_argument("--domain", dest="domain_sub")
    a = ap.parse_args()
    a.domain = getattr(a, "domain_sub", None) or a.domain

    if a.cmd == "get":
        if not a.path.startswith("/"): die("PATH must start with /")
        base = BASES[os.environ["MAILGUN_REGION"].lower()] if os.environ.get("MAILGUN_REGION") else (
            base_for(domain_arg(a)) if (a.domain or os.environ.get("MAILGUN_DOMAIN")) else BASES["us"])
        out(check(*request(base + a.path)))
        return

    dom = domain_arg(a)
    q = urllib.parse.quote(dom)

    if a.cmd == "domain":
        d = check(*request(f"{base_for(dom)}/v3/domains/{q}"))
        dm = d.get("domain", {})
        recs = [{"type": r.get("record_type"), "name": r.get("name"), "valid": r.get("valid")}
                for r in d.get("sending_dns_records", []) + d.get("receiving_dns_records", [])]
        out({"name": dm.get("name"), "state": dm.get("state"), "type": dm.get("type"),
             "spam_action": dm.get("spam_action"), "dns": recs})

    elif a.cmd == "send":
        if not (a.text or a.text_file or a.html_file): die("give --text, --text-file or --html-file")
        text = a.text if a.text is not None else (open(a.text_file).read() if a.text_file else None)
        html = open(a.html_file).read() if a.html_file else None
        fields = [("from", a.from_), ("subject", a.subject)] + [("to", t) for t in a.to] + \
                 [("cc", c) for c in a.cc] + [("bcc", c) for c in a.bcc] + [("o:tag", t) for t in a.tag]
        if text is not None: fields.append(("text", text))
        if html is not None: fields.append(("html", html))
        if a.reply_to: fields.append(("h:Reply-To", a.reply_to))
        for h in a.header:
            name, _, val = h.partition(":")
            fields.append((f"h:{name.strip()}", val.strip()))
        if a.test_mode: fields.append(("o:testmode", "yes"))
        for f in a.attach:
            if not os.path.isfile(f): die(f"no such attachment: {f}")
        preview = {"domain": dom, "from": a.from_, "to": a.to, "cc": a.cc, "bcc": a.bcc, "reply_to": a.reply_to,
                   "subject": a.subject, "text": text, "html": f"<{len(html)} chars from {a.html_file}>" if html else None,
                   "attachments": a.attach, "tags": a.tag, "test_mode": a.test_mode}
        if not a.yes:
            print("DRY RUN, nothing sent:", file=sys.stderr)
            out(preview)
            print("Re-run with --yes after the user approves this exact message.", file=sys.stderr)
            return
        body, ctype = multipart(fields, [("attachment", f) for f in a.attach])
        out(check(*request(f"{base_for(dom)}/v3/{q}/messages", body, {"Content-Type": ctype})))

    elif a.cmd == "events":
        params = {"limit": str(min(a.limit, 300))}
        if a.message_id: params["message-id"] = a.message_id.strip("<>")
        if a.event: params["event"] = a.event
        if a.recipient: params["recipient"] = a.recipient
        d = check(*request(f"{base_for(dom)}/v3/{q}/events?{urllib.parse.urlencode(params)}"))
        rows = []
        for it in d.get("items", []):
            ds = it.get("delivery-status") or {}
            rows.append({"time": it.get("timestamp"), "event": it.get("event"), "recipient": it.get("recipient"),
                         "severity": it.get("severity"), "reason": it.get("reason"),
                         "code": ds.get("code"), "message": (ds.get("message") or ds.get("description") or "")[:200],
                         "message_id": (it.get("message") or {}).get("headers", {}).get("message-id"),
                         "subject": (it.get("message") or {}).get("headers", {}).get("subject")})
        out(rows)

    elif a.cmd == "suppressions":
        path = f"/v3/{q}/{a.table}" + (f"/{urllib.parse.quote(a.address)}" if a.address else "")
        code, d = request(base_for(dom) + path)
        if a.address and code == 404:
            out({"address": a.address, "suppressed": False})
        else:
            out(check(code, d))


if __name__ == "__main__":
    main()
