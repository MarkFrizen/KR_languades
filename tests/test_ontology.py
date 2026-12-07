"""Тесты онтологического слоя: состав, сохранение, согласованность."""

from __future__ import annotations

from pathlib import Path

import pytest

from drugchecker.integration import KnowledgeBase
from drugchecker.ontology import (
    build_ontology,
    check_consistency,
    count_individuals,
    load_ontology,
    save_ontology,
)

PROLOG_DIR = Path(__file__).resolve().parent.parent / "prolog"


@pytest.fixture(scope="module")
def kb() -> KnowledgeBase:
    return KnowledgeBase(PROLOG_DIR, model_path=None)


@pytest.fixture(scope="module")
def ontology(kb):
    return build_ontology(kb)


def test_individuals_match_facts(ontology, kb) -> None:
    """Число индивидов каждого класса совпадает с числом фактов."""
    facts = kb.knowledge_facts()
    counts = count_individuals(ontology)

    assert counts["Ingredient"] == len(facts.ingredients) == 40
    assert counts["Drug"] == len(facts.drugs) == 68
    assert counts["Disease"] == len(facts.diseases) == 12
    assert counts["Enzyme"] == len(kb.enzymes()) == 17


def test_relations_become_properties(ontology, kb) -> None:
    """Связи базы знаний представлены объектными свойствами."""
    facts = kb.knowledge_facts()
    ingredient = next(
        item for item in ontology.Ingredient.instances() if item.name == "ketoconazole"
    )

    assert "cyp3a4" in {enzyme.name for enzyme in ingredient.inhibits}
    assert facts.interactions
    assert all(
        ingredient.interactsWith or ingredient.contraindicatedIn
        for ingredient in ontology.Ingredient.instances()
        if ingredient.name in {item for pair in facts.interactions for item in pair}
    )


def test_save_and_reload(tmp_path: Path, ontology) -> None:
    """Сохранённый файл перечитывается с тем же числом индивидов."""
    target = tmp_path / "drug_interactions.owl"
    saved = save_ontology(ontology, target)

    assert saved.exists() and saved.stat().st_size > 0

    reloaded = load_ontology(saved)
    assert count_individuals(reloaded)["Ingredient"] == 40
    assert count_individuals(reloaded)["Drug"] == 68


def test_consistency_reports_result_or_degrades(ontology) -> None:
    """Проверка согласованности даёт результат либо честно деградирует."""
    result = check_consistency(ontology)

    assert result["consistent"] in (True, None)
    if result["consistent"] is None:
        assert result["reason"]