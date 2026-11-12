"""Inside Higher Ed 공고 다이제스트.

RSS로 새 공고를 모아 프로필과 맞는 정도로 점수를 매기고, 이전에 보낸 공고는 빼고 메일로 보낸다.
표준 라이브러리만 사용한다.

환경변수
  SMTP_USER, SMTP_PASS, MAIL_TO   메일 발송용 (GitHub Secrets)
  SMTP_HOST, SMTP_PORT            기본값 smtp.gmail.com, 465
  DRY_RUN=1                       메일을 보내지 않고 preview.html만 만든다. seen.json도 바꾸지 않는다.
"""
import html
import json
import os
import re
import smtplib
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.mime.text import MIMEText
from email.utils import parsedate_to_datetime
from pathlib import Path

HERE = Path(__file__).parent
SEEN_FILE = HERE / "seen.json"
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
]

# (정규식, 점수, 메일에 보일 이름). 제목과 요약에서 찾는다.
POSITIVE = [
    (r"phenotyp", 3, "phenotyping"),
    (r"phenomic", 3, "phenomics"),
    (r"soybean|legume", 3, "soybean/legume"),
    (r"\bplant", 2, "plant"),
    (r"\bcrop", 2, "crop"),
    (r"breeding", 2, "breeding"),
    (r"agricult|agronom", 2, "agriculture"),
    (r"computer vision|image analysis|imaging", 2, "imaging/vision"),
    (r"deep learning|machine learning|artificial intelligence|\bAI\b", 1, "AI/ML"),
    (r"genomic|genetic|\bQTL\b|\bGWAS\b", 1, "genetics"),
    (r"post-?doc|postdoctoral", 2, "postdoc"),
    (r"research (scientist|associate)", 2, "research scientist"),
]
NEGATIVE = [  # 교수직 제외, 분야 밖 공고 감점
    (r"professor|tenure|lecturer|instructor|faculty", -4),
    (r"clinical|medicine|medical|nursing|patient|cancer|neuro|psychiatr", -3),
    (r"\bdean\b|director|manager|coordinator", -3),
    (r"adjunct|part-time|undergraduate|graduate student", -4),
    (r"technician|technologist|assistant\b", -1),
]
# 이 중 하나는 걸려야 보낸다 (의학 유전학, 일반 AI 공고 제외)
DOMAIN = {"phenotyping", "phenomics", "soybean/legume", "plant", "crop", "breeding", "agriculture"}
MIN_SCORE = 3
MAX_ITEMS = 15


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
        desc = " ".join((it.findtext("description") or "").split())
        lines = [l.strip() for l in (it.findtext("description") or "").splitlines() if l.strip()]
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
    title = f"{job['position']}"
    for pat, w in NEGATIVE:
        if re.search(pat, title, re.I):
            s += w
    return s, hits


def render(jobs, now):
    rows = []
    for j in jobs:
        meta = " · ".join(x for x in [j["employer"], j["location"], f"게시 {j['posted']}" if j["posted"] else "", f"마감 {j['close']}" if j["close"] else ""] if x)
        rows.append(
            f"<li style='margin-bottom:14px'><b><a href='{html.escape(j['link'])}'>{html.escape(j['position'])}</a></b> "
            f"<span style='color:#888'>(점수 {j['score']})</span><br>"
            f"<span style='color:#555'>{html.escape(meta)}</span><br>"
            f"<span style='color:#2a6'>맞는 이유: {html.escape(', '.join(j['hits']))}</span></li>"
        )
    return (
        f"<div style='font-family:sans-serif;font-size:14px'>"
        f"<h3>공고 다이제스트 · {now:%Y-%m-%d %H:%M} KST · 새 공고 {len(jobs)}건</h3>"
        f"<ol>{''.join(rows)}</ol>"
        f"<p style='color:#888;font-size:12px'>출처: Inside Higher Ed RSS (검색어 {len(QUERIES)}개, 교수직·의학 분야 감점). "
        f"ScholarshipDB와 LinkedIn 공고는 각 사이트 알림 메일로 따로 옵니다.</p></div>"
    )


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


def main():
    dry = os.environ.get("DRY_RUN") == "1"
    seen = set(json.loads(SEEN_FILE.read_text())) if SEEN_FILE.exists() else set()
    jobs = {}
    for q in QUERIES:
        try:
            for j in fetch(q):
                jobs.setdefault(j["id"], j)
        except Exception as e:  # 검색어 하나가 실패해도 나머지는 진행
            print(f"[warn] {q}: {e}", file=sys.stderr)

    new = [j for jid, j in jobs.items() if jid not in seen]
    for j in new:
        j["score"], j["hits"] = score(j)
    picked = sorted((j for j in new if j["score"] >= MIN_SCORE), key=lambda j: (j["score"], j["posted"]), reverse=True)[:MAX_ITEMS]
    print(f"수집 {len(jobs)}건, 새 공고 {len(new)}건, 보낼 공고 {len(picked)}건")

    now = datetime.now(KST)
    body = render(picked, now)
    if dry:
        (HERE / "preview.html").write_text(body, encoding="utf-8")
        print("DRY_RUN: preview.html 저장, 메일 발송과 seen.json 갱신은 건너뜀")
        return
    if picked:
        send(f"[공고] 새 공고 {len(picked)}건 · {now:%m/%d %H시}", body)
        print("메일 발송 완료")
    else:
        print("보낼 새 공고 없음, 메일 생략")
    SEEN_FILE.write_text(json.dumps(sorted(seen | set(jobs)), indent=0))


if __name__ == "__main__":
    main()
