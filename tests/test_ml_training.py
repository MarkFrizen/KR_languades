"""Тесты обучения, артефактов и загрузки модели."""

from __future__ import annotations

from pathlib import Path

import pytest

from drugchecker.ml_model import (
    SEVERITY_CLASSES,
    TrainingConfig,
    _group_split,
    dataset_feature_columns,
    generate_dataset,
    GeneratorConfig,
    load_dataset,
    load_model,
    predict,
    train_and_save,
    train_models,
)

FAST_CONFIG = TrainingConfig(
    tree_depths=(3,),
    logistic_c=(0.1,),
    forest_estimators=(20,),
)


@pytest.fixture(scope="module")
def small_dataset(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("ml-training") / "small.csv"
    generate_dataset(GeneratorConfig(n_rows=1500), output_path=path)
    return path


def test_group_split_keeps_groups_disjoint(small_dataset: Path) -> None:
    frame = load_dataset(small_dataset)
    split = _group_split(frame, FAST_CONFIG)

    train_groups = set(split["train"]["group_key"])
    val_groups = set(split["val"]["group_key"])
    test_groups = set(split["test"]["group_key"])

    assert not train_groups & test_groups
    assert not train_groups & val_groups
    assert not val_groups & test_groups


def test_training_reports_both_splits(small_dataset: Path) -> None:
    report = train_models(small_dataset, FAST_CONFIG)

    assert report["dataset"]["rows"] == 1500
    assert set(report["splits"]) == {"random", "group"}
    for split in report["splits"].values():
        assert split["sizes"]["train"] > 0
        assert 0.0 <= split["threshold"]["threshold"] <= 1.0
        assert set(split["candidates"]) == {
            "decision_tree",
            "logistic_regression",
            "random_forest",
        }
        assert set(split["test"]["per_class"]) == set(SEVERITY_CLASSES)
        assert "high_risk" in split["test"]
    assert report["ablation"]["dropped_features"]


def test_selected_model_has_best_validation_score(small_dataset: Path) -> None:
    report = train_models(small_dataset, FAST_CONFIG)

    for split in report["splits"].values():
        candidates = split["candidates"]
        best_family = max(
            candidates,
            key=lambda family: candidates[family]["validation"]["macro_f1"],
        )
        assert split["selected"]["family"] == best_family
        assert 0.0 <= split["threshold"]["threshold"] <= 1.0


def test_saved_model_reproduces_prediction(
    small_dataset: Path, tmp_path: Path
) -> None:
    card = train_and_save(small_dataset, tmp_path, FAST_CONFIG)
    model_path = tmp_path / "model.pkl"
    features = tuple(card["features"])

    bundle = load_model(model_path, expected_features=features)
    frame = load_dataset(small_dataset)
    row = {
        name: float(frame.iloc[0][name])
        for name in features
    }

    first = predict(bundle, row)
    second = predict(load_model(model_path), row)

    assert first == second
    assert abs(sum(first["probabilities"].values()) - 1.0) < 1e-6
    assert first["severity"] in SEVERITY_CLASSES
    assert 0.0 <= first["high_risk_probability"] <= 1.0


def test_model_card_schema(small_dataset: Path, tmp_path: Path) -> None:
    card = train_and_save(small_dataset, tmp_path, FAST_CONFIG)

    for key in (
        "model",
        "features",
        "target",
        "classes",
        "threshold",
        "threshold_selection",
        "seed",
        "generator_weights",
        "dataset",
        "test_metrics",
        "ablation",
        "synthetic_disclaimer",
    ):
        assert key in card

    assert card["target"] == "severity"
    assert card["classes"] == list(SEVERITY_CLASSES)
    assert 0.0 <= card["threshold"] <= 1.0
    assert (tmp_path / "metrics.json").exists()


def test_model_rejects_feature_mismatch(small_dataset: Path, tmp_path: Path) -> None:
    train_and_save(small_dataset, tmp_path, FAST_CONFIG)

    with pytest.raises(ValueError):
        load_model(tmp_path / "model.pkl", expected_features=("age",))


def test_feature_columns_match_dataset(small_dataset: Path) -> None:
    frame = load_dataset(small_dataset)
    features = dataset_feature_columns(frame)

    assert "severity" not in features
    assert "group_key" not in features
    assert "ingredient_warfarin" in features
    assert "disease_K25" in features