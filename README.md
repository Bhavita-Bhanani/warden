# Warden

**Encrypted change-intelligence for the pages that matter.**

Warden watches a list of public web pages, keeps an encrypted local history
of what they said, and tells you — in plain English — what actually changed
and whether it's worth your attention. It combines three things on purpose:

- **Scraping** — fetches and extracts the text you care about from a page
- **Encryption** — every snapshot is stored on disk encrypted, never in plaintext
- **AI** — reads the diff and writes a one-line human summary with a severity
  rating, with a transparent non-AI fallback if you don't configure a key

Built for things like: watching a vendor's status/pricing/terms page, a
competitor's public changelog, or a security advisory feed — anywhere you'd
otherwise have to remember to check back manually.

## Why it's built this way

- **Nothing leaves your machine except the page fetch itself.** Snapshots,
  diffs, and history are encrypted at rest with a key derived from your own
  passphrase (PBKDF2-HMAC-SHA256 → Fernet/AES). Lose the passphrase, lose
  the history — there's no backdoor.
- **It respects `robots.txt` by default.** Warden checks before fetching and
  skips (with a clear message) anything disallowed, unless you explicitly
  pass `--ignore-robots` because you have permission to do otherwise.
- **It never pretends to be more certain than it is.** If you haven't set
  up an API key, it tells you it's using a heuristic, not an AI opinion
  dressed up as one.

## Use it responsibly

Warden is built for monitoring pages **you're authorized to monitor** — your
own properties, a vendor's public docs, public advisories, a competitor's
already-public marketing pages. It is not built for, and shouldn't be used
for: scraping personal data, bypassing logins/paywalls/CAPTCHAs, or
monitoring anything behind authentication you don't have a right to access.
When in doubt, check the site's terms of service first.

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env        # then fill in WARDEN_PASSPHRASE (and optionally ANTHROPIC_API_KEY)
python -m warden init       # writes a starter config.yaml
```

Edit `config.yaml` with the pages you want to watch — see
`config.example.yaml` for the format.

## Usage

```bash
python -m warden run               # fetch every target, diff, report
python -m warden list               # show what's currently configured
python -m warden run --ignore-robots   # only with explicit permission
```

Example output:

```
Target                      Status     Severity      Summary
Example: pricing page       changed    SIGNIFICANT   Monthly price moved from $10 to $25.
Example: status page        no change  —             —
Example: security advisories changed    NOTABLE       New advisory added about a minor API issue.
```

## Project layout

```
warden/
├── warden/
│   ├── scraper.py    # fetch + extract, robots.txt-aware, retries with backoff
│   ├── crypto.py      # passphrase → key derivation, encrypt/decrypt
│   ├── storage.py     # encrypted snapshot read/write + diffing
│   ├── ai.py           # Claude-based change assessment, heuristic fallback
│   └── cli.py           # the command-line interface
├── tests/                 # unit tests, no network required
├── config.example.yaml
├── .env.example
└── requirements.txt
```

## Running tests

```bash
pytest
```

All tests run offline — they exercise encryption and diffing logic directly,
with no real network calls.

## Extending it

A few natural next steps if you want to take this further: a `--schedule`
flag that runs continuously via `cron`/`systemd`, an email or Slack webhook
on `SIGNIFICANT` changes, or swapping the heuristic fallback for a local
model if you'd rather not depend on an external API at all. The module
boundaries (`scraper` / `storage` / `ai`) were kept deliberately separate so
any one of them can be swapped without touching the others.
