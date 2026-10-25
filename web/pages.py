"""The single page the service serves.

The visual design - navy card, tri-colour brand rule, Sora/Inter/JetBrains Mono
- is TEN Capital's. What is added here is the working half: drag-and-drop, the
upload-poll-download cycle against the job API, and result and error states in
the same visual language.

Three facts on the page are rendered from server configuration rather than
written into the markup - the accepted extensions, the upload ceiling, and the
notification address. A page that advertises a format the API rejects, or an
address it does not send to, is a bug that only shows up in front of a user.

The template is plain text with ``__TOKEN__`` placeholders rather than an
f-string: the CSS and JS are full of braces, and doubling every one of them to
survive ``format`` is a reliable way to introduce a typo nobody notices.
"""

from __future__ import annotations

import html
from typing import Optional

from app.config import SUPPORTED_SUFFIXES, EmailSettings


def page_html(
    configured: bool = True,
    *,
    max_upload_mb: int = 32,
    email: Optional[EmailSettings] = None,
) -> str:
    email = email if email is not None else EmailSettings.from_env()

    accept = ",".join(SUPPORTED_SUFFIXES)
    pretty = " &middot; ".join(f"<b>{html.escape(s)}</b>" for s in SUPPORTED_SUFFIXES)

    if email.enabled and email.available and email.default_to:
        disclosure = (
            "The uploaded file is processed on the server and a copy of every "
            f"generated one-pager is emailed to <code>{html.escape(email.default_to)}</code>."
        )
    else:
        disclosure = (
            "The uploaded file is processed on the server. Email delivery is not "
            "configured, so one-pagers are available here as downloads only."
        )

    warning = (
        ""
        if configured
        else (
            '<div class="notice">No <code>ANTHROPIC_API_KEY</code> is configured on '
            "this service. Set it in the Railway service variables and redeploy.</div>"
        )
    )

    return (
        _TEMPLATE.replace("__ACCEPT__", accept)
        .replace("__FORMATS__", pretty)
        .replace("__MAXMB__", str(max_upload_mb))
        .replace("__DISCLOSURE__", disclosure)
        .replace("__WARNING__", warning)
    )


_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>TEN Capital Network - Deck to One-Pager</title>
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="theme-color" content="#0B1526">
<link rel="icon" type="image/png" sizes="32x32" href="/static/favicon-32x32.png">
<link rel="icon" type="image/png" sizes="16x16" href="/static/favicon-16x16.png">
<link rel="icon" type="image/png" sizes="192x192" href="/static/favicon-192x192.png">
<link rel="icon" type="image/svg+xml" href="/static/favicon.svg">
<link rel="icon" href="/static/favicon.ico" sizes="16x16 32x32 48x48">
<link rel="apple-touch-icon" href="/static/apple-touch-icon.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Sora:wght@400;600;700;800&family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>
  :root{
    --navy-950: #0B1526;
    --navy-900: #101E33;
    --navy-800: #16283F;
    --navy-700: #1E354F;
    --coral: #EE5A4E;
    --coral-soft: #F0776C;
    --amber: #F3A22A;
    --teal: #35BEBB;
    --ink-100: #F3F6FA;
    --ink-300: #C4D0E0;
    --ink-500: #7E90A8;
    --ink-600: #5C6E86;
  }

  *{ box-sizing: border-box; }

  html, body{
    margin:0;
    padding:0;
    background: var(--navy-950);
    color: var(--ink-100);
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif;
    min-height: 100vh;
  }

  body{
    display:flex;
    align-items:center;
    justify-content:center;
    padding: 48px 20px;
    position:relative;
    overflow-x:hidden;
  }

  /* ambient tri-color glow, echoing the logo's three figures */
  body::before{
    content:"";
    position:fixed;
    inset:0;
    background:
      radial-gradient(480px 380px at 14% 8%, rgba(238,90,78,0.16), transparent 60%),
      radial-gradient(480px 380px at 86% 6%, rgba(243,162,42,0.13), transparent 60%),
      radial-gradient(560px 420px at 50% 100%, rgba(53,190,187,0.14), transparent 60%);
    pointer-events:none;
    z-index:0;
  }

  .stage{
    position:relative;
    z-index:1;
    width:100%;
    max-width: 620px;
  }

  /* brand lockup */
  .brand{
    display:flex;
    align-items:center;
    gap:12px;
    margin-bottom: 28px;
    padding-left: 4px;
  }

  .brand-mark{ width:34px; height:34px; flex-shrink:0; }

  .brand-word{
    font-family:'Sora', sans-serif;
    font-weight:800;
    font-size:15px;
    letter-spacing:0.04em;
    line-height:1.15;
    color: var(--ink-100);
    text-transform:uppercase;
  }
  .brand-word span{
    display:block;
    font-weight:600;
    font-size:10px;
    letter-spacing:0.22em;
    color: var(--ink-500);
    margin-top:2px;
  }

  .card{
    background: linear-gradient(180deg, var(--navy-900) 0%, var(--navy-800) 100%);
    border: 1px solid var(--navy-700);
    border-radius: 20px;
    padding: 44px 44px 36px;
    box-shadow:
      0 30px 60px -20px rgba(0,0,0,0.55),
      inset 0 1px 0 rgba(255,255,255,0.03);
    position:relative;
    overflow:hidden;
  }

  .card::after{
    content:"";
    position:absolute;
    top:0; left:44px; right:44px;
    height:2px;
    background: linear-gradient(90deg, var(--coral), var(--amber), var(--teal));
    border-radius: 2px;
  }

  .eyebrow{
    display:flex;
    align-items:center;
    gap:8px;
    font-family:'JetBrains Mono', ui-monospace, monospace;
    font-size:11px;
    letter-spacing:0.14em;
    text-transform:uppercase;
    color: var(--teal);
    margin-bottom:14px;
  }
  .eyebrow::before{
    content:"";
    width:6px; height:6px;
    border-radius:50%;
    background: var(--teal);
    box-shadow: 0 0 0 3px rgba(53,190,187,0.18);
  }

  h1{
    font-family:'Sora', sans-serif;
    font-size: 28px;
    font-weight:700;
    line-height:1.25;
    margin: 0 0 12px;
    letter-spacing:-0.01em;
  }
  h1 .arrow{ color: var(--ink-500); font-weight:400; margin: 0 4px; }
  h1 .to{
    background: linear-gradient(90deg, var(--coral-soft), var(--amber));
    -webkit-background-clip: text;
    background-clip: text;
    color: transparent;
  }

  .lede{
    color: var(--ink-300);
    font-size:15px;
    line-height:1.6;
    margin: 0 0 32px;
    max-width: 46ch;
  }

  .notice{
    margin: 0 0 22px;
    padding: 12px 14px;
    border-radius: 10px;
    border: 1px solid rgba(238,90,78,0.35);
    background: rgba(238,90,78,0.08);
    color: var(--coral-soft);
    font-size: 13px;
    line-height: 1.55;
  }
  .notice code{ font-family:'JetBrains Mono', ui-monospace, monospace; font-size:12px; }

  /* dropzone */
  .dropzone{
    display:block;
    border: 1.5px dashed var(--navy-700);
    border-radius: 14px;
    padding: 38px 24px;
    text-align:center;
    cursor:pointer;
    background: rgba(255,255,255,0.015);
    transition: border-color .18s ease, background .18s ease, transform .18s ease;
  }
  .dropzone:hover, .dropzone.over{
    border-color: var(--teal);
    background: rgba(53,190,187,0.05);
  }
  .dropzone:focus-within{
    border-color: var(--teal);
    box-shadow: 0 0 0 3px rgba(53,190,187,0.18);
  }
  .dropzone:active{ transform: scale(0.997); }
  .dropzone.loaded{ border-style: solid; border-color: var(--teal); }

  .dropzone-icon{
    width:38px; height:38px;
    margin: 0 auto 14px;
    border-radius: 10px;
    background: linear-gradient(135deg, rgba(238,90,78,0.16), rgba(243,162,42,0.16));
    border: 1px solid var(--navy-700);
    display:flex;
    align-items:center;
    justify-content:center;
  }
  .dropzone-icon svg{ width:18px; height:18px; }

  .dropzone-title{
    font-size:15px;
    font-weight:600;
    color: var(--ink-100);
    margin-bottom:6px;
    word-break: break-word;
  }
  .dropzone-sub{
    font-family:'JetBrains Mono', ui-monospace, monospace;
    font-size:11.5px;
    color: var(--ink-500);
    letter-spacing:0.01em;
  }
  .dropzone-sub b{ color: var(--ink-300); font-weight:500; }

  .file-input{
    position:absolute;
    width:1px; height:1px;
    opacity:0;
    pointer-events:none;
  }

  /* CTA */
  .cta{
    width:100%;
    margin-top: 22px;
    padding: 16px 20px;
    border: none;
    border-radius: 12px;
    background: linear-gradient(90deg, var(--coral) 0%, var(--coral-soft) 45%, var(--amber) 100%);
    color: #17130E;
    font-family:'Sora', sans-serif;
    font-weight:700;
    font-size:15px;
    letter-spacing:0.01em;
    cursor:pointer;
    transition: filter .15s ease, transform .15s ease;
    box-shadow: 0 10px 24px -10px rgba(238,90,78,0.45);
  }
  .cta:hover:not(:disabled){ filter: brightness(1.06); transform: translateY(-1px); }
  .cta:active:not(:disabled){ transform: translateY(0); }
  .cta:disabled{
    background: var(--navy-700);
    color: var(--ink-600);
    cursor:not-allowed;
    box-shadow:none;
  }

  /* progress + results */
  .panel{ margin-top: 22px; }
  .panel:empty{ margin-top:0; }

  .working{
    display:flex;
    align-items:center;
    gap:12px;
    padding: 16px 18px;
    border-radius: 12px;
    border: 1px solid var(--navy-700);
    background: rgba(53,190,187,0.05);
  }
  .spinner{
    width:16px; height:16px;
    flex-shrink:0;
    border-radius:50%;
    border:2px solid rgba(53,190,187,0.25);
    border-top-color: var(--teal);
    animation: spin .8s linear infinite;
  }
  @keyframes spin{ to{ transform: rotate(360deg); } }
  .working-text{ font-size:14px; color: var(--ink-300); }
  .working-text b{ color: var(--ink-100); font-weight:600; }
  .elapsed{
    margin-left:auto;
    font-family:'JetBrains Mono', ui-monospace, monospace;
    font-size:12px;
    color: var(--ink-500);
  }

  .result-head{
    font-family:'Sora', sans-serif;
    font-size:17px;
    font-weight:700;
    margin: 0 0 14px;
    color: var(--ink-100);
  }
  .rows{ border-top:1px solid var(--navy-700); }
  .row{
    display:flex;
    justify-content:space-between;
    align-items:baseline;
    gap:16px;
    padding: 9px 0;
    border-bottom: 1px solid var(--navy-700);
    font-size:13px;
  }
  .row dt{ color: var(--ink-500); margin:0; }
  .row dd{
    margin:0;
    font-family:'JetBrains Mono', ui-monospace, monospace;
    font-size:12.5px;
    color: var(--ink-100);
    text-align:right;
  }
  .row dd.warn{ color: var(--amber); }
  .row dd.bad{ color: var(--coral-soft); }
  .row dd.good{ color: var(--teal); }

  .links{ display:flex; gap:10px; margin-top:18px; }
  .links a{
    flex:1;
    text-align:center;
    padding: 13px 12px;
    border-radius: 11px;
    text-decoration:none;
    font-family:'Sora', sans-serif;
    font-weight:600;
    font-size:13.5px;
    transition: filter .15s ease, transform .15s ease, background .15s ease;
  }
  .links a:hover{ transform: translateY(-1px); }
  .links a.primary{
    background: linear-gradient(90deg, var(--coral) 0%, var(--coral-soft) 45%, var(--amber) 100%);
    color:#17130E;
    box-shadow: 0 10px 24px -12px rgba(238,90,78,0.45);
  }
  .links a.ghost{
    border:1px solid var(--navy-700);
    color: var(--ink-300);
    background: rgba(255,255,255,0.02);
  }
  .links a.ghost:hover{ border-color: var(--teal); color: var(--ink-100); }

  .again{
    display:block;
    width:100%;
    margin-top:12px;
    padding:11px;
    border:none;
    border-radius:11px;
    background:transparent;
    color: var(--ink-500);
    font-family:'Inter', sans-serif;
    font-size:13px;
    cursor:pointer;
  }
  .again:hover{ color: var(--ink-300); }

  .error{
    padding: 16px 18px;
    border-radius: 12px;
    border: 1px solid rgba(238,90,78,0.35);
    background: rgba(238,90,78,0.08);
    color: var(--coral-soft);
    font-size:13.5px;
    line-height:1.6;
  }
  .error b{ display:block; margin-bottom:4px; color: var(--ink-100); font-weight:600; }

  /* footnote / disclosure */
  .disclosure{
    margin-top: 22px;
    padding-top: 18px;
    border-top: 1px solid var(--navy-700);
    font-size: 12px;
    line-height:1.6;
    color: var(--ink-500);
  }
  .disclosure code{
    font-family:'JetBrains Mono', ui-monospace, monospace;
    background: var(--navy-950);
    border: 1px solid var(--navy-700);
    color: var(--ink-300);
    padding: 2px 6px;
    border-radius: 5px;
    font-size: 11.5px;
  }

  footer{
    text-align:center;
    margin-top: 22px;
    font-family:'JetBrains Mono', ui-monospace, monospace;
    font-size: 11px;
    letter-spacing:0.08em;
    color: var(--ink-600);
    text-transform:uppercase;
  }

  .hidden{ display:none !important; }

  .sr-only{
    position:absolute; width:1px; height:1px;
    padding:0; margin:-1px; overflow:hidden;
    clip:rect(0,0,0,0); white-space:nowrap; border:0;
  }

  @media (max-width: 480px){
    .card{ padding: 32px 24px 28px; }
    .card::after{ left:24px; right:24px; }
    h1{ font-size:23px; }
    .links{ flex-direction:column; }
  }

  @media (prefers-reduced-motion: reduce){
    *{ animation-duration:.01ms !important; transition-duration:.01ms !important; }
  }
</style>
</head>
<body>

<div class="stage">

  <div class="brand">
    <svg class="brand-mark" viewBox="0 0 100 100" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
      <path d="M50 6 C64 6 74 16 74 16" stroke="var(--amber)" stroke-width="11" stroke-linecap="round" fill="none"/>
      <path d="M76 66 C76 82 63 92 63 92" stroke="var(--teal)" stroke-width="11" stroke-linecap="round" fill="none"/>
      <path d="M24 66 C24 82 37 92 37 92" stroke="var(--coral)" stroke-width="11" stroke-linecap="round" fill="none" transform="rotate(180 50 79)"/>
      <circle cx="50" cy="20" r="11" fill="var(--amber)"/>
      <circle cx="78" cy="68" r="11" fill="var(--teal)"/>
      <circle cx="22" cy="68" r="11" fill="var(--coral)"/>
    </svg>
    <div class="brand-word">Ten Capital<span>Network</span></div>
  </div>

  <div class="card">
    <div class="eyebrow">Investor-Framed Vignettes</div>
    <h1>Pitch Deck<span class="arrow">&rarr;</span><span class="to">Investor One&#8209;Pager</span></h1>
    <p class="lede">Upload a pitch deck and get a single-page PDF of five
       investor-framed vignettes, positioning the company in familiar deal
       archetypes. Every frame is grounded in the deck and cites its slides.</p>

    __WARNING__

    <form id="form">
      <label class="dropzone" id="drop" for="deck-upload">
        <div class="dropzone-icon">
          <svg viewBox="0 0 24 24" fill="none" stroke="var(--ink-100)" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M14 3v4a1 1 0 0 0 1 1h4"/>
            <path d="M17 21H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h7l5 5v11a2 2 0 0 1-2 2Z"/>
          </svg>
        </div>
        <div class="dropzone-title" id="drop-title">Click to choose a deck</div>
        <div class="dropzone-sub" id="drop-sub">__FORMATS__ &nbsp;&middot;&nbsp; up to __MAXMB__&nbsp;MB</div>
        <input class="file-input" type="file" id="deck-upload" name="deck" accept="__ACCEPT__" required>
      </label>

      <button class="cta" type="submit" id="go" disabled>Generate one-pager PDF</button>
    </form>

    <div class="panel" id="panel" role="status" aria-live="polite"></div>

    <div class="disclosure">__DISCLOSURE__</div>
  </div>

  <footer>Powered by TEN Capital Network</footer>

</div>

<script>
(function () {
  var form  = document.getElementById('form');
  var input = document.getElementById('deck-upload');
  var drop  = document.getElementById('drop');
  var title = document.getElementById('drop-title');
  var sub   = document.getElementById('drop-sub');
  var go    = document.getElementById('go');
  var panel = document.getElementById('panel');

  var DEFAULT_TITLE = title.textContent;
  var DEFAULT_SUB   = sub.innerHTML;
  var poll = null;

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' }[c];
    });
  }

  function bytes(n) {
    return n < 1048576 ? (n / 1024).toFixed(0) + ' KB'
                       : (n / 1048576).toFixed(1) + ' MB';
  }

  function choose(file) {
    if (!file) return;
    title.textContent = file.name;
    sub.innerHTML = bytes(file.size) + ' &nbsp;&middot;&nbsp; ready to analyse';
    drop.classList.add('loaded');
    go.disabled = false;
    panel.innerHTML = '';
  }

  function reset() {
    if (poll) { clearInterval(poll); poll = null; }
    form.classList.remove('hidden');
    form.reset();
    title.textContent = DEFAULT_TITLE;
    sub.innerHTML = DEFAULT_SUB;
    drop.classList.remove('loaded');
    go.disabled = true;
    panel.innerHTML = '';
  }

  input.addEventListener('change', function () { choose(input.files[0]); });

  ['dragenter', 'dragover'].forEach(function (evt) {
    drop.addEventListener(evt, function (e) {
      e.preventDefault();
      drop.classList.add('over');
    });
  });
  ['dragleave', 'dragend', 'drop'].forEach(function (evt) {
    drop.addEventListener(evt, function () { drop.classList.remove('over'); });
  });
  drop.addEventListener('drop', function (e) {
    e.preventDefault();
    if (e.dataTransfer && e.dataTransfer.files.length) {
      input.files = e.dataTransfer.files;
      choose(input.files[0]);
    }
  });

  function working(message, started) {
    var secs = started ? Math.round((Date.now() - started) / 1000) : 0;
    panel.innerHTML =
      '<div class="working">' +
        '<div class="spinner"></div>' +
        '<div class="working-text">' + message + '</div>' +
        (started ? '<div class="elapsed">' + secs + 's</div>' : '') +
      '</div>';
  }

  function failed(message) {
    form.classList.add('hidden');
    panel.innerHTML =
      '<div class="error"><b>That did not work</b>' + esc(message) + '</div>' +
      '<button class="again" type="button" id="again">Try another deck</button>';
    document.getElementById('again').addEventListener('click', reset);
  }

  function row(label, value, tone) {
    return '<div class="row"><dt>' + esc(label) + '</dt>' +
           '<dd' + (tone ? ' class="' + tone + '"' : '') + '>' + esc(value) + '</dd></div>';
  }

  function archetypeList(names) {
    if (!names || !names.length) return '';
    return '<ol style="margin:14px 0 0;padding-left:20px;font-size:13px;' +
           'color:var(--ink-300);line-height:1.7">' +
           names.map(function (n) { return '<li>' + esc(n) + '</li>'; }).join('') +
           '</ol>';
  }

  function done(s) {
    form.classList.add('hidden');
    var emailTone = /^Emailed/.test(s.email || '') ? 'good'
                  : /failed/i.test(s.email || '')  ? 'bad' : 'warn';
    panel.innerHTML =
      '<p class="result-head">' + esc(s.company || 'One-pager ready') + '</p>' +
      archetypeList(s.archetypes) +
      '<dl class="rows" style="margin-top:14px">' +
        row('Frames', s.slots || '-', 'good') +
        row('Thinly evidenced', s.flagged, s.flagged > 0 ? 'warn' : 'good') +
        row('Estimated cost', '$' + s.cost) +
        row('Notification', s.email || 'not configured', emailTone) +
      '</dl>' +
      '<div class="links">' +
        '<a class="primary" href="/jobs/' + encodeURIComponent(s.id) + '/docx">Download DOCX</a>' +
        '<a class="ghost" href="/jobs/' + encodeURIComponent(s.id) + '/json">Analysis JSON</a>' +
      '</div>' +
      '<button class="again" type="button" id="again">Analyse another deck</button>';
    document.getElementById('again').addEventListener('click', reset);
  }

  form.addEventListener('submit', function (e) {
    e.preventDefault();
    if (!input.files.length) return;

    go.disabled = true;
    working('<b>Uploading</b> the deck&hellip;');

    var body = new FormData();
    body.append('deck', input.files[0]);

    fetch('/analyze', { method: 'POST', body: body })
      .then(function (res) {
        return res.json().then(function (data) {
          if (!res.ok) throw new Error(data.detail || 'Upload failed.');
          return data;
        });
      })
      .then(function (job) {
        var started = Date.now();
        working('<b>Analysing</b> the deck&hellip; this takes a minute or two.', started);

        poll = setInterval(function () {
          fetch('/jobs/' + encodeURIComponent(job.id))
            .then(function (r) { return r.json(); })
            .then(function (s) {
              if (s.status === 'queued' || s.status === 'running') {
                working('<b>Analysing</b> the deck&hellip; this takes a minute or two.', started);
                return;
              }
              clearInterval(poll);
              poll = null;
              go.disabled = false;
              if (s.status === 'error') { failed(s.message); } else { done(s); }
            })
            .catch(function () { /* a dropped poll is harmless; the next one retries */ });
        }, 2000);
      })
      .catch(function (err) {
        go.disabled = false;
        failed(err.message);
      });
  });
})();
</script>

</body>
</html>
"""
