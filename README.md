# Investor Deal Archetypes

Turns a pitch deck into a one-page PDF carrying **five investor-framed
vignettes** that position the company in familiar deal archetypes — as a CLI
tool or a web service, using Claude for the analysis.

The document does not answer *what does this startup do?* It answers:

> What familiar investment patterns does this opportunity resemble, and why
> might those patterns matter?

Each vignette gives an investor frame, why the company fits it, two or three
deck facts with slide citations, the investment logic if the frame holds, and
the question to validate before relying on it.

The document is defined by a single contract in
[`app/output/document_structure.py`](app/output/document_structure.py). That
module generates the schemas Claude answers against, the layout the renderer
draws, and the human-readable template in
[`templates/DOCUMENT_STRUCTURE.md`](templates/DOCUMENT_STRUCTURE.md). Changing
the document is one edit in one place.

## The rule the whole design serves

**The vignettes are interpretation; the evidence under them is not.** Every
figure, name, status and date must come from the deck. Where a frame rests on
inference the language says so ("The deck suggests…", "If validated…"), and the
vignette is marked low confidence — a red dot on the page and a footer caveat.
A frankly hedged vignette is correct output; a confident one resting on invented
detail is a failure of the whole document.

An archetype is never forced. If the deck cannot support five distinct frames,
the analysis records that rather than inventing a fifth.

## Quick start

```bash
pip install -r requirements.txt
cp .env.example .env          # then paste your key from console.anthropic.com

python main.py deck.pdf                    # -> output/<Company>_vignettes.pdf + .json
python main.py deck.pptx --output ./out
python main.py --template                  # regenerate the structure template
```

Run the web service locally:

```bash
pip install -r requirements-dev.txt
uvicorn web.server:app --reload --port 8000
```

### Branding assets

The favicon set is generated from the official mark:
`python tools/make_favicon.py` derives everything in `web/static/` from
`app/assets/ten_capital_mark.png`, so the artwork lives in one place and the
tab icon cannot drift from the brand.

An earlier version *drew* the mark from vector geometry, because the artwork
was not to hand. It was close but wrong — its teal was `#35BEBB` against the
official `#4FC4D6`, a difference of 59 across the channels and obvious side by
side. A test now asserts the generated icons share the artwork's dominant
colours, which the reconstruction would fail.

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
404s, and that the icons derive from the committed artwork.

Because the source is a 236px raster, `favicon.svg` wraps the artwork rather
than describing it in paths: it exists so every icon has the same shape, not
because it is resolution-independent. 16–192px are downscales; 512px is a mild
upscale Android only uses for a splash screen.

`.railwayignore` excludes `*.png` for screenshots, so it carries explicit
`!web/static/**` and `!app/assets/**` exemptions. The second one matters at
runtime: the DOCX footer loads its logo when the document renders, so without
it the deployed memo silently loses its logo and nothing else breaks — the kind
of failure that only shows up in production.

### The web UI

TEN Capital's design: navy card, tri-colour brand rule, Sora / Inter / JetBrains
Mono. Drag-and-drop upload, a live elapsed timer while Claude works, then a
result panel listing the five archetypes, the count resting on thin evidence,
the cost, and the notification status — with the PDF and analysis JSON as
downloads.

Three facts on the page are rendered from server config rather than written into
the markup: the accepted extensions, the upload ceiling, and the notification
address. A page that offers a format the API rejects — or names an address it
does not send to — is a bug users find before you do, so tests assert all three
stay in sync.

## Email notifications

Every successful generation is emailed to `Info@tencapital.group` with the
one-page PDF attached. The body carries all five vignettes in full - frame, fit,
evidence, logic and key question - so a partner can read the analysis without
opening the attachment.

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

Three passes, in this order for a reason: **facts are established before any
framing is formed from them, and the framing is scored before any of it is
written.** Collapsing this into one prompt is what produces confident prose
resting on invented detail.

```
deck.pdf / .pptx
   |
   |  ingestion/      PyMuPDF + pdfplumber, or python-pptx
   v                  -> normalised Deck: slides, titles, bullets, tables, notes
Deck
   |
   |  A. facts        what the deck says - 20-40 evidence items, each with a
   |                  slide number and a verbatim quote. The source PDF is
   v                  attached here, so charts and image-only slides are read.
CompanyProfile
   |
   |  B. archetypes   8-12 candidate frames, each scored out of 100 on six
   |                  components (evidence 30, relevance 20, distinctiveness 15,
   v                  model fit 15, traction 10, insight 10)
Candidates
   |
   |  selector/       deterministic Python: drops near-duplicates, then takes the
   v                  best frame in each dimension before filling by score
5 archetypes
   |
   |  C. vignettes    the five written up, to the word budgets in the contract
   v
Analysis
   |
   |  validation      citations to non-existent slides dropped, uncited frames
   |                  demoted to low confidence, renamed archetypes restored,
   v                  promotional language flagged
output/               one-page PDF + JSON with facts, candidates and provenance
   |
   |  notifications/  Resend: the vignettes emailed with the PDF attached.
   v                  Non-fatal - a delivery failure is reported, not raised.
Info@tencapital.group
```

Only pass A attaches the PDF; B and C work from the extracted profile and the
deck text, which keeps a run near the cost of a single deep pass (about $0.78 on
a 30-slide deck) rather than tripling it.

### Why the selector is Python, not a fourth prompt

Two reasons. The same candidates always produce the same five, and *distinctness*
is enforced mechanically rather than hoped for. Five frames that all restate the
business model are five ways of saying one thing, so the selector takes the best
candidate in each dimension first - market, business model, defensibility,
growth, strategic - then fills remaining slots by score. Near-duplicates are
caught by label overlap and by resting on the same slides.

### Ingestion

PDF text, titles (largest span in the top third of the page) and chart labels
come from PyMuPDF; tables from pdfplumber. PPTX reads shapes, grouped shapes,
tables, chart categories and speaker notes. A deck with no text layer is
**rejected**, not silently analysed as an empty document.

### Analysis

Three calls to `claude-opus-5` with adaptive thinking, streamed, each
constrained by a schema generated from the document contract. System prompts are
cached across runs.

The API's schema grammar has three limits worth knowing, because the code is
shaped around them and the reasons are easy to lose:

| Limit | Consequence |
|---|---|
| No `minimum`/`maximum`, no `maxItems` | Ranges and caps live in descriptions, enforced in `coerce_payload` and `_post_validate` |
| At most 16 union-typed parameters | Absence is `""`, not `null`; mapped back to `None` on arrival |
| Bounded compiled grammar size | Each pass keeps a small, flat schema - which is also why the work is split into three |

Decks over 4MB are uploaded via the Files API rather than base64-inlined —
inlining a large deck can exhaust memory before the request is even sent.
Uploaded files are deleted after the call.

### Rendering

ReportLab, drawing a header, five numbered vignette cards and a footer. Each card
puts the six parts behind small-caps labels in a left column, so a reader can
scan one part across all five frames without reading the prose.

Every region can measure itself before drawing, so the fitter *measures* rather
than hopes: it walks a bounded ladder of type and spacing scales until the five
fit, and only at the floor does it shorten copy — the spare third evidence bullet
first, then over-long prose — recording each trim in `provenance.truncations`.
**Body text never goes below 7.5pt**, and a two-page result is impossible by
construction.

The label column is measured from the widest label rather than fixed: INVESTMENT
LOGIC letter-spaced is far wider than WHY IT FITS, and a hardcoded column
silently overran it into the body text.

Fonts resolve to Open Sans, then Arial, then DejaVu Sans, then Helvetica (which
needs no font file, so a bare container still renders correctly).

## Output

```
output/
  <Company>_vignettes.pdf
  <Company>_vignettes.json
```

The JSON carries the full audit trail, not just the printed page: the company
fact model with its evidence quotes, **every candidate archetype considered with
its six component scores** - so a reader can see what was rejected and why - the
five written vignettes, the selector's notes, and a provenance block. Its exact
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
python -m pytest          # 155 tests, no API calls
```

Tests use a fake LLM that serves a different canned reply per pass, keyed off the
schema it is handed - which also asserts the three passes run in the right order
with the right schemas. They cover both ingestion formats and their failure
modes, the grounding rules (dropped citations, clamped scores, restored
archetypes, flagged promotional language), selector coverage and de-duplication,
the one-page guarantee under overlong content, the HTTP surface, email delivery,
and that the committed tree can boot on its own.

## Limitations

- **Image-only decks are refused**, not OCR'd. Adding Tesseract would change
  this, at the cost of an unreliable text layer feeding a grounded document.
- **Jobs are in-memory**, so the service is single-replica and a restart loses
  in-flight work.
- **Estimated cost is list-price arithmetic** from token counts, not billed cost.
- **Email requires a verified Resend domain** to reach anything but the Resend
  account owner's address. This is a Resend account setting, not a code change.
- **The five frames are only as good as the deck.** A thin deck yields thin
  vignettes, hedged and marked low confidence. That is the intended behaviour,
  but the document is a reading aid, not a substitute for diligence.
- **Coverage is preferred over raw score.** A deck with two strong frames in one
  dimension will see the weaker dropped in favour of covering another dimension,
  even where it scored higher. The JSON records what was dropped and why.
- The deck text sent in the prompt is capped at 120,000 characters; longer decks
  are truncated, and the truncation is recorded in the JSON.
