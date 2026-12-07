"""Интеграционные тесты Python-слоя над Prolog-ядром.

Тесты написаны до реализации ``drugchecker.integration`` (change
add-python-integration, задача 3.1). На этом шаге модуль падает на импорте
пакета ``drugchecker`` — это ожидаемое состояние. Никаких ``pytest.skip``:
отсутствие биндинга или пакета — ошибка окружения, а не повод пропустить
проверку.
"""

import itertools
import sys
from pathlib import Path

import pytest

# При запуске консольного скрипта pytest каталог проекта не попадает в
# sys.path автоматически; добавляем его, чтобы пакет drugchecker (Система/
# drugchecker) был импортируем при запуске из Система/.
PROJECT_DIR = Path(__file__).resolve().parent.parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from drugchecker import (
    KnowledgeBase,
    KnowledgeBaseError,
    UnknownDiseaseError,
    UnknownDrugError,
)

# Реальный каталог БЗ: путь содержит кириллицу и пробелы («Универ (1)»,
# «4-й курс», «Языки инженерии»), поэтому загрузка из него проверяет
# сценарий спеки неявно — через фикстуру kb.
PROLOG_DIR = PROJECT_DIR / "prolog"

SEVERITY_RANK = {"severe": 3, "moderate": 2, "minor": 1}

_pid_counter = itertools.count(1001)
_used_pids: list[int] = []


@pytest.fixture(scope="module")
def kb():
    """Одна база знаний на модуль; после тестов контексты пациентов чисты."""
    knowledge_base = KnowledgeBase(PROLOG_DIR)
    yield knowledge_base
    for patient_id in _used_pids:
        knowledge_base.clear_patient(patient_id)


@pytest.fixture
def pid(kb):
    """Уникальный пациент; его контекст очищается до и после теста."""
    patient_id = next(_pid_counter)
    _used_pids.append(patient_id)
    kb.clear_patient(patient_id)
    yield patient_id
    kb.clear_patient(patient_id)


def _warnings_by_rule(warnings, rule):
    return [warning for warning in warnings if warning.rule == rule]


def test_loads_knowledge_base_from_real_prolog_dir(kb, pid):
    """Сценарий: загрузка БЗ по пути с кириллицей и пробелами."""
    assert PROLOG_DIR.is_dir()
    kb.set_patient(pid, 45, [], ["Варфарин", "Аспирин"])
    assert any(warning.rule == "r1" for warning in kb.check(pid))


def test_missing_knowledge_base_dir_raises(tmp_path):
    """Сценарий: несуществующий каталог БЗ даёт KnowledgeBaseError с путём."""
    missing_dir = tmp_path / "нет такой базы"
    with pytest.raises(KnowledgeBaseError) as excinfo:
        KnowledgeBase(missing_dir)

    assert str(missing_dir) in str(excinfo.value)


def test_r1_interaction_for_warfarin_and_aspirin(kb, pid):
    """Сценарий: «Варфарин» + «Аспирин» дают severe-взаимодействие r1."""
    kb.set_patient(pid, 45, [], ["Варфарин", "Аспирин"])

    warnings = _warnings_by_rule(kb.check(pid), "r1")
    assert warnings, "ядро должно выдать предупреждение r1"

    warning = warnings[0]
    assert warning.type == "interaction"
    assert warning.severity == "severe"
    assert warning.rule == "r1"
    for field in ("type", "severity", "subject_a", "subject_b", "rule", "explanation"):
        assert isinstance(getattr(warning, field), str)

    assert warning.explanation.strip()
    assert "Варфарин" in warning.explanation
    assert "Аспирин" in warning.explanation


def test_no_drugs_returns_empty_list(kb, pid):
    """Сценарий: без препаратов запрос предупреждений возвращает пустой список."""
    kb.set_patient(pid, 45, [], [])
    assert kb.check(pid) == []


def test_replacing_context_does_not_keep_previous_drugs(kb, pid):
    """Сценарий: повторная установка контекста заменяет препараты, а не дополняет."""
    kb.set_patient(pid, 45, [], ["Варфарин", "Аспирин"])
    assert any(warning.rule == "r1" for warning in kb.check(pid))

    kb.set_patient(pid, 45, [], ["Метформин"])
    assert all(warning.rule != "r1" for warning in kb.check(pid))


def test_clear_patient_returns_empty_list(kb, pid):
    """Сценарий: после очистки контекста предупреждений нет."""
    kb.set_patient(pid, 45, [], ["Варфарин", "Аспирин"])
    assert kb.check(pid)

    kb.clear_patient(pid)
    assert kb.check(pid) == []


def test_warnings_are_sorted_and_deduplicated(kb, pid):
    """Сценарий: порядок severe→moderate→minor и отсутствие дублей пар."""
    kb.set_patient(
        pid,
        45,
        [],
        ["Варфарин", "Аспирин", "Метформин", "Симвастатин"],
        consumes=["alcohol", "grapefruit"],
    )

    warnings = kb.check(pid)
    assert warnings, "ядро должно выдать хотя бы одно предупреждение"
    assert all(warning.severity in SEVERITY_RANK for warning in warnings)
    assert {warning.severity for warning in warnings} >= {"severe", "moderate"}

    ranks = [SEVERITY_RANK[warning.severity] for warning in warnings]
    assert ranks == sorted(ranks, reverse=True), (
        "предупреждения должны идти от severe к minor: "
        f"{[warning.severity for warning in warnings]}"
    )

    pairs = [(warning.type, warning.subject_a, warning.subject_b) for warning in warnings]
    assert len(pairs) == len(set(pairs)), f"дубли пар предупреждений: {pairs}"


def test_unknown_drug_raises_and_keeps_previous_context(kb, pid):
    """Сценарий: неизвестное название — ошибка до изменения контекста."""
    kb.set_patient(pid, 45, [], ["Варфарин", "Аспирин"])
    assert any(warning.rule == "r1" for warning in kb.check(pid))

    unknown_name = "нЕизВестНый"
    with pytest.raises(UnknownDrugError) as excinfo:
        kb.set_patient(pid, 45, [], ["Метформин", unknown_name])

    assert excinfo.value.name == unknown_name
    assert any(warning.rule == "r1" for warning in kb.check(pid))


def test_drug_name_lookup_ignores_case_and_outer_whitespace(kb, pid):
    """Сценарий: регистр и пробелы по краям не мешают распознать препарат."""
    kb.set_patient(pid, 45, [], ["  аспирин  ", "  ВАРФАРИН  "])
    assert any(warning.rule == "r1" for warning in kb.check(pid))

    kb.set_patient(pid, 45, [], ["АСПИРИН", "варфарин"])
    assert any(warning.rule == "r1" for warning in kb.check(pid))


def test_directories_for_input_hints(kb):
    """Сценарий: справочники препаратов (все названия из БЗ) и заболеваний (K25)."""
    drug_names = kb.drug_names()
    assert isinstance(drug_names, list)
    # Справочник содержит все исходные торговые названия из knowledge.pl
    # и может расширяться (change expand-knowledge-base добавляет дженерики).
    expected = {
        "Варфарин", "Аспирин", "Кардиомагнил", "Кетоконазол", "Симвастатин",
        "Клацид", "Метформин", "Сиофор", "Дигоксин", "Верапамил",
        "Парацетамол", "Амоксициллин", "Флуоксетин", "Трамадол", "Инсулин",
        "Ибупрофен", "Нурофен",
    }
    assert expected <= set(drug_names)
    assert len(drug_names) == len(set(drug_names))

    disease_names = kb.disease_names()
    assert disease_names
    assert all(
        isinstance(item, tuple) and len(item) == 2 for item in disease_names
    )
    assert all(
        isinstance(code, str) and isinstance(name, str) and name
        for code, name in disease_names
    )
    assert any(code == "K25" for code, _ in disease_names)


def test_r5_age_restriction_with_numeric_subject(kb, pid):
    """Сценарий: аспирин в 8 лет — возрастное предупреждение r5 с числом."""
    kb.set_patient(pid, 8, [], ["Аспирин"])

    warnings = _warnings_by_rule(kb.check(pid), "r5")
    assert warnings, "ядро должно выдать возрастное предупреждение r5"

    warning = warnings[0]
    assert warning.type == "age"
    assert warning.severity == "severe"
    assert isinstance(warning.subject_b, str)
    assert "12" in warning.subject_b


def test_r9_food_interaction_with_alcohol(kb, pid):
    """Сценарий: метформин и алкоголь — пищевое предупреждение r9."""
    kb.set_patient(pid, 45, [], ["Метформин"], consumes=["alcohol"])

    warnings = _warnings_by_rule(kb.check(pid), "r9")
    assert warnings, "ядро должно выдать пищевое предупреждение r9"

    warning = warnings[0]
    assert warning.type == "food"
    assert warning.severity == "severe"
    assert isinstance(warning.subject_b, str)


def test_russian_alcohol_alias_is_normalized(kb, pid):
    """Сценарий: «алкоголь» по-русски сводится к атому alcohol и даёт r9 severe."""
    kb.set_patient(pid, 45, [], ["Метформин"], consumes=["алкоголь"])

    warnings = _warnings_by_rule(kb.check(pid), "r9")
    assert warnings, "русское название вещества должно распознаваться"
    assert warnings[0].type == "food"
    assert warnings[0].severity == "severe"


def test_grapefruit_alias_ignores_case(kb, pid):
    """Сценарий: «ГРЕЙПФРУТ» с симвастатином — r9 moderate."""
    kb.set_patient(pid, 45, [], ["Симвастатин"], consumes=["ГРЕЙПФРУТ"])

    warnings = _warnings_by_rule(kb.check(pid), "r9")
    assert warnings, "грейпфрут в верхнем регистре должен распознаваться"
    assert warnings[0].type == "food"
    assert warnings[0].severity == "moderate"


def test_unknown_disease_raises_and_keeps_previous_context(kb, pid):
    """Сценарий: неизвестный код МКБ — UnknownDiseaseError до изменения контекста."""
    kb.set_patient(pid, 45, [], ["Варфарин", "Аспирин"])
    assert any(warning.rule == "r1" for warning in kb.check(pid))

    with pytest.raises(UnknownDiseaseError) as excinfo:
        kb.set_patient(pid, 45, ["K255"], ["Метформин"])

    assert excinfo.value.name == "K255"
    # Прежний контекст не тронут: r1 по-прежнему на месте.
    assert any(warning.rule == "r1" for warning in kb.check(pid))


def test_public_resolvers_validate_without_changing_context(kb, pid):
    """Сценарий: resolve_diseases/resolve_drugs только проверяют значения."""
    kb.set_patient(pid, 45, [], ["Варфарин", "Аспирин"])
    before = kb.check(pid)

    assert kb.resolve_diseases(["K25"]) == ["K25"]
    assert kb.resolve_drugs(["  аспирин  "]) == ["D_asp"]
    assert kb.check(pid) == before

    with pytest.raises(UnknownDiseaseError) as excinfo:
        kb.resolve_diseases(["K255"])
    assert excinfo.value.name == "K255"
    assert kb.check(pid) == before