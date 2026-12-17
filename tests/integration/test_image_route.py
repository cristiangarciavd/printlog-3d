"""The signed image route `GET /api/v1/jobs/{id}/image` (spec §6, §1.1 *Serving*).

AC-RTE-01 to 05, 07, 08, 09, 11 to 14 (M3.3b); AC-AUTH-13 is in
`test_auth_middleware.py`.
"""

import io
import logging
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from printlog.schemas.filament import FilamentCreate
from printlog.schemas.print_job import PrintJobCreate, PrintJobUpdate
from printlog.schemas.printer import PrinterCreate
from printlog.services import clock, storage
from printlog.services import filament as filament_service
from printlog.services import print_job as job_service
from printlog.services import printer as printer_service
from tests.helpers import assert_no_markers

NOW = datetime(2026, 3, 1, 14, 37, 52, tzinfo=UTC)
NOT_FOUND = {"detail": "Not found"}
NOT_AUTHENTICATED = {"detail": "Not authenticated"}


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    monkeypatch.setattr(clock, "now", lambda: NOW)


@pytest.fixture
def anon(client):
    """The session-scoped client with no cookie: the route needs no session."""
    client.cookies.clear()
    return client


def capture_server_logs(caplog) -> None:
    """Capture every logger at DEBUG except `httpx`: its INFO line is the test
    client's own request (the browser side), not something the server logs."""
    caplog.set_level(logging.DEBUG)
    caplog.set_level(logging.WARNING, logger="httpx")


def set_clock(monkeypatch, value: datetime) -> None:
    monkeypatch.setattr(clock, "now", lambda: value)


def png_bytes(color=(200, 10, 10)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (40, 30), color).save(out, format="PNG")
    return out.getvalue()


def make_job(db, with_image=True):
    printer = printer_service.create_printer(
        db, PrinterCreate(name="Bambu Lab A1", power_watts=150, spare_parts_cost=500000, useful_life_hours=5000)
    )
    filament = filament_service.create_filament(
        db, FilamentCreate(brand="Grilon3", material="PLA", color="Negro", price_per_kg=20000)
    )
    data = PrintJobCreate(
        part_name="Engranaje",
        printer_id=printer.id,
        filaments=[{"filament_id": filament.id, "grams_used": 27.19}],
        print_time_minutes=56,
        status="OK",
    )
    if not with_image:
        return job_service.create_job(db, data)
    return job_service.create_job(db, data, image_intent="replace", image_data=png_bytes())


def stem(job) -> str:
    return job.image_path.removesuffix(".jpg")


def url_for(job) -> str:
    return storage.signed_image_url(job.id, stem(job), clock.now())


def query_of(url: str) -> dict[str, str]:
    return {key: values[0] for key, values in parse_qs(urlsplit(url).query).items()}


def assert_401(response) -> None:
    assert response.status_code == 401
    assert response.json() == NOT_AUTHENTICATED
    assert "cache-control" not in response.headers


def assert_404(response) -> None:
    assert response.status_code == 404
    assert response.json() == NOT_FOUND
    assert "cache-control" not in response.headers


# --- 200 ------------------------------------------------------------------------


def test_valid_url_serves_the_image_without_session(anon, db, caplog):  # AC-RTE-01
    job = make_job(db)
    url = url_for(job)
    capture_server_logs(caplog)
    response = anon.get(url, follow_redirects=False)
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.headers["cache-control"] == "private, max-age=86400"
    assert response.content == storage.image_file(job.image_path).read_bytes()
    assert_no_markers(caplog, [query_of(url)["sig"], url])


# --- Check 1: non-numeric id -> 404 ---------------------------------------------


@pytest.mark.parametrize("query", ["", "?v=x&exp=abc&sig=zz"])
def test_non_numeric_id_is_404(anon, db, query):  # AC-RTE-11
    assert_404(anon.get(f"/api/v1/jobs/abc/image{query}"))


@pytest.mark.parametrize(
    "raw_id", ["-1", "+7", "%D9%A1%D9%A2", "%207", "7.0"]
)
def test_id_not_ascii_digits_is_404(anon, db, raw_id):  # AC-RTE-13
    assert_404(anon.get(f"/api/v1/jobs/{raw_id}/image"))


@pytest.mark.parametrize(
    "raw_id", ["1" * 5000, "9" * 20, str(2**63)]
)
def test_id_too_large_is_404_never_500(db, raw_id):
    # Over Python's 4300-digit `int()` limit, or outside SQLite's 64-bit range:
    # no job can have it, so check 1 answers `404` even with a signature-shaped query.
    from printlog.main import app

    response = TestClient(app, raise_server_exceptions=False).get(
        f"/api/v1/jobs/{raw_id}/image?v=x&exp=1&sig={'a' * 64}"
    )
    assert_404(response)


def test_many_leading_zeros_still_name_the_job(anon, db):
    job = make_job(db)
    query = urlsplit(url_for(job)).query
    response = anon.get(f"/api/v1/jobs/{'0' * 5000}{job.id}/image?{query}")
    assert response.status_code == 200


def test_leading_zeros_parse_to_the_same_job(anon, db):  # AC-RTE-14
    for _ in range(6):
        make_job(db, with_image=False)
    job = make_job(db)
    assert job.id == 7
    query = urlsplit(url_for(job)).query
    response = anon.get(f"/api/v1/jobs/007/image?{query}")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert_401(anon.get("/api/v1/jobs/007/image"))


# --- Check 2: signature -> 401 --------------------------------------------------


def test_missing_sig_is_401(anon, db):  # AC-RTE-02
    job = make_job(db)
    q = query_of(url_for(job))
    assert_401(anon.get(f"/api/v1/jobs/{job.id}/image", params={"v": q["v"], "exp": q["exp"]}))


def test_tampered_sig_is_401(anon, db):  # AC-RTE-02
    job = make_job(db)
    q = query_of(url_for(job))
    tampered = ("0" if q["sig"][0] != "0" else "1") + q["sig"][1:]
    assert_401(anon.get(f"/api/v1/jobs/{job.id}/image", params={**q, "sig": tampered}))


def test_sig_of_another_job_is_401(anon, db):  # AC-RTE-02
    job = make_job(db)
    other = storage.signed_image_url(job.id + 1, stem(job), clock.now())
    query = urlsplit(other).query
    assert_401(anon.get(f"/api/v1/jobs/{job.id}/image?{query}"))


def test_exp_in_the_past_is_401(anon, db):  # AC-RTE-02
    job = make_job(db)
    old = storage.signed_image_url(job.id, stem(job), NOW - timedelta(days=10))
    assert int(query_of(old)["exp"]) < NOW.timestamp()
    assert_401(anon.get(old))


def test_uppercase_sig_is_401(anon, db):
    job = make_job(db)
    q = query_of(url_for(job))
    assert_401(anon.get(f"/api/v1/jobs/{job.id}/image", params={**q, "sig": q["sig"].upper()}))


@pytest.mark.parametrize(
    "change",
    [
        {"exp": "abc"},
        {"exp": "-1"},
        {"exp": ""},
        {"v": None},
        {"v": ""},
        {"sig": ""},
        {"exp": None},
        {"exp": "9" * 5000},
        {"exp": "9" * 30},
    ],
)
def test_malformed_query_is_401_never_422(db, change):  # AC-RTE-08
    from printlog.main import app

    job = make_job(db)
    q = {**query_of(url_for(job)), **change}
    params = {key: value for key, value in q.items() if value is not None}
    client = TestClient(app, raise_server_exceptions=False)
    assert_401(client.get(f"/api/v1/jobs/{job.id}/image", params=params))


def test_expiry_boundary(anon, db, monkeypatch):  # AC-RTE-07
    job = make_job(db)
    url = url_for(job)
    exp = datetime.fromtimestamp(int(query_of(url)["exp"]), UTC)
    set_clock(monkeypatch, exp)
    assert_401(anon.get(url))
    set_clock(monkeypatch, exp - timedelta(seconds=1))
    assert anon.get(url).status_code == 200


# --- Check 3: after a valid signature -> 404 ------------------------------------


def test_missing_job_is_401_without_sig_and_404_with_it(anon, db):  # AC-RTE-12
    assert_401(anon.get("/api/v1/jobs/999/image"))
    url = storage.signed_image_url(999, "0b7e9d1c-4c55-4c0a-9a43-3f6f0b1a2c3d", clock.now())
    assert_404(anon.get(url))


def test_replaced_image_url_is_404(anon, db):  # AC-RTE-03
    job = make_job(db)
    url = url_for(job)
    job_service.update_job(
        db, job.id, PrintJobUpdate(), image_intent="replace", image_data=png_bytes((0, 0, 200))
    )
    assert_404(anon.get(url))
    assert anon.get(url_for(job)).status_code == 200


def test_removed_image_url_is_404(anon, db):  # AC-RTE-03
    job = make_job(db)
    url = url_for(job)
    job_service.update_job(db, job.id, PrintJobUpdate(), image_intent="remove")
    assert job.image_path is None
    assert_404(anon.get(url))


def test_deleted_job_is_404(anon, db):  # AC-RTE-04
    job = make_job(db)
    url = url_for(job)
    job_service.delete_job(db, job.id)
    assert_404(anon.get(url))


def test_v_not_current_is_404_even_with_its_own_valid_sig(anon, db):
    # The file is found from `job.image_path`, never from `v`.
    job = make_job(db)
    other = make_job(db)
    url = storage.signed_image_url(job.id, stem(other), clock.now())
    assert_404(anon.get(url))


def test_file_missing_on_disk_is_404_with_one_warning(anon, db, caplog):  # AC-RTE-05
    job = make_job(db)
    url = url_for(job)
    storage.image_file(job.image_path).unlink()
    capture_server_logs(caplog)
    assert_404(anon.get(url))
    warnings = [
        r for r in caplog.records
        if r.name == "printlog.api.images" and r.levelno == logging.WARNING
    ]
    assert len(warnings) == 1
    assert f"job_id={job.id}" in warnings[0].getMessage()
    q = query_of(url)
    assert_no_markers(caplog, [q["sig"], url, f"exp={q['exp']}"])


# --- 500 ------------------------------------------------------------------------


def test_unexpected_error_is_generic_500(client, db, monkeypatch, caplog):  # AC-RTE-09
    from printlog.main import app

    job = make_job(db)
    url = url_for(job)

    def boom(*args, **kwargs):
        raise RuntimeError("boom /secret/path")

    monkeypatch.setattr(job_service, "get_job", boom)
    capture_server_logs(caplog)
    response = TestClient(app, raise_server_exceptions=False).get(url)
    assert response.status_code == 500
    assert response.text == '{"detail":"Internal server error"}'
    assert response.json() == {"detail": "Internal server error"}
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert len(errors) == 1
    message = errors[0].getMessage()
    assert "RuntimeError" in message
    assert f"/api/v1/jobs/{job.id}/image" in message
    assert "?" not in message
    assert errors[0].exc_info is None
    assert_no_markers(caplog, [query_of(url)["sig"], url, "boom", "/secret/path"])
