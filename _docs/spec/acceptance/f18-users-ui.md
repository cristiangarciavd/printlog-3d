Conventions and sources: [`../acceptance-cases.md`](../acceptance-cases.md).

## F18. User account in the UI (decision D25) — §1.1 *Authentication*, §5 `/account`

Task #74. User `ana` is logged in unless the row says otherwise. Sign-up from the login page (`ALLOW_SIGNUP`) is #77 and gets its own cases.

| ID | Task | Given | When | Then | Ref |
| --- | --- | --- | --- | --- | --- |
| AC-USR-01 | #74 | Logged in / no session | Look at the header; `GET /account` | The header shows **Trabajos** \| **Catálogos** \| **Mi cuenta** (`/account`) \| **Salir**; without a session `/account` redirects to `/login` | §1.1, §5 *Layout* |
| AC-USR-02 | #74 | — | Open `/account` | Title `Mi cuenta`, the line *"Usuario actual: ana"*, a `Usuario` form (`Nombre de usuario` prefilled with `ana`, **Guardar usuario**) and a `Contraseña` form (`Contraseña actual`, `Nueva contraseña`, `Repetir nueva contraseña`, **Cambiar contraseña**) | §5 `/account` |
| AC-USR-03 | #74 | — | Save the username `Ana.Perez2` | Stored as `ana.perez2`; notify *"Usuario actualizado."* (`positive`); the page shows *"Usuario actual: ana.perez2"*; the session stays valid (same `token_version`); login works as `ana.perez2` and no longer as `ana` | §1.1 *Username rules*, §5 |
| AC-USR-04 | #74 | — | Save `ab`, `ana perez`, or 51 characters | *"Usá de 3 a 50 caracteres: letras, números, punto, guion o guion bajo."* under the input; nothing saved | §1.1 *Username rules* |
| AC-USR-05 | #74 | User `bob` exists | Save `bob` or `BOB`; or `bob` while the lookup misses it (race on the unique constraint) | *"Ese nombre de usuario ya existe."* under the input; nothing saved | §1.1, §3.1 |
| AC-USR-06 | #74 | — | Save `ana`, `ANA` or `" Ana "` | No write, no notify, no error (decision D20 spirit) | §5 *Success notifications* |
| AC-USR-07 | #74 | `ana` also has another session | Correct current password, new password of 10+ characters twice, **Cambiar contraseña** | Hash updated, `token_version` + 1, notify *"Contraseña cambiada."* (`positive`), the three inputs are cleared; this tab's stored `token_version` is updated, so it stays logged in; the other session goes to `/login` on its next page load or mutating event | §1.1 `token_version` |
| AC-USR-08 | #74 | — | Wrong current password | *"La contraseña actual no es correcta."* under `Contraseña actual`; hash and `token_version` unchanged | §1.1 |
| AC-USR-09 | #74 | — | New password of 9 characters; new and repeat differ (also only by a trailing space); new with spaces at both ends | *"Mínimo 10 caracteres."* under `Nueva contraseña` / *"Las contraseñas no coinciden."* under `Repetir nueva contraseña`; nothing changed / the password is stored untrimmed. An empty current password shows *"Completá este campo."* | §1.1 |
| AC-USR-10 | #74 | — | New password equal to the current one | Accepted like any other change (`token_version` + 1) | — |
| AC-USR-11 | #74 | Session expired while `/account` is open | Click **Guardar usuario** or **Cambiar contraseña** | Notify *"Tu sesión expiró. Volvé a ingresar."*, `/login`; nothing changed | §1.1 `@require_user` |
| AC-USR-12 | #74 | — | Double-click **Guardar usuario** / **Cambiar contraseña** | One change (one notify; `token_version` + 1 only once): each button has its own `InFlightGuard`; the rename and the argon2 verify / hash run in `run.io_bound`, never on the event loop | §5 *No double submit* |
| AC-USR-13 | #74 | Log capture at `DEBUG` | Rename, change the password, try a wrong current password | Records `Renamed user <id>` and `Changed password of user <id>`; no record contains a username or a password | §1.1 *No customer data or credentials in logs* |
| AC-USR-14 | #74 | — | Call `rename_user(db, user_id, new_username)` and `change_password(db, user_id, current, new)` | They reuse `normalize_username()` / `check_password()`; `rename_user` returns `False` with no write for the same name and raises `UserExistsError` for a taken one; `change_password` returns the new `token_version` and raises `WrongPasswordError` for a wrong current password; the CLI is unchanged | §1.1 |
