# Investor Deal Summary

Turns a pitch deck into a one-page investor summary — as a CLI tool or a web
service — using Claude for the analysis.

The document it produces is defined by a single contract in
[`app/output/document_structure.py`](app/output/document_structure.py). That
module generates the extraction schema Claude answers against, the layout the
renderer draws, and the human-readable template in
[`templates/DOCUMENT_STRUCTURE.md`](templates/DOCUMENT_STRUCTURE.md). Adding a
field is one edit in one place.

## The rule the whole design serves

**A slot the deck does not fill stays empty.** No benchmark, no sector average,
no figure recalled from outside the deck. Absent values print `Not stated` in
grey, carry `confidence: 0.0` and no slide citation, and the footer counts how
many fields fell below 60% confidence. An empty field is a correct answer.

Everything printed is traceable: each value records the slides it came from, a
confidence score, and a note when a figure was derived or when two slides
disagree.

## Quick start

```bash
pip install -r requirements.txt
cp .env.example .env          # then paste your key from console.anthropic.com

python main.py deck.pdf                    # -> output/<Company>_onepager.pdf + .json
python main.py deck.pptx --output ./out
python main.py --template                  # regenerate the structure template
```

Run the web service locally:

```bash
pip install -r requirements-dev.txt
uvicorn web.server:app --reload --port 8000
```

### Branding assets

The favicon is generated, not hand-drawn: `python tools/make_favicon.py` writes
the whole set into `web/static/` from the geometry and brand tokens in that
script — regenerate at any size without hunting for a source file.

| File | Used by |
|---|---|
| `favicon.png` | Anything expecting exactly that name (32x32) |
| `favicon-16x16.png`, `favicon-32x32.png` | What desktop browsers draw in the tab |
| `favicon-192x192.png`, `favicon-512x512.png` | Android home-screen shortcuts |
| `favicon.svg` | Modern browsers — crisp at any size, 662 bytes |
| `favicon.ico` | Older browsers and pinned tabs (16/32/48/64) |
| `apple-touch-icon.png` | iOS home screen, on navy so it isn't composited on black |

Tab icons are transparent so they read on light and dark browser chrome. Tests
assert each PNG is the size its link tag claims, that nothing in the `<head>`
404s, and that the mark's colours still match the page CSS.

`.railwayignore` excludes `*.png`, so it carries an explicit `!web/static/**`
exemption — without it the touch icon would be missing on Railway and nowhere
else.

### The web UI

TEN Capital's design: navy card, tri-colour brand rule, Sora / Inter / JetBrains
Mono. Drag-and-drop upload, a live elapsed timer while Claude works, then a
result panel with the field count, the low-confidence count, the cost, and the
notification status — with the PDF and analysis JSON as downloads.

Three facts on the page are rendered from server config rather than written into
the markup: the accepted extensions, the upload ceiling, and the notification
address. A page that offers a format the API rejects — or names an address it
does not send to — is a bug users find before you do, so tests assert all three
stay in sync.

## Email notifications

Every successful generation is emailed to `Info@tencapital.group` with the
one-page PDF attached. The body carries the headline deal terms, how many
fields were populated, how many fell below 60% confidence, and the three
assessment lists (strengths, risks, requests from founder).

Set `RESEND_API_KEY` to turn it on. Without it the app generates normally and
simply does not email.

> **Before this reaches `Info@`, verify the domain.** Until `tencapital.group`
> is verified at [resend.com/domains](https://resend.com/domains), Resend's
> shared sender (`onboarding@resend.dev`) delivers **only to the Resend account
> owner's own address** and rejects everything else with a 403. Verify the
> domain, then set `RESEND_FROM` to an address on it, e.g.
> `TEN Capital <deals@tencapital.group>`.

**Email never breaks a generation.** A missing key, bad address, unverified
domain, outage or timeout is reported — in the CLI summary, in the web result
panel, and in `/health` — while the PDF and JSON remain on disk and
downloadable. Delivery is attempted last, after the artefacts are written.

```bash
python main.py deck.pdf --no-email               # suppress it for one run
python main.py deck.pdf --email-to me@corp.com   # send somewhere else
```

## Deploying to Railway

```bash
railway init
railway up
```

Then, in the service's **Variables** tab, set:

| Variable | Value |
|---|---|
| `ANTHROPIC_API_KEY` | your key from the Claude Console |
| `RESEND_API_KEY` | your key from the Resend dashboard |
| `RESEND_FROM` | an address on your verified domain |
| `REPORT_EMAIL_TO` | `Info@tencapital.group` (the default) |

Only `ANTHROPIC_API_KEY` is required; the other three enable email.

`railway.json` supplies the start command, health check (`/health`) and restart
policy; `.python-version` and `requirements.txt` are what Nixpacks builds from.

**Never commit the keys.** `.env` is listed in both `.gitignore` and
`.railwayignore`, so the deployed container gets its keys from Railway's
variables and never from the repo. If a key has been pasted anywhere shared,
rotate it — in the Claude Console, and at resend.com/api-keys.

Two deployment notes:

- **Single replica.** Jobs are held in memory, so `railway.json` pins
  `numReplicas: 1`. Multiple replicas would route a status poll to a container
  that never saw the upload. Moving jobs to Redis or Postgres is the change
  that lifts this.
- **Legacy `.ppt`.** Converting the old binary PowerPoint format needs
  LibreOffice, which adds roughly 1GB to the image, so it is not installed.
  `.pdf` and `.pptx` work; a `.ppt` upload fails with a message telling the user
  to re-save it. To enable it, uncomment the `aptPkgs` lines in `nixpacks.toml`.

## How it works

```
deck.pdf / .pptx
   |
   |  ingestion/      PyMuPDF + pdfplumber, or python-pptx
   v                  -> normalised Deck: slides, titles, bullets, tables, notes, metrics
Deck
   |
   |  analysis/       one schema-constrained call to Claude, with the source PDF
   v                  attached so charts and image-only slides are read too
Document              30 slots, each with value + confidence + source slides + note
   |
   |  post-validation drops citations to slides that do not exist, demotes
   |                  uncited values, enforces item caps and enum vocabularies
   v
output/               one-page PDF + JSON with full provenance
   |
   |  notifications/  Resend: the summary emailed with the PDF attached.
   v                  Non-fatal - a delivery failure is reported, not raised.
Info@tencapital.group
```

### Ingestion

PDF text, titles (largest span in the top third of the page) and chart labels
come from PyMuPDF; tables from pdfplumber. PPTX reads shapes, grouped shapes,
tables, chart categories and speaker notes. A deck with no text layer is
**rejected**, not silently analysed as an empty document.

### Analysis

One call to `claude-opus-5` with adaptive thinking, streamed, constrained by a
JSON schema generated from the document contract. The system prompt is cached
across runs.

The API's schema grammar has three limits worth knowing, because the code is
shaped around them and the reasons are easy to lose:

| Limit | Consequence |
|---|---|
| No `minimum`/`maximum`, no `maxItems` | Ranges and caps live in descriptions, enforced in `coerce_payload` and `_post_validate` |
| At most 16 union-typed parameters | Absence is `""`, not `null`; mapped back to `None` on arrival |
| Bounded compiled grammar size | The reply is flat values plus **one** repeated evidence record, reassembled by `merge_reply` |

Decks over 4MB are uploaded via the Files API rather than base64-inlined —
inlining a large deck can exhaust memory before the request is even sent.
Uploaded files are deleted after the call.

### Rendering

ReportLab, drawing onto a fixed grid: identity header, five-cell deal strip, two
body columns, a three-column assessment band, footer. Every region can measure
itself before drawing, so the fitter *measures* rather than hopes: it walks a
bounded ladder of type and spacing scales until the content fits, and only if it
reaches the floor does it trim content — lowest-value first, and the trim is
recorded in `provenance.truncations`. **Body text never goes below 7.5pt**, and a
two-page result is impossible by construction.

Fonts resolve to Open Sans, then Arial, then DejaVu Sans, then Helvetica (which
needs no font file, so a bare container still renders correctly).

## Output

```
output/
  <Company>_onepager.pdf
  <Company>_onepager.json
```

The JSON carries every slot in its evidence envelope plus a provenance block
(model, token counts, estimated cost, ingest warnings, truncations). Its exact
shape is documented in `templates/DOCUMENT_STRUCTURE.md`.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `ANTHROPIC_API_KEY` | — | Required |
| `ONEPAGER_MODEL` | `claude-opus-5` | Model id |
| `ONEPAGER_EFFORT` | `high` | `low` … `max` |
| `ONEPAGER_ATTACH_PDF` | `1` | Attach the source PDF so charts are read |
| `ONEPAGER_TIMEOUT` | `600` | Seconds per request |
| `ONEPAGER_LOG_LEVEL` | `INFO` | Logging verbosity |
| `RESEND_API_KEY` | — | Enables email; absent means no email |
| `REPORT_EMAIL_TO` | `Info@tencapital.group` | Recipient(s), comma separated |
| `RESEND_FROM` | `TEN Capital <onboarding@resend.dev>` | Use a verified domain in production |
| `RESEND_REPLY_TO` | — | Optional reply-to |
| `REPORT_EMAIL_ATTACH_JSON` | `0` | `1` also attaches the analysis JSON |
| `REPORT_EMAIL_ENABLED` | `1` | `0` disables email entirely |

## Tests

```bash
python -m pytest          # 107 tests, no API calls
```

Tests use a fake LLM returning canned replies in the real wire shape, so the
suite is free and offline. They cover both ingestion formats and their failure
modes, the grounding rules (absence, bad citations, item caps, out-of-vocabulary
enums), the one-page guarantee under overlong content, the HTTP surface, and
email delivery (content, attachments, and every failure mode).

## Limitations

- **Image-only decks are refused**, not OCR'd. Adding Tesseract would change
  this, at the cost of an unreliable text layer feeding a grounded document.
- **Jobs are in-memory**, so the service is single-replica and a restart loses
  in-flight work.
- **Estimated cost is list-price arithmetic** from token counts, not billed cost.
- **Email requires a verified Resend domain** to reach anything but the Resend
  account owner's address. This is a Resend account setting, not a code change.
- **One analysis pass.** The assessment band (strengths, risks, requests) is
  generated in the same call as the extraction it rests on. Splitting it into a
  second pass would let the judgement be formed strictly after the facts, at
  roughly double the input tokens.
- The deck text sent in the prompt is capped at 120,000 characters; longer decks
  are truncated, and the truncation is recorded in the JSON.
