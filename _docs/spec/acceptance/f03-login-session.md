Conventions and sources: [`../acceptance-cases.md`](../acceptance-cases.md).

## F3. Login, session & access — §1.1 *Authentication*, §5

| ID | Task | Given | When | Then | Ref |
| --- | --- | --- | --- | --- | --- |
| AC-AUTH-01 | M1.2b | User `ana` exists | Login with correct credentials | Redirect to `/`; `app.storage.user` has `user_id`, `token_version`, `login_at` (UTC ISO 8601 with `Z`) | §1.1 |
| AC-AUTH-02 | M1.2b | User `ana` exists | Login with a wrong password | *"Usuario o contraseña incorrectos."* | §1.1, §5 |
| AC-AUTH-03 | M1.2b | User `ana` exists | Login as `Ana` or `" ana "` | Login succeeds (trimmed, case-insensitive lookup) | §1.1 |
| AC-AUTH-04 | M1.2b | — | Login as `a`, or with an empty username | Same generic error as AC-AUTH-02 (the rules are not revealed) | §1.1 |
| AC-AUTH-05 | M1.2b | No session | `GET /`, `GET /catalogs` | Redirect to `/login` | §1.1, §7 |
| AC-AUTH-06 | M1.2b | No session | `GET /login`; `GET /_nicegui_ws/socket.io/?EIO=4&transport=polling` | `200`; not redirected | §7 *Middleware* |
| AC-AUTH-07 | M1.2b | Valid session | Open `/login` | Redirect to `/` | §5 |
| AC-AUTH-08 | M1.2b | `login_at` 25 h ago, `SESSION_EXPIRE_MINUTES=1440`, activity in between | Page load | Redirect to `/login` (absolute expiry) | §1.1 |
| AC-AUTH-09 | M1.2b | Session expired while the job modal is open | Click **Guardar** | Notify *"Tu sesión expiró. Volvé a ingresar."*, navigate to `/login`, nothing is saved | §1.1 |
| AC-AUTH-10 | M1.2b | Logged-in user's row deleted from the DB | Next page load or mutating action | Redirect to `/login` | §1.1, §7 *Auth* |
| AC-AUTH-11 | M1.2b | Logged in | Click **Salir** | `app.storage.user` is cleared and the browser goes to `/login`; a later `/` redirects to `/login` | §1.1, §5 |
| AC-AUTH-12 | M1.2b | `login_at = T`, `minutes = 60` | `is_session_expired(T, T + 60 min, 60)` / `(T, T + 59 min 59 s, 60)` | `True` / `False` (`now >= login_at + minutes`) | §1.1 |
| AC-AUTH-13 | M1.2b | No session | `GET /favicon.ico`; `GET /api/v1/jobs/1/image` without `sig` | Not redirected to `/login`; the image request gets `401` | §1.1 *Two layers* |
| AC-AUTH-14 | M1.2b | Session whose `token_version` no longer matches | Page load | Middleware clears `app.storage.user` and redirects to `/login` (tested as UI test (2b), see AC-UIT-09) | §1.1, §7 |
| AC-AUTH-15 | M1.2b | Session that is valid by `token_version` but expired | Open `/login` | The login form is shown (no redirect to `/`) | §5 |
| AC-AUTH-16 | M2.2 | Session expired, `/catalogs` open | Click **Reactivar** on an inactive printer | Notify *"Tu sesión expiró. Volvé a ingresar."*, `/login`, the printer stays inactive | §1.1, §5 *Mutating handlers* |
| AC-AUTH-17 *(r3)* | M1.2b | User `bob` created with password `"  secreto  "` | Login with `"secreto"` / with `"  secreto  "` | Generic error / success (the login form does not trim passwords) | §1.1 |
| AC-AUTH-18 *(r6)* | M1.2b | No session | `GET /login-help` (a path that starts with `/login` and has no page) | Not redirected to `/login` (the `/login` prefix is public; accepted in §1.1); no page exists, so no application data is returned | §1.1 *Two layers* (`PUBLIC_PREFIXES`) |
