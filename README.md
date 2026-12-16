# job-digest

A ranked list of academic job ads that match your research profile, refreshed on a schedule.

![screenshot](assets/screenshot.png)

[한국어 README](README.ko.md)

## Why

- **No API keys.** Reads public job-board RSS feeds.
- **No dependencies.** One Python file, standard library only.
- **Read it where you like.** A GitHub Pages page, a desktop browser window, or email.

## Quick start

Local runs and Claude Code need **Python 3.11+**. Route B runs on GitHub only and needs nothing installed.

### A. With Claude Code (2 minutes)

1. **Use this template** → create your repo, then `git clone` **your new repo**. Do not clone this one: its `origin` would be the author's repo and `git push` fails.
2. Run `claude` in the folder, then type `/setup`.
3. Give it your CV. It writes a private `me.md`, drafts `profile.toml`, previews your matches, tunes them with you and sets up a schedule.

### B. By hand (browser only)

1. **Use this template** → create your repo.
2. Copy a file from [`examples/`](examples/) over `profile.toml`, or edit the top block of `profile.toml` and delete everything under *Optional fine-tuning* (it is tuned for the author's field).
3. Set `language` and `utc_offset`.
4. Edit the `cron:` hours in `.github/workflows/job-digest.yml`. They are UTC.
5. **Actions** → **job-digest** → **Run workflow**.
6. **Settings** → **Pages** → Deploy from a branch → `main`, `/docs`. Open `https://<user>.github.io/<repo>/`.

To try a profile locally: `python job_digest.py`, then open `preview.html`.

## profile.toml

The top block is all most people need:

```toml
topics = ["phenotyping", "plant breeding"]     # 3 points each; plain words are also search terms
fields = ["plant", "crop", "agricult*"]        # 2 points each; a job must mention at least one
positions = ["postdoc", "research scientist"]  # +2 each
avoid = ["clinical, medical", "director*"]     # -3 per item that appears in the title
countries = ["US"]                             # [] keeps every country
language = "en"                                # "en" or "ko"
utc_offset = -5                                # hours from UTC
```

- `positions`: choose from `postdoc`, `research scientist`, `faculty`, `staff`, `phd student`. `faculty`, `staff` and `phd student` cost −4 in a title when you did not choose them.
- `topics` and `fields` can also be tables (`[topics]`, then `label = "words"`). The label is shown as the match reason.
- Topics, fields and keywords are matched in the title, employer and summary. `avoid` and `[title_penalties]` check the title only.
- `countries`: the ISO code at the end of an ad's location, e.g. `(CN)`.

Word rules (comma-separated, whole words, case-insensitive):

| Pattern | Matches |
|---|---|
| `plant` | plant, plants (plural included) |
| `phenotyp*` | phenotype, phenotyping (prefix match) |
| `*chemistry` | chemistry, biochemistry (suffix match) |
| `"soybean, legume"` | either word, counted once |
| `AI`, `QTL` | case-sensitive (ALL-CAPS terms of 4 letters or fewer) |

### Fine-tuning (optional)

Everything below "Optional fine-tuning" in `profile.toml` is optional and safe to delete.

| Section | What it does |
|---|---|
| `[search]` | `queries`: extra search terms (quote phrases; each pulls the newest 20 ads per source). `sources`: job boards (see Sources). |
| `[match]` | `min_score`, `max_items`, `new_hours` (NEW badge window), `required` (extra labels that also satisfy the field rule). |
| `[keywords]` | `label = [points, "words"]`, matched in the title, employer and summary. |
| `[title_penalties]` | Same format, negative points, title only. |
| `[summary_penalties]` | Same format, summary only (e.g. clinical or mouse studies). |
| `[exclude] employers` | Drops a job when the employer name or title contains any of these words. |

Tune with points and words; the code does not need to change.

## Run modes

| Command | Output | State file | Use |
|---|---|---|---|
| `python job_digest.py` (= `preview`) | `preview.html`; the list with a short summary of each job on stdout | none changed | testing a profile |
| `python job_digest.py local` | `local_digest.html`, opens a browser window when new jobs appear | `seen_local.json` | desktop scheduler |
| `python job_digest.py page` | `DIGEST.md`, `docs/index.html` | `seen.json` | GitHub Actions + Pages |
| `python job_digest.py mail` | email with new jobs | `seen_mail.json` | see [Mail](#mail) |

The script stops with a clear message on Python < 3.11, a TOML error or an unknown position in `profile.toml`, and when every fetch fails (the existing page is kept).

## Mail

- Settings come from environment variables: `SMTP_USER`, `SMTP_PASS` (Gmail app password), `MAIL_TO`. Optional: `SMTP_HOST` (default `smtp.gmail.com`), `SMTP_PORT` (default `465`; SSL only, so `587` does not work).
- Never put them in `profile.toml` or any committed file.
- **GitHub Actions (optional).** Add them under **Settings** → **Secrets and variables** → **Actions**. In `.github/workflows/job-digest.yml`, add this step before `Save` and add `seen_mail.json` to the `git add` line of `Save`:

  ```yaml
        - name: Mail new jobs
          run: python job_digest.py mail
          env:
            SMTP_USER: ${{ secrets.SMTP_USER }}
            SMTP_PASS: ${{ secrets.SMTP_PASS }}
            MAIL_TO: ${{ secrets.MAIL_TO }}
  ```

- **Local** (PowerShell; on macOS/Linux use `export SMTP_USER=...`):

  ```powershell
  $env:SMTP_USER = "you@gmail.com"; $env:SMTP_PASS = "your app password"; $env:MAIL_TO = "you@example.org"
  python job_digest.py mail
  ```

## Scheduling

**GitHub Actions.** `.github/workflows/job-digest.yml` runs `page` four times a day and commits `DIGEST.md`, `seen.json` and `docs/`. Cron times are UTC: edit the `cron:` lines for your time zone (08:00 at UTC−5 is `0 13 * * *`). Scheduled runs can start late; **Run workflow** runs it now.

**Windows** (PowerShell, daily at 08, 12, 17 and 21):

```powershell
$repo = "C:\path\to\job-digest"
$pyw  = (Get-Command pythonw.exe).Source
$act  = New-ScheduledTaskAction -Execute $pyw -Argument "job_digest.py local" -WorkingDirectory $repo
$trg  = 8, 12, 17, 21 | ForEach-Object { New-ScheduledTaskTrigger -Daily -At "$($_):00" }
$set  = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
Register-ScheduledTask -TaskName JobDigest -Action $act -Trigger $trg -Settings $set -Force
```

- If `Get-Command` finds no `pythonw.exe`, set `$pyw` to its full path. It sits next to `python.exe` (`where.exe python`).
- Output and errors go to `local_run.log`.

**macOS / Linux** (`crontab -e`, local time):

```
0 8,12,17,21 * * * cd /path/to/job-digest && python3 job_digest.py local >> local_run.log 2>&1
```

Use the full path of a Python 3.11+ interpreter (`which python3.11`); cron's default `python3` may be older.


cron may not be able to open a browser window; `local_digest.html` is still written. Use `mail` for a notification.

## `/jobs` in Claude Code

`/jobs` runs the preview, reads your `me.md` and picks the 5 best fits. For each: one line on why it fits, one on what to check (deadline, visa or citizenship, start date). It opens the ad only when the summary leaves one of these out. Run `/setup` first.

## Privacy

- Your CV is never committed. `me.md`, `private/` and `*.pdf`, `*.docx`, `*.doc`, `*.hwp`, `*.hwpx` are gitignored; keep the CV in `private/`.
- `me.md` holds no name, email, phone number or address.
- Before you push, `git remote -v` should show your own repo.
- If the repo is public, `profile.toml`, `DIGEST.md` and the Pages page are public too. GitHub Pages on a private repo requires a paid plan.

## Sources

Tested feeds; add any of them to `[search] sources`:

| Source | URL |
|---|---|
| Inside Higher Ed Careers (default) | `https://careers.insidehighered.com` |
| Science Careers | `https://jobs.sciencecareers.org` |
| Nature Careers (worldwide; locations end in a country code such as `(CN)`, so `countries` applies) | `https://www.nature.com/naturecareers` |

Other Madgex-based boards that serve `/jobsrss/` may work. PRs welcome; run `python test_job_digest.py` before opening one.

## License

MIT. See [LICENSE](LICENSE).
