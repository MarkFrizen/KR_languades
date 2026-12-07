"""Онтологический слой: OWL-онтология из фактов базы знаний.

Модуль формирует онтологию через Owlready2 (классы, объектные свойства,
индивиды), сохраняет её в файл OWL, пригодный для открытия в Protégé, и
проверяет согласованность reasoner, если он доступен в окружении.

Запуск::

    ../.venv/bin/python -m drugchecker.ontology --check
"""

from __future__ import annotations

import argparse
from pathlib import Path

from .integration import KnowledgeBase

ONTOLOGY_IRI = "http://example.org/drug-interactions.owl"
DEFAULT_OUTPUT = Path("ontology/drug_interactions.owl")


def build_ontology(kb: KnowledgeBase):
    """Построить онтологию из фактов базы знаний.

    Возвращает объект онтологии Owlready2. Классы: вещество, препарат,
    заболевание, фермент (включая мишени и транспортёры), побочный эффект.
    """
    from owlready2 import ObjectProperty, Thing, get_ontology

    facts = kb.knowledge_facts()
    ontology = get_ontology(ONTOLOGY_IRI)

    with ontology:
        class Ingredient(Thing):
            pass

        class Drug(Thing):
            pass

        class Disease(Thing):
            pass

        class Enzyme(Thing):
            pass

        class SideEffect(Thing):
            pass

        class contains(ObjectProperty):
            domain = [Drug]
            range = [Ingredient]

        class inhibits(ObjectProperty):
            domain = [Ingredient]
            range = [Enzyme]

        class metabolizedBy(ObjectProperty):
            domain = [Ingredient]
            range = [Enzyme]

        class actsOn(ObjectProperty):
            domain = [Ingredient]
            range = [Enzyme]

        class interactsWith(ObjectProperty):
            domain = [Ingredient]
            range = [Ingredient]

        class contraindicatedIn(ObjectProperty):
            domain = [Ingredient]
            range = [Disease]

        ingredient_nodes = {}
        for ingredient_id, ingredient in facts.ingredients.items():
            individual = Ingredient(ingredient_id)
            individual.label = [ingredient.name]
            ingredient_nodes[ingredient_id] = individual

        for drug_id, drug in facts.drugs.items():
            individual = Drug(drug_id)
            individual.label = [drug.name]
            individual.contains = [ingredient_nodes[drug.ingredient]]

        disease_nodes = {}
        for code, name in facts.diseases.items():
            individual = Disease(code)
            individual.label = [name]
            disease_nodes[code] = individual

        enzyme_nodes = {}
        for enzyme_id, enzyme_name, _kind in kb.enzymes():
            individual = Enzyme(enzyme_id)
            individual.label = [enzyme_name]
            enzyme_nodes[enzyme_id] = individual

        for ingredient_id, enzymes in facts.inhibits.items():
            ingredient_nodes[ingredient_id].inhibits = [
                enzyme_nodes[enzyme_id] for enzyme_id in enzymes
            ]
        for ingredient_id, enzymes in facts.metabolized_by.items():
            ingredient_nodes[ingredient_id].metabolizedBy = [
                enzyme_nodes[enzyme_id] for enzyme_id in enzymes
            ]
        for ingredient_id, targets in facts.acts_on.items():
            ingredient_nodes[ingredient_id].actsOn = [
                enzyme_nodes[target_id] for target_id in targets
            ]
        for pair in facts.interactions:
            first, second = sorted(pair)
            # Связь записывается в обе стороны: reasoner не обязателен,
            # а интерфейс и тесты читают свойство без вывода.
            ingredient_nodes[first].interactsWith.append(ingredient_nodes[second])
            ingredient_nodes[second].interactsWith.append(ingredient_nodes[first])
        for (ingredient_id, code), _kind in facts.contraindications.items():
            ingredient_nodes[ingredient_id].contraindicatedIn.append(disease_nodes[code])

        for ingredient_id in facts.severe_side_effects:
            effect_id = "SE_%s" % ingredient_id
            SideEffect(effect_id).label = ["тяжёлый побочный эффект"]

    return ontology


def save_ontology(ontology, path: Path) -> Path:
    """Сохранить онтологию в файл OWL, создав каталог при необходимости."""
    if not path.parent.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
    if not path.parent.is_dir():
        raise NotADirectoryError("каталог не создан: %s" % path.parent)
    ontology.save(file=str(path), format="rdfxml")
    return path


def load_ontology(path: Path):
    """Загрузить онтологию из файла в отдельном мире (для проверки)."""
    from owlready2 import World

    world = World()
    ontology = world.get_ontology(path.resolve().as_uri()).load()
    return ontology


def count_individuals(ontology) -> dict[str, int]:
    """Число индивидов по классам онтологии."""
    return {
        klass.name: len(list(klass.instances()))
        for klass in ontology.classes()
    }


def check_consistency(ontology) -> dict[str, object]:
    """Проверить согласованность онтологии reasoner.

    Возвращает словарь с полями ``consistent`` (True/False/None) и
    ``reason``. Если reasoner недоступен (нет Java), ``consistent`` равно
    None, а причина попадает в ``reason`` — это не ошибка работы модуля.
    """
    try:
        from owlready2 import OwlReadyInconsistentOntologyError, sync_reasoner
    except ImportError as error:  # pragma: no cover - защита от старой версии
        return {"consistent": None, "reason": "owlready2 недоступен: %s" % error}

    try:
        sync_reasoner([ontology], infer_property_values=False)
    except OwlReadyInconsistentOntologyError:
        return {"consistent": False, "reason": "reasoner нашёл противоречие"}
    except Exception as error:  # noqa: BLE001 - деградация без Java
        return {"consistent": None, "reason": "reasoner недоступен: %s" % error}
    return {"consistent": True, "reason": None}


def main(argv: list[str] | None = None) -> int:
    """Собрать онтологию, сохранить файл и при `--check` проверить согласованность."""
    parser = argparse.ArgumentParser(description="OWL-онтология предметной области")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--check", action="store_true", help="проверить согласованность")
    parser.add_argument(
        "--prolog", type=Path, default=Path(__file__).resolve().parent.parent / "prolog"
    )
    args = parser.parse_args(argv)

    kb = KnowledgeBase(args.prolog)
    ontology = build_ontology(kb)
    path = save_ontology(ontology, args.output)
    counts = count_individuals(ontology)
    print(f"Онтология сохранена: {path}")
    print("Индивидов: " + ", ".join("%s=%d" % item for item in sorted(counts.items())))

    if args.check:
        result = check_consistency(ontology)
        if result["consistent"] is True:
            print("Проверка согласованности: согласована")
        elif result["consistent"] is False:
            print("Проверка согласованности: ПРОТИВОРЕЧИЕ")
        else:
            print("Проверка согласованности пропущена: %s" % result["reason"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())