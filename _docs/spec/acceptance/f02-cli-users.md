Conventions and sources: [`../acceptance-cases.md`](../acceptance-cases.md).

## F2. CLI user management — §1.1 *CLI interface*

| ID | Task | Given | When | Then | Ref |
| --- | --- | --- | --- | --- | --- |
| AC-CLI-01 | M1.2a | Empty DB, no `SECRET_KEY`/`STORAGE_SECRET`, `PRINTLOG_PASSWORD` of 10 chars | `create-admin ana` | Migrations applied, user `ana` created, stdout `User "ana" created.`, exit `0` | §1.1 |
| AC-CLI-02 | M1.2a | Empty DB | `create-admin " Ana "` | Stored username is `ana` | §1.1 *Username rules* |
| AC-CLI-03 | M1.2a | User `ana` exists | `create-admin ANA` | One English line on stderr, exit `1`, no new row | §1.1 |
| AC-CLI-04 | M1.2a | — | `create-admin ab`, `create-admin "a b"`, `create-admin ána`, a 51-char username | Exit `1` each, no row | §1.1 |
| AC-CLI-05 | M1.2a | `PRINTLOG_PASSWORD` of 9 chars / of exactly 10 chars | `create-admin bob` | 9 chars: exit `1`; 10 chars: exit `0` | §1.1 |
| AC-CLI-06 | M1.2a | Interactive TTY, `PRINTLOG_PASSWORD` unset | `create-admin bob`, two different passwords typed | Exit `1`, no row | §1.1 |
| AC-CLI-07 | M1.2a | Interactive TTY, `PRINTLOG_PASSWORD` set | `create-admin bob` | No prompt; the env password is used | §1.1 |
| AC-CLI-08 | M1.2a | No user `ghost` | `set-password ghost` | Exit `1` | §1.1 |
| AC-CLI-09 | M1.2a, M1.2b | `ana` logged in on the dashboard (`token_version = 0`) | `set-password ANA` | `ana.token_version = 1`; the next page load or mutating action in the open tab redirects to `/login` | §1.1, checklist 2 |
| AC-CLI-10 | M1.2a | — | No subcommand, unknown subcommand, or missing argument | Exactly one line on stderr, exit `1` (not argparse's `2`) | §1.1 |
| AC-CLI-11 | M1.2a | `PRINTLOG_PASSWORD=""` (set but empty) | `create-admin bob` or `set-password ana` | Counts as set and fails the 10-character rule: exit `1`, no change | §1.1 |
| AC-CLI-12 | M1.2a | User `ana` with password P1 | `set-password ana` with a valid P2 | One stdout line, exit `0`; login with P1 fails, with P2 succeeds | §1.1 |
| AC-CLI-13 *(r3)* | M1.2a | `PRINTLOG_PASSWORD="  secreto  "` (7 letters + 4 spaces = 11 chars) / `"  secre  "` (5 letters + 4 spaces = 9 chars) | `create-admin bob` | 11 chars: exit `0`, and the stored hash verifies `"  secreto  "` but not `"secreto"`; 9 chars: exit `1` (spaces count, passwords are never trimmed) | §1.1 |
| AC-CLI-14 *(r3)* | M1.2a | `SECRET_KEY` set to 5 characters, `STORAGE_SECRET` unset | `create-admin ana` | Works (exit `0`): the CLI never calls `require_web_secrets()` and never writes `.env` | §1.1 *Authentication* |
| AC-CLI-15 *(r6)* | M1.2a | Empty DB; `clock.now()` patched to `2026-12-02T10:00:00Z` | `services/user.py` creates `" Ana "` with a 10-char password; then `services/auth.py` verifies the credentials and builds the session values | User `ana` stored with an argon2 hash (never the plaintext) and `token_version 0`; the right password verifies; a wrong password, an unknown username, and an invalid username (`"a"`) all fail the same way (no distinction a caller could show); the session values are `user_id`, `token_version = 0`, and `login_at` as an ISO 8601 string ending in `Z` that parses back to `2026-12-02T10:00:00` UTC. The CLI and the UI tests use this same `create user` function | §1.1, M1.2a *Tests* |
