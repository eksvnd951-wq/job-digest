# 공고 다이제스트 (하루 4번 메일)

Inside Higher Ed의 새 공고를 하루 4번(한국시간 8·12·17·21시) 모아, 프로필과 맞는 공고만 골라 메일로 보냅니다.
GitHub Actions에서 돌기 때문에 PC가 꺼져 있어도 됩니다.

- **보내는 공고:** 미국, 식물·작물·농업·육종·표현체 분야, 포닥·연구직. 교수직·강사·의학 분야는 감점하거나 제외합니다.
- **새 공고만:** 이미 보낸 공고는 `seen.json`에 기록해서 다시 보내지 않고, 새 공고가 없으면 메일을 보내지 않습니다.
- **ScholarshipDB, LinkedIn:** 자동 수집이 막혀 있어 여기서는 다루지 않습니다. 각 사이트의 알림 메일을 그대로 쓰세요.

## 설정 (한 번만, 약 15분)

### 1. 보내는 메일 계정의 앱 비밀번호 만들기 (Gmail 기준)
1. 보낼 때 쓸 Gmail 계정에 2단계 인증을 켭니다.
2. Google 계정 → 보안 → **앱 비밀번호**에서 새 비밀번호(16자리)를 만듭니다.
3. 이 비밀번호는 아래 3단계에서 GitHub Secrets에만 넣습니다. 코드나 다른 곳에는 적지 마세요.

### 2. GitHub에 비공개 저장소 만들고 올리기
1. GitHub에서 **Private** 저장소를 새로 만듭니다(예: `job-digest`).
2. 이 폴더를 올립니다. 터미널에서 할 경우:
   ```bash
   cd "C:\Users\Paakue\Desktop\Claude projects\job-digest"
   git init -b main
   git add .
   git commit -m "Add job digest"
   git remote add origin https://github.com/<내아이디>/job-digest.git
   git push -u origin main
   ```
   웹에서 끌어다 올릴 경우, 숨김 폴더인 `.github/workflows/job-digest.yml`이 빠지지 않았는지 확인하세요.

### 3. 비밀값 등록
저장소 → Settings → Secrets and variables → Actions → **New repository secret**에서 3개를 등록합니다.

| 이름 | 값 |
|---|---|
| `SMTP_USER` | 보내는 Gmail 주소 |
| `SMTP_PASS` | 1단계에서 만든 앱 비밀번호 |
| `MAIL_TO` | 받을 주소 (예: SNU 메일) |

Gmail이 아닌 메일로 보내려면 `SMTP_HOST`, `SMTP_PORT`(SSL 포트)도 추가합니다.

### 4. 시험 실행
저장소 → Actions → **job-digest** → **Run workflow**를 누릅니다. 1–2분 안에 메일이 오면 끝입니다.
- 첫 실행 때는 쌓여 있던 공고 중 점수가 높은 것만 최대 15건을 보내고, 나머지는 '본 공고'로 기록합니다.
- 실패하면 Actions 실행 기록의 로그를 확인하세요. 로그인 오류라면 대개 앱 비밀번호 문제입니다.

## 조정하는 곳 (`job_digest.py` 위쪽)
| 바꾸고 싶은 것 | 고칠 곳 |
|---|---|
| 검색어 | `QUERIES` |
| 점수 주는 단어와 가중치 | `POSITIVE`, `NEGATIVE` |
| 반드시 걸려야 하는 분야 | `DOMAIN` |
| 메일에 넣을 최소 점수, 최대 건수 | `MIN_SCORE`(기본 3), `MAX_ITEMS`(기본 15) |
| 보내는 시각 | `.github/workflows/job-digest.yml`의 `cron` (UTC 기준, 한국시간에서 9시간을 뺌) |

로컬에서 메일 없이 결과만 보려면:
```bash
DRY_RUN=1 python job_digest.py
```
`preview.html`이 생깁니다.

## 알아둘 점
- GitHub 예약 실행은 몇십 분 늦게 돌 때가 있습니다.
- Inside Higher Ed가 RSS 형식을 바꾸면 수집이 멈출 수 있습니다. 메일이 오래 안 오면 Actions 로그를 확인하세요.
