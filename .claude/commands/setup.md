---
description: Set up job-digest from your CV - me.md, profile.toml, preview, schedule
argument-hint: "[path to CV]"
---

Set up job-digest for this user. Keep it short: ask everything in step 1 in one message, then do the work.

## 1. Ask (one message)

- CV: file path or pasted text. If `$ARGUMENTS` is a path, use it as the CV.
- Field and subfield (e.g. "plant science / root phenotyping", "computational biology / single-cell genomics").
- Target positions: postdoc, research scientist, faculty, staff, phd student (one or more).
- Countries (ISO codes as in ad locations, e.g. `US`), or all.
- Page language: `en` or `ko`.
- Time zone.

## 2. Write me.md (private)

- Confirm `.gitignore` lists `me.md`, `private/` and the CV file types (`*.pdf`, `*.docx`, ...); add them if missing.
- Read the CV. Write `me.md`, about 10 lines: degree and year, field and subfield, methods, organisms or systems, target roles, countries.
- Leave out name, email, phone number and address.
- If the CV file sits outside `private/`, suggest moving it there.

## 3. Draft profile.toml (simple mode)

Start from the closest `examples/*.toml`, or from the current top block. Follow the word rules in the header of `profile.toml`.

- `topics`: 3–6 core research topics, table form (`label = "words"`). Include plain words (no `*`): they are also the search queries.
- `fields`: 2–4 broad field words. A job must mention at least one.
- `positions`: from the answer. Unchosen `faculty`, `staff`, `phd student` already cost −4; `postdoc` does not, so a faculty seeker adds `postdoc*` to `avoid`.
- `avoid`: unwanted title words, e.g. neighbouring fields that share words, management roles.
- `countries`, `language`, `utc_offset` (hours from UTC), `note`.
- Delete the "Optional fine-tuning" block. Add a section back only when step 4 needs it.

## 4. Preview and tune (up to 3 rounds)

- Run `python job_digest.py`. Show the top 10: title, employer, score, matched labels.
- Ask what is wrong: off-field ads, missing ads, wrong role level.
- Fix with words first: off-field → `avoid` words or narrower `fields`; missing → more plain words in `topics`; wrong level → `positions`, `avoid`.
- Fine-tuning only if that is not enough: `[search] queries` for phrases, `[search] sources` with Nature Careers for countries outside the US, `[summary_penalties]` for biomedical overlap, `[exclude] employers`, `[match] min_score`.
- Rerun the preview after each change. Stop after 3 rounds or when the user is satisfied.

## 5. Offer a schedule

Ask which one. Show the exact commands with real paths and run them only after the user says yes.

**GitHub Actions + Pages**
1. `git remote -v`. `origin` must be the user's own repo. If it is the template's original repo, stop: the user creates their repo with **Use this template**, then `git remote set-url origin <their repo URL>`.
2. `gh repo view --json visibility`. If public, say `profile.toml` and the page will be public, and ask before committing.
3. Convert the user's preferred local times to UTC and edit the `cron:` lines in `.github/workflows/job-digest.yml`.
4. `git status` (`me.md`, `private/` and CV files must not appear), then `git add profile.toml .github/workflows/job-digest.yml && git commit -m "Set up profile"`.
5. `git push` only after an explicit OK.
6. `gh workflow run job-digest.yml`
7. Pages: Settings → Pages → Deploy from a branch → `main`, `/docs`, or `gh api -X POST repos/OWNER/REPO/pages -f "source[branch]=main" -f "source[path]=/docs"`.
8. Page: `https://OWNER.github.io/REPO/`.
9. Mail (optional): `gh secret set SMTP_USER` (and `SMTP_PASS`, `MAIL_TO`), then the workflow step in README → Mail.

**Windows** (PowerShell; set the hours to the user's):

```powershell
$repo = "C:\full\path\job-digest"
$pyw  = (Get-Command pythonw.exe).Source   # if not found: pythonw.exe next to `where.exe python`
$act  = New-ScheduledTaskAction -Execute $pyw -Argument "job_digest.py local" -WorkingDirectory $repo
$trg  = 8, 12, 17, 21 | ForEach-Object { New-ScheduledTaskTrigger -Daily -At "$($_):00" }
$set  = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
Register-ScheduledTask -TaskName JobDigest -Action $act -Trigger $trg -Settings $set -Force
```

**macOS / Linux** (`crontab -e`):

```
0 8,12,17,21 * * * cd /full/path/job-digest && python3 job_digest.py local >> local_run.log 2>&1
```

End with what was set up and where to look: page URL, `local_digest.html` or email.
