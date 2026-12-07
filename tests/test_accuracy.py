"""Оценка точности символьного ядра на ручной матрице пар препаратов.

Матрица хранится в ``docs/accuracy-matrix.md``: для каждой пары указано
ожидание (``interaction`` или ``compatible``) и обоснование. Тест разбирает
таблицу, прогоняет каждую пару через ``KnowledgeBase.check()`` и считает
precision и recall, перечисляя ложноположительные и ложноотрицательные пары.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from drugchecker.integration import KnowledgeBase

PROJECT_DIR = Path(__file__).resolve().parent.parent
MATRIX_PATH = PROJECT_DIR.parent / "docs" / "accuracy-matrix.md"
PROLOG_DIR = PROJECT_DIR / "prolog"

ROW = re.compile(r"^\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*(interaction|compatible)\s*\|")
PATIENT_ID = 999

# Ожидаемые метрики, зафиксированные в docs/accuracy-matrix.md.
EXPECTED_PRECISION = 1.0
EXPECTED_RECALL = 0.833
# Известные пробелы БЗ: взаимодействие есть клинически, предупреждения нет.
EXPECTED_FALSE_NEGATIVES = {
    ("Парацетамол", "Варфарин"),
    ("Диклофенак", "Преднизолон"),
    ("Теофиллин", "Азитромицин"),
}


def load_matrix() -> list[tuple[str, str, str]]:
    """Разобрать таблицы матрицы: (препарат A, препарат B, ожидание)."""
    assert MATRIX_PATH.exists(), f"нет файла матрицы: {MATRIX_PATH}"
    rows: list[tuple[str, str, str]] = []
    for line in MATRIX_PATH.read_text(encoding="utf-8").splitlines():
        match = ROW.match(line.strip())
        if match:
            rows.append((match.group(1), match.group(2), match.group(3)))
    return rows


def detects_interaction(kb: KnowledgeBase, drug_a: str, drug_b: str) -> bool:
    """Есть ли для пары предупреждение о взаимодействии или противопоказании."""
    try:
        kb.set_patient(PATIENT_ID, 45, [], [drug_a, drug_b])
        warnings = kb.check(PATIENT_ID)
    finally:
        kb.clear_patient(PATIENT_ID)
    return any(
        warning.type in ("interaction", "contraindication") for warning in warnings
    )


@pytest.fixture(scope="module")
def matrix() -> list[tuple[str, str, str]]:
    rows = load_matrix()
    assert rows, "матрица точности пуста"
    return rows


@pytest.fixture(scope="module")
def kb() -> KnowledgeBase:
    return KnowledgeBase(PROLOG_DIR, model_path=None)


def test_matrix_covers_both_classes(matrix) -> None:
    """Матрица содержит не менее 15 пар каждого класса."""
    positives = [row for row in matrix if row[2] == "interaction"]
    negatives = [row for row in matrix if row[2] == "compatible"]
    assert len(positives) >= 15, f"пар с взаимодействием: {len(positives)}"
    assert len(negatives) >= 15, f"совместимых пар: {len(negatives)}"


def test_matrix_pairs_are_known_drugs(kb, matrix) -> None:
    """Все пары используют препараты, известные базе знаний."""
    known = set(kb.drug_names())
    unknown = sorted(
        {drug for a, b, _ in matrix for drug in (a, b) if drug not in known}
    )
    assert not unknown, f"в матрице неизвестные препараты: {unknown}"


def test_accuracy_metrics(kb, matrix, capsys) -> None:
    """Precision и recall правил на размеченной матрице."""
    true_positive = false_positive = false_negative = true_negative = 0
    false_positives: list[tuple[str, str]] = []
    false_negatives: list[tuple[str, str]] = []

    for drug_a, drug_b, expected in matrix:
        detected = detects_interaction(kb, drug_a, drug_b)
        if expected == "interaction" and detected:
            true_positive += 1
        elif expected == "interaction" and not detected:
            false_negative += 1
            false_negatives.append((drug_a, drug_b))
        elif expected == "compatible" and detected:
            false_positive += 1
            false_positives.append((drug_a, drug_b))
        else:
            true_negative += 1

    precision = (
        true_positive / (true_positive + false_positive)
        if true_positive + false_positive
        else 0.0
    )
    recall = (
        true_positive / (true_positive + false_negative)
        if true_positive + false_negative
        else 0.0
    )

    print(
        f"\nTP={true_positive} FP={false_positive} "
        f"FN={false_negative} TN={true_negative}"
    )
    print(f"precision={precision:.3f} recall={recall:.3f}")
    if false_positives:
        print("ложноположительные:", false_positives)
    if false_negatives:
        print("ложноотрицательные:", false_negatives)

    assert round(precision, 3) == EXPECTED_PRECISION, (
        f"precision {precision:.3f} не совпадает с документом"
    )
    assert round(recall, 3) == EXPECTED_RECALL, (
        f"recall {recall:.3f} не совпадает с документом"
    )
    assert set(false_negatives) == EXPECTED_FALSE_NEGATIVES, (
        f"изменился список пробелов БЗ: {sorted(false_negatives)}"
    )
    assert not false_positives, f"появились ложные срабатывания: {false_positives}"