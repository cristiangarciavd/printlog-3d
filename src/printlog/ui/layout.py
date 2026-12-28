"""The header of every authenticated page (spec §5 *Layout*)."""

from nicegui import app as nicegui_app
from nicegui import ui

from printlog.ui import messages
from printlog.ui.auth_guard import LOGIN_PATH


def logout() -> None:
    """**Salir**: clear the session storage and go to `/login`."""
    nicegui_app.storage.user.clear()
    ui.navigate.to(LOGIN_PATH)


def header() -> None:
    """**Trabajos** (`/`) | **Calculadora** (`/calculator`, D32) | **Catálogos y variables**
    (`/catalogs`, D30) | **Mi cuenta** (`/account`) | **Salir**."""
    with ui.header().classes("items-center gap-4"):
        ui.link(messages.NAV_JOBS, "/").classes("text-white")
        ui.link(messages.NAV_CALCULATOR, "/calculator").classes("text-white")
        ui.link(messages.CATALOGS_AND_VARIABLES, "/catalogs").classes("text-white")
        ui.link(messages.NAV_ACCOUNT, "/account").classes("text-white")
        ui.space()
        ui.button(messages.NAV_LOGOUT, on_click=logout).props("flat color=white")
