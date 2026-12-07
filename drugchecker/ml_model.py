"""Синтетическая выборка для ML-модуля оценки риска.

Модуль строит имитационную модель клинического риска на фактах Prolog-базы
знаний и формирует детерминированный датасет для обучения. Метки рождаются
из собственного генеративного процесса: механизменные термы БЗ дополняются
дозой, полипрагмазией, коморбидностью и шумом, поэтому модель учится не
копировать правила, а оценивать риск по наблюдаемым признакам.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np

SEED = 42
PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PACKAGE_DIR.parent
DEFAULT_PROLOG_DIR = PROJECT_DIR / "prolog"
DEFAULT_DATA_DIR = PROJECT_DIR / "data"
DATASET_NAME = "synthetic.csv"

SEVERITY_CLASSES = ("none", "minor", "moderate", "severe")
SEVERITY_TO_INT = {name: index for index, name in enumerate(SEVERITY_CLASSES)}

#: Пороги вероятности, отделяющие классы друг от друга.
CLASS_THRESHOLDS = ((0.20, "none"), (0.45, "minor"), (0.75, "moderate"))

#: Веса имитационной модели. Фиксируются до обучения и не подбираются по тесту.
GENERATOR_WEIGHTS = {
    "intercept": -4.2,
    "age": 1.2,
    "polypharmacy": 0.35,
    "comorbidity": 0.45,
    "dose": 0.9,
    "interaction_severe": 2.0,
    "interaction_moderate": 1.0,
    "interaction_minor": 0.3,
    "inhibit_metabolism": 1.4,
    "shared_target": 0.7,
    "contraindication_absolute": 3.0,
    "contraindication_relative": 1.1,
    "min_age_violation": 2.2,
    "duplicate_ingredient": 0.5,
    "severe_side_effect": 0.5,
    "alcohol": 0.9,
    "grapefruit": 0.5,
    "noise_sigma": 1.0,
}

#: Колонки, которых не должно быть среди признаков: это выводы правил.
FORBIDDEN_FEATURES = ("rule_id", "warning_count", "has_contraindication")


@dataclass(frozen=True)
class Ingredient:
    id: str
    name: str
    group: str
    mechanism: str


@dataclass(frozen=True)
class Drug:
    id: str
    name: str
    ingredient: str
    form: str
    dosage: float


@dataclass(frozen=True)
class KnowledgeFacts:
    """Снимок фактов БЗ, нужных генератору и прогнозу."""

    ingredients: dict[str, Ingredient]
    drugs: dict[str, Drug]
    diseases: dict[str, str]
    interactions: dict[frozenset[str], str]
    contraindications: dict[tuple[str, str], str]
    min_age: dict[str, int]
    metabolized_by: dict[str, frozenset[str]]
    inhibits: dict[str, frozenset[str]]
    acts_on: dict[str, frozenset[str]]
    food: dict[tuple[str, str], str]
    severe_side_effects: dict[str, int]

    @property
    def groups(self) -> tuple[str, ...]:
        return tuple(sorted({item.group for item in self.ingredients.values()}))

    def reference_dose(self, ingredient: str) -> float:
        doses = [
            drug.dosage
            for drug in self.drugs.values()
            if drug.ingredient == ingredient and drug.dosage > 0
        ]
        return max(doses) if doses else 1.0


@dataclass(frozen=True)
class PatientSample:
    """Один пациент: возраст, болезни, препараты, доли доз, вещества."""

    age: int
    drug_ids: tuple[str, ...]
    disease_codes: tuple[str, ...]
    dose_ratios: tuple[float, ...]
    consumes: tuple[str, ...] = ()


@dataclass(frozen=True)
class GeneratorConfig:
    n_rows: int = 20_000
    seed: int = SEED
    age_min: int = 18
    age_max: int = 90
    drug_count_weights: tuple[float, ...] = (0.15, 0.30, 0.30, 0.15, 0.10)
    disease_count_weights: tuple[float, ...] = (0.40, 0.35, 0.18, 0.07)
    dose_min: float = 0.5
    dose_max: float = 1.5
    alcohol_rate: float = 0.05
    grapefruit_rate: float = 0.05


@dataclass(frozen=True)
class Analysis:
    """Промежуточные величины, из которых считаются признаки и метка."""

    n_drugs: int
    n_diseases: int
    mean_dose: float
    max_dose: float
    n_inhibit_metab: int
    n_shared_target: int
    n_duplicate_extra: int
    n_food: int
    n_absolute: int
    n_relative: int
    n_min_age: int
    n_severe_side_effects: int
    explicit_score: float
    alcohol_term: float
    grapefruit_term: float
    age_norm: float


def _atom(value: object) -> str:
    return str(value)


def _query(prolog: object, goal: str) -> list[dict[str, object]]:
    return [dict(row) for row in prolog.query(goal)]  # type: ignore[attr-defined]


def load_knowledge(
    prolog_dir: Path | None = None,
    prolog: object | None = None,
) -> KnowledgeFacts:
    """Загружает факты ``knowledge.pl`` и строит индексы.

    Если передан уже созданный ``prolog`` (например, из ``KnowledgeBase``),
    повторный consult не выполняется — используется тот же движок.
    """

    directory = Path(prolog_dir) if prolog_dir is not None else DEFAULT_PROLOG_DIR
    knowledge_path = directory / "knowledge.pl"
    if not knowledge_path.exists():
        raise FileNotFoundError(f"Не найден файл базы знаний: {knowledge_path}")

    if prolog is None:
        from pyswip import Prolog

        prolog = Prolog()
        prolog.consult(str(knowledge_path))

    ingredients = {
        _atom(row["Id"]): Ingredient(
            id=_atom(row["Id"]),
            name=_atom(row["Name"]),
            group=_atom(row["Group"]),
            mechanism=_atom(row["Mechanism"]),
        )
        for row in _query(prolog, "active_ingredient(Id, Name, Group, Mechanism)")
    }
    drugs = {
        _atom(row["Id"]): Drug(
            id=_atom(row["Id"]),
            name=_atom(row["Name"]),
            ingredient=_atom(row["Ingredient"]),
            form=_atom(row["Form"]),
            dosage=float(row["Dosage"]),
        )
        for row in _query(prolog, "drug(Id, Name, Ingredient, Form, Dosage)")
    }
    diseases = {
        _atom(row["Code"]): _atom(row["Name"])
        for row in _query(prolog, "disease(Code, Name)")
    }

    interactions: dict[frozenset[str], str] = {}
    for row in _query(prolog, "interaction(A, B, Type, Severity, Mechanism)"):
        a, b, severity = _atom(row["A"]), _atom(row["B"]), _atom(row["Severity"])
        key = frozenset((a, b))
        current = interactions.get(key)
        if current is None or SEVERITY_TO_INT[severity] > SEVERITY_TO_INT[current]:
            interactions[key] = severity

    contraindications = {
        (_atom(row["Ingredient"]), _atom(row["Code"])): _atom(row["Type"])
        for row in _query(prolog, "contraindicated(Ingredient, Code, Type)")
    }
    min_age = {
        _atom(row["Ingredient"]): int(row["Age"])
        for row in _query(prolog, "min_age(Ingredient, Age)")
    }
    metabolized_by: dict[str, set[str]] = {}
    for row in _query(prolog, "metabolized_by(Ingredient, Enzyme)"):
        metabolized_by.setdefault(_atom(row["Ingredient"]), set()).add(_atom(row["Enzyme"]))
    inhibits: dict[str, set[str]] = {}
    for row in _query(prolog, "inhibits(Ingredient, Enzyme)"):
        inhibits.setdefault(_atom(row["Ingredient"]), set()).add(_atom(row["Enzyme"]))
    acts_on: dict[str, set[str]] = {}
    for row in _query(prolog, "acts_on(Ingredient, Target)"):
        acts_on.setdefault(_atom(row["Ingredient"]), set()).add(_atom(row["Target"]))

    food: dict[tuple[str, str], str] = {}
    for row in _query(prolog, "food_interaction(Ingredient, Substance, Severity, Mechanism)"):
        key = (_atom(row["Ingredient"]), _atom(row["Substance"]))
        severity = _atom(row["Severity"])
        current = food.get(key)
        if current is None or SEVERITY_TO_INT[severity] > SEVERITY_TO_INT[current]:
            food[key] = severity

    severe_side_effects: dict[str, int] = {}
    severe_ids = {
        _atom(row["Id"])
        for row in _query(prolog, "side_effect(Id, Description, Frequency, Severity)")
        if _atom(row["Severity"]) == "severe"
    }
    for row in _query(prolog, "causes(Ingredient, SideEffect)"):
        if _atom(row["SideEffect"]) in severe_ids:
            ingredient = _atom(row["Ingredient"])
            severe_side_effects[ingredient] = severe_side_effects.get(ingredient, 0) + 1

    return KnowledgeFacts(
        ingredients=ingredients,
        drugs=drugs,
        diseases=diseases,
        interactions=interactions,
        contraindications=contraindications,
        min_age=min_age,
        metabolized_by={key: frozenset(value) for key, value in metabolized_by.items()},
        inhibits={key: frozenset(value) for key, value in inhibits.items()},
        acts_on={key: frozenset(value) for key, value in acts_on.items()},
        food=food,
        severe_side_effects=severe_side_effects,
    )


def sample_patient(
    facts: KnowledgeFacts,
    rng: np.random.Generator,
    config: GeneratorConfig,
) -> PatientSample:
    """Случайный пациент с воспроизводимой последовательностью выборок."""

    age = int(rng.integers(config.age_min, config.age_max + 1))

    drug_ids = np.array(sorted(facts.drugs), dtype=object)
    n_drugs = int(rng.choice(np.arange(1, 6), p=np.array(config.drug_count_weights)))
    chosen_drugs = sorted(str(value) for value in rng.choice(drug_ids, size=n_drugs, replace=False))

    disease_codes = np.array(sorted(facts.diseases), dtype=object)
    n_diseases = int(rng.choice(np.arange(0, 4), p=np.array(config.disease_count_weights)))
    chosen_diseases: list[str] = []
    if n_diseases:
        chosen_diseases = sorted(
            str(value) for value in rng.choice(disease_codes, size=n_diseases, replace=False)
        )

    dose_ratios = tuple(
        float(value)
        for value in rng.uniform(config.dose_min, config.dose_max, size=n_drugs)
    )

    consumes: list[str] = []
    if rng.random() < config.alcohol_rate:
        consumes.append("alcohol")
    if rng.random() < config.grapefruit_rate:
        consumes.append("grapefruit")

    return PatientSample(
        age=age,
        drug_ids=tuple(chosen_drugs),
        disease_codes=tuple(chosen_diseases),
        dose_ratios=dose_ratios,
        consumes=tuple(sorted(consumes)),
    )


def analyze(facts: KnowledgeFacts, sample: PatientSample) -> Analysis:
    """Считает механизменные и клинические термы для одного пациента."""

    ingredients = [facts.drugs[drug_id].ingredient for drug_id in sample.drug_ids]
    unique_ingredients = sorted(set(ingredients))

    n_inhibit_metab = 0
    n_shared_target = 0
    explicit_score = 0.0
    for index, first in enumerate(unique_ingredients):
        for second in unique_ingredients[index + 1 :]:
            if facts.inhibits.get(first, frozenset()) & facts.metabolized_by.get(second, frozenset()):
                n_inhibit_metab += 1
            if facts.inhibits.get(second, frozenset()) & facts.metabolized_by.get(first, frozenset()):
                n_inhibit_metab += 1
            if facts.acts_on.get(first, frozenset()) & facts.acts_on.get(second, frozenset()):
                n_shared_target += 1
            severity = facts.interactions.get(frozenset((first, second)))
            if severity is not None:
                explicit_score += GENERATOR_WEIGHTS[f"interaction_{severity}"]

    n_duplicate_extra = len(ingredients) - len(unique_ingredients)

    n_food = 0
    alcohol = 0.0
    grapefruit = 0.0
    for ingredient in ingredients:
        for substance in sample.consumes:
            if (ingredient, substance) not in facts.food:
                continue
            n_food += 1
            if substance == "alcohol":
                alcohol = GENERATOR_WEIGHTS["alcohol"]
            elif substance == "grapefruit":
                grapefruit = GENERATOR_WEIGHTS["grapefruit"]

    n_absolute = 0
    n_relative = 0
    for ingredient in ingredients:
        for code in sample.disease_codes:
            kind = facts.contraindications.get((ingredient, code))
            if kind == "absolute":
                n_absolute += 1
            elif kind == "relative":
                n_relative += 1

    n_min_age = sum(
        1
        for ingredient in ingredients
        if sample.age < facts.min_age.get(ingredient, 0)
    )
    n_severe_side_effects = sum(
        facts.severe_side_effects.get(ingredient, 0) for ingredient in ingredients
    )

    age_norm = (sample.age - 18) / (90 - 18)
    mean_dose = float(np.mean(sample.dose_ratios)) if sample.dose_ratios else 0.0
    max_dose = float(np.max(sample.dose_ratios)) if sample.dose_ratios else 0.0

    return Analysis(
        n_drugs=len(sample.drug_ids),
        n_diseases=len(sample.disease_codes),
        mean_dose=mean_dose,
        max_dose=max_dose,
        n_inhibit_metab=n_inhibit_metab,
        n_shared_target=n_shared_target,
        n_duplicate_extra=n_duplicate_extra,
        n_food=n_food,
        n_absolute=n_absolute,
        n_relative=n_relative,
        n_min_age=n_min_age,
        n_severe_side_effects=n_severe_side_effects,
        explicit_score=explicit_score,
        alcohol_term=alcohol,
        grapefruit_term=grapefruit,
        age_norm=age_norm,
    )


def latent_score(analysis: Analysis) -> float:
    """Латентный logit риска без шума и без принудительных правил."""

    weights = GENERATOR_WEIGHTS
    return (
        weights["intercept"]
        + weights["age"] * analysis.age_norm
        + weights["polypharmacy"] * max(0, analysis.n_drugs - 1)
        + weights["comorbidity"] * analysis.n_diseases
        + weights["dose"] * analysis.mean_dose
        + analysis.explicit_score
        + weights["inhibit_metabolism"] * analysis.n_inhibit_metab
        + weights["shared_target"] * analysis.n_shared_target
        + weights["contraindication_absolute"] * analysis.n_absolute
        + weights["contraindication_relative"] * analysis.n_relative
        + weights["min_age_violation"] * analysis.n_min_age
        + weights["duplicate_ingredient"] * analysis.n_duplicate_extra
        + weights["severe_side_effect"] * max(0, analysis.n_severe_side_effects - 1)
        + analysis.alcohol_term
        + analysis.grapefruit_term
    )


def severity_from_probability(probability: float) -> str:
    """Переводит вероятность риска в класс серьёзности."""

    for threshold, name in CLASS_THRESHOLDS:
        if probability < threshold:
            return name
    return "severe"


def compute_label(facts: KnowledgeFacts, sample: PatientSample, noise: float = 0.0) -> str:
    """Метка пациента: абсолютное противопоказание всегда даёт ``severe``."""

    analysis = analyze(facts, sample)
    if analysis.n_absolute > 0:
        return "severe"
    score = latent_score(analysis) + noise
    probability = 1.0 / (1.0 + math.exp(-score))
    return severity_from_probability(probability)


def feature_columns(
    groups: Iterable[str],
    ingredients: Iterable[str] = (),
    diseases: Iterable[str] = (),
) -> tuple[str, ...]:
    """Полный и стабильный порядок признаков для обучения и прогноза."""

    return (
        "age",
        "n_drugs",
        "n_diseases",
        *(f"group_{group}" for group in sorted(groups)),
        *(f"ingredient_{ingredient}" for ingredient in sorted(ingredients)),
        *(f"disease_{code}" for code in sorted(diseases)),
        "dose_max_ratio",
        "dose_mean_ratio",
        "n_inhibit_metab_pairs",
        "n_shared_target_pairs",
        "n_duplicate_ingredient_pairs",
        "n_food_pairs",
        "alcohol",
        "grapefruit",
    )


def build_features(
    facts: KnowledgeFacts,
    sample: PatientSample,
    analysis: Analysis | None = None,
) -> dict[str, float | int]:
    """Наблюдаемые признаки пациента без выводов правил."""

    stats = analysis if analysis is not None else analyze(facts, sample)
    values: dict[str, float | int] = {
        "age": sample.age,
        "n_drugs": stats.n_drugs,
        "n_diseases": stats.n_diseases,
        "dose_max_ratio": round(stats.max_dose, 6),
        "dose_mean_ratio": round(stats.mean_dose, 6),
        "n_inhibit_metab_pairs": stats.n_inhibit_metab,
        "n_shared_target_pairs": stats.n_shared_target,
        "n_duplicate_ingredient_pairs": stats.n_duplicate_extra,
        "n_food_pairs": stats.n_food,
        "alcohol": int("alcohol" in sample.consumes),
        "grapefruit": int("grapefruit" in sample.consumes),
    }
    for group in facts.groups:
        values[f"group_{group}"] = 0
    for ingredient in facts.ingredients:
        values[f"ingredient_{ingredient}"] = 0
    for code in facts.diseases:
        values[f"disease_{code}"] = 0
    for drug_id in sample.drug_ids:
        ingredient = facts.drugs[drug_id].ingredient
        values[f"ingredient_{ingredient}"] = 1
        values[f"group_{facts.ingredients[ingredient].group}"] = 1
    for code in sample.disease_codes:
        values[f"disease_{code}"] = 1
    return values


def group_key(facts: KnowledgeFacts, sample: PatientSample) -> str:
    """Ключ группировки: набор действующих веществ, а не торговых названий."""

    ingredients = sorted({facts.drugs[drug_id].ingredient for drug_id in sample.drug_ids})
    return "+".join(ingredients)


def generate_dataset(
    config: GeneratorConfig | None = None,
    facts: KnowledgeFacts | None = None,
    output_path: Path | None = None,
) -> Path:
    """Генерирует CSV детерминированно: один seed даёт один и тот же файл."""

    settings = config or GeneratorConfig()
    knowledge = facts or load_knowledge()
    target = Path(output_path) if output_path is not None else DEFAULT_DATA_DIR / DATASET_NAME
    target.parent.mkdir(parents=True, exist_ok=True)

    rng = np.random.default_rng(settings.seed)
    columns = feature_columns(
        knowledge.groups,
        knowledge.ingredients,
        knowledge.diseases,
    )

    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow((*columns, "severity", "group_key"))
        for _ in range(settings.n_rows):
            sample = sample_patient(knowledge, rng, settings)
            analysis = analyze(knowledge, sample)
            features = build_features(knowledge, sample, analysis)
            noise = float(rng.normal(0.0, GENERATOR_WEIGHTS["noise_sigma"]))
            label = compute_label(knowledge, sample, noise=noise)
            row = [features[column] for column in columns]
            for index in range(3, len(columns)):
                value = row[index]
                if isinstance(value, float):
                    row[index] = f"{value:.6f}"
            writer.writerow((*row, label, group_key(knowledge, sample)))

    return target


def dataset_hash(path: Path) -> str:
    """SHA-256 файла выборки — для карточки модели и проверки воспроизводимости."""

    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


MODELS_DIR = PROJECT_DIR / "models"
MODEL_NAME = "model.pkl"
METRICS_NAME = "metrics.json"
CARD_NAME = "model_card.json"

HIGH_RISK_LABELS = ("moderate", "severe")
MODEL_VERSION = 1


@dataclass(frozen=True)
class TrainingConfig:
    seed: int = SEED
    test_size: float = 0.2
    val_size: float = 0.15
    tree_depths: tuple[int, ...] = (4, 6, 8)
    logistic_c: tuple[float, ...] = (0.1, 1.0)
    forest_estimators: tuple[int, ...] = (100, 200)


@dataclass(frozen=True)
class ModelBundle:
    model: object
    feature_names: tuple[str, ...]
    classes: tuple[str, ...]
    threshold: float
    family: str

    def above_threshold(self, high_risk_probability: float) -> bool:
        return high_risk_probability > self.threshold


def load_dataset(path: Path | None = None):
    """Читает выборку; pandas импортируется лениво, чтобы генератор работал без него."""

    import pandas as pd

    target = Path(path) if path is not None else DEFAULT_DATA_DIR / DATASET_NAME
    if not target.exists():
        raise FileNotFoundError(f"Не найдена выборка: {target}")
    return pd.read_csv(target)


def dataset_feature_columns(frame) -> tuple[str, ...]:
    return tuple(
        column for column in frame.columns if column not in ("severity", "group_key")
    )


def _random_split(frame, config: TrainingConfig) -> dict[str, object]:
    from sklearn.model_selection import train_test_split

    train_val, test = train_test_split(
        frame,
        test_size=config.test_size,
        random_state=config.seed,
        stratify=frame["severity"],
    )
    val_share = config.val_size / (1.0 - config.test_size)
    train, val = train_test_split(
        train_val,
        test_size=val_share,
        random_state=config.seed,
        stratify=train_val["severity"],
    )
    return {"train": train, "val": val, "test": test}


def _group_split(frame, config: TrainingConfig) -> dict[str, object]:
    from sklearn.model_selection import GroupShuffleSplit

    first = GroupShuffleSplit(
        n_splits=1,
        test_size=config.test_size,
        random_state=config.seed,
    )
    train_val_idx, test_idx = next(
        first.split(frame, groups=frame["group_key"])
    )
    train_val = frame.iloc[train_val_idx]
    test = frame.iloc[test_idx]

    val_share = config.val_size / (1.0 - config.test_size)
    second = GroupShuffleSplit(
        n_splits=1,
        test_size=val_share,
        random_state=config.seed + 1,
    )
    train_idx, val_idx = next(
        second.split(train_val, groups=train_val["group_key"])
    )
    return {
        "train": train_val.iloc[train_idx],
        "val": train_val.iloc[val_idx],
        "test": test,
    }


def _fit_model(family: str, params: dict[str, object], features, target):
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.tree import DecisionTreeClassifier

    common = {"class_weight": "balanced", "random_state": SEED}
    if family == "decision_tree":
        model = DecisionTreeClassifier(**common, **params)
    elif family == "logistic_regression":
        model = make_pipeline(
            StandardScaler(),
            LogisticRegression(max_iter=2000, **common, **params),
        )
    elif family == "random_forest":
        model = RandomForestClassifier(
            max_depth=10,
            min_samples_leaf=5,
            n_jobs=-1,
            **common,
            **params,
        )
    else:
        raise ValueError(f"Неизвестное семейство модели: {family}")
    model.fit(np.asarray(features), np.asarray(target))
    return model


def evaluate_model(model, features, target) -> dict[str, object]:
    from sklearn.metrics import (
        accuracy_score,
        confusion_matrix,
        f1_score,
        precision_recall_fscore_support,
    )

    labels = list(SEVERITY_CLASSES)
    features = np.asarray(features)
    target = np.asarray(target)
    predicted = model.predict(features)
    precision, recall, f1, support = precision_recall_fscore_support(
        target,
        predicted,
        labels=labels,
        zero_division=0,
    )
    return {
        "accuracy": float(accuracy_score(target, predicted)),
        "macro_f1": float(
            f1_score(target, predicted, labels=labels, average="macro", zero_division=0)
        ),
        "per_class": {
            label: {
                "precision": float(precision[index]),
                "recall": float(recall[index]),
                "f1": float(f1[index]),
                "support": int(support[index]),
            }
            for index, label in enumerate(labels)
        },
        "confusion_matrix": {
            "labels": labels,
            "values": confusion_matrix(target, predicted, labels=labels).tolist(),
        },
    }


def high_risk_probability(model, features) -> np.ndarray:
    probabilities = model.predict_proba(np.asarray(features))
    classes = list(model.classes_)
    indexes = [classes.index(label) for label in HIGH_RISK_LABELS if label in classes]
    return probabilities[:, indexes].sum(axis=1)


def select_threshold(target, probabilities: np.ndarray) -> dict[str, object]:
    """Порог по validation: максимум F1 для класса «moderate или severe»."""

    from sklearn.metrics import f1_score, precision_score, recall_score

    binary = np.isin(np.asarray(target), HIGH_RISK_LABELS).astype(int)
    best: dict[str, object] | None = None
    for threshold in np.round(np.arange(0.05, 0.96, 0.01), 2):
        predicted = (probabilities > threshold).astype(int)
        score = float(f1_score(binary, predicted, zero_division=0))
        if best is None or score > float(best["f1"]):
            best = {
                "threshold": float(threshold),
                "f1": score,
                "precision": float(precision_score(binary, predicted, zero_division=0)),
                "recall": float(recall_score(binary, predicted, zero_division=0)),
            }
    assert best is not None
    return best


def _binary_metrics(target, probabilities: np.ndarray, threshold: float) -> dict[str, float]:
    from sklearn.metrics import f1_score, precision_score, recall_score

    binary = np.isin(np.asarray(target), HIGH_RISK_LABELS).astype(int)
    predicted = (probabilities > threshold).astype(int)
    return {
        "threshold": float(threshold),
        "precision": float(precision_score(binary, predicted, zero_division=0)),
        "recall": float(recall_score(binary, predicted, zero_division=0)),
        "f1": float(f1_score(binary, predicted, zero_division=0)),
    }


def _candidate_grids(config: TrainingConfig) -> dict[str, list[dict[str, object]]]:
    return {
        "decision_tree": [{"max_depth": depth} for depth in config.tree_depths],
        "logistic_regression": [{"C": value} for value in config.logistic_c],
        "random_forest": [
            {"n_estimators": value} for value in config.forest_estimators
        ],
    }


def _evaluate_split(split, features: tuple[str, ...], config: TrainingConfig) -> dict[str, object]:
    train, val, test = split["train"], split["val"], split["test"]
    x_train, y_train = train[list(features)], train["severity"]
    x_val, y_val = val[list(features)], val["severity"]

    candidates: dict[str, object] = {}
    best_family = ""
    best_params: dict[str, object] = {}
    best_model = None
    best_score = -1.0

    for family, grid in _candidate_grids(config).items():
        family_best: dict[str, object] | None = None
        for params in grid:
            model = _fit_model(family, params, x_train, y_train)
            metrics = evaluate_model(model, x_val, y_val)
            score = float(metrics["macro_f1"])
            if family_best is None or score > float(family_best["validation"]["macro_f1"]):
                family_best = {
                    "params": params,
                    "validation": metrics,
                    "model": model,
                }
        assert family_best is not None
        candidates[family] = {
            "params": family_best["params"],
            "validation": family_best["validation"],
        }
        score = float(family_best["validation"]["macro_f1"])
        if score > best_score:
            best_score = score
            best_family = family
            best_params = dict(family_best["params"])
            best_model = family_best["model"]

    assert best_model is not None
    threshold_info = select_threshold(
        y_val,
        high_risk_probability(best_model, x_val),
    )

    # Финальная модель обучается на train+val, тест остаётся нетронутым.
    from pandas import concat

    train_val_features = concat([train[list(features)], val[list(features)]])
    train_val_target = concat([train["severity"], val["severity"]])
    final_model = _fit_model(best_family, best_params, train_val_features, train_val_target)

    x_test, y_test = test[list(features)], test["severity"]
    test_metrics = evaluate_model(final_model, x_test, y_test)
    test_metrics["high_risk"] = _binary_metrics(
        y_test,
        high_risk_probability(final_model, x_test),
        float(threshold_info["threshold"]),
    )

    return {
        "sizes": {
            "train": int(len(train)),
            "validation": int(len(val)),
            "test": int(len(test)),
        },
        "candidates": candidates,
        "selected": {"family": best_family, "params": best_params},
        "threshold": threshold_info,
        "test": test_metrics,
        "_final_model": final_model,
    }


def _jsonable(value):
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    return value


def _clean_report(report: dict[str, object]) -> dict[str, object]:
    return {key: value for key, value in report.items() if not key.startswith("_")}


def train_models(
    dataset_path: Path | None = None,
    config: TrainingConfig | None = None,
) -> dict[str, object]:
    """Обучает три семейства, выбирает модель и порог, считает ablation."""

    settings = config or TrainingConfig()
    frame = load_dataset(dataset_path)
    features = dataset_feature_columns(frame)

    reports: dict[str, object] = {}
    splits = {
        "random": _random_split(frame, settings),
        "group": _group_split(frame, settings),
    }
    for name, split in splits.items():
        reports[name] = _evaluate_split(split, features, settings)

    group_split = splits["group"]
    selected = reports["group"]["selected"]
    base_features = list(features)
    ablated_features = [
        feature
        for feature in base_features
        if feature not in ("n_drugs", "dose_max_ratio", "dose_mean_ratio")
    ]
    train, val, test = group_split["train"], group_split["val"], group_split["test"]
    from pandas import concat

    x_train_val = concat([train[ablated_features], val[ablated_features]])
    y_train_val = concat([train["severity"], val["severity"]])
    ablated_model = _fit_model(
        str(selected["family"]),
        dict(selected["params"]),
        x_train_val,
        y_train_val,
    )
    ablated_metrics = evaluate_model(ablated_model, test[ablated_features], test["severity"])

    return {
        "dataset": {
            "path": str(Path(dataset_path) if dataset_path else DEFAULT_DATA_DIR / DATASET_NAME),
            "sha256": dataset_hash(Path(dataset_path) if dataset_path else DEFAULT_DATA_DIR / DATASET_NAME),
            "rows": int(len(frame)),
            "class_distribution": {
                label: int((frame["severity"] == label).sum())
                for label in SEVERITY_CLASSES
            },
        },
        "features": list(features),
        "splits": reports,
        "ablation": {
            "dropped_features": ["n_drugs", "dose_max_ratio", "dose_mean_ratio"],
            "macro_f1": ablated_metrics["macro_f1"],
            "accuracy": ablated_metrics["accuracy"],
            "delta_macro_f1": float(
                reports["group"]["test"]["macro_f1"] - ablated_metrics["macro_f1"]
            ),
        },
    }


def save_model(
    model,
    path: Path,
    feature_names: tuple[str, ...],
    threshold: float,
    family: str,
) -> Path:
    import joblib

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "version": MODEL_VERSION,
            "family": family,
            "model": model,
            "feature_names": list(feature_names),
            "classes": list(model.classes_),
            "threshold": float(threshold),
        },
        target,
    )
    return target


def load_model(
    path: Path,
    expected_features: tuple[str, ...] | None = None,
) -> ModelBundle:
    import joblib

    payload = joblib.load(Path(path))
    if not isinstance(payload, dict) or "model" not in payload:
        raise ValueError("Файл модели имеет неизвестный формат")
    if payload.get("version") != MODEL_VERSION:
        raise ValueError("Неподдерживаемая версия файла модели")
    bundle = ModelBundle(
        model=payload["model"],
        feature_names=tuple(payload["feature_names"]),
        classes=tuple(payload["classes"]),
        threshold=float(payload["threshold"]),
        family=str(payload["family"]),
    )
    if expected_features is not None and bundle.feature_names != tuple(expected_features):
        missing = sorted(set(expected_features) - set(bundle.feature_names))
        extra = sorted(set(bundle.feature_names) - set(expected_features))
        raise ValueError(
            "Схема признаков модели не совпадает: "
            f"не хватает {missing}, лишние {extra}"
        )
    return bundle


def predict(bundle: ModelBundle, features: dict[str, float | int]) -> dict[str, object]:
    """Вероятности классов и итоговая серьёзность для одного пациента."""

    row = np.array([[float(features[name]) for name in bundle.feature_names]])
    probabilities = bundle.model.predict_proba(row)[0]
    # Округление до 6 знаков убирает 1-ULP разброс от параллельного
    # усреднения деревьев: прогноз становится воспроизводимым.
    by_class = {
        str(label): round(float(probability), 6)
        for label, probability in zip(bundle.model.classes_, probabilities)
    }
    severity = max(by_class, key=by_class.get)
    high = round(sum(by_class.get(label, 0.0) for label in HIGH_RISK_LABELS), 6)
    return {
        "probabilities": by_class,
        "high_risk_probability": high,
        "severity": severity,
        "above_threshold": bundle.above_threshold(high),
    }


def train_and_save(
    dataset_path: Path | None = None,
    models_dir: Path | None = None,
    config: TrainingConfig | None = None,
) -> dict[str, object]:
    """Обучает, сохраняет модель, метрики и карточку; возвращает карточку."""

    import json

    settings = config or TrainingConfig()
    dataset = Path(dataset_path) if dataset_path else DEFAULT_DATA_DIR / DATASET_NAME
    directory = Path(models_dir) if models_dir else MODELS_DIR
    directory.mkdir(parents=True, exist_ok=True)

    report = train_models(dataset, settings)
    group = report["splits"]["group"]
    selected = group["selected"]
    threshold = float(group["threshold"]["threshold"])
    final_model = group["_final_model"]
    features = tuple(report["features"])

    save_model(
        final_model,
        directory / MODEL_NAME,
        features,
        threshold,
        str(selected["family"]),
    )

    metrics_payload = {
        "dataset": report["dataset"],
        "splits": {
            name: _clean_report(value) for name, value in report["splits"].items()
        },
        "ablation": report["ablation"],
        "primary_split": "group",
        "selected": selected,
        "threshold": group["threshold"],
    }
    (directory / METRICS_NAME).write_text(
        json.dumps(_jsonable(metrics_payload), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    card = {
        "model": {
            "family": selected["family"],
            "params": selected["params"],
            "file": MODEL_NAME,
        },
        "features": list(features),
        "target": "severity",
        "classes": list(SEVERITY_CLASSES),
        "threshold": threshold,
        "threshold_selection": {
            "metric": "f1",
            "positive_classes": list(HIGH_RISK_LABELS),
            "split": "validation",
            "value": group["threshold"]["f1"],
            "precision": group["threshold"]["precision"],
            "recall": group["threshold"]["recall"],
        },
        "seed": settings.seed,
        "generator_weights": GENERATOR_WEIGHTS,
        "class_thresholds": CLASS_THRESHOLDS,
        "dataset": report["dataset"],
        "test_metrics": {
            "macro_f1": group["test"]["macro_f1"],
            "accuracy": group["test"]["accuracy"],
            "high_risk": group["test"]["high_risk"],
        },
        "ablation": report["ablation"],
        "synthetic_disclaimer": (
            "Метки получены имитационной моделью; клиническая валидность "
            "не заявляется. Проверяются воспроизводимость и согласованность."
        ),
    }
    (directory / CARD_NAME).write_text(
        json.dumps(_jsonable(card), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return card


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Генерация синтетической выборки и обучение модели риска"
    )
    parser.add_argument("--rows", type=int, default=GeneratorConfig.n_rows)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--output", type=Path, default=DEFAULT_DATA_DIR / DATASET_NAME)
    parser.add_argument("--models-dir", type=Path, default=MODELS_DIR)
    parser.add_argument("--train", action="store_true")
    args = parser.parse_args(argv)

    if not args.output.exists():
        generate_dataset(
            GeneratorConfig(n_rows=args.rows, seed=args.seed),
            output_path=args.output,
        )
        print(f"Записано {args.rows} строк в {args.output}")
        print(f"SHA-256: {dataset_hash(args.output)}")

    if args.train:
        card = train_and_save(args.output, args.models_dir, TrainingConfig(seed=args.seed))
        print(
            "Обучена модель "
            f"{card['model']['family']} {card['model']['params']}, "
            f"порог {card['threshold']:.2f}, "
            f"macro-F1 на тесте {card['test_metrics']['macro_f1']:.3f}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())