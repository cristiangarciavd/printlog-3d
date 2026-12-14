## 5. Screens (NiceGUI) (continued)

**UI texts (canonical):** `ui/messages.py` holds these strings verbatim. Texts already quoted earlier in this section (parse messages, states, dashboard note) and in §1.1 (login, session expired, `not_found`, image error) are not repeated.

| Where | Text |
| --- | --- |
| Section titles | `Trabajos`, `Catálogos`; on `/catalogs`: `Impresoras`, `Filamentos`, and the hint *"Editar o desactivar un ítem no cambia los trabajos ya registrados."* |
| Buttons | **Nueva impresión**, **Nueva impresora**, **Nuevo filamento**, **Editar**, **Eliminar**, **Presupuesto PDF**, **Guardar**, **Cancelar**, **Descargar**, **Desactivar**, **Reactivar**, **Elegir imagen** (the job modal's button that opens the browser's file picker; the `ui.upload` behind it is hidden), **Quitar imagen**, **Ir a Catálogos**, **Recalcular con precios actuales** (job list, decision D15), **Recalcular** (bulk confirmation) |
| Job list headers | (thumbnail: no visible header, screen-reader text `Imagen`), `Fecha`, `Pieza`, `Impresora`, `Filamento`, `Gramos`, `Duración`, `Estado`, `Costo`, `2x`, `3x`, `4x`, `Acciones` |
| Job modal | Titles `Nueva impresión` / `Editar impresión`. Labels `Pieza`, `Impresora`, `Filamento`, `Gramos usados`, `Tiempo de impresión (min)`, `Fecha de impresión`, `Estado`, `Motivo de la falla`, `Notas (opcional)`, `Imagen (opcional)`. Selector placeholders `Elegí una impresora` / `Elegí un filamento`. Image hint `JPG, PNG o WebP, hasta 10 MB.`; a pending image shows `Se aplica al guardar.` Preview labels `Costo de producción`, `2x`, `3x`, `4x`; with an input missing or invalid, the hint `Completá impresora, filamento, gramos y minutos para ver el costo.` Edit only: checkbox `Recalcular con precios actuales` with the hint `Usa los valores actuales de la impresora, el filamento y el costo del kWh.` (decision D15) |
| Quote modal | Title `Presupuesto PDF` with the part name below it. Labels `Cliente (opcional)`, `Precio` (tier buttons `2x`, `3x`, `4x`, `Otro precio`), `Precio unitario ($)` (only for `Otro precio`), `Cantidad`, `Descuento (%)`; preview rows use the §4.4 table labels |
| Delete confirmation | Title *"¿Eliminar «{part_name}»?"*, text *"Se borra el trabajo y su imagen. No se puede deshacer."*, buttons **Cancelar** / **Eliminar** |
| Bulk recalculation confirmation | Title *"¿Recalcular {n} trabajos con los precios actuales?"* (`n` = 1: *"¿Recalcular 1 trabajo con los precios actuales?"*), text *"Se actualizan el costo y los precios sugeridos con los valores actuales de los catálogos y el costo del kWh. No se puede deshacer."*, buttons **Cancelar** / **Recalcular** (decision D15). `{n}` uses the es-AR integer format (`1000` → `1.000`, `format_int`, as `Cantidad` in §4.4) |
| Discard confirmation | Title *"¿Descartar los cambios?"*, text *"Lo que cambiaste no se va a guardar."*, buttons **Seguir editando** (flat) / **Descartar** (decision D17) |
| Catalog modals | Titles `Nueva impresora` / `Editar impresora` / `Nuevo filamento` / `Editar filamento`. Printer labels `Nombre`, `Potencia (W)`, `Desgaste ($/h)`; filament labels `Material`, `Color`, `Marca`, `Precio ($/kg)` |
| Catalog tables | Headers as in the column lists above (`Nombre`, `Potencia`, `Desgaste`, `Material`, `Color`, `Marca`, `Precio`, `Estado`, `Acciones`); badges `activo` / `inactivo`; empty *"Todavía no cargaste impresoras."* / *"Todavía no cargaste filamentos."* |
| Success notifications | Job created *"Impresión registrada."*; job edited *"Cambios guardados."*; job deleted *"Trabajo eliminado."*; PDF *"Presupuesto descargado."*; printer/filament saved *"Impresora guardada."* / *"Filamento guardado."*; deactivated *"Impresora desactivada."* / *"Filamento desactivado."*; reactivated *"Impresora reactivada."* / *"Filamento reactivado."*; bulk recalculation, where `{n}` is the number of jobs whose values **changed** (es-AR integer format), *"Se recalcularon {n} trabajos."* / *"Se recalculó 1 trabajo."* / with `0` changed *"Los trabajos ya tenían los precios actuales."* |
| Validation (by Pydantic `type`, shown under the field) | `missing`, `string_too_short`: *"Completá este campo."* (`printer_id` / `filament_id`: *"Elegí una opción."*); `string_too_long`: *"Máximo {max_length} caracteres."*; `greater_than` (`gt 0`): *"Tiene que ser mayor que 0."*; `greater_than_equal`: *"No puede ser negativo."* when `ge` is `0`, else *"Tiene que ser al menos {ge}."*; `less_than_equal`: *"El máximo es {le}."* (`le` per field, below); `int_type`, `finite_number`, `decimal_parsing`: *"Ingresá un número válido."*; `timezone_aware`: *"Ingresá una fecha válida (dd/mm/aaaa)."*; `unit_price_not_allowed`: *"El precio unitario solo se usa con Otro precio."* |
| `ErrorCode` messages | `inactive_printer`: *"Esa impresora está inactiva. Elegí una activa."*; `inactive_filament`: *"Ese filamento está inactivo. Elegí uno activo."*; `failure_reason_required`: *"Contá qué falló para guardar una impresión fallida."*; `printed_at_in_future`: *"La fecha no puede ser posterior a hoy."*; `failed_job_quote`: *"No se puede cotizar una impresión fallida."*; `zero_unit_price`: *"El precio unitario es $ 0. Elegí otro precio para cotizar."*; `invalid_image`: the §1.1 text |
| Unexpected error (notify) | *"Algo salió mal. Probá de nuevo."* |
| `/login` | Title `PrintLog 3D`; labels `Usuario`, `Contraseña`; button **Ingresar** |
| `/account` (decision D25) | Header link **Mi cuenta**; title `Mi cuenta`; *"Usuario actual: {username}"*; section `Usuario` with label `Nombre de usuario` and button **Guardar usuario**; section `Contraseña` with labels `Contraseña actual`, `Nueva contraseña`, `Repetir nueva contraseña` and button **Cambiar contraseña**; notifies *"Usuario actualizado."* / *"Contraseña cambiada."*; errors under the field *"Usá de 3 a 50 caracteres: letras, números, punto, guion o guion bajo."*, *"Ese nombre de usuario ya existe."*, *"La contraseña actual no es correcta."*, *"Mínimo 10 caracteres."*, *"Las contraseñas no coinciden."* (proposed in grooming; the owner may change them) |
| Status texts | Filter **Todos**, `OK`, `FAILED`; status badges and the job-modal status options show `OK` / `FAILED` as is |

`{le}` in *"El máximo es {le}."*, by field (the map lives in `ui/messages.py`): `grams_used` `5.000,0 g`; `print_time_minutes` `20.160 min`; `power_watts` `10.000 W`; `wear_cost_per_hour` `$ 100.000`; `price_per_kg` `$ 2.000.000`; `unit_price` `$ 300.000.000`; `quantity` `1.000`; `discount_percent` `100`.

---

## 6. HTTP Routes (non-UI)

The MVP has **no REST API** (moved to §8, cut on day 0 in v1.7). FastAPI hosts the NiceGUI pages and exactly one non-UI route, used by `<img>` tags:

| Method & Path | Purpose | Errors |
| --- | --- | --- |
| `GET /api/v1/jobs/{id}/image?v=<uuid>&exp=<unix seconds>&sig=<hex>` | Serve the job's stored image (`image/jpeg`) through a signed URL (§1.1 *Serving*) | `401` missing, invalid, or expired signature; `404` job not found, job without image, `v` not equal to the current image, or file missing on disk |

* **Response headers:** `Cache-Control: private, max-age=86400`. Every replacement gets a new UUID, so a changed image always gets a new URL.
* **Error bodies:** `401` → `{"detail": "Not authenticated"}`; `404` → `{"detail": "Not found"}`; unexpected errors → `500` with `{"detail": "Internal server error"}`.
* **Parameter parsing (never FastAPI's `422`):** `id` is declared as `str` and `v`, `exp`, `sig` as `str | None = None`. Checks run in this order: (1) an `id` that does not match `^[0-9]+$` (ASCII digits only; parsed with `int()`, and the signature is verified against that integer, so `007` is job 7) → `404`; (2) a missing or malformed `v`, `exp`, or `sig`, or a bad or expired signature → `401`; (3) a job that does not exist (including one deleted after the URL was rendered), no image, a non-current `v`, or a missing file → `404`. Integration tests cover a missing `sig` (`401`) and `/api/v1/jobs/abc/image` with no signature (`404`).
* FastAPI's automatic docs are disabled (`docs_url=None`, `redoc_url=None`, `openapi_url=None`).
* Datetimes are never serialized over HTTP in the MVP; the UI renders them per §1.2.
