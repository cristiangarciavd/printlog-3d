"""Error model and Spanish messages (spec §1.1 *Error Model*, §5 *UI texts*).

AC-ERR-01, AC-ERR-04.
"""

import pytest

from printlog.services.errors import DomainError, ErrorCode, NotFoundError
from printlog.ui import messages

FIELDS = {
    "inactive_printer": "printer_id",
    "inactive_filament": "filament_id",
    "duplicate_filament": "filament_id",
    "inactive_supply": "supply_id",
    "duplicate_supply": "supply_id",
    "failure_reason_required": "failure_reason",
    "printed_at_in_future": "printed_at",
    "invalid_image": "image",
    "failed_job_quote": None,
    "zero_unit_price": None,
}


def test_error_code_members():
    assert {member.value for member in ErrorCode} == set(FIELDS)
    assert len(ErrorCode) == 10


@pytest.mark.parametrize("code", list(ErrorCode))
def test_domain_error_keeps_code_and_field(code):
    error = DomainError(code, FIELDS[code.value])
    assert error.code is code
    assert error.field == FIELDS[code.value]


@pytest.mark.parametrize("code", list(ErrorCode))
def test_domain_error_rejects_another_field(code):
    # AC-ERR-04
    wrong = "notes" if FIELDS[code.value] is None else None
    with pytest.raises(ValueError):
        DomainError(code, wrong)
    with pytest.raises(ValueError):
        DomainError(code, "part_name")


def test_domain_error_rejects_a_plain_string():
    with pytest.raises(TypeError):
        DomainError("failure_reason_required", "failure_reason")


def test_not_found_error():
    error = NotFoundError("print_job", "job_id")
    assert (error.resource, error.loc, error.index) == ("print_job", "job_id", None)
    assert str(error) == "print_job not found (job_id)"


def test_line_errors_carry_the_index():  # AC-ERR-04 (D26: the line index is carried too)
    error = DomainError(ErrorCode.DUPLICATE_FILAMENT, "filament_id", index=1)
    assert (error.code, error.field, error.index) == (
        ErrorCode.DUPLICATE_FILAMENT,
        "filament_id",
        1,
    )
    assert DomainError(ErrorCode.INACTIVE_PRINTER, "printer_id").index is None
    missing = NotFoundError("filament", "filament_id", index=2)
    assert (missing.resource, missing.loc, missing.index) == ("filament", "filament_id", 2)
    assert str(missing) == "filament not found (filament_id, line 2)"
    # D27: supply lines too (AC-ERR-04).
    supply = DomainError(ErrorCode.DUPLICATE_SUPPLY, "supply_id", index=3)
    assert (supply.field, supply.index) == ("supply_id", 3)
    assert DomainError(ErrorCode.INACTIVE_SUPPLY, "supply_id", index=0).index == 0
    gone = NotFoundError("supply", "supply_id", index=1)
    assert (gone.resource, gone.loc, gone.index) == ("supply", "supply_id", 1)


def test_every_error_has_a_message():
    # AC-ERR-01: a member added without a message fails here.
    for code in ErrorCode:
        assert messages.ERROR_MESSAGES.get(code, "").strip(), code
    assert set(messages.ERROR_MESSAGES) == set(ErrorCode)
    assert messages.NOT_FOUND.strip()
    assert messages.UNEXPECTED_ERROR.strip()


def test_texts_verbatim():
    m = messages
    assert m.ERROR_MESSAGES[ErrorCode.FAILURE_REASON_REQUIRED] == (
        "Contá qué falló para guardar una impresión fallida."
    )
    assert m.ERROR_MESSAGES[ErrorCode.INVALID_IMAGE] == (
        "La imagen es demasiado grande o no se pudo procesar. "
        "Probá con una más chica (JPG, PNG o WebP)."
    )
    assert m.ERROR_MESSAGES[ErrorCode.ZERO_UNIT_PRICE] == (
        "El precio unitario es $ 0. Elegí otro precio para cotizar."
    )
    assert m.ERROR_MESSAGES[ErrorCode.DUPLICATE_FILAMENT] == "Ese filamento ya está en otra línea."
    assert m.ERROR_MESSAGES[ErrorCode.INACTIVE_SUPPLY] == "Ese insumo está inactivo. Elegí uno activo."
    assert m.ERROR_MESSAGES[ErrorCode.DUPLICATE_SUPPLY] == "Ese insumo ya está en otra línea."
    assert m.NOT_FOUND == "Este elemento ya no existe. Se actualizó la lista."
    assert m.UNEXPECTED_ERROR == "Algo salió mal. Probá de nuevo."
    assert m.LOGIN_FAILED == "Usuario o contraseña incorrectos."
    assert m.SESSION_EXPIRED == "Tu sesión expiró. Volvé a ingresar."
    assert (m.LOGIN_TITLE, m.LOGIN_USERNAME, m.LOGIN_PASSWORD, m.LOGIN_BUTTON) == (
        "PrintLog 3D", "Usuario", "Contraseña", "Ingresar",
    )
    assert m.REQUIRED == "Completá este campo."
    assert m.REQUIRED_CHOICE == "Elegí una opción."
    assert m.CHOICE_FIELDS == {"printer_id", "filament_id", "supply_id"}
    assert m.MAX_LENGTH.format(max_length=100) == "Máximo 100 caracteres."
    assert m.AT_LEAST.format(ge=1) == "Tiene que ser al menos 1."
    assert m.NOT_NEGATIVE == "No puede ser negativo."
    assert m.INVALID_DATE == "Ingresá una fecha válida (dd/mm/aaaa)."
    # No mojibake: accents stay single code points.
    for text in (m.REQUIRED, m.LOGIN_PASSWORD, m.UNEXPECTED_ERROR):
        assert "Ã" not in text and "�" not in text


def test_validation_types():
    assert set(messages.VALIDATION_MESSAGES) == {
        "missing", "string_too_short", "string_too_long", "greater_than",
        "greater_than_equal", "less_than_equal", "int_type", "finite_number",
        "decimal_parsing", "timezone_aware", "unit_price_not_allowed", "otro_field_not_allowed",
        "labour_field_not_allowed",
    }
    assert all(text.strip() for text in messages.VALIDATION_MESSAGES.values())


def test_max_values_map():
    assert messages.MAX_VALUES == {
        "grams_used": "5.000,0 g",
        "print_time_minutes": "20.160 min",
        "power_watts": "10.000 W",
        "spare_parts_cost": "$ 500.000.000",  # D30
        "useful_life_hours": "100.000 h",
        "kwh_cost": "$ 10.000",
        "error_margin_percent": "100",
        "labour_rate_per_hour": "$ 1.000.000",
        ("design", "amount"): "$ 10.000.000",
        ("postprocess", "amount"): "$ 10.000.000",
        ("design", "rate"): "$ 1.000.000",
        ("postprocess", "rate"): "$ 1.000.000",
        ("design", "minutes"): "20.160 min",
        ("postprocess", "minutes"): "20.160 min",
        "price_per_kg": "$ 2.000.000",
        "unit_cost": "$ 1.000.000",
        "unit_price": "$ 300.000.000",
        "quantity": "1.000",
        ("supplies", "quantity"): "100",  # D27: a supply line's quantity, by the loc tail
        "discount_percent": "100",
        "commission_percent": "99",  # D32, calculator
    }
    assert messages.AT_MOST.format(le=messages.MAX_VALUES["grams_used"]) == (
        "El máximo es 5.000,0 g."
    )
