"""Мост между ML-моделью риска и символьным ядром.

Модуль не знает о Prolog: он получает снимок фактов и разрешённый контекст
пациента, строит признаки и возвращает вероятностную оценку. Решение о
выдаче предупреждения принимает правило ``r10`` в Prolog.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .ml_model import (
    HIGH_RISK_LABELS,
    KnowledgeFacts,
    ModelBundle,
    PatientSample,
    build_features,
    feature_columns,
    load_model,
    predict,
)

DEFAULT_MODEL_FILE = "model.pkl"


@dataclass(frozen=True)
class Prediction:
    """Результат прогноза для одного пациента."""

    probabilities: dict[str, float]
    high_risk_probability: float
    severity: str
    threshold: float
    above_threshold: bool


class RiskPredictor:
    """Загруженная модель плюс снимок фактов, нужный для признаков."""

    def __init__(self, bundle: ModelBundle, facts: KnowledgeFacts) -> None:
        self._bundle = bundle
        self._facts = facts

    @classmethod
    def from_file(cls, path: Path, facts: KnowledgeFacts) -> "RiskPredictor":
        expected = feature_columns(
            facts.groups,
            facts.ingredients,
            facts.diseases,
        )
        bundle = load_model(Path(path), expected_features=expected)
        return cls(bundle, facts)

    @property
    def threshold(self) -> float:
        return self._bundle.threshold

    @property
    def feature_names(self) -> tuple[str, ...]:
        return self._bundle.feature_names

    def predict(self, sample: PatientSample) -> Prediction:
        unknown = [drug for drug in sample.drug_ids if drug not in self._facts.drugs]
        if unknown:
            raise ValueError("неизвестные препараты для модели: %s" % ", ".join(unknown))

        features = build_features(self._facts, sample)
        result = predict(self._bundle, features)
        return Prediction(
            probabilities=dict(result["probabilities"]),
            high_risk_probability=float(result["high_risk_probability"]),
            severity=str(result["severity"]),
            threshold=self._bundle.threshold,
            above_threshold=bool(result["above_threshold"]),
        )


def try_load_predictor(
    model_path: Path,
    facts: KnowledgeFacts,
    diagnostics: list[str] | None = None,
) -> RiskPredictor | None:
    """Загружает модель, не роняя систему при её отсутствии или повреждении."""

    try:
        return RiskPredictor.from_file(Path(model_path), facts)
    except (OSError, ValueError, KeyError, TypeError) as error:
        if diagnostics is not None:
            diagnostics.append(str(error))
        return None


def high_risk_classes() -> tuple[str, ...]:
    """Классы, сумма вероятностей которых сравнивается с порогом."""

    return HIGH_RISK_LABELS