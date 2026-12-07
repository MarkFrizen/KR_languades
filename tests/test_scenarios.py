"""Сценарии апробации системы на реальной базе знаний.

Каждый тест задаёт контекст пациента и проверяет точные ожидания по типу,
серьёзности и правилу предупреждения. Названия препаратов — русские
торговые из БЗ; вещества передаются в том виде, который принимает
``set_patient`` (см. ``KnowledgeBase._resolve_consumes``).
"""

from __future__ import annotations

import itertools
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

# При запуске pytest из каталога проекта пакет drugchecker импортируем без
# установки: добавляем «Система» в sys.path, как это делают другие тесты.
PROJECT_DIR = Path(__file__).resolve().parent.parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from drugchecker import KnowledgeBase, Warning

PROLOG_DIR = PROJECT_DIR / "prolog"
MODEL_PATH = PROJECT_DIR / "models" / "model.pkl"

_pid_counter = itertools.count(1)
_used_pids: list[int] = []


@pytest.fixture(scope="module")
def kb() -> Iterator[KnowledgeBase]:
    """Одна база знаний на модуль; контексты пациентов очищаются в конце."""
    knowledge_base = KnowledgeBase(
        PROLOG_DIR,
        MODEL_PATH if MODEL_PATH.is_file() else None,
    )
    yield knowledge_base
    for patient_id in _used_pids:
        knowledge_base.clear_patient(patient_id)


def _new_patient() -> int:
    """Выдать новый идентификатор пациента и запомнить его для очистки."""
    patient_id = next(_pid_counter)
    _used_pids.append(patient_id)
    return patient_id


def _describe(warnings: list[Warning]) -> str:
    """Краткое описание выдачи для сообщения об ошибке."""
    if not warnings:
        return "предупреждений нет"
    return "; ".join(
        "%s/%s/%s (%s, %s)"
        % (
            warning.rule,
            warning.type,
            warning.severity,
            warning.subject_a,
            warning.subject_b,
        )
        for warning in warnings
    )


def _expect_rule(warnings: list[Warning], rule: str) -> Warning:
    """Вернуть предупреждение с указанным правилом или провалить тест."""
    matches = [warning for warning in warnings if warning.rule == rule]
    assert matches, "ожидалось предупреждение %s; фактически: %s" % (
        rule,
        _describe(warnings),
    )
    return matches[0]


def test_explicit_interaction_warfarin_aspirin(kb: KnowledgeBase) -> None:
    """Варфарин и аспирин: явное взаимодействие r1, серьёзное."""
    patient_id = _new_patient()
    kb.set_patient(patient_id, 45, [], ["Варфарин", "Аспирин"])

    warnings = kb.check(patient_id)

    warning = _expect_rule(warnings, "r1")
    assert warning.type == "interaction", "r1 должен иметь тип interaction: %s" % (
        _describe(warnings),
    )
    assert warning.severity == "severe", (
        "r1 для варфарина и аспирина должен быть severe: %s" % _describe(warnings)
    )


def test_enzyme_interaction_ketoconazole_simvastatin(kb: KnowledgeBase) -> None:
    """Кетоконазол ингибирует CYP3A4 и повышает уровень симвастатина: r2."""
    patient_id = _new_patient()
    kb.set_patient(patient_id, 50, [], ["Кетоконазол", "Симвастатин"])

    warnings = kb.check(patient_id)

    warning = _expect_rule(warnings, "r2")
    assert warning.type == "interaction", "r2 должен иметь тип interaction: %s" % (
        _describe(warnings),
    )
    assert warning.severity == "severe", (
        "r2 для кетоконазола и симвастатина должен быть severe: %s"
        % _describe(warnings)
    )


def test_duplicate_ingredient_aspirin_cardiomagnyl(kb: KnowledgeBase) -> None:
    """Аспирин и Кардиомагнил содержат одно вещество: дублирование r7."""
    patient_id = _new_patient()
    kb.set_patient(patient_id, 45, [], ["Аспирин", "Кардиомагнил"])

    warnings = kb.check(patient_id)

    warning = _expect_rule(warnings, "r7")
    assert warning.type == "duplication", (
        "r7 должен иметь тип duplication: %s" % _describe(warnings)
    )
    assert warning.severity == "moderate", (
        "r7 должен быть moderate: %s" % _describe(warnings)
    )


def test_contraindication_aspirin_ulcer(kb: KnowledgeBase) -> None:
    """Аспирин при язвенной болезни K25: абсолютное противопоказание r4."""
    patient_id = _new_patient()
    kb.set_patient(patient_id, 45, ["K25"], ["Аспирин"])

    warnings = kb.check(patient_id)

    warning = _expect_rule(warnings, "r4")
    assert warning.type == "contraindication", (
        "r4 должен иметь тип contraindication: %s" % _describe(warnings)
    )
    assert warning.severity == "severe", (
        "r4 при абсолютном противопоказании должен быть severe: %s"
        % _describe(warnings)
    )


def test_age_limit_and_boundary(kb: KnowledgeBase) -> None:
    """Аспирин до 12 лет даёт r5; ровно в 12 лет предупреждения нет."""
    young_id = _new_patient()
    kb.set_patient(young_id, 8, [], ["Аспирин"])

    young_warnings = kb.check(young_id)

    warning = _expect_rule(young_warnings, "r5")
    assert warning.type == "age", "r5 должен иметь тип age: %s" % _describe(
        young_warnings,
    )
    assert warning.severity == "severe", "r5 всегда severe: %s" % _describe(
        young_warnings,
    )

    boundary_id = _new_patient()
    kb.set_patient(boundary_id, 12, [], ["Аспирин"])

    boundary_warnings = kb.check(boundary_id)

    assert not [w for w in boundary_warnings if w.rule == "r5"], (
        "в 12 лет возрастное ограничение аспирина не должно срабатывать: %s"
        % _describe(boundary_warnings)
    )


def test_food_interaction_metformin_alcohol(kb: KnowledgeBase) -> None:
    """Метформин и алкоголь: пищевое взаимодействие r9, серьёзное."""
    patient_id = _new_patient()
    kb.set_patient(
        patient_id,
        50,
        [],
        ["Метформин"],
        consumes=["алкоголь"],
    )

    warnings = kb.check(patient_id)

    warning = _expect_rule(warnings, "r9")
    assert warning.type == "food", "r9 должен иметь тип food: %s" % _describe(
        warnings,
    )
    assert warning.severity == "severe", (
        "r9 для метформина и алкоголя должен быть severe: %s"
        % _describe(warnings)
    )


def test_hybrid_warning_high_risk(kb: KnowledgeBase) -> None:
    """Пожилой пациент с язвой и парой варфарин+аспирин: гибридное r10."""
    if not kb.ml_available:
        pytest.skip("файл модели не найден; гибридное правило r10 недоступно")

    patient_id = _new_patient()
    kb.set_patient(patient_id, 70, ["K25"], ["Аспирин", "Варфарин"])

    warnings = kb.check(patient_id)

    warning = _expect_rule(warnings, "r10")
    assert warning.type == "hybrid", "r10 должен иметь тип hybrid: %s" % (
        _describe(warnings),
    )
    assert warning.confidence is not None, "у гибридного предупреждения нет вероятности"
    assert warning.confidence > 0.5, (
        "вероятность высокого риска должна превышать порог 0.5: %r"
        % (warning.confidence,)
    )


def test_compatible_pair_no_interaction() -> None:
    """Парацетамол и амоксициллин совместимы; работает и без ML-модели."""
    knowledge_base = KnowledgeBase(PROLOG_DIR, None)
    patient_id = _new_patient()
    try:
        knowledge_base.set_patient(
            patient_id,
            45,
            [],
            ["Парацетамол", "Амоксициллин"],
        )

        warnings = knowledge_base.check(patient_id)

        pair = {("D_para", "D_amox"), ("D_amox", "D_para")}
        interactions = [
            warning
            for warning in warnings
            if warning.type == "interaction"
            and (warning.subject_a, warning.subject_b) in pair
        ]
        assert not interactions, (
            "у пары парацетамол+амоксициллин не должно быть interaction: %s"
            % _describe(warnings)
        )
    finally:
        knowledge_base.clear_patient(patient_id)