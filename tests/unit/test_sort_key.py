"""Catalog sort key (spec §5 *Catalog ordering*)."""

from printlog.services.sorting import sort_key


def test_accent_and_case_insensitive_order():
    assert sorted(["zeta", "Bambu", "ábaco"], key=sort_key) == ["ábaco", "Bambu", "zeta"]
    assert sort_key("ábaco") < sort_key("Bambu") < sort_key("zeta")


def test_accents_and_case_are_ignored():
    assert sort_key("Bambú") == sort_key("bambu")
    assert sort_key("ÁMBAR") == "ambar"
