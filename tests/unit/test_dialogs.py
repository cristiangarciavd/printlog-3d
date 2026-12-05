"""`ui/dialogs.texts_changed()`: the pure part of the unsaved-changes rule (D17)."""

from printlog.ui.dialogs import texts_changed


def test_same_texts_are_no_change():
    assert not texts_changed({"a": "PLA", "b": ""}, {"a": "PLA", "b": ""})


def test_any_different_text_is_a_change():
    assert texts_changed({"a": "PLA", "b": ""}, {"a": "PLA", "b": "x"})


def test_exact_comparison_counts_spaces():
    assert texts_changed({"a": "Prusa"}, {"a": "Prusa "})
    assert texts_changed({"a": "1.500"}, {"a": "1500"})


def test_missing_opening_text_is_empty():
    assert not texts_changed({}, {"a": ""})
    assert texts_changed({}, {"a": "PLA"})
