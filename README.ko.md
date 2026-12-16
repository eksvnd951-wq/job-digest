# job-digest

연구 분야에 맞는 학계 채용 공고를 점수순으로 정리해 주기적으로 갱신하는 도구

![screenshot](assets/screenshot.png)

[English README](README.md)

## 특징

- API 키 불필요: 채용 사이트의 공개 RSS 피드 사용
- 설치할 패키지 없음: Python 파일 1개, 표준 라이브러리만 사용
- 확인 방식 선택: GitHub Pages 웹 페이지, PC 브라우저 창, 메일

## 빠른 시작

- PC 실행·Claude Code 사용 시 **Python 3.11 이상** 필요. B는 GitHub에서만 실행되어 설치 불필요

### A. Claude Code 사용 (약 2분)

1. **Use this template** → 내 저장소 생성 → **내 저장소**를 `git clone` 후 폴더 열기
   - 이 저장소를 직접 clone하면 `origin`이 원작자 저장소로 지정되어 `git push` 실패
2. 폴더에서 `claude` 실행 → `/setup` 입력
3. CV 제공 → 비공개 `me.md` 작성, `profile.toml` 초안 작성, 조건에 맞는 공고 미리보기·조정, 예약 실행 설정까지 진행

### B. 직접 설정 (브라우저만 사용)

1. **Use this template** → 내 저장소 생성
2. [`examples/`](examples/)의 예시 프로필 하나를 `profile.toml`에 덮어쓰기, 또는 `profile.toml` 첫 블록(간단 모드) 수정 후 *Optional fine-tuning* 아래 전부 삭제 (작성자 분야용 설정임)
3. `language`, `utc_offset` 설정
4. `.github/workflows/job-digest.yml`의 `cron:` 시각 수정 (UTC 기준)
5. **Actions** → **job-digest** → **Run workflow**
6. **Settings** → **Pages** → Deploy from a branch → `main`, `/docs` → `https://<user>.github.io/<repo>/` 접속

- PC에서 프로필 시험: `python job_digest.py` 실행(미리보기) 후 `preview.html` 확인

## profile.toml

### 간단 모드

- 대부분 첫 블록만으로 충분

  ```toml
  topics = ["phenotyping", "plant breeding"]     # 연구 주제, 각 3점. * 없는 단어는 검색어로도 사용
  fields = ["plant", "crop", "agricult*"]        # 연구 분야, 각 2점. 공고에 1개 이상 있어야 함
  positions = ["postdoc", "research scientist"]  # 지원 직위, 각 2점
  avoid = ["clinical, medical", "director*"]     # 제목에 나온 항목마다 -3점
  countries = ["US"]                             # 국가 코드, []이면 전체
  language = "ko"                                # 페이지 언어: "en" 또는 "ko"
  utc_offset = 9                                 # UTC 기준 시차(시간)
  ```

- `positions` 선택지: `postdoc`, `research scientist`, `faculty`, `staff`, `phd student`. 선택하지 않은 `faculty`, `staff`, `phd student`는 제목에 있으면 -4점
- `topics`, `fields`는 표 형식도 가능 (`[topics]` 아래 `이름 = "단어"`). 이름은 '맞는 이유'로 표시
- 검사 범위: `topics`, `fields`, `[keywords]`는 제목·기관명·요약, `avoid`, `[title_penalties]`는 제목만
- `countries`: 근무지 끝의 ISO 국가 코드 (예: `(CN)`)

### 단어 규칙

- 쉼표로 구분, 단어 단위 일치, 대소문자 구분 없음

| 표기 | 일치 대상 |
|---|---|
| `plant` | plant, plants (복수형 포함) |
| `phenotyp*` | phenotype, phenotyping (끝의 `*`: 전방 일치) |
| `*chemistry` | chemistry, biochemistry (앞의 `*`: 후방 일치) |
| `"soybean, legume"` | 둘 중 하나, 1회로 계산 |
| `AI`, `QTL` | 대소문자 구분 (4자 이하 대문자 약어) |

### 세부 조정 (선택)

- `profile.toml`의 "Optional fine-tuning" 아래 항목은 모두 선택 사항, 삭제 가능

| 항목 | 기능 |
|---|---|
| `[search]` | `queries`: 추가 검색어 (구는 큰따옴표, 검색어별·채용 사이트별 최신 공고 20건), `sources`: 채용 사이트 |
| `[match]` | `min_score`(최저 점수), `max_items`(최대 표시 건수), `new_hours`(NEW 표시 기간), `required`(연구 분야 조건을 함께 충족하는 추가 이름) |
| `[keywords]` | `이름 = [점수, "단어"]`, 제목·기관명·요약 검사 |
| `[title_penalties]` | 같은 형식의 감점, 제목만 검사 |
| `[summary_penalties]` | 같은 형식의 감점, 요약만 검사 (예: 임상·동물 실험 연구) |
| `[exclude] employers` | 기관명·제목에 해당 단어가 있으면 제외 |

- 조정은 코드가 아닌 점수·단어 수정으로 진행

## 실행 방식

| 명령 | 결과 | 상태 파일 | 용도 |
|---|---|---|---|
| `python job_digest.py` (= `preview`) | `preview.html`, 터미널에 공고별 짧은 요약 포함 목록 출력 | 변경 없음 | 프로필 시험 |
| `python job_digest.py local` | `local_digest.html`, 새 공고가 있으면 브라우저 창 열림 | `seen_local.json` | PC 예약 실행 |
| `python job_digest.py page` | `DIGEST.md`, `docs/index.html` | `seen.json` | GitHub Actions·Pages |
| `python job_digest.py mail` | 새 공고 메일 발송 | `seen_mail.json` | 아래 '메일' 참조 |

- 상태 파일(seen.json): 공고를 처음 수집한 시각 기록, NEW 표시 기준. 직접 수정하지 않음
- 다음 경우 원인 메시지 출력 후 종료: Python 3.11 미만, `profile.toml`의 TOML 문법 오류, 알 수 없는 직위, 모든 공고 수집 실패(기존 페이지 유지)

## 메일

- 설정값은 환경 변수에서 읽음: `SMTP_USER`, `SMTP_PASS`(Gmail 앱 비밀번호), `MAIL_TO`
- 선택 환경 변수: `SMTP_HOST`(기본값 `smtp.gmail.com`), `SMTP_PORT`(기본값 `465`). Gmail 외 메일 서버 사용 시 지정. SSL 연결만 지원하여 `587` 사용 불가
- 비밀번호 등 설정값은 `profile.toml`이나 커밋되는 파일에 기록하지 않음
- GitHub Actions (선택): **Settings** → **Secrets and variables** → **Actions**에 위 값 등록 → `.github/workflows/job-digest.yml`의 `Save` 단계 앞에 아래 단계 추가 → `Save` 단계의 `git add` 줄에 `seen_mail.json` 추가

  ```yaml
        - name: Mail new jobs
          run: python job_digest.py mail
          env:
            SMTP_USER: ${{ secrets.SMTP_USER }}
            SMTP_PASS: ${{ secrets.SMTP_PASS }}
            MAIL_TO: ${{ secrets.MAIL_TO }}
  ```

- PC 실행 (PowerShell, macOS·Linux는 `export SMTP_USER=...` 형식)

  ```powershell
  $env:SMTP_USER = "you@gmail.com"; $env:SMTP_PASS = "앱 비밀번호"; $env:MAIL_TO = "you@example.org"
  python job_digest.py mail
  ```

## 예약 실행

- GitHub Actions: 하루 4회 `page` 실행 후 `DIGEST.md`, `seen.json`, `docs/` 커밋. cron은 UTC 기준, 한국 08시 = `0 23 * * *`. 예약 실행은 늦게 시작될 수 있음, **Run workflow**로 즉시 실행
- Windows (PowerShell, 매일 08·12·17·21시)

  ```powershell
  $repo = "C:\path\to\job-digest"
  $pyw  = (Get-Command pythonw.exe).Source
  $act  = New-ScheduledTaskAction -Execute $pyw -Argument "job_digest.py local" -WorkingDirectory $repo
  $trg  = 8, 12, 17, 21 | ForEach-Object { New-ScheduledTaskTrigger -Daily -At "$($_):00" }
  $set  = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
  Register-ScheduledTask -TaskName JobDigest -Action $act -Trigger $trg -Settings $set -Force
  ```

  - `$repo`: 내 저장소 폴더 경로로 변경
  - `Get-Command`가 `pythonw.exe`를 찾지 못하면 `$pyw`에 전체 경로 지정. `python.exe`와 같은 폴더에 있음 (`where.exe python`으로 확인)
  - 출력·오류는 `local_run.log`에 기록
- macOS·Linux (`crontab -e`, PC 현지 시각 기준)

  ```
  0 8,12,17,21 * * * cd /path/to/job-digest && python3 job_digest.py local >> local_run.log 2>&1
  ```

- cron 기본 `python3`는 3.11 미만일 수 있음 → 3.11 이상 인터프리터의 전체 경로 사용 (`which python3.11`)


  - cron 환경에서는 브라우저 창이 열리지 않을 수 있음. `local_digest.html`은 계속 갱신, 알림은 `mail` 사용

## Claude Code 명령

- `/setup`: CV 기반 초기 설정. 가장 가까운 `examples/` 예시 프로필에서 시작해 간단 모드로 `profile.toml` 작성, 세부 조정은 필요할 때만 추가
- `/jobs`: 미리보기 실행 후 `me.md` 기준 공고 5건 선정. 건별 선정 이유 1줄, 확인 사항(마감일, 비자·시민권 요건, 임용 예정일) 1줄. 요약에 없는 항목만 공고 원문 확인

## 개인정보

- CV는 커밋되지 않음: `me.md`, `private/`, `*.pdf`·`*.docx`·`*.doc`·`*.hwp`·`*.hwpx`는 `.gitignore` 대상. CV 파일은 `private/`에 보관
- `me.md`에 이름·이메일·전화번호·주소 기록하지 않음
- push 전 `git remote -v`로 내 저장소 지정 여부 확인
- 공개 저장소이면 `profile.toml`, `DIGEST.md`, Pages 페이지도 공개. 비공개 저장소의 Pages는 유료 요금제 필요

## 공고 출처

- 동작 확인된 피드 (`[search] sources`에 추가해 사용)
  - Inside Higher Ed Careers (기본): `https://careers.insidehighered.com`
  - Science Careers: `https://jobs.sciencecareers.org`
  - Nature Careers (전 세계 공고, 근무지 끝에 `(CN)` 같은 국가 코드가 붙어 `countries` 필터 적용): `https://www.nature.com/naturecareers`
- `/jobsrss/` 피드를 제공하는 다른 Madgex 기반 채용 사이트도 동작 가능. PR 환영, PR 전 `python test_job_digest.py` 실행

## 라이선스

MIT ([LICENSE](LICENSE) 참조)
