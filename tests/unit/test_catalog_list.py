"""Catalog filter and paging helpers (`services/catalog_list.py`, D31): AC-CAT-44, AC-CAT-45;
the stored-prefs cleaning of `ui/catalogs_prefs.py` (AC-CAT-52, pure part)."""

from printlog.services import catalog_list as cl
from printlog.ui import catalogs_prefs as prefs


def _fil(id_, material, color, brand, active=True):
    return {"id": id_, "material": material, "color": color, "brand": brand, "is_active": active}


FILAMENTS = [
    _fil(1, "PLA", "Rojo", "Printalot"),
    _fil(2, "pla", "Azul", "Printalot"),
    _fil(3, "PLA Silk", "Dorado", "Printalot"),
    _fil(4, "PETG", "Negro", "Grilon3", active=False),
]


def _ids(rows):
    return [r["id"] for r in rows]


def test_filament_filters_ac_cat_44():
    def f(text="", status=cl.ALL, material=None):
        return _ids(cl.filter_filaments(FILAMENTS, text, status, material))

    assert f("printalot") == [1, 2, 3]
    assert f("rojo") == [1]
    assert f("pla rojo") == [1]  # label match
    assert f(material="pla") == [1, 2]  # not `PLA Silk`
    assert f(status=cl.INACTIVE) == [4]
    assert f(status=cl.ACTIVE) == [1, 2, 3]
    assert f("xyz") == []
    assert f("  ROJO  ") == [1]  # trimmed, case-insensitive
    assert f("pla", material="pla silk") == [3]  # AND


def test_text_is_accent_insensitive():
    rows = [{"id": 1, "name": "Pegamento Ácido", "is_active": True}, {"id": 2, "name": "Lija", "is_active": False}]
    assert _ids(cl.filter_by_name(rows, "acido", cl.ALL)) == [1]
    assert _ids(cl.filter_by_name(rows, "", cl.INACTIVE)) == [2]
    assert _ids(cl.filter_by_name(rows, None, cl.ALL)) == [1, 2]


def test_material_options_grouped_by_sort_key():
    assert cl.material_options(["pla", "PETG", "PLA", "PLA Silk", "petg"]) == {
        "petg": "PETG",
        "pla": "PLA",
        "pla silk": "PLA Silk",
    }
    assert cl.material_options([]) == {}


def test_paginate_ac_cat_45():
    items = list(range(16))
    assert cl.paginate(items, 1, 15) == cl.Page(items[:15], 16, 1)
    assert cl.paginate(items, 2, 15) == cl.Page([15], 16, 2)
    assert cl.paginate(items, 3, 15) == cl.Page([15], 16, 2)  # clamped
    assert cl.paginate(items, 0, 15) == cl.Page(items[:15], 16, 1)
    assert cl.paginate([], 4, 5) == cl.Page([], 0, 1)
    assert cl.page_count(0, 5) == 1 and cl.page_count(7, 5) == 2
    assert cl.page_of(5, 5) == 2 and cl.page_of(4, 5) == 1


def test_clean_prefs_drops_each_invalid_value_alone():
    assert prefs.clean_tab("filaments") == "filaments"
    assert prefs.clean_tab(5) is None and prefs.clean_tab("foo") is None
    assert prefs.clean_filters("printers", {"status": "x"}) == {"text": "", "status": "all"}
    assert prefs.clean_filters("filaments", {"material_key": 5, "text": 5, "status": "inactive"}) == {
        "text": "",
        "status": "inactive",
        "material_key": None,
    }
    assert prefs.clean_filters("supplies", {"text": "a" * 101})["text"] == ""
    assert prefs.clean_filters("supplies", {"text": "a" * 100})["text"] == "a" * 100
    assert prefs.clean_filters("supplies", "broken") == {"text": "", "status": "all"}
