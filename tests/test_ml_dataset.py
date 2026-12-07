"""Тесты синтетической выборки ML-модуля."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from drugchecker.ml_model import (
    FORBIDDEN_FEATURES,
    SEVERITY_CLASSES,
    GeneratorConfig,
    PatientSample,
    compute_label,
    dataset_hash,
    generate_dataset,
    load_knowledge,
)


@pytest.fixture(scope="module")
def facts():
    return load_knowledge()


@pytest.fixture(scope="module")
def dataset(facts, tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("ml-dataset") / "synthetic.csv"
    generate_dataset(GeneratorConfig(n_rows=5000), facts=facts, output_path=path)
    return path


def _read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_dataset_is_deterministic(facts, tmp_path: Path) -> None:
    first = generate_dataset(
        GeneratorConfig(n_rows=300),
        facts=facts,
        output_path=tmp_path / "first.csv",
    )
    second = generate_dataset(
        GeneratorConfig(n_rows=300),
        facts=facts,
        output_path=tmp_path / "second.csv",
    )

    assert dataset_hash(first) == dataset_hash(second)
    assert first.read_bytes() == second.read_bytes()


def test_dataset_contains_all_severity_classes(dataset: Path) -> None:
    rows = _read_rows(dataset)

    assert len(rows) == 5000
    assert {row["severity"] for row in rows} == set(SEVERITY_CLASSES)


def test_dataset_has_no_rule_leakage_columns(dataset: Path) -> None:
    rows = _read_rows(dataset)
    columns = set(rows[0])

    assert not columns & set(FORBIDDEN_FEATURES)
    assert not [column for column in columns if column.startswith("rule_")]


def test_group_key_is_canonical(dataset: Path) -> None:
    rows = _read_rows(dataset)

    for row in rows:
        parts = row["group_key"].split("+")
        assert row["group_key"]
        assert parts == sorted(parts)
        assert len(parts) == len(set(parts))


def test_absolute_contraindication_forces_severe(facts) -> None:
    ingredient, code = next(
        (ingredient, code)
        for (ingredient, code), kind in facts.contraindications.items()
        if kind == "absolute"
    )
    drug_id = next(
        drug.id for drug in facts.drugs.values() if drug.ingredient == ingredient
    )
    sample = PatientSample(
        age=40,
        drug_ids=(drug_id,),
        disease_codes=(code,),
        dose_ratios=(1.0,),
    )

    assert compute_label(facts, sample, noise=-50.0) == "severe"
    assert compute_label(facts, sample, noise=50.0) == "severe"