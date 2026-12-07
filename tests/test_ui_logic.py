"""Тесты логики интерфейса: проверка ввода, группировка, объяснения.

Модуль не требует графического дисплея: Tk сюда не импортируется.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from drugchecker import ui_logic
from drugchecker.integration import KnowledgeBase

PROJECT_DIR = Path(__file__).resolve().parent.parent
PROLOG_DIR = PROJECT_DIR / "prolog"
MODEL_PATH = PROJECT_DIR / "models" / "model.pkl"


@pytest.fixture(scope="module")
def kb() -> KnowledgeBase:
    return KnowledgeBase(PROLOG_DIR, model_path=None)


@pytest.fixture(scope="module")
def kb_with_model() -> KnowledgeBase:
    return KnowledgeBase(PROLOG_DIR, model_path=MODEL_PATH)


def test_parse_valid_input(kb) -> None:
    """Корректный ввод нормализуется в коды МКБ и идентификаторы препаратов."""
    age, diseases, drugs = ui_logic.parse_patient_input(kb, "45", "K25", "Аспирин, Варфарин")

    assert age == 45
    assert diseases == ["K25"]
    # Возвращаются исходные названия: set_patient разрешает их сам.
    assert drugs == ["Аспирин", "Варфарин"]


def test_parse_rejects_bad_age(kb) -> None:
    """Нецелый или недопустимый возраст даёт понятную ошибку."""
    with pytest.raises(ValueError, match="целым числом"):
        ui_logic.parse_patient_input(kb, "сорок", "", "Аспирин")
    with pytest.raises(ValueError, match="диапазоне"):
        ui_logic.parse_patient_input(kb, "0", "", "Аспирин")


def test_parse_rejects_unknown_drug(kb) -> None:
    """Неизвестный препарат не пропускается к проверке."""
    with pytest.raises(ValueError):
        ui_logic.parse_patient_input(kb, "45", "", "Несуществующий препарат")


def test_parse_requires_drug(kb) -> None:
    """Пустой список препаратов не допускается."""
    with pytest.raises(ValueError, match="хотя бы один препарат"):
        ui_logic.parse_patient_input(kb, "45", "", "")


def test_group_order_is_severity_descending() -> None:
    """Группы идут в порядке severe → moderate → minor, пустых нет."""
    from drugchecker.integration import Warning

    warnings = [
        Warning(type="interaction", severity="minor", subject_a="a", subject_b="b", rule="r3", explanation="", confidence=None),
        Warning(type="interaction", severity="severe", subject_a="a", subject_b="b", rule="r1", explanation="", confidence=None),
        Warning(type="interaction", severity="moderate", subject_a="a", subject_b="b", rule="r1", explanation="", confidence=None),
    ]
    groups = ui_logic.group_warnings(warnings)

    assert [severity for severity, _ in groups] == ["severe", "moderate", "minor"]
    assert sum(len(items) for _, items in groups) == 3


def test_group_skips_empty_levels() -> None:
    """Отсутствующие уровни не создают пустых групп."""
    from drugchecker.integration import Warning

    warnings = [
        Warning(type="duplication", severity="moderate", subject_a="a", subject_b="b", rule="r7", explanation="", confidence=None)
    ]
    groups = ui_logic.group_warnings(warnings)

    assert [severity for severity, _ in groups] == ["moderate"]
    assert ui_logic.empty_result_message()


def test_warning_title_contains_rule_and_types(kb) -> None:
    """Подпись предупреждения содержит участников, тип и правило."""
    kb.set_patient(1, 45, [], ["Аспирин", "Варфарин"])
    try:
        warnings = kb.check(1)
    finally:
        kb.clear_patient(1)

    title = ui_logic.warning_title(kb, warnings[0])
    assert "Аспирин" in title and "Варфарин" in title
    assert warnings[0].rule in title


def test_explanation_for_hybrid_warning(kb_with_model) -> None:
    """Для гибридного предупреждения объяснение содержит вероятность и порог."""
    kb_with_model.set_patient(2, 70, ["K25"], ["Аспирин", "Варфарин"])
    try:
        warnings = kb_with_model.check(2)
    finally:
        kb_with_model.clear_patient(2)

    hybrid = [warning for warning in warnings if warning.type == "hybrid"]
    assert hybrid, "ожидалось гибридное предупреждение"

    text = ui_logic.warning_explanation(kb_with_model, hybrid[0])
    assert "предварительная" in text
    assert "порог" in text


def test_ui_logic_does_not_import_tkinter() -> None:
    """Логика интерфейса не зависит от графической библиотеки."""
    source = (PROJECT_DIR / "drugchecker" / "ui_logic.py").read_text(encoding="utf-8")

    assert "import tkinter" not in source
    assert "from tkinter" not in source