Conventions and sources: [`../acceptance-cases.md`](../acceptance-cases.md).

## F9. Signed image route — §1.1 *Serving*, §6

| ID | Task | Given | When | Then | Ref |
| --- | --- | --- | --- | --- | --- |
| AC-RTE-01 | M3.3b | Valid signed URL for the job's current image, no session cookie | `GET` | `200`, `image/jpeg`, `Cache-Control: private, max-age=86400` | §6 |
| AC-RTE-02 | M3.3b | Numeric id; missing `sig`, tampered `sig`, `sig` for another `job_id`, or `exp` in the past | `GET` | `401` `{"detail": "Not authenticated"}` | §6 |
| AC-RTE-03 | M3.3b | Valid signature whose `v` is a replaced/removed image | `GET` | `404` `{"detail": "Not found"}` | §6 |
| AC-RTE-04 | M3.3b | Valid signature, job deleted | `GET` | `404` | §6 |
| AC-RTE-05 | M3.3b | Valid signature, file missing on disk | `GET` | `404` and one WARNING | §1.1, §6 |
| AC-RTE-06 | M3.2 | `now = 2026-12-02T10:00Z`, `SESSION_EXPIRE_MINUTES=1440` | `signed_image_url()` | `exp` = `2026-12-04T00:00Z`; a second call later the same UTC day returns the same URL | §1.1 |
| AC-RTE-07 | M3.2, M3.3b | Valid signed URL | Request at `now == exp` / at `exp − 1 s` | `401` / `200` | §1.1 |
| AC-RTE-08 | M3.3b | Numeric id of an existing job | A request with `exp=abc` or without `v` | `401`; never FastAPI's `422` | §6 *Parameter parsing* |
| AC-RTE-09 | M3.3b | The route's job lookup patched to raise `RuntimeError` (valid signature) *(updated r6)* | `GET` through a test client that returns server errors as responses (not the default re-raise) | `500` `{"detail": "Internal server error"}`, produced by the exception handler on the parent app; the body has no traceback, `sig`, or path | §6, M3.3b |
| AC-RTE-10 *(r3)* | M3.2 | `SESSION_EXPIRE_MINUTES=1440`; `now = 2026-12-02T00:00:00Z` and `now = 2026-12-02T23:59:59Z` | `signed_image_url()` | Both give `exp` = `2026-12-04T00:00Z` ("first UTC midnight **after**" is strict, which is what keeps `exp` stable over the whole UTC day) | §1.1 *Signed URL* |
| AC-RTE-11 *(r4)* | M3.3b | No session | `GET /api/v1/jobs/abc/image` with no `v`/`exp`/`sig`; and `GET /api/v1/jobs/abc/image?v=x&exp=abc&sig=zz` | Both `404` `{"detail": "Not found"}` (check 1, non-numeric `id`, runs before the signature check); never `401` or `422` | §6 *Parameter parsing* |
| AC-RTE-12 *(r4)* | M3.3b | No job `999` | `GET /api/v1/jobs/999/image` without `sig` / with a valid signature for `999` | `401` (the signature is checked before the lookup, so a missing job is not revealed) / `404` | §6 *Parameter parsing* |
| AC-RTE-13 *(r5)* | M3.3b | No session, no `v`/`exp`/`sig` | `GET /api/v1/jobs/{id}/image` with `id` = `-1`, `+7`, `١٢` (Arabic-Indic digits, percent-encoded in the URL), `%207` (`" 7"`), `7.0` | Each `404` `{"detail": "Not found"}`: check 1 requires `^[0-9]+$` (ASCII digits only), even where `int()` would accept the text; never `401` or `422` | §6 *Parameter parsing* |
| AC-RTE-14 *(r5)* | M3.3b | Job 7 with a current image; a valid signed URL for job 7 | Send the same query string to `/api/v1/jobs/007/image`; and `/api/v1/jobs/007/image` without `sig` | `200` `image/jpeg` (`007` matches `^[0-9]+$`, is parsed with `int()` to `7`, and the signature is verified against that integer) / `401` | §6 *Parameter parsing* check 1, §1.1 *Signed URL* |
