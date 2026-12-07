"""Семантическая сеть предметной области и её визуализация.

Граф строится из фактов базы знаний, а не из отдельного описания: узлы —
действующие вещества, препараты, ферменты и мишени, рёбра — связи
«препарат содержит вещество», «вещество ингибирует фермент», «вещество
метаболизируется ферментом», «вещество действует на мишень» и
«вещества взаимодействуют».

Запуск::

    ../.venv/bin/python -m drugchecker.semantic_net --only interactions
    ../.venv/bin/python -m drugchecker.semantic_net --only all --output data/semantic_net.png
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path

from .integration import KnowledgeBase

NodeKind = str  # ingredient | drug | enzyme | target | transporter

#: Оформление узлов по типу: форма и цвет для Graphviz.
NODE_STYLE: dict[str, dict[str, str]] = {
    "ingredient": {"shape": "ellipse", "style": "filled", "fillcolor": "#cfe8ff"},
    "drug": {"shape": "box", "style": "filled", "fillcolor": "#e8f5e9"},
    "enzyme": {"shape": "diamond", "style": "filled", "fillcolor": "#fff3cd"},
    "target": {"shape": "hexagon", "style": "filled", "fillcolor": "#f8d7da"},
    "transporter": {"shape": "parallelogram", "style": "filled", "fillcolor": "#e2e3f5"},
}


@dataclass
class Graph:
    """Узлы и рёбра семантической сети."""

    nodes: dict[str, tuple[str, NodeKind]] = field(default_factory=dict)
    edges: list[tuple[str, str, str]] = field(default_factory=list)

    def add_node(self, node_id: str, label: str, kind: NodeKind) -> None:
        self.nodes.setdefault(node_id, (label, kind))

    def add_edge(self, source: str, target: str, label: str) -> None:
        self.edges.append((source, target, label))

    @property
    def node_count(self) -> int:
        """Число узлов графа."""
        return len(self.nodes)

    @property
    def edge_count(self) -> int:
        """Число рёбер графа."""
        return len(self.edges)

    @property
    def is_empty(self) -> bool:
        """Правда, если в графе нет ни одного узла."""
        return not self.nodes


def build_graph(kb: KnowledgeBase, only: str = "interactions") -> Graph:
    """Построить граф из фактов базы знаний.

    ``only="interactions"`` — только вещества, участвующие в явных
    взаимодействиях, и соответствующие рёбра; ``only="all"`` — вся база.
    """
    if only not in ("interactions", "all"):
        raise ValueError("неизвестный отбор: %s (ожидается interactions или all)" % only)

    facts = kb.knowledge_facts()
    graph = Graph()

    if only == "interactions":
        involved = {
            ingredient
            for pair in facts.interactions
            for ingredient in tuple(pair)
        }
        for ingredient in sorted(involved):
            name = facts.ingredients[ingredient].name
            graph.add_node(ingredient, name, "ingredient")
        for pair, severity in sorted(
            facts.interactions.items(), key=lambda item: tuple(sorted(item[0]))
        ):
            source, target = sorted(pair)
            graph.add_edge(source, target, severity)
        return graph

    for enzyme_id, enzyme_name, kind in kb.enzymes():
        graph.add_node("enzyme:%s" % enzyme_id, enzyme_name, kind)

    for ingredient_id, ingredient in facts.ingredients.items():
        graph.add_node(ingredient_id, ingredient.name, "ingredient")
    for drug_id, drug in facts.drugs.items():
        graph.add_node(drug_id, drug.name, "drug")
        graph.add_edge(drug_id, drug.ingredient, "содержит")
    for ingredient_id, enzymes in facts.inhibits.items():
        for enzyme_id in enzymes:
            graph.add_edge(ingredient_id, "enzyme:%s" % enzyme_id, "ингибирует")
    for ingredient_id, enzymes in facts.metabolized_by.items():
        for enzyme_id in enzymes:
            graph.add_edge(ingredient_id, "enzyme:%s" % enzyme_id, "метаболизм")
    for ingredient_id, targets in facts.acts_on.items():
        for target_id in targets:
            graph.add_edge(ingredient_id, "enzyme:%s" % target_id, "действует на")
    for pair, severity in facts.interactions.items():
        source, target = sorted(pair)
        graph.add_edge(source, target, severity)
    return graph


def to_dot(graph: Graph, name: str = "drug_interactions") -> str:
    """Представление графа в формате Graphviz DOT."""
    lines = ["digraph %s {" % name, "    rankdir=LR;", "    node [fontname=\"Helvetica\"];"]
    for node_id, (label, kind) in sorted(graph.nodes.items()):
        style = NODE_STYLE.get(kind, {})
        attrs = ", ".join(
            '%s="%s"' % (key, value) for key, value in sorted(style.items())
        )
        safe_label = label.replace('"', "'")
        lines.append('    "%s" [label="%s", %s];' % (node_id, safe_label, attrs))
    for source, target, label in graph.edges:
        lines.append('    "%s" -> "%s" [label="%s"];' % (source, target, label))
    lines.append("}")
    return "\n".join(lines) + "\n"


def render(graph: Graph, output: Path) -> Path:
    """Сохранить изображение графа через Graphviz."""
    from graphviz import Source

    output.parent.mkdir(parents=True, exist_ok=True)
    source = Source(to_dot(graph), format=output.suffix.lstrip(".") or "png")
    rendered = source.render(
        filename=output.stem,
        directory=str(output.parent),
        cleanup=True,
    )
    return Path(rendered)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Семантическая сеть предметной области")
    parser.add_argument("--only", choices=("interactions", "all"), default="interactions")
    parser.add_argument("--output", type=Path, default=Path("data/semantic_net.png"))
    parser.add_argument(
        "--prolog", type=Path, default=Path(__file__).resolve().parent.parent / "prolog"
    )
    args = parser.parse_args(argv)

    kb = KnowledgeBase(args.prolog)
    graph = build_graph(kb, only=args.only)
    if graph.is_empty:
        print("Нечего визуализировать: граф пуст.")
        return 0

    path = render(graph, args.output)
    print(f"Узлов: {graph.node_count}, рёбер: {graph.edge_count}")
    print(f"Изображение: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())