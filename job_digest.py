"""Job digest.

Collects jobs from Madgex job-board RSS feeds, scores them against the profile in
profile.toml and renders the matching ones. Standard library only.

Modes (first argument)
  local    write local_digest.html and open it in a browser when there are new jobs (for a PC task scheduler)
  page     write DIGEST.md and docs/index.html (for GitHub Actions / GitHub Pages)
  mail     mail only the new jobs (needs SMTP_USER, SMTP_PASS, MAIL_TO; optional SMTP_HOST/SMTP_PORT)
  preview  change no state file; write preview.html and print the list to stdout (for testing)
"""
import html
import json
import os
import re
import smtplib
import sys
if sys.version_info < (3, 11):
    sys.exit(f"job-digest needs Python 3.11+ (found {sys.version_info[0]}.{sys.version_info[1]})")
import tomllib
import traceback
import urllib.parse
import urllib.request
import webbrowser
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.mime.text import MIMEText
from email.utils import parsedate_to_datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
LEGACY_HOST = "careers.insidehighered.com"  # its job keys stay bare ids so existing seen.json files stay valid

LABELS = {
    "en": {
        "digest": "Job digest",
        "preview": "Job digest (preview)",
        "when": "%b %d %H:%M",
        "score": "score", "posted": "posted", "closes": "closes",
        "why": "Why it matched",
        "none": "No jobs match your criteria.",
        "matches": "{n} matching jobs",
        "new_count": "{n} new in the last {h} h",
        "updated": "Updated",
        "source": "Source: {src} RSS ({q} queries)",
        "local_title": "{digest} · {when} · {fresh} new / {n} matching",
        "page_title": "{digest} · updated {when} · {n} matching ({new} new)",
        "mail_subject": "[Jobs] {n} new · {when}",
        "mail_title": "{n} new jobs",
    },
    "ko": {
        "digest": "공고 다이제스트",
        "preview": "공고 다이제스트 (미리보기)",
        "when": "%m/%d %H시",
        "score": "점수", "posted": "게시", "closes": "마감",
        "why": "맞는 이유",
        "none": "조건에 맞는 공고 없음",
        "matches": "조건에 맞는 공고 {n}건",
        "new_count": "최근 {h}시간 새 공고 {n}건",
        "updated": "마지막 갱신",
        "source": "출처: {src} RSS (검색어 {q}개)",
        "local_title": "{digest} · {when} · 새 공고 {fresh}건 / 맞는 공고 {n}건",
        "page_title": "{digest} · {when} 갱신 · 맞는 공고 {n}건 (NEW {new}건)",
        "mail_subject": "[공고] 새 공고 {n}건 · {when}",
        "mail_title": "새 공고 {n}건",
    },
}


# ---------- profile ----------

def term_regex(term):
    """One profile term -> regex source. 'plant' also matches plurals; a trailing/leading * allows any ending/beginning.
    A short all-caps term (AI, QTL, US, C++) matches case-sensitively and without the plural rule."""
    t = term.strip()
    plain = t.strip("*").strip()
    core = re.escape(plain)
    short_caps = len(plain) <= 4 and plain == plain.upper()
    head = r"\w*" if t.startswith("*") else r"(?<!\w)"
    tail = r"\w*" if t.endswith("*") else (r"(?!\w)" if short_caps else r"(?:s|es)?(?!\w)")
    return f"(?-i:{head}{core}{tail})" if short_caps else head + core + tail


def words(text):
    """Comma-separated terms -> one compiled, case-insensitive regex (terms OR-ed)."""
    terms = [t for t in str(text).split(",") if t.strip("* ")]
    return re.compile("|".join(term_regex(t) for t in terms), re.I) if terms else None


def table(d):
    """{label: [points, "words"]} -> [(label, points, regex)]"""
    out = []
    for label, v in d.items():
        if not (isinstance(v, list) and len(v) == 2 and isinstance(v[0], (int, float)) and isinstance(v[1], str)):
            sys.exit(f'[error] profile.toml: {label!r} must look like [points, "word, word"] (got {v!r})')
        out.append((label, v[0], words(v[1])))
    return out


# name: (words that earn +2 anywhere, title words that cost -4 when this position is NOT wanted)
POSITIONS = {
    "postdoc": ("post-doc*, postdoc*, postdoctoral, post doctoral", ""),
    "research scientist": ("research scientist, research associate, staff scientist, research fellow", ""),
    "faculty": ("assistant professor, associate professor, professor, lecturer, tenure*, faculty",
                "professor*, tenure*, lecturer*, instructor*, faculty, adjunct"),
    "staff": ("technician, research specialist, lab manager, research coordinator",
              "technician, technologist, lab manager, coordinator*"),
    "phd student": ("phd student*, phd position*, doctoral student*, graduate research assistant*",
                    "undergraduate, graduate student*, phd student*, doctoral student*"),
}


def labelled(raw, key):
    """topics/fields: list of words or {label: words} -> {label: words}. In a list, each item is its own label (without *)."""
    v = raw.get(key, [])
    if isinstance(v, dict) and all(isinstance(w, str) for w in v.values()):
        return dict(v)
    if isinstance(v, list) and all(isinstance(w, str) for w in v):
        return {w.replace("*", "").strip(): w for w in v}
    sys.exit(f'[error] profile.toml: {key} must be a list of words or a table {{label = "words"}}')


def derive(raw):
    """Simple-mode keys -> (keywords, title penalties, required, queries) in the advanced-table format."""
    topics, fields = labelled(raw, "topics"), labelled(raw, "fields")
    kw = {k: [3, w] for k, w in topics.items()}
    kw.update({k: [2, w] for k, w in fields.items()})
    pen = {}
    chosen = raw.get("positions")
    if chosen is not None:
        if not (isinstance(chosen, list) and all(isinstance(x, str) for x in chosen)):
            sys.exit("[error] profile.toml: positions must be a list of names")
        chosen = [x.strip().lower() for x in chosen]
        for x in chosen:
            if x not in POSITIONS:
                sys.exit(f"[error] profile.toml: unknown position '{x}' (choose from: {', '.join(POSITIONS)})")
        for name, (want, avoid_words) in POSITIONS.items():
            if name in chosen:
                kw[name] = [2, want]
            elif avoid_words:
                pen[f"not {name}"] = [-4, avoid_words]
    avoid = raw.get("avoid", [])
    if not (isinstance(avoid, list) and all(isinstance(x, str) for x in avoid)):
        sys.exit("[error] profile.toml: avoid must be a list of strings")
    for i, words_ in enumerate(avoid, 1):
        pen[f"avoid {i}"] = [-3, words_]
    queries = []
    for w in topics.values():
        for t in (t.strip() for t in w.split(",")):
            if t and "*" not in t:
                queries.append(f'"{t}"' if " " in t else t)
    return kw, pen, set(fields), queries


def compile_profile(raw):
    """Parsed profile.toml (dict) -> ready-to-use settings. Every word list is compiled once here."""
    lang = raw.get("language", "en")
    if lang not in LABELS:
        sys.exit(f"[error] profile.toml: language must be one of {', '.join(LABELS)} (got {lang!r})")
    search, match = raw.get("search", {}), raw.get("match", {})
    off = raw.get("utc_offset", 0)
    d_kw, d_pen, d_required, d_queries = derive(raw)
    queries, seen_q = [], set()
    for q in d_queries + list(search.get("queries", [])):  # de-duplicated case-insensitively, order kept
        if q.lower() not in seen_q:
            seen_q.add(q.lower())
            queries.append(q)
    keywords = {**d_kw, **raw.get("keywords", {})}  # an explicit entry overrides a derived one with the same label
    countries = raw.get("countries", search.get("countries", []))
    if isinstance(countries, str):  # accept countries = "US"
        countries = [countries]
    p = {
        "L": LABELS[lang],
        "tz": timezone(timedelta(hours=off)),
        "tz_name": f"UTC{off:+g}",
        "note": raw.get("note", "").strip(),
        "sources": search.get("sources") or ["https://careers.insidehighered.com"],
        "queries": queries,
        "countries": {c.strip().upper() for c in countries},
        "min_score": match.get("min_score", 3),
        "max_items": match.get("max_items", 30),
        "new_hours": match.get("new_hours", 24),
        "required": d_required | set(match.get("required", [])),  # empty = no gating
        "kw": table(keywords),
        "title_pen": table({**d_pen, **raw.get("title_penalties", {})}),
        "summary_pen": table(raw.get("summary_penalties", {})),
        "exclude": words(raw.get("exclude", {}).get("employers", "")),
    }
    unknown = p["required"] - {label for label, _, _ in p["kw"]}
    if unknown:
        sys.exit(f"[error] profile.toml: [match] required labels not found in topics, fields or [keywords]: {', '.join(sorted(unknown))}")
    if not p["queries"]:
        sys.exit("[error] profile.toml: add plain-word topics or [search].queries")
    return p


def load_profile(path=HERE / "profile.toml"):
    try:
        with open(path, "rb") as f:
            raw = tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        sys.exit(f"[error] profile.toml: {e}")
    return compile_profile(raw)


# ---------- fetch and score ----------

def fetch(source, query, tz):
    """Yield jobs from <source>/jobsrss/ for one query (newest 20)."""
    host = urllib.parse.urlparse(source).netloc
    url = source.rstrip("/") + "/jobsrss/?" + urllib.parse.urlencode({"Keywords": query, "sort": "Date"})
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        root = ET.fromstring(r.read())
    for it in root.iter("item"):
        link = (it.findtext("link") or "").strip()
        m = re.search(r"/job/(\d+)/", link)
        if not m:
            continue
        title = (it.findtext("title") or "").strip()
        employer, _, position = title.partition(": ")
        raw = it.findtext("description") or ""
        desc = " ".join(raw.split())
        lines = [l.strip() for l in raw.splitlines() if l.strip()]
        close = re.search(r"Clos(?:e|ing) Date:?\s*([A-Z][a-z]{2,8}\.? \d{1,2},? \d{4}|\d{1,2}/\d{1,2}/\d{4})", desc)
        try:
            posted = parsedate_to_datetime(it.findtext("pubDate")).astimezone(tz).strftime("%Y-%m-%d")
        except Exception:
            posted = ""
        yield {
            "id": m.group(1) if host == LEGACY_HOST else f"{host}/{m.group(1)}",
            "employer": employer if position else "",
            "position": position or title,
            "location": lines[-1] if lines else "",
            "desc": desc,
            "close": close.group(1) if close else "",
            "posted": posted,
            "link": link.split("?")[0],
        }


def score(job, p):
    """Return (score, hit labels); score is -99 for jobs that must be dropped."""
    text = f"{job['position']} {job['employer']} {job['desc']}"
    s, hits = 0, []
    for label, pts, rx in p["kw"]:
        if rx and rx.search(text):
            s += pts
            hits.append(label)
    country = re.search(r"\(([A-Z]{2})\)\s*$", job["location"])
    if country and p["countries"] and country.group(1) not in p["countries"]:
        return -99, hits
    if p["required"] and not p["required"] & set(hits):
        return -99, hits
    if p["exclude"] and p["exclude"].search(f"{job['employer']} {job['position']}"):
        return -99, hits
    for _, pts, rx in p["title_pen"]:
        if rx and rx.search(job["position"]):
            s += pts
    for _, pts, rx in p["summary_pen"]:
        if rx and rx.search(job["desc"]):
            s += pts
    return s, hits


# ---------- rendering ----------

def meta_line(j, L):
    return " · ".join(x for x in [
        j["employer"], j["location"],
        f"{L['posted']} {j['posted']}" if j["posted"] else "",
        f"{L['closes']} {j['close']}" if j["close"] else "",
    ] if x)


def footer_text(p):
    src = ", ".join(urllib.parse.urlparse(s).netloc for s in p["sources"])
    return p["L"]["source"].format(src=src, q=len(p["queries"])) + (f". {p['note']}" if p["note"] else "")


def header_text(jobs, now, n_new, p):
    L = p["L"]
    return " · ".join([
        L["matches"].format(n=len(jobs)),
        L["new_count"].format(n=n_new, h=p["new_hours"]),
        f"{L['updated']} {now:%Y-%m-%d %H:%M} {p['tz_name']}",
    ])


CSS = """
:root{--bg:#f5f6f8;--card:#fff;--fg:#1d2330;--mute:#667085;--line:#e4e7ec;--link:#1a56db;--pill:#eef2ff;--pillfg:#3730a3;--chip:#e8f5ee;--chipfg:#1b6b43}
@media(prefers-color-scheme:dark){:root{--bg:#10131a;--card:#1a1f2b;--fg:#e6e9f0;--mute:#98a2b3;--line:#2a3140;--link:#7aa7ff;--pill:#27305a;--pillfg:#c7d2fe;--chip:#173a2a;--chipfg:#8fe0b4}}
*{box-sizing:border-box}
body{margin:0;padding:16px;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,"Noto Sans KR","Malgun Gothic",sans-serif}
main{max-width:820px;margin:0 auto}
h1{margin:8px 0 4px;font-size:22px}
.sub{margin:0 0 16px;color:var(--mute);font-size:13px}
ol{list-style:none;margin:0;padding:0}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin-bottom:10px}
.top{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
.top a{color:var(--link);font-weight:600;text-decoration:none;flex:1 1 220px}
.top a:hover{text-decoration:underline}
.new{background:#e5322d;color:#fff;border-radius:4px;padding:1px 6px;font-size:11px;font-weight:700}
.pill{background:var(--pill);color:var(--pillfg);border-radius:999px;padding:1px 10px;font-size:12px;white-space:nowrap}
.meta{color:var(--mute);font-size:13px;margin-top:4px}
.chips{margin-top:8px;display:flex;flex-wrap:wrap;align-items:center;gap:6px}
.why{color:var(--mute);font-size:12px}
.chip{background:var(--chip);color:var(--chipfg);border-radius:6px;padding:1px 8px;font-size:12px}
.empty{color:var(--mute);padding:24px 0;text-align:center}
footer{color:var(--mute);font-size:12px;margin-top:16px}
"""


def render_html(jobs, now, title, p, n_new):
    """Full HTML page; used for local, page, preview and mail output."""
    L = p["L"]
    cards = []
    for j in jobs:
        cards.append(
            "<li class='card'><div class='top'>"
            + ("<span class='new'>NEW</span>" if j["new"] else "")
            + f"<a href='{html.escape(j['link'])}'>{html.escape(j['position'])}</a>"
            f"<span class='pill'>{L['score']} {j['score']}</span></div>"
            f"<div class='meta'>{html.escape(meta_line(j, L))}</div>"
            f"<div class='chips'><span class='why'>{L['why']}</span>"
            + "".join(f"<span class='chip'>{html.escape(h)}</span>" for h in j["hits"])
            + "</div></li>"
        )
    body = f"<ol>{''.join(cards)}</ol>" if cards else f"<p class='empty'>{L['none']}</p>"
    return (
        f"<!doctype html><html><head><meta charset='utf-8'>"
        f"<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<meta name='color-scheme' content='light dark'>"
        f"<title>{html.escape(title)}</title><style>{CSS}</style></head><body><main>"
        f"<h1>{html.escape(L['digest'])}</h1><p class='sub'>{html.escape(header_text(jobs, now, n_new, p))}</p>"
        f"{body}<footer>{html.escape(footer_text(p))}</footer></main></body></html>"
    )


def render_md(jobs, now, n_new, p, summaries=False):
    L = p["L"]
    out = [f"# {L['digest']}", "", header_text(jobs, now, n_new, p), ""]
    for i, j in enumerate(jobs, 1):
        title = j["position"].replace("[", "(").replace("]", ")")
        out.append(f"{i}. {'🆕 ' if j['new'] else ''}**[{title}]({j['link']})** ({L['score']} {j['score']})  ")
        out.append(f"   {meta_line(j, L)}  ")
        out.append(f"   {L['why']}: {', '.join(j['hits'])}")
        if summaries:  # preview only, so Claude can judge fit
            out.append(f"   > {j['desc'][:300]}")
    if not jobs:
        out.append(L["none"])
    out += ["", f"_{footer_text(p)}_"]
    return "\n".join(out) + "\n"


# ---------- mail ----------

def check_mail_settings():
    """Print the settings status without revealing secrets; exit with the reason if something is missing."""
    user = os.environ.get("SMTP_USER", "").strip()
    pw = os.environ.get("SMTP_PASS", "").replace(" ", "")
    to = os.environ.get("MAIL_TO", "").strip()
    host = os.environ.get("SMTP_HOST", "").strip() or "smtp.gmail.com"
    print(f"[check] mail server: {host}")
    print(f"[check] SMTP_USER: {'empty' if not user else 'domain ' + user.split('@')[-1]}")
    print(f"[check] SMTP_PASS: {'empty' if not pw else f'{len(pw)} chars'} (a Gmail app password is 16 chars)")
    print(f"[check] MAIL_TO: {'empty' if not to else 'domain ' + to.split('@')[-1]}")
    problems = [n for n, v in (("SMTP_USER", user), ("SMTP_PASS", pw), ("MAIL_TO", to)) if not v]
    if problems:
        sys.exit(f"[error] empty secrets: {', '.join(problems)}. Add them under Settings -> Secrets and variables -> Actions.")
    if host == "smtp.gmail.com" and not user.endswith(("@gmail.com", "@googlemail.com")):
        print("[warn] the mail server is Gmail but SMTP_USER is not a Gmail address. Use the Gmail address that owns the app password.")
    return user, pw, to, host


def send(subject, body):
    user, pw, to, host = check_mail_settings()
    msg = MIMEText(body, "html", "utf-8")
    msg["Subject"] = subject
    msg["From"] = user
    msg["To"] = to
    port = int(os.environ.get("SMTP_PORT", "").strip() or "465")
    try:
        with smtplib.SMTP_SSL(host, port, timeout=30) as s:
            s.login(user, pw)
            s.send_message(msg)
    except (smtplib.SMTPAuthenticationError, smtplib.SMTPServerDisconnected) as e:
        sys.exit(f"[error] mail server login failed ({type(e).__name__}). Check that SMTP_PASS is a Gmail app password (16 chars) "
                 f"and SMTP_USER is the Gmail address that created it.")


# ---------- main ----------

def load_seen(path):
    """Job key -> first-seen time ('YYYY-MM-DD HH:MM' in the profile's UTC offset). Also reads the old list format."""
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {k: "" for k in data}


def main(mode):
    if mode not in ("local", "page", "mail", "preview"):
        sys.exit(f"unknown mode: {mode} (use local, page, mail or preview)")
    p = load_profile()
    L, tz = p["L"], p["tz"]
    seen_file = HERE / {"local": "seen_local.json", "mail": "seen_mail.json"}.get(mode, "seen.json")
    seen = load_seen(seen_file)
    now = datetime.now(tz)
    stamp = now.strftime("%Y-%m-%d %H:%M")
    when = now.strftime(L["when"])

    jobs, errors = {}, 0
    for src in p["sources"]:
        for q in p["queries"]:
            try:
                for j in fetch(src, q, tz):
                    jobs.setdefault(j["id"], j)
            except Exception as e:  # one failing query must not stop the rest
                errors += 1
                print(f"[warn] {src} {q}: {e}", file=sys.stderr)
    if errors and not jobs:  # nothing was fetched: do not overwrite DIGEST.md/docs with an empty list
        sys.exit(f"[error] every fetch failed ({errors} errors); nothing written")

    new_ids = set(jobs) - set(seen)
    first_run = not seen
    for jid in new_ids:
        seen[jid] = "" if first_run else stamp  # jobs already listed on the first run do not count as NEW

    window = timedelta(hours=p["new_hours"])

    def is_recent(jid):
        if first_run or not seen.get(jid):
            return False
        return now - datetime.strptime(seen[jid], "%Y-%m-%d %H:%M").replace(tzinfo=tz) < window

    matches = []
    for jid, j in jobs.items():
        j["score"], j["hits"] = score(j, p)
        j["new"] = is_recent(jid)
        if j["score"] >= p["min_score"]:
            matches.append(j)
    matches.sort(key=lambda j: (j["new"], j["score"], j["posted"]), reverse=True)
    matches = matches[:p["max_items"]]
    fresh = [j for j in matches if j["id"] in new_ids]
    n_recent = sum(j["new"] for j in matches)
    print(f"[{stamp}] fetched {len(jobs)}, first seen {len(new_ids)}, matching {len(matches)} ({len(fresh)} newly matched this run)")

    if mode == "preview":
        (HERE / "preview.html").write_text(render_html(matches, now, L["preview"], p, n_recent), encoding="utf-8")
        print("saved preview.html (state files untouched)\n")
        print(render_md(matches, now, n_recent, p, summaries=True))
        return

    if mode == "local":
        page = HERE / "local_digest.html"
        title = L["local_title"].format(digest=L["digest"], when=when, fresh=len(fresh), n=len(matches))
        page.write_text(render_html(matches, now, title, p, n_recent), encoding="utf-8")
        if fresh or first_run:
            webbrowser.open(page.as_uri())
            print("opened browser window")
        else:
            print("no new jobs, window not opened")
    elif mode == "page":
        (HERE / "DIGEST.md").write_text(render_md(matches, now, n_recent, p), encoding="utf-8")
        # web page for GitHub Pages (same look as the local page)
        title = L["page_title"].format(digest=L["digest"], when=when, n=len(matches), new=n_recent)
        docs = HERE / "docs"
        docs.mkdir(exist_ok=True)
        (docs / "index.html").write_text(render_html(matches, now, title, p, n_recent), encoding="utf-8")
        (docs / ".nojekyll").touch()
        print("updated DIGEST.md, docs/index.html")
    elif mode == "mail":
        if fresh:
            send(L["mail_subject"].format(n=len(fresh), when=when),
                 render_html(fresh, now, L["mail_title"].format(n=len(fresh)), p, len(fresh)))
            print("mail sent")
        else:
            print("no new jobs, mail skipped")

    seen_file.write_text(json.dumps(seen, indent=0, sort_keys=True), encoding="utf-8")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "preview"
    if mode == "local" and sys.stdout is None:  # under pythonw there is no console, so log to a file
        sys.stdout = sys.stderr = open(HERE / "local_run.log", "a", encoding="utf-8")
    if sys.stdout is not None:
        if sys.stdout.isatty():
            sys.stdout.reconfigure(errors="replace")  # emoji in the markdown must not crash a legacy console
        else:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        main(mode)
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        sys.exit(1)
