"""Тесты прогноза риска и моста к Prolog."""

from __future__ import annotations

from pathlib import Path

import pytest

from drugchecker.hybrid import RiskPredictor, try_load_predictor
from drugchecker.integration import KnowledgeBase
from drugchecker.ml_model import MODELS_DIR, load_knowledge

PROLOG_DIR = Path(__file__).resolve().parent.parent / "prolog"
MODEL_PATH = MODELS_DIR / "model.pkl"


@pytest.fixture(scope="module")
def facts():
    return load_knowledge()


@pytest.fixture(scope="module")
def predictor(facts) -> RiskPredictor:
    path = MODELS_DIR / "model.pkl"
    if not path.exists():
        pytest.skip("файл модели не найден; сначала выполните обучение")
    return RiskPredictor.from_file(path, facts)


def _any_drugs(facts, count: int) -> tuple[str, ...]:
    return tuple(sorted(facts.drugs)[:count])


def test_probabilities_sum_to_one(predictor, facts) -> None:
    from drugchecker.ml_model import PatientSample

    sample = PatientSample(
        age=70,
        drug_ids=_any_drugs(facts, 2),
        disease_codes=(),
        dose_ratios=(1.0, 1.0),
    )

    prediction = predictor.predict(sample)

    assert abs(sum(prediction.probabilities.values()) - 1.0) < 1e-5
    assert prediction.severity == max(
        prediction.probabilities,
        key=prediction.probabilities.get,
    )
    assert prediction.above_threshold == (
        prediction.high_risk_probability > prediction.threshold
    )


def test_prediction_without_drugs(predictor) -> None:
    from drugchecker.ml_model import PatientSample

    sample = PatientSample(
        age=40,
        drug_ids=(),
        disease_codes=(),
        dose_ratios=(),
    )

    prediction = predictor.predict(sample)

    assert abs(sum(prediction.probabilities.values()) - 1.0) < 1e-5
    assert prediction.high_risk_probability >= 0.0


def test_missing_model_degrades(facts, tmp_path: Path) -> None:
    diagnostics: list[str] = []
    predictor = try_load_predictor(tmp_path / "absent.pkl", facts, diagnostics)

    assert predictor is None
    assert diagnostics


def test_knowledge_base_emits_hybrid_warning() -> None:
    kb = KnowledgeBase(PROLOG_DIR, model_path=MODEL_PATH)
    try:
        kb.set_patient(101, 70, ["K25"], ["Аспирин", "Варфарин"])
        warnings = kb.check(101)

        hybrid = [warning for warning in warnings if warning.type == "hybrid"]
        assert len(hybrid) == 1
        assert hybrid[0].rule == "r10"
        assert hybrid[0].confidence is not None
        assert "предварительная" in hybrid[0].explanation
        assert any(warning.rule == "r4" for warning in warnings)

        assert kb.check(101) == warnings
    finally:
        kb.clear_patient(101)


def test_manual_ml_assessment_can_be_replaced() -> None:
    kb = KnowledgeBase(PROLOG_DIR)
    try:
        kb.set_patient(106, 70, [], ["Варфарин"])
        kb.set_ml_assessment(106, 0.9, "severe", 0.5)
        assert any(warning.rule == "r10" for warning in kb.check(106))

        kb.set_ml_assessment(106, 0.2, "minor", 0.5)
        assert not [w for w in kb.check(106) if w.type == "hybrid"]
    finally:
        kb.clear_patient(106)


def test_clear_patient_removes_hybrid_warning() -> None:
    kb = KnowledgeBase(PROLOG_DIR, model_path=MODEL_PATH)
    kb.set_patient(102, 70, ["K25"], ["Аспирин", "Варфарин"])
    assert any(warning.type == "hybrid" for warning in kb.check(102))

    kb.clear_patient(102)

    assert kb.check(102) == []


def test_missing_model_keeps_base_behaviour(tmp_path: Path) -> None:
    kb = KnowledgeBase(PROLOG_DIR, model_path=tmp_path / "absent.pkl")
    try:
        assert not kb.ml_available
        assert kb.ml_diagnostics

        kb.set_patient(103, 45, [], ["Варфарин", "Аспирин"])
        warnings = kb.check(103)

        assert any(warning.rule == "r1" for warning in warnings)
        assert not [warning for warning in warnings if warning.type == "hybrid"]
    finally:
        kb.clear_patient(103)


def test_corrupt_model_degrades(tmp_path: Path) -> None:
    broken = tmp_path / "model.pkl"
    broken.write_bytes(b"not a model")
    kb = KnowledgeBase(PROLOG_DIR, model_path=broken)
    try:
        assert not kb.ml_available
        assert kb.ml_diagnostics

        kb.set_patient(104, 45, [], ["Варфарин", "Аспирин"])
        assert not [w for w in kb.check(104) if w.type == "hybrid"]
    finally:
        kb.clear_patient(104)


def test_end_to_end_hybrid_scenario() -> None:
    """70 лет, четыре препарата: правила r1/r2 и гибридное подтверждение."""
    kb = KnowledgeBase(PROLOG_DIR, model_path=MODEL_PATH)
    try:
        kb.set_patient(
            105,
            70,
            [],
            ["Варфарин", "Аспирин", "Кетоконазол", "Симвастатин"],
        )
        warnings = kb.check(105)

        rules = {warning.rule for warning in warnings}
        assert {"r1", "r2", "r10"} <= rules

        hybrid = next(warning for warning in warnings if warning.type == "hybrid")
        assert hybrid.confidence is not None and hybrid.confidence > 0
        assert "r1" in hybrid.explanation
        assert "r2" in hybrid.explanation
        assert "предварительная" in hybrid.explanation
    finally:
        kb.clear_patient(105)