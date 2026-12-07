"""Тесты семантической сети: состав графа и его DOT-представление."""

from __future__ import annotations

from pathlib import Path

import pytest

from drugchecker.integration import KnowledgeBase
from drugchecker.semantic_net import Graph, build_graph, to_dot

PROLOG_DIR = Path(__file__).resolve().parent.parent / "prolog"


@pytest.fixture(scope="module")
def kb() -> KnowledgeBase:
    return KnowledgeBase(PROLOG_DIR, model_path=None)


def test_interaction_view_matches_facts(kb) -> None:
    """Узлы графа взаимодействий совпадают с веществами из фактов."""
    graph = build_graph(kb, only="interactions")
    facts = kb.knowledge_facts()
    involved = {ingredient for pair in facts.interactions for ingredient in pair}

    assert set(graph.nodes) == involved
    assert graph.edge_count == len(facts.interactions)


def test_all_view_contains_enzymes_and_edges(kb) -> None:
    """Полный граф содержит ферменты и связи ингибирования."""
    graph = build_graph(kb, only="all")

    assert "enzyme:cyp3a4" in graph.nodes
    assert ("ketoconazole", "enzyme:cyp3a4", "ингибирует") in graph.edges
    assert ("D_asp", "aspirin", "содержит") in graph.edges


def test_dot_contains_edge_and_node_styles(kb) -> None:
    """DOT-описание содержит ребро и разное оформление типов узлов."""
    dot = to_dot(build_graph(kb, only="all"))

    assert '"ketoconazole" -> "enzyme:cyp3a4"' in dot
    assert 'shape="diamond"' in dot      # ферменты
    assert 'shape="ellipse"' in dot      # вещества
    assert 'shape="box"' in dot          # препараты


def test_unknown_selector_rejected(kb) -> None:
    """Неизвестный отбор графа не принимается."""
    with pytest.raises(ValueError):
        build_graph(kb, only="everything")


def test_empty_graph_is_empty_and_renderable() -> None:
    """Пустой граф распознаётся и не ломает формирование DOT."""
    graph = Graph()

    assert graph.is_empty
    assert "digraph" in to_dot(graph)