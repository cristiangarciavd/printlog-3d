"""Spanish (es-AR) UI messages (spec §1.1 *Error Model*, §5 *UI texts*).

Every text is verbatim from §5. `validation_message()` turns one Pydantic
error (`type`, `loc`, `ctx`) into the Spanish text shown under its field.
"""

from collections.abc import Mapping
from typing import Any

from printlog.services.errors import ErrorCode

# --- Validation, by Pydantic error `type` (shown under the field) ---
REQUIRED = "Completá este campo."
REQUIRED_CHOICE = "Elegí una opción."
# Fields whose `missing` / `string_too_short` text is `REQUIRED_CHOICE`.
CHOICE_FIELDS = frozenset({"printer_id", "filament_id", "supply_id"})
MAX_LENGTH = "Máximo {max_length} caracteres."
GREATER_THAN_ZERO = "Tiene que ser mayor que 0."
NOT_NEGATIVE = "No puede ser negativo."
AT_LEAST = "Tiene que ser al menos {ge}."
AT_MOST = "El máximo es {le}."
INVALID_NUMBER = "Ingresá un número válido."
# UI parse message (§5 *Numeric input*), not a Pydantic type.
DECIMAL_COMMA = "Usá coma para los decimales (ej.: 27,32)."
INVALID_DATE = "Ingresá una fecha válida (dd/mm/aaaa)."
UNIT_PRICE_NOT_ALLOWED = "El precio unitario solo se usa con Otro precio."
# D27: a catalog supply line with a name or unit cost; the job modal never sends one
OTRO_FIELD_NOT_ALLOWED = "Este dato solo se usa con Otro."
# D30: a labour item field its mode does not take; the job modal never sends one
LABOUR_FIELD_NOT_ALLOWED = "Este dato no se usa con esta forma de cobro."
# `too_short` / `too_long` on a whole list, by its field (D26, D27; shown under the section title)
LIST_TOO_SHORT: dict[str, str] = {"filaments": "Agregá al menos un filamento."}
LIST_TOO_LONG: dict[str, str] = {
    "filaments": "Máximo 16 filamentos.",
    "supplies": "Máximo 10 insumos.",
}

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
    "otro_field_not_allowed": OTRO_FIELD_NOT_ALLOWED,
    "labour_field_not_allowed": LABOUR_FIELD_NOT_ALLOWED,
}

# `{le}` in `AT_MOST`, by field, already formatted for es-AR. A line field is
# looked up first by the tail of its `loc` (`("supplies", "quantity")`), so the
# supply line's quantity and the quote's `quantity` stay separate.
MAX_VALUES: dict[str | tuple[str, str], str] = {
    "grams_used": "5.000,0 g",
    "print_time_minutes": "20.160 min",
    "power_watts": "10.000 W",
    # Printer `R` and `L` (D30); `useful_life_hours` below 1 uses `AT_LEAST`.
    "spare_parts_cost": "$ 500.000.000",
    "useful_life_hours": "100.000 h",
    # Variables (D30)
    "kwh_cost": "$ 10.000",
    "error_margin_percent": "100",
    "labour_rate_per_hour": "$ 1.000.000",
    # Labour items (D30); `minutes` below 1 uses `AT_LEAST`.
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
    ("supplies", "quantity"): "100",
    "discount_percent": "100",
    "commission_percent": "99",  # D32, calculator
}



def validation_message(error: Mapping[str, Any]) -> str:
    """The Spanish text for one Pydantic error (`ValidationError.errors()` item).

    The field is the last string in `loc` (a filament line error,
    `("filaments", 0, "grams_used")`, names `grams_used`). A type with no
    entry, or an entry whose context is missing, gives `UNEXPECTED_ERROR`; it
    never raises.
    """
    error_type = error.get("type")
    ctx = error.get("ctx") or {}
    names = [part for part in error.get("loc", ()) if isinstance(part, str)]
    field = names[-1] if names else None
    try:
        if error_type in ("missing", "string_too_short"):
            return REQUIRED_CHOICE if field in CHOICE_FIELDS else REQUIRED
        if error_type == "string_too_long":
            return MAX_LENGTH.format(max_length=ctx["max_length"])
        if error_type == "greater_than_equal":
            ge = ctx["ge"]
            return NOT_NEGATIVE if ge == 0 else AT_LEAST.format(ge=ge)
        if error_type == "less_than_equal":
            le = MAX_VALUES.get(tuple(names[-2:])) or MAX_VALUES.get(field) or ctx["le"]  # type: ignore[arg-type]
            return AT_MOST.format(le=le)
        if error_type == "too_short":
            return LIST_TOO_SHORT[field]  # type: ignore[index]  # KeyError -> UNEXPECTED_ERROR
        if error_type == "too_long":
            return LIST_TOO_LONG[field]  # type: ignore[index]
        return VALIDATION_MESSAGES[error_type]
    except (KeyError, TypeError):
        return UNEXPECTED_ERROR


# --- Domain errors ---
ERROR_MESSAGES: dict[ErrorCode, str] = {
    ErrorCode.INACTIVE_PRINTER: "Esa impresora está inactiva. Elegí una activa.",
    ErrorCode.INACTIVE_FILAMENT: "Ese filamento está inactivo. Elegí uno activo.",
    ErrorCode.DUPLICATE_FILAMENT: "Ese filamento ya está en otra línea.",
    ErrorCode.INACTIVE_SUPPLY: "Ese insumo está inactivo. Elegí uno activo.",
    ErrorCode.DUPLICATE_SUPPLY: "Ese insumo ya está en otra línea.",
    ErrorCode.FAILURE_REASON_REQUIRED: "Contá qué falló para guardar una impresión fallida.",
    ErrorCode.FAILED_JOB_QUOTE: "No se puede cotizar una impresión fallida.",
    ErrorCode.ZERO_UNIT_PRICE: "El precio unitario es $ 0. Elegí otro precio para cotizar.",
    ErrorCode.PRINTED_AT_IN_FUTURE: "La fecha no puede ser posterior a hoy.",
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
SIGNUP_LINK = "Crear usuario"

# --- /signup (D25; behind ALLOW_SIGNUP; the inputs reuse LOGIN_USERNAME / LOGIN_PASSWORD) ---
SIGNUP_TITLE = "Crear usuario"
SIGNUP_REPEAT_PASSWORD = "Repetir contraseña"
SIGNUP_BUTTON = "Crear usuario"
SIGNUP_LOGIN_LINK = "Ingresar"
USER_CREATED = "Usuario creado."

# --- Header (every authenticated page) ---
NAV_JOBS = "Trabajos"
NAV_CALCULATOR = "Calculadora"  # D32, between Trabajos and Catálogos y variables
NAV_CATALOGS = "Catálogos"
# D30: the header link and the `/catalogs` title become this (#121 switches them)
CATALOGS_AND_VARIABLES = "Catálogos y variables"
NAV_ACCOUNT = "Mi cuenta"
NAV_LOGOUT = "Salir"

# --- /account (D25; the title is `NAV_ACCOUNT`, "Mi cuenta") ---
ACCOUNT_CURRENT_USER = "Usuario actual: {username}"
ACCOUNT_USERNAME_SECTION = "Usuario"
ACCOUNT_USERNAME = "Nombre de usuario"
SAVE_USERNAME = "Guardar usuario"
ACCOUNT_PASSWORD_SECTION = "Contraseña"
CURRENT_PASSWORD = "Contraseña actual"
NEW_PASSWORD = "Nueva contraseña"
REPEAT_PASSWORD = "Repetir nueva contraseña"
CHANGE_PASSWORD = "Cambiar contraseña"
USERNAME_SAVED = "Usuario actualizado."
PASSWORD_CHANGED = "Contraseña cambiada."
INVALID_USERNAME = "Usá de 3 a 50 caracteres: letras, números, punto, guion o guion bajo."
USERNAME_TAKEN = "Ese nombre de usuario ya existe."
WRONG_CURRENT_PASSWORD = "La contraseña actual no es correcta."
PASSWORD_TOO_SHORT = "Mínimo 10 caracteres."
PASSWORDS_DIFFER = "Las contraseñas no coinciden."

# --- Catalog status (selector suffix, catalog badge) ---
INACTIVE = "inactivo"
ACTIVE = "activo"

# --- /catalogs ---
CATALOGS_TITLE = "Catálogos"
PRINTERS_TITLE = "Impresoras"
FILAMENTS_TITLE = "Filamentos"
SUPPLIES_TITLE = "Insumos"
CATALOGS_HINT = "Editar o desactivar un ítem no cambia los trabajos ya registrados."
# Variables section (D30, #121): title, hint, labels, the margin helper, button
# and notify (the kWh and rate helpers are the money helper `= $ 150`)
VARIABLES_TITLE = "Variables"
VARIABLES_HINT = (
    "Los trabajos nuevos usan el kWh y el margen de error; los ya registrados "
    "los toman con Recalcular con precios actuales. La tarifa de mano de obra "
    "solo se propone al cargar un trabajo."
)
VARIABLES_KWH = "Precio del kWh ($)"
VARIABLES_MARGIN = "Margen de error (%)"
VARIABLES_LABOUR_RATE = "Tarifa de mano de obra ($/h)"
PERCENT_HELPER = "= {n} %"
SAVE_VARIABLES = "Guardar variables"
VARIABLES_SAVED = "Variables guardadas."
NEW_PRINTER = "Nueva impresora"
NEW_FILAMENT = "Nuevo filamento"
NEW_SUPPLY = "Nuevo insumo"
EDIT = "Editar"
DEACTIVATE = "Desactivar"
REACTIVATE = "Reactivar"
SAVE = "Guardar"
CANCEL = "Cancelar"
EDIT_PRINTER = "Editar impresora"
EDIT_FILAMENT = "Editar filamento"
EDIT_SUPPLY = "Editar insumo"
# Discard confirmation (unsaved changes in a create/edit modal, D17)
DISCARD_TITLE = "¿Descartar los cambios?"
DISCARD_TEXT = "Lo que cambiaste no se va a guardar."
KEEP_EDITING = "Seguir editando"
DISCARD = "Descartar"
# Modal labels
PRINTER_NAME = "Nombre"
PRINTER_POWER = "Potencia (W)"
PRINTER_SPARE_PARTS = "Precio de repuestos ($)"
PRINTER_USEFUL_LIFE = "Vida útil (h)"
# The helper line below them while both are valid (D30); `{n}` is `ceil(R / L)`, es-AR
PRINTER_WEAR_HINT = "Desgaste: $ {n} por hora."
FILAMENT_MATERIAL = "Material"
FILAMENT_COLOR = "Color"
FILAMENT_BRAND = "Marca"
FILAMENT_PRICE = "Precio ($/kg)"
SUPPLY_NAME = "Nombre"
SUPPLY_UNIT_COST = "Costo unitario ($)"
# Table headers
HEADER_NAME = "Nombre"
HEADER_POWER = "Potencia"
HEADER_SPARE_PARTS = "Repuestos"
HEADER_USEFUL_LIFE = "Vida útil"
HEADER_WEAR = "Desgaste"
HEADER_MATERIAL = "Material"
HEADER_COLOR = "Color"
HEADER_BRAND = "Marca"
HEADER_PRICE = "Precio"
HEADER_UNIT_COST = "Costo unitario"
HEADER_STATUS = "Estado"
HEADER_ACTIONS = "Acciones"
NO_PRINTERS = "Todavía no cargaste impresoras."
NO_FILAMENTS = "Todavía no cargaste filamentos."
NO_SUPPLIES = "Todavía no cargaste insumos."

# `/catalogs` tabs, filters and pager (D31).
TAB_VARIABLES = "Variables e impresoras"
TAB_FILAMENTS = "Filamentos"
TAB_SUPPLIES = "Insumos"
SEARCH_PRINTER = "Buscar impresora"
SEARCH_FILAMENT = "Buscar filamento"
SEARCH_FILAMENT_HINT = "Material, color o marca"
SEARCH_SUPPLY = "Buscar insumo"
FILTER_MATERIAL = "Material"
FILTER_STATUS = "Estado"
STATUS_ALL_F = "Todas"
STATUS_ACTIVE_F = "Activas"
STATUS_INACTIVE_F = "Inactivas"
STATUS_ALL_M = "Todos"
STATUS_ACTIVE_M = "Activos"
STATUS_INACTIVE_M = "Inactivos"
CLEAR_FILTERS = "Limpiar filtros"
NO_MATCHING_PRINTERS = "Ninguna impresora coincide con los filtros."
NO_MATCHING_FILAMENTS = "Ningún filamento coincide con los filtros."
NO_MATCHING_SUPPLIES = "Ningún insumo coincide con los filtros."
PAGER_RANGE = "{start}–{end} de {total}"
# Success notifications
PRINTER_SAVED = "Impresora guardada."
FILAMENT_SAVED = "Filamento guardado."
SUPPLY_SAVED = "Insumo guardado."
PRINTER_DEACTIVATED = "Impresora desactivada."
FILAMENT_DEACTIVATED = "Filamento desactivado."
SUPPLY_DEACTIVATED = "Insumo desactivado."
PRINTER_REACTIVATED = "Impresora reactivada."
FILAMENT_REACTIVATED = "Filamento reactivado."
SUPPLY_REACTIVATED = "Insumo reactivado."

# --- / (job list) ---
# The section title is `NAV_JOBS` ("Trabajos").
NEW_JOB = "Nueva impresión"
DELETE = "Eliminar"
# Delete confirmation (buttons `CANCEL` / `DELETE`) and its success notification
DELETE_JOB_TITLE = "¿Eliminar «{part_name}»?"
DELETE_JOB_TEXT = "Se borra el trabajo y su imagen. No se puede deshacer."
JOB_DELETED = "Trabajo eliminado."
QUOTE_PDF = "Presupuesto PDF"
GO_TO_CATALOGS = "Ir a Catálogos"
FILTER_ALL = "Todos"
# Job list headers; the thumbnail header is screen-reader-only text.
HEADER_IMAGE = "Imagen"
HEADER_DATE = "Fecha"
HEADER_PART = "Pieza"
HEADER_PRINTER = "Impresora"
HEADER_FILAMENT = "Filamento"
HEADER_GRAMS = "Gramos"
HEADER_DURATION = "Duración"
HEADER_COST = "Costo"
HEADER_2X = "2x"
HEADER_3X = "3x"
HEADER_4X = "4x"
HEADER_5X = "5x"  # D29: the job list column (key `x5`) and preview row (#122, #123)
# Filament info dialog (D26): the icon's tooltip / `aria-label` and the close
# button; the title is `FILAMENTS_TITLE`, the headers are `HEADER_MATERIAL`,
# `HEADER_COLOR`, `HEADER_BRAND`, `HEADER_GRAMS` and `HEADER_COST`
VIEW_FILAMENTS = "Ver filamentos"
CLOSE = "Cerrar"
# Job list supplies column and info dialog (D27, #98): the header (also the
# picker checkbox and the dialog title), the icon's tooltip / `aria-label`, and
# the dialog's headers (`HEADER_UNIT_COST` too) and its last row; **Cerrar** is `CLOSE`
HEADER_SUPPLIES = "Insumos"
VIEW_SUPPLIES = "Ver insumos"
HEADER_SUPPLY = "Insumo"
HEADER_QUANTITY = "Cantidad"
HEADER_TOTAL = "Total"
# Column picker (D24): the gear's tooltip / `aria-label` and the reset button
COLUMNS = "Columnas"
RESET_COLUMNS = "Restablecer columnas"
# States and the list-limit note
NO_ACTIVE_CATALOG = "Necesitás al menos una impresora y un filamento activos."
NO_JOBS = "Todavía no registraste impresiones."
NO_FILTERED_JOBS = "No hay trabajos con este filtro."
# Job list filters, sort and pager (D31)
SEARCH_PART = "Buscar pieza"
FILTER_PRINTER = "Impresora"
FILTER_ALL_F = "Todas"
DATE_FROM = "Desde"
DATE_TO = "Hasta"
FILTERS_ACTIVE = "Filtros activos"
SORT_BY = "Ordenar por"
SORT_DESCENDING = "Orden descendente"
SORT_ASCENDING = "Orden ascendente"
PAGE_SIZE = "Por página"
JOB_CREATED_HIDDEN = "Impresión registrada. No se ve con los filtros actuales."
# Bulk recalculation (D15): button, confirmation (buttons `CANCEL` / `RECALCULATE`)
# and result notify; `{n}` is es-AR formatted (`format_int`)
RECALCULATE_ALL = "Recalcular con precios actuales"
RECALCULATE = "Recalcular"
RECALCULATE_TITLE = "¿Recalcular {n} trabajos con los precios actuales?"
RECALCULATE_TITLE_ONE = "¿Recalcular 1 trabajo con los precios actuales?"
RECALCULATE_TEXT = (
    "Se actualizan el costo y los precios sugeridos con los valores actuales "
    "de los catálogos y de las variables (kWh y margen de error). La mano de "
    "obra no cambia. No se puede deshacer."
)
RECALCULATE_FIX_DATE = "Corregí la fecha para recalcular."
RECALCULATE_FILTERS = "Filtros: {items}"
RECALCULATE_NO_FILTERS = "Todos los trabajos."
RECALCULATE_FILTER_PART = "pieza «{text}»"
RECALCULATE_FILTER_PRINTER = "Impresora {name}"
RECALCULATE_FILTER_MATERIAL = "Material {material}"
RECALCULATE_FILTER_FROM = "desde {date}"
RECALCULATE_FILTER_TO = "hasta {date}"
JOBS_RECALCULATED = "Se recalcularon {n} trabajos."
JOB_RECALCULATED_ONE = "Se recalculó 1 trabajo."
JOBS_ALREADY_CURRENT = "Los trabajos ya tenían los precios actuales."
# Row action (D23): its label is `RECALCULATE_ALL`; result notify
JOB_PRICES_UPDATED = "Precios actualizados."
JOB_ALREADY_CURRENT = "Ya tenía los precios actuales."

# --- Job modal (labels reuse the list headers where the text is the same) ---
EDIT_JOB = "Editar impresión"
# The create title is `NEW_JOB` ("Nueva impresión").
JOB_GRAMS = "Gramos usados"
JOB_MINUTES = "Tiempo de impresión (min)"
# Print time input (D33, #160): caption / section title, switch, split inputs and their errors
PRINT_TIME = "Tiempo de impresión"
PRINT_TIME_MINUTES_ONLY = "Cargar solo minutos"
PRINT_TIME_HOURS = "Horas"
PRINT_TIME_MINUTES = "Minutos"
PRINT_TIME_HOURS_MAX = "El máximo es 336 h."
PRINT_TIME_MINUTES_MAX = "El máximo es 59."
JOB_DATE = "Fecha de impresión"
JOB_FAILURE_REASON = "Motivo de la falla"
JOB_NOTES = "Notas (opcional)"
JOB_IMAGE = "Imagen (opcional)"
CHOOSE_IMAGE = "Elegir imagen"
REMOVE_IMAGE = "Quitar imagen"
IMAGE_HINT = "JPG, PNG o WebP, hasta 10 MB."
IMAGE_PENDING = "Se aplica al guardar."
CHOOSE_PRINTER = "Elegí una impresora"
CHOOSE_FILAMENT = "Elegí un filamento"
# Filament lines (D26): section title, add button, remove icon tooltip / `aria-label`
JOB_FILAMENTS = "Filamentos"
ADD_FILAMENT = "Agregar filamento"
REMOVE_FILAMENT = "Quitar filamento"
GRAMS_HINT = "¿Quisiste decir {suggestion}?"
PREVIEW_COST = "Costo de producción"
PREVIEW_HINT = "Completá impresora, filamento, gramos y tiempo para ver el costo."
# Supply lines (D27): section title, add button, remove icon tooltip / `aria-label`,
# line labels (`Otro` adds `SUPPLY_NAME` / `SUPPLY_UNIT_COST`), preview rows and hint
JOB_SUPPLIES = "Insumos"
ADD_SUPPLY = "Agregar insumo"
REMOVE_SUPPLY = "Quitar insumo"
JOB_SUPPLY = "Insumo"
CHOOSE_SUPPLY = "Elegí un insumo"
SUPPLY_OTRO = "Otro"
JOB_SUPPLY_QUANTITY = "Cantidad"
PREVIEW_SUPPLIES = "Insumos"
PREVIEW_TOTAL = "Costo total"
PREVIEW_SUPPLIES_HINT = "Completá los datos de los insumos para ver el costo."
# Labour (D30, #122): section title, item blocks, toggle options, labels, preview
# row (the `5x` row is `HEADER_5X`), the margin line below `Costo de producción`
# and the hint while only a labour input is missing or invalid
JOB_LABOUR = "Mano de obra"
LABOUR_DESIGN = "Diseño"
LABOUR_POSTPROCESS = "Posprocesado"
LABOUR_NO = "No"
LABOUR_FIXED = "Monto fijo"
LABOUR_HOURLY = "Por hora"
LABOUR_AMOUNT = "Monto ($)"
LABOUR_RATE = "Tarifa ($/h)"
LABOUR_MINUTES = "Tiempo (min)"
PREVIEW_LABOUR = "Mano de obra"
PREVIEW_MARGIN = "Incluye {f} % de margen de error."
PREVIEW_LABOUR_HINT = "Completá los datos de mano de obra para ver el costo."
JOB_CREATED = "Impresión registrada."
JOB_SAVED = "Cambios guardados."

# --- Quote modal (the title is `QUOTE_PDF`, "Presupuesto PDF") ---
QUOTE_CLIENT = "Cliente (opcional)"
QUOTE_TIER = "Precio"
QUOTE_CUSTOM_TIER = "Otro precio"
QUOTE_UNIT_PRICE = "Precio unitario ($)"
QUOTE_QUANTITY = "Cantidad"
QUOTE_DISCOUNT = "Descuento (%)"
DOWNLOAD = "Descargar"
QUOTE_DOWNLOADED = "Presupuesto descargado."
# Preview rows: the §4.4 PDF table labels
QUOTE_ROW_PART = "Pieza"
QUOTE_ROW_FILAMENT = "Filamentos"
QUOTE_ROW_QUANTITY = "Cantidad"
QUOTE_ROW_UNIT_PRICE = "Precio unitario"
QUOTE_ROW_SUBTOTAL = "Subtotal"
QUOTE_ROW_DISCOUNT = "Descuento"
QUOTE_ROW_DISCOUNT_PERCENT = "Descuento ({n} %)"
QUOTE_ROW_TOTAL = "Total"
NO_VALUE = "—"
"""A preview value whose inputs are empty or invalid."""

# --- Quote modal notes and supplies (D28) ---
QUOTE_NOTES = "Notas (opcional)"
QUOTE_INCLUDE_SUPPLIES = "Incluir insumos"
QUOTE_ROW_NOTES = "Notas"
QUOTE_ROW_SUPPLIES = "Insumos utilizados"

# --- /calculator (D32; the title is `NAV_CALCULATOR`; shared labels reuse the
# job modal's: `HEADER_FILAMENT`, `JOB_GRAMS`, `FILAMENT_PRICE`, `JOB_MINUTES`,
# `HEADER_PRINTER`, `PRINTER_POWER`, ..., `PREVIEW_COST`, `HEADER_2X`...) ---
CALC_HINT = "Calculá el costo y los precios de una pieza sin registrar un trabajo. No se guarda nada."
CALC_FILAMENTS = "Filamentos"
CALC_TIME = "Tiempo de impresión"
CALC_PRINTER_AND_POWER = "Impresora y luz"
CALC_RESULT = "Resultado"
CALC_OTRO = "Otro"
CALC_MATERIAL = "Material"
CALC_ELECTRICITY = "Electricidad"
CALC_WEAR = "Desgaste"
CALC_ERROR_MARGIN = "Margen de error"
CALC_ROUNDING_NOTE = (
    "Cada fila se redondea por separado; el costo de producción se redondea una sola vez."
)
CALC_PRICE = "Precio"
CALC_PROFIT = "Ganancia"
CALC_WITH_COMMISSION = "Con comisión"
CALC_PRODUCTION_HINT = "Completá filamentos, tiempo, impresora y luz para ver el costo."
CALC_CLEAR = "Limpiar"
CALC_COMMISSION = "Comisión de venta"
CALC_COMMISSION_INPUT = "Comisión de venta (%)"
CALC_COMMISSION_HINT = (
    "Lo que se queda el canal de venta (por ejemplo, un marketplace). "
    "El precio con comisión te deja el precio sugerido después de pagarla."
)
