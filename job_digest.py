"""Inside Higher Ed 공고 다이제스트.

RSS로 공고를 모아 프로필과 맞는 정도로 점수를 매기고, 맞는 공고를 정리해 보여준다.
표준 라이브러리만 사용한다.

실행 방식 (첫 번째 인자)
  local   맞는 공고를 local_digest.html로 만들고, 새 공고가 있으면 브라우저 창으로 연다 (PC 작업 스케줄러용)
  page    맞는 공고를 DIGEST.md로 만든다 (GitHub Actions용, 저장소 웹에서 확인)
  mail    새 공고만 메일로 보낸다 (SMTP_USER, SMTP_PASS, MAIL_TO 필요, SMTP_HOST/PORT 선택)
  preview 아무것도 바꾸지 않고 preview.html만 만든다 (시험용)
"""
import html
import json
import os
import re
import smtplib
import sys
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
KST = timezone(timedelta(hours=9))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"

# 검색어마다 최신순 20건을 가져온다.
QUERIES = [
    "phenomics",
    "phenotyping",
    '"plant breeding"',
    '"plant science"',
    '"crop science"',
    "soybean",
    '"computer vision"',
    '"precision agriculture"',
    "postdoctoral agriculture",
]

# (정규식, 점수, 화면에 보일 이름). 제목과 요약에서 찾는다.
POSITIVE = [
    (r"phenotyp", 3, "phenotyping"),
    (r"phenomic", 3, "phenomics"),
    (r"soybean|legume", 3, "soybean/legume"),
    (r"\bplants?\b", 2, "plant"),  # 단어 끝까지 맞춤 (Plantation St 같은 주소 제외)
    (r"\bcrops?\b", 2, "crop"),
    (r"breeding", 2, "breeding"),
    (r"agricult|agronom|horticult", 2, "agriculture"),
    (r"computer vision|image analysis|imaging", 2, "imaging/vision"),
    (r"deep learning|machine learning|artificial intelligence|\bAI\b", 1, "AI/ML"),
    (r"genomic|genetic|\bQTL\b|\bGWAS\b", 1, "genetics"),
    (r"post-?doc|postdoctoral", 2, "postdoc"),
    (r"research (scientist|associate)", 2, "research scientist"),
]
NEGATIVE = [  # 교수직 제외, 분야 밖 공고 감점 (제목 기준)
    (r"professor|tenure|lecturer|instructor|faculty", -4),
    (r"clinical|medicine|medical|nursing|patient|cancer|neuro|psychiatr", -3),
    (r"\bdean\b|director|manager|coordinator", -3),
    (r"adjunct|part-time|undergraduate|graduate student", -4),
    (r"technician|technologist|assistant\b", -1),
    (r"ecolog|evolution|marine|ocean|wildlife|fisher|forest|entomolog|chemistry|physics|astronom", -2),  # 일반 자연과학
]
# 의대·병원 소속이면 제외 (기관명·직위 기준)
MEDICAL_EMPLOYER = r"medical|medicine|health|hospital|clinic|cancer|children'?s|nursing|pharmac|dental|veterinary"
# 요약에 동물·사람 연구 단어가 있으면 감점 (마우스 표현형 분석, 마우스 교배 공고 등)
BIOMEDICAL_TEXT = (r"\bmice\b|\bmouse\b|murine|rodent|zebrafish|\bpatients?\b|clinical|biomedical|\bhuman\b|disease model", -4)
# 이 중 하나는 걸려야 보여준다. phenotyping·breeding만으로는 통과 못 함 (마우스 표현형·교배 공고가 섞였음)
DOMAIN = {"soybean/legume", "plant", "crop", "agriculture"}
MIN_SCORE = 3
MAX_ITEMS = 30          # 화면·페이지에 보일 최대 건수
NEW_WINDOW = timedelta(hours=24)  # 이 시간 안에 처음 본 공고에 NEW 표시


def fetch(query):
    url = "https://careers.insidehighered.com/jobsrss/?" + urllib.parse.urlencode(
        {"Keywords": query, "sort": "Date"}
    )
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
            posted = parsedate_to_datetime(it.findtext("pubDate")).astimezone(KST).strftime("%Y-%m-%d")
        except Exception:
            posted = ""
        yield {
            "id": m.group(1),
            "employer": employer if position else "",
            "position": position or title,
            "location": lines[-1] if lines else "",
            "desc": desc,
            "close": close.group(1) if close else "",
            "posted": posted,
            "link": link.split("?")[0],
        }


def score(job):
    text = f"{job['position']} {job['employer']} {job['desc']}"
    s, hits = 0, []
    for pat, w, name in POSITIVE:
        if re.search(pat, text, re.I):
            s += w
            hits.append(name)
    country = re.search(r"\(([A-Z]{2})\)\s*$", job["location"])
    if (country and country.group(1) != "US") or not DOMAIN & set(hits):  # 미국 공고, 식물·농업 분야만
        return -99, hits
    if re.search(MEDICAL_EMPLOYER, f"{job['employer']} {job['position']}", re.I):
        return -99, hits
    for pat, w in NEGATIVE:
        if re.search(pat, job["position"], re.I):
            s += w
    if re.search(BIOMEDICAL_TEXT[0], job["desc"], re.I):
        s += BIOMEDICAL_TEXT[1]
    return s, hits


def meta_line(j):
    return " · ".join(x for x in [
        j["employer"], j["location"],
        f"게시 {j['posted']}" if j["posted"] else "",
        f"마감 {j['close']}" if j["close"] else "",
    ] if x)


PUBLIC_NOTE = ("미국 대학·연구기관의 식물·작물·농업 분야 포닥·연구직 공고만 골라 "
               "하루 4번(한국시간 8·12·17·21시) 자동 갱신합니다. 점수는 키워드 일치 정도이며, 지원 전 원문 공고를 확인하세요.")


def html_page(title, body):
    return (
        "<!doctype html><html lang='ko'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>{html.escape(title)}</title></head>"
        f"<body style='margin:0;padding:16px;background:#fff;color:#222'>{body}</body></html>"
    )


def render_html(jobs, now, title, note="ScholarshipDB와 LinkedIn 공고는 각 사이트 알림으로 따로 옵니다."):
    rows = []
    for j in jobs:
        badge = "<span style='background:#e33;color:#fff;border-radius:4px;padding:1px 6px;font-size:12px'>NEW</span> " if j["new"] else ""
        rows.append(
            f"<li style='margin-bottom:14px'>{badge}<b><a href='{html.escape(j['link'])}'>{html.escape(j['position'])}</a></b> "
            f"<span style='color:#888'>(점수 {j['score']})</span><br>"
            f"<span style='color:#555'>{html.escape(meta_line(j))}</span><br>"
            f"<span style='color:#2a6'>맞는 이유: {html.escape(', '.join(j['hits']))}</span></li>"
        )
    return (
        f"<div style='font-family:sans-serif;font-size:14px;max-width:820px;margin:auto'>"
        f"<h3>{html.escape(title)}</h3>"
        f"<ol>{''.join(rows) or '<li>조건에 맞는 공고가 없습니다.</li>'}</ol>"
        f"<p style='color:#888;font-size:12px'>{now:%Y-%m-%d %H:%M} KST 기준 · 출처: Inside Higher Ed RSS (검색어 {len(QUERIES)}개, 미국·식물/농업 분야, 교수직·의학 분야 제외). "
        f"{html.escape(note)}</p></div>"
    )


def render_md(jobs, now, n_new):
    out = [
        "# 공고 다이제스트",
        "",
        f"마지막 갱신: **{now:%Y-%m-%d %H:%M} KST** · 조건에 맞는 공고 {len(jobs)}건 · 🆕 최근 24시간 새 공고 {n_new}건",
        "",
        "하루 4번(8·12·17·21시) GitHub Actions가 자동으로 갱신합니다. 출처: Inside Higher Ed RSS.",
        "",
    ]
    for i, j in enumerate(jobs, 1):
        title = j["position"].replace("[", "(").replace("]", ")")
        out.append(f"{i}. {'🆕 ' if j['new'] else ''}**[{title}]({j['link']})** (점수 {j['score']})  ")
        out.append(f"   {meta_line(j)}  ")
        out.append(f"   맞는 이유: {', '.join(j['hits'])}")
    if not jobs:
        out.append("조건에 맞는 공고가 없습니다.")
    return "\n".join(out) + "\n"


def check_mail_settings():
    """비밀값을 드러내지 않고 설정 상태만 출력한다. 문제가 있으면 이유를 남기고 멈춘다."""
    user = os.environ.get("SMTP_USER", "").strip()
    pw = os.environ.get("SMTP_PASS", "").replace(" ", "")
    to = os.environ.get("MAIL_TO", "").strip()
    host = os.environ.get("SMTP_HOST", "").strip() or "smtp.gmail.com"
    print(f"[점검] 메일 서버: {host}")
    print(f"[점검] SMTP_USER: {'비어 있음' if not user else '도메인 ' + user.split('@')[-1]}")
    print(f"[점검] SMTP_PASS: {'비어 있음' if not pw else f'{len(pw)}자'} (Gmail 앱 비밀번호는 16자)")
    print(f"[점검] MAIL_TO: {'비어 있음' if not to else '도메인 ' + to.split('@')[-1]}")
    problems = [n for n, v in (("SMTP_USER", user), ("SMTP_PASS", pw), ("MAIL_TO", to)) if not v]
    if problems:
        sys.exit(f"[오류] 비밀값이 비어 있습니다: {', '.join(problems)}. Settings → Secrets and variables → Actions에서 등록하세요.")
    if host == "smtp.gmail.com" and not user.endswith(("@gmail.com", "@googlemail.com")):
        print("[경고] 메일 서버는 Gmail인데 SMTP_USER가 Gmail 주소가 아닙니다. 보내는 Gmail 주소를 넣으세요.")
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
        sys.exit(f"[오류] 메일 서버 로그인 실패 ({type(e).__name__}). SMTP_PASS가 Gmail 앱 비밀번호(16자)인지, "
                 f"SMTP_USER가 그 앱 비밀번호를 만든 Gmail 주소인지 확인하세요.")


def load_seen(path):
    """공고 ID → 처음 본 시각(KST, 'YYYY-MM-DD HH:MM'). 예전 목록 형식도 읽는다."""
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {k: "" for k in data}


def main(mode):
    seen_file = HERE / ("seen_local.json" if mode == "local" else "seen.json")
    seen = load_seen(seen_file)
    now = datetime.now(KST)
    stamp = now.strftime("%Y-%m-%d %H:%M")

    jobs = {}
    for q in QUERIES:
        try:
            for j in fetch(q):
                jobs.setdefault(j["id"], j)
        except Exception as e:  # 검색어 하나가 실패해도 나머지는 진행
            print(f"[warn] {q}: {e}", file=sys.stderr)

    new_ids = set(jobs) - set(seen)
    first_run = not seen
    for jid in new_ids:
        seen[jid] = "" if first_run else stamp  # 첫 실행 때 이미 있던 공고는 NEW로 치지 않음

    def is_recent(jid):
        if first_run or not seen.get(jid):
            return False
        return now - datetime.strptime(seen[jid], "%Y-%m-%d %H:%M").replace(tzinfo=KST) < NEW_WINDOW

    matches = []
    for jid, j in jobs.items():
        j["score"], j["hits"] = score(j)
        j["new"] = is_recent(jid)
        if j["score"] >= MIN_SCORE:
            matches.append(j)
    matches.sort(key=lambda j: (j["new"], j["score"], j["posted"]), reverse=True)
    matches = matches[:MAX_ITEMS]
    fresh = [j for j in matches if j["id"] in new_ids]
    n_recent = sum(j["new"] for j in matches)
    print(f"[{stamp}] 수집 {len(jobs)}건, 처음 본 공고 {len(new_ids)}건, 맞는 공고 {len(matches)}건 (이번에 새로 맞은 공고 {len(fresh)}건)")

    if mode == "preview":
        (HERE / "preview.html").write_text(render_html(matches, now, "공고 다이제스트 (미리보기)"), encoding="utf-8")
        print("preview.html 저장 (기록 파일은 바꾸지 않음)")
        return

    if mode == "local":
        page = HERE / "local_digest.html"
        title = f"공고 다이제스트 · {now:%m/%d %H시} · 새 공고 {len(fresh)}건 / 맞는 공고 {len(matches)}건"
        page.write_text(html_page(title, render_html(matches, now, title)), encoding="utf-8")
        if fresh or first_run:
            webbrowser.open(page.as_uri())
            print("브라우저 창을 열었음")
        else:
            print("새 공고 없음, 창을 열지 않음")
    elif mode == "page":
        (HERE / "DIGEST.md").write_text(render_md(matches, now, n_recent), encoding="utf-8")
        # GitHub Pages로 공유하는 웹 페이지 (PC 창과 같은 형식)
        title = f"공고 다이제스트 · {now:%m/%d %H시} 갱신 · 맞는 공고 {len(matches)}건 (NEW {n_recent}건)"
        docs = HERE / "docs"
        docs.mkdir(exist_ok=True)
        (docs / "index.html").write_text(html_page(title, render_html(matches, now, title, PUBLIC_NOTE)), encoding="utf-8")
        (docs / ".nojekyll").touch()
        print("DIGEST.md, docs/index.html 갱신")
    elif mode == "mail":
        if fresh:
            send(f"[공고] 새 공고 {len(fresh)}건 · {now:%m/%d %H시}", render_html(fresh, now, f"새 공고 {len(fresh)}건"))
            print("메일 발송 완료")
        else:
            print("보낼 새 공고 없음, 메일 생략")
    else:
        sys.exit(f"알 수 없는 실행 방식: {mode} (local, page, mail, preview 중 하나)")

    seen_file.write_text(json.dumps(seen, indent=0, sort_keys=True), encoding="utf-8")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ("preview" if os.environ.get("DRY_RUN") == "1" else "mail")
    if mode == "local" and sys.stdout is None:  # pythonw로 실행하면 콘솔이 없으므로 기록 파일에 남긴다
        sys.stdout = sys.stderr = open(HERE / "local_run.log", "a", encoding="utf-8")
    try:
        main(mode)
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        raise
