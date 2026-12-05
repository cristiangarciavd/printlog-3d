"""Spanish (es-AR) UI messages (spec §1.1 *Error Model*, §5 *UI texts*).

Every text is verbatim from §5. Applying the Pydantic rules at runtime
(choosing a text from an error's `type`, `loc` and context) is M2.2.
"""

from printlog.services.errors import ErrorCode

# --- Validation, by Pydantic error `type` (shown under the field) ---
REQUIRED = "Completá este campo."
REQUIRED_CHOICE = "Elegí una opción."
# Fields whose `missing` / `string_too_short` text is `REQUIRED_CHOICE`.
CHOICE_FIELDS = frozenset({"printer_id", "filament_id"})
MAX_LENGTH = "Máximo {max_length} caracteres."
GREATER_THAN_ZERO = "Tiene que ser mayor que 0."
NOT_NEGATIVE = "No puede ser negativo."
AT_LEAST = "Tiene que ser al menos {ge}."
AT_MOST = "El máximo es {le}."
INVALID_NUMBER = "Ingresá un número válido."
INVALID_DATE = "Ingresá una fecha válida (dd/mm/aaaa)."
UNIT_PRICE_NOT_ALLOWED = "El precio unitario solo se usa con Otro precio."

VALIDATION_MESSAGES: dict[str, str] = {
    "missing": REQUIRED,
    "string_too_short": REQUIRED,
    "string_too_long": MAX_LENGTH,
    "greater_than": GREATER_THAN_ZERO,
    # `ge == 0` uses `NOT_NEGATIVE`; any other `ge` uses `AT_LEAST`.
    "greater_than_equal": AT_LEAST,
    "less_than_equal": AT_MOST,
    "int_type": INVALID_NUMBER,
    "finite_number": INVALID_NUMBER,
    "decimal_parsing": INVALID_NUMBER,
    "timezone_aware": INVALID_DATE,
    "unit_price_not_allowed": UNIT_PRICE_NOT_ALLOWED,
}

# `{le}` in `AT_MOST`, by field, already formatted for es-AR.
MAX_VALUES: dict[str, str] = {
    "grams_used": "5.000,0 g",
    "print_time_minutes": "20.160 min",
    "power_watts": "5.000 W",
    "wear_cost_per_hour": "$ 100.000",
    "price_per_kg": "$ 2.000.000",
    "unit_price": "$ 300.000.000",
    "quantity": "1.000",
    "discount_percent": "100",
}

# --- Domain errors ---
ERROR_MESSAGES: dict[ErrorCode, str] = {
    ErrorCode.INACTIVE_PRINTER: "Esa impresora está inactiva. Elegí una activa.",
    ErrorCode.INACTIVE_FILAMENT: "Ese filamento está inactivo. Elegí uno activo.",
    ErrorCode.FAILURE_REASON_REQUIRED: "Contá qué falló para guardar una impresión fallida.",
    ErrorCode.FAILED_JOB_QUOTE: "No se puede cotizar una impresión fallida.",
    ErrorCode.ZERO_UNIT_PRICE: "El precio unitario es $ 0. Elegí otro precio para cotizar.",
    ErrorCode.PRINTED_AT_IN_FUTURE: "La fecha y hora no pueden ser posteriores a ahora.",
    ErrorCode.INVALID_IMAGE: (
        "La imagen es demasiado grande o no se pudo procesar. "
        "Probá con una más chica (JPG, PNG o WebP)."
    ),
}
NOT_FOUND = "Este elemento ya no existe. Se actualizó la lista."
UNEXPECTED_ERROR = "Algo salió mal. Probá de nuevo."

# --- /login ---
LOGIN_TITLE = "PrintLog 3D"
LOGIN_USERNAME = "Usuario"
LOGIN_PASSWORD = "Contraseña"
LOGIN_BUTTON = "Ingresar"
LOGIN_FAILED = "Usuario o contraseña incorrectos."
SESSION_EXPIRED = "Tu sesión expiró. Volvé a ingresar."

# --- Header (every authenticated page) ---
NAV_JOBS = "Trabajos"
NAV_CATALOGS = "Catálogos"
NAV_LOGOUT = "Salir"

# --- Catalog status (selector suffix, catalog badge) ---
INACTIVE = "inactivo"
