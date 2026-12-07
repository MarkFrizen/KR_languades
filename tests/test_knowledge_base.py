"""Тесты целостности декларативной базы знаний ``prolog/knowledge.pl``.

В отличие от ``test_prolog.py`` (запуск plunit-набора из ``prolog/tests.pl``),
здесь проверки сформулированы на Python поверх PySWIP: те же инварианты
(наличие предикатов, перечислимые значения, ссылочная целостность,
отсутствие дублей и «мёртвых» сущностей) плюс объём базы и достижимость
правил вывода на текущих данных.

Тесты написаны до расширения БЗ (change expand-knowledge-base): на текущих
данных ``test_volume`` и ``test_rules_reachable`` падают — это ожидаемая
red-фаза. Пороги намеренно не подгоняются под текущий объём.
"""

from pathlib import Path

import pytest
from pyswip import Prolog

PROLOG_DIR = Path(__file__).resolve().parent.parent / "prolog"
KNOWLEDGE_PL = PROLOG_DIR / "knowledge.pl"

# Схемы предикатов из шапки knowledge.pl: имя -> арность.
FACT_PREDICATES = {
    "active_ingredient": 4,
    "drug": 5,
    "disease": 2,
    "side_effect": 4,
    "enzyme": 3,
    "interaction": 5,
    "contraindicated": 3,
    "min_age": 2,
    "food_interaction": 4,
    "metabolized_by": 2,
    "inhibits": 2,
    "acts_on": 2,
    "causes": 2,
}

# Обязательные предикаты задачи 1: в базе должен быть хотя бы один факт.
REQUIRED_PREDICATES = FACT_PREDICATES

SEVERITIES = {"minor", "moderate", "severe"}
FREQUENCIES = {"common", "rare", "occasional"}
INTERACTION_TYPES = {"pharmacodynamic", "pharmacokinetic"}
CONTRAINDICATION_TYPES = {"absolute", "relative"}
ENZYME_KINDS = {"enzyme", "target", "transporter"}

# Целевой объём БЗ (не текущий): пороги фиксируют требования change
# expand-knowledge-base, поэтому до расширения тест обязан падать.
MIN_INGREDIENTS = 40
MIN_DRUGS = 60
MIN_DISEASES = 12
MIN_ENZYMES = 17

# Минимальное число достижимых срабатываний правила на текущих данных.
MIN_RULE_ACTIVATIONS = 5

# Запросы-прокси достижимости правил: (цель Prolog, считать уникальные пары).
RULE_QUERIES = {
    "r1": (
        r"findall(A-B, (interaction(I1,I2,_,_,_), drug(A,_,I1,_,_),"
        r" drug(B,_,I2,_,_), A @< B), L)",
        True,
    ),
    "r2": (
        r"findall(A-B, (inhibits(I1,E), metabolized_by(I2,E), I1 \== I2,"
        r" drug(A,_,I1,_,_), drug(B,_,I2,_,_)), L)",
        True,
    ),
    "r3": (
        r"findall(A-B, (acts_on(I1,T), acts_on(I2,T), I1 @< I2,"
        r" drug(A,_,I1,_,_), drug(B,_,I2,_,_)), L)",
        True,
    ),
    "r4": (r"findall(A-C, (contraindicated(I,C,_), drug(A,_,I,_,_)), L)", False),
    "r5": (r"findall(A, (min_age(I,_), drug(A,_,I,_,_)), L)", False),
    "r7": (
        r"findall(A-B, (drug(A,_,I,_,_), drug(B,_,I,_,_), A @< B), L)",
        False,
    ),
    "r8": (
        r"findall(A-B, (causes(I1,SE), causes(I2,SE), I1 @< I2,"
        r" drug(A,_,I1,_,_), drug(B,_,I2,_,_)), L)",
        True,
    ),
    "r9": (r"findall(A, (food_interaction(I,_,_,_), drug(A,_,I,_,_)), L)", False),
}


@pytest.fixture(scope="module")
def prolog():
    """Один экземпляр Prolog с загруженной knowledge.pl на весь модуль."""
    assert KNOWLEDGE_PL.is_file(), f"файл базы знаний не найден: {KNOWLEDGE_PL}"
    instance = Prolog()
    instance.consult(str(KNOWLEDGE_PL))
    yield instance


def _arg_tuples(prolog, predicate, arity):
    """Все факты предиката как кортежи аргументов (без дедупликации)."""
    names = [f"V{index}" for index in range(arity)]
    goal = f"{predicate}({', '.join(names)})"
    return [
        tuple(solution[name] for name in names) for solution in prolog.query(goal)
    ]


def _ingredient_ids(prolog):
    return {row[0] for row in _arg_tuples(prolog, "active_ingredient", 4)}


def _disease_ids(prolog):
    return {row[0] for row in _arg_tuples(prolog, "disease", 2)}


def _side_effect_ids(prolog):
    return {row[0] for row in _arg_tuples(prolog, "side_effect", 4)}


def _enzyme_ids(prolog):
    return {row[0] for row in _arg_tuples(prolog, "enzyme", 3)}


def _missing(values, known):
    """Отсортированный список значений из ``values``, которых нет в ``known``."""
    return sorted({value for value in values if value not in known})


def test_required_predicates_present(prolog):
    """Каждый обязательный предикат содержит хотя бы один факт."""
    empty = [
        predicate
        for predicate, arity in REQUIRED_PREDICATES.items()
        if not _arg_tuples(prolog, predicate, arity)
    ]
    assert not empty, f"в базе нет ни одного факта для предикатов: {empty}"


def test_enumerated_values(prolog):
    """Все перечислимые аргументы принадлежат допустимым множествам."""
    side_effects = _arg_tuples(prolog, "side_effect", 4)
    interactions = _arg_tuples(prolog, "interaction", 5)
    contraindications = _arg_tuples(prolog, "contraindicated", 3)
    enzymes = _arg_tuples(prolog, "enzyme", 3)
    food_interactions = _arg_tuples(prolog, "food_interaction", 4)

    severities = (
        {row[3] for row in side_effects}
        | {row[3] for row in interactions}
        | {row[2] for row in food_interactions}
    )
    frequencies = {row[2] for row in side_effects}
    interaction_types = {row[2] for row in interactions}
    contraindication_types = {row[2] for row in contraindications}
    enzyme_kinds = {row[2] for row in enzymes}

    # Непустые множества гарантируют, что проверка не вырождена.
    assert severities, "в базе нет ни одного значения серьёзности"
    assert frequencies, "в базе нет ни одного значения частоты"
    assert interaction_types, "в базе нет ни одного типа взаимодействия"
    assert contraindication_types, "в базе нет ни одного типа противопоказания"
    assert enzyme_kinds, "в базе нет ни одного вида сущности enzyme/3"

    assert severities <= SEVERITIES, f"недопустимая серьёзность: {severities - SEVERITIES}"
    assert frequencies <= FREQUENCIES, f"недопустимая частота: {frequencies - FREQUENCIES}"
    assert interaction_types <= INTERACTION_TYPES, (
        f"недопустимый тип взаимодействия: {interaction_types - INTERACTION_TYPES}"
    )
    assert contraindication_types <= CONTRAINDICATION_TYPES, (
        "недопустимый тип противопоказания: "
        f"{contraindication_types - CONTRAINDICATION_TYPES}"
    )
    assert enzyme_kinds <= ENZYME_KINDS, (
        f"недопустимый вид enzyme/3: {enzyme_kinds - ENZYME_KINDS}"
    )


def test_drug_ingredients_reference_existing(prolog):
    """Каждый drug/5 ссылается на существующий active_ingredient."""
    ingredients = _ingredient_ids(prolog)
    referenced = [row[2] for row in _arg_tuples(prolog, "drug", 5)]
    assert not _missing(referenced, ingredients), (
        f"drug/5 ссылается на отсутствующие вещества: {_missing(referenced, ingredients)}"
    )


def test_metabolized_by_references_existing(prolog):
    """metabolized_by/2 ссылается на существующие вещество и enzyme."""
    ingredients = _ingredient_ids(prolog)
    enzymes = _enzyme_ids(prolog)
    rows = _arg_tuples(prolog, "metabolized_by", 2)

    assert not _missing([row[0] for row in rows], ingredients), (
        f"metabolized_by/2: неизвестные вещества "
        f"{_missing([row[0] for row in rows], ingredients)}"
    )
    assert not _missing([row[1] for row in rows], enzymes), (
        f"metabolized_by/2: неизвестные enzyme "
        f"{_missing([row[1] for row in rows], enzymes)}"
    )


def test_inhibits_references_existing(prolog):
    """inhibits/2 ссылается на существующие вещество и enzyme."""
    ingredients = _ingredient_ids(prolog)
    enzymes = _enzyme_ids(prolog)
    rows = _arg_tuples(prolog, "inhibits", 2)

    assert not _missing([row[0] for row in rows], ingredients), (
        f"inhibits/2: неизвестные вещества {_missing([row[0] for row in rows], ingredients)}"
    )
    assert not _missing([row[1] for row in rows], enzymes), (
        f"inhibits/2: неизвестные enzyme {_missing([row[1] for row in rows], enzymes)}"
    )


def test_contraindicated_references_existing(prolog):
    """contraindicated/3 ссылается на существующие disease и вещество."""
    ingredients = _ingredient_ids(prolog)
    diseases = _disease_ids(prolog)
    rows = _arg_tuples(prolog, "contraindicated", 3)

    assert not _missing([row[0] for row in rows], ingredients), (
        f"contraindicated/3: неизвестные вещества "
        f"{_missing([row[0] for row in rows], ingredients)}"
    )
    assert not _missing([row[1] for row in rows], diseases), (
        f"contraindicated/3: неизвестные МКБ-коды "
        f"{_missing([row[1] for row in rows], diseases)}"
    )


def test_causes_references_existing(prolog):
    """causes/2 ссылается на существующие side_effect и вещество."""
    ingredients = _ingredient_ids(prolog)
    side_effects = _side_effect_ids(prolog)
    rows = _arg_tuples(prolog, "causes", 2)

    assert not _missing([row[0] for row in rows], ingredients), (
        f"causes/2: неизвестные вещества {_missing([row[0] for row in rows], ingredients)}"
    )
    assert not _missing([row[1] for row in rows], side_effects), (
        f"causes/2: неизвестные побочные эффекты "
        f"{_missing([row[1] for row in rows], side_effects)}"
    )


def test_food_interaction_references_existing(prolog):
    """food_interaction/4 ссылается на существующее вещество."""
    ingredients = _ingredient_ids(prolog)
    rows = _arg_tuples(prolog, "food_interaction", 4)
    assert rows, "food_interaction/4 пуст"
    assert not _missing([row[0] for row in rows], ingredients), (
        f"food_interaction/4: неизвестные вещества "
        f"{_missing([row[0] for row in rows], ingredients)}"
    )


def test_acts_on_references_existing(prolog):
    """acts_on/2 ссылается на существующие вещество и enzyme/мишень."""
    ingredients = _ingredient_ids(prolog)
    enzymes = _enzyme_ids(prolog)
    rows = _arg_tuples(prolog, "acts_on", 2)

    assert not _missing([row[0] for row in rows], ingredients), (
        f"acts_on/2: неизвестные вещества {_missing([row[0] for row in rows], ingredients)}"
    )
    assert not _missing([row[1] for row in rows], enzymes), (
        f"acts_on/2: неизвестные мишени {_missing([row[1] for row in rows], enzymes)}"
    )


def test_interaction_references_existing(prolog):
    """interaction/5 ссылается на существующие вещества с обеих сторон."""
    ingredients = _ingredient_ids(prolog)
    rows = _arg_tuples(prolog, "interaction", 5)
    referenced = [row[0] for row in rows] + [row[1] for row in rows]
    assert not _missing(referenced, ingredients), (
        f"interaction/5: неизвестные вещества {_missing(referenced, ingredients)}"
    )


def test_min_age_references_existing(prolog):
    """min_age/2 ссылается на существующее вещество."""
    ingredients = _ingredient_ids(prolog)
    rows = _arg_tuples(prolog, "min_age", 2)
    assert not _missing([row[0] for row in rows], ingredients), (
        f"min_age/2: неизвестные вещества {_missing([row[0] for row in rows], ingredients)}"
    )


def test_detector_finds_dangling_drug_ingredient():
    """Проверка ссылочной целостности реально ловит висячую ссылку.

    Во временном экземпляре Prolog факт drug/5 с несуществующим веществом
    должен быть найден тем же способом, что и в test_drug_ingredients_reference_existing.
    """
    assert KNOWLEDGE_PL.is_file(), f"файл базы знаний не найден: {KNOWLEDGE_PL}"
    temp = Prolog()
    temp.consult(str(KNOWLEDGE_PL))

    def dangling():
        ingredients = _ingredient_ids(temp)
        referenced = [row[2] for row in _arg_tuples(temp, "drug", 5)]
        return _missing(referenced, ingredients)

    # Исходная база чиста — иначе детектор бесполезен.
    assert dangling() == []

    # Факты из файла статические; для assertz/1 объявляем предикат динамическим.
    # База SWI-Prolog общая для процесса, поэтому внедрённый факт обязательно
    # откатываем, иначе он протечёт в другие тесты (например, ML-датасет).
    list(temp.query("dynamic(drug/5)"))
    try:
        temp.assertz("drug('D_test', 'Тестовый препарат', no_such_ing, tablet, 1)")
        assert "no_such_ing" in dangling(), (
            "детектор висячих ссылок не нашёл внедрённый "
            "drug('D_test', ..., no_such_ing, ...)"
        )
    finally:
        list(temp.query("retractall(drug('D_test', _, _, _, _))"))


def test_no_duplicate_facts(prolog):
    """Ни в одном предикате нет двух фактов с одинаковыми аргументами."""
    duplicated = {}
    for predicate, arity in FACT_PREDICATES.items():
        rows = _arg_tuples(prolog, predicate, arity)
        if len(rows) != len(set(rows)):
            duplicates = sorted({row for row in rows if rows.count(row) > 1})
            duplicated[f"{predicate}/{arity}"] = duplicates
    assert not duplicated, f"найдены дублирующиеся факты: {duplicated}"


def test_no_symmetric_pairs(prolog):
    """Нет одновременных пар (A,B) и (B,A) для interaction/5 и contraindicated/3."""
    def symmetric_pairs(pairs):
        unique = {(first, second) for first, second, *_ in pairs}
        return sorted(
            (first, second)
            for first, second in unique
            if first != second and (second, first) in unique
        )

    for predicate, arity in (("interaction", 5), ("contraindicated", 3)):
        offenders = symmetric_pairs(_arg_tuples(prolog, predicate, arity))
        assert not offenders, (
            f"{predicate}/{arity}: пары заданы в обе стороны: {offenders}"
        )


def test_no_dead_entities(prolog):
    """Каждая сущность базы используется хотя бы в одном факте."""
    ingredients = _ingredient_ids(prolog)
    used_ingredients = set()

    drug_rows = _arg_tuples(prolog, "drug", 5)
    used_ingredients.update(row[2] for row in drug_rows)
    used_ingredients.update(row[0] for row in _arg_tuples(prolog, "metabolized_by", 2))
    used_ingredients.update(row[0] for row in _arg_tuples(prolog, "inhibits", 2))
    used_ingredients.update(row[0] for row in _arg_tuples(prolog, "acts_on", 2))
    used_ingredients.update(row[0] for row in _arg_tuples(prolog, "causes", 2))
    used_ingredients.update(row[0] for row in _arg_tuples(prolog, "contraindicated", 3))
    used_ingredients.update(row[0] for row in _arg_tuples(prolog, "min_age", 2))
    used_ingredients.update(row[0] for row in _arg_tuples(prolog, "food_interaction", 4))
    for first, second, *_ in _arg_tuples(prolog, "interaction", 5):
        used_ingredients.update((first, second))

    assert ingredients <= used_ingredients, (
        f"вещества без единого использования: {sorted(ingredients - used_ingredients)}"
    )
    assert all(row[2] for row in drug_rows), (
        "у препарата отсутствует действующее вещество: "
        f"{[row[0] for row in drug_rows if not row[2]]}"
    )

    # Заболевания — справочник для выбора диагноза пациента (drugchecker
    # отдаёт его как disease_names), поэтому отсутствие противопоказания
    # (например, у I10 и E11) не делает disease «мёртвой» сущностью.
    # Проверяем, что справочник непуст и что contraindicated/3 не ссылается
    # на коды вне справочника.
    diseases = _disease_ids(prolog)
    assert diseases, "справочник disease/2 пуст"
    used_diseases = {row[1] for row in _arg_tuples(prolog, "contraindicated", 3)}
    assert used_diseases <= diseases, (
        f"contraindicated/3 ссылается на отсутствующие заболевания: "
        f"{sorted(used_diseases - diseases)}"
    )

    used_side_effects = {row[1] for row in _arg_tuples(prolog, "causes", 2)}
    assert _side_effect_ids(prolog) <= used_side_effects, (
        "побочные эффекты без causes/2: "
        f"{sorted(_side_effect_ids(prolog) - used_side_effects)}"
    )

    used_enzymes = set()
    used_enzymes.update(row[1] for row in _arg_tuples(prolog, "metabolized_by", 2))
    used_enzymes.update(row[1] for row in _arg_tuples(prolog, "inhibits", 2))
    used_enzymes.update(row[1] for row in _arg_tuples(prolog, "acts_on", 2))
    assert _enzyme_ids(prolog) <= used_enzymes, (
        f"enzyme/мишени без использования: {sorted(_enzyme_ids(prolog) - used_enzymes)}"
    )


def test_volume(prolog):
    """Целевой объём базы: >=40 веществ, >=60 препаратов, >=12 болезней, >=17 enzyme."""
    ingredients = _arg_tuples(prolog, "active_ingredient", 4)
    drugs = _arg_tuples(prolog, "drug", 5)
    diseases = _arg_tuples(prolog, "disease", 2)
    enzymes = _arg_tuples(prolog, "enzyme", 3)

    problems = []
    if len(ingredients) < MIN_INGREDIENTS:
        problems.append(
            f"active_ingredient/4: {len(ingredients)} < {MIN_INGREDIENTS}"
        )
    if len(drugs) < MIN_DRUGS:
        problems.append(f"drug/5: {len(drugs)} < {MIN_DRUGS}")
    if len(diseases) < MIN_DISEASES:
        problems.append(f"disease/2: {len(diseases)} < {MIN_DISEASES}")
    if len(enzymes) < MIN_ENZYMES:
        problems.append(f"enzyme/3: {len(enzymes)} < {MIN_ENZYMES}")

    kinds = {row[2] for row in enzymes}
    missing_kinds = ENZYME_KINDS - kinds
    if missing_kinds:
        problems.append(f"enzyme/3: отсутствуют виды {sorted(missing_kinds)}")

    assert not problems, "объём базы знаний недостаточен: " + "; ".join(problems)


def test_rules_reachable(prolog):
    """Каждое правило r1,r2,r3,r4,r5,r7,r8,r9 срабатывает на данных >=5 раз."""
    counts = {}
    for rule, (goal, unique_pairs) in RULE_QUERIES.items():
        result = list(prolog.query(goal))
        assert result, f"{rule}: запрос достижимости не дал решения: {goal}"
        findings = result[0]["L"]
        counts[rule] = (
            len({str(item) for item in findings}) if unique_pairs else len(findings)
        )

    unreachable = {
        rule: count for rule, count in counts.items() if count < MIN_RULE_ACTIVATIONS
    }
    assert not unreachable, (
        f"правила срабатывают реже {MIN_RULE_ACTIVATIONS} раз "
        f"(все счётчики: {counts}): {unreachable}"
    )