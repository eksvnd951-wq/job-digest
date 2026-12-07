# 공고 다이제스트 (하루 4번)

Inside Higher Ed의 공고를 하루 4번(한국시간 8·12·17·21시) 모아, 프로필과 맞는 공고만 골라 보여줍니다.
보는 곳은 두 군데입니다.

| 보는 곳 | 어떻게 | 조건 |
|---|---|---|
| **PC 브라우저 창** | 새 공고가 있으면 그 시각에 브라우저 창이 자동으로 열림. 없으면 안 열림 | PC가 켜져 있고 로그인돼 있어야 함. 꺼져 있던 시간대는 다음에 켤 때 한 번 실행 |
| **GitHub 웹 페이지** | 저장소의 [`DIGEST.md`](DIGEST.md)가 자동 갱신됨. 폰의 GitHub 앱이나 브라우저에서 확인 | PC가 꺼져 있어도 됨 |
| **공유 링크 (GitHub Pages)** | PC 창과 같은 형식의 `docs/index.html`이 자동 갱신됨. 링크만 있으면 누구나 볼 수 있음 | 저장소 공개 + Settings → Pages에서 `main` 브랜치 `/docs` 폴더 선택 |

- **고르는 기준:** 미국, 식물·작물·농업·육종·표현체 분야, 포닥·연구직. 교수직·강사·의학 분야는 감점하거나 제외합니다.
- **NEW 표시:** 처음 본 지 24시간이 안 된 공고에 붙습니다.
- **ScholarshipDB, LinkedIn:** 자동 수집이 막혀 있어 여기서는 다루지 않습니다. 각 사이트의 알림을 그대로 쓰세요.

## PC 브라우저 창 (Windows 작업 스케줄러)
작업 이름 `JobDigest`로 등록돼 있습니다. 실행 명령은 `pythonw.exe job_digest.py local`입니다.

| 하고 싶은 것 | 방법 |
|---|---|
| 지금 바로 한 번 실행 | 작업 스케줄러 → 작업 스케줄러 라이브러리 → `JobDigest` → 오른쪽 **실행** |
| 잠시 끄기 / 다시 켜기 | 같은 곳에서 **사용 안 함** / **사용** |
| 마지막 결과 다시 보기 | 이 폴더의 `local_digest.html` 열기 |
| 오류 확인 | 이 폴더의 `local_run.log` |

## GitHub 웹 페이지 (GitHub Actions)
`.github/workflows/job-digest.yml`이 하루 4번 `python job_digest.py page`를 돌려 `DIGEST.md`를 갱신합니다.
지금 바로 갱신하려면 Actions → **job-digest** → **Run workflow**를 누르세요. 예약 실행은 몇십 분 늦게 돌 때가 있습니다.

## 조정하는 곳 (`job_digest.py` 위쪽)
| 바꾸고 싶은 것 | 고칠 곳 |
|---|---|
| 검색어 | `QUERIES` |
| 점수 주는 단어와 가중치 | `POSITIVE`, `NEGATIVE` |
| 반드시 걸려야 하는 분야 | `DOMAIN` |
| 최소 점수, 최대 건수, NEW 기간 | `MIN_SCORE`(3), `MAX_ITEMS`(30), `NEW_WINDOW`(24시간) |

고친 뒤에는 GitHub에도 올려야 웹 페이지 쪽에 반영됩니다(`git pull` 후 `git push`).

## 실행 방식
```bash
python job_digest.py preview
```
아무 기록도 바꾸지 않고 `preview.html`만 만듭니다. 그 밖의 방식은 `local`(PC 창), `page`(DIGEST.md), `mail`(메일, `SMTP_USER`·`SMTP_PASS`·`MAIL_TO` 필요)입니다.
