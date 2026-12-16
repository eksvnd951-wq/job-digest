# CLAUDE.md

job-digest ranks academic job ads from job-board RSS feeds against the user's profile. Stdlib-only Python ≥ 3.11.

## Files

- `job_digest.py`: the whole program. Modes: `preview` (the default with no argument), `local`, `page`, `mail` (README → Run modes).
- `profile.toml`: every personal setting. A simple-mode top block (`topics`, `fields`, `positions`, `avoid`, `countries`, `language`, `utc_offset`, `note`), then an optional fine-tuning block. Word rules are in its header.
- `examples/*.toml`: ready-to-use simple-mode profiles for other fields.
- `me.md`: private CV summary written by `/setup`, without name, email, phone or address. Gitignored.
- `private/`: the user's CV and other private files. Gitignored, as are `*.pdf`, `*.docx`, `*.doc`, `*.hwp`, `*.hwpx`.
- `seen.json` (page), `seen_local.json` (local), `seen_mail.json` (mail): first-seen times for the NEW badge, written by the script.
- `DIGEST.md`, `docs/index.html`: output of `page`, committed by the workflow.
- `.github/workflows/job-digest.yml`: runs `page` 4×/day (cron in UTC) and commits the output.
- `test_job_digest.py`: plain-assert tests.
- `.claude/commands/setup.md`, `jobs.md`: the `/setup` and `/jobs` commands.

The script exits with a clear message on Python < 3.11, a TOML error, an unknown `language` or position, an unknown `required` label, and when every fetch fails (the page is kept). Fix the profile, not the code.

## Commands

```
python job_digest.py           # preview: writes preview.html, prints the list with summaries, changes no state
python test_job_digest.py      # tests
```

## Rules

- Never commit or push the user's CV, `me.md` or anything under `private/`. Check `git status` before every commit.
- Before any push, run `git remote -v`. `origin` must be the user's own repo; if it is the template's original repo, stop and have the user create their repo with **Use this template** (or `git remote set-url origin <their repo>`).
- Ask before committing `profile.toml` to a public repo (`gh repo view --json visibility`).
- Never push without the user's OK.
- Write `profile.toml` in simple mode. Add fine-tuning sections only when tuning needs them.
- After editing `profile.toml`, always run `python job_digest.py` and summarize the top matches with their scores and reasons (the matched labels).
- To tune, change points and words in `profile.toml`, not code. Edit `job_digest.py` only for a requested feature or a bug, then run the tests.
- Don't edit `seen.json`, `seen_local.json` or `seen_mail.json` by hand.
