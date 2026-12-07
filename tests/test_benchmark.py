"""Проверки бенчмарка: CSV формируется и замеры воспроизводимы.

Закрывают сценарии ``evaluation`` «Замер записывается в файл» и «Замер
воспроизводим»: ранее они подтверждались только ручным прогоном.
"""

from __future__ import annotations

import csv
import subprocess
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
BENCHMARK = PROJECT_DIR / "benchmark.py"
OPERATIONS = {"init", "check_only", "set_patient_and_check", "materialize"}
METADATA_PREFIX = "# "


def run_benchmark(output: Path, runs: int = 5) -> subprocess.CompletedProcess[str]:
    """Запустить benchmark.py и вернуть результат процесса."""
    return subprocess.run(
        [
            sys.executable,
            str(BENCHMARK),
            "--runs",
            str(runs),
            "--output",
            str(output),
        ],
        cwd=PROJECT_DIR,
        capture_output=True,
        text=True,
        timeout=300,
    )


def read_rows(path: Path) -> tuple[dict[str, str], list[dict[str, str]]]:
    """Разобрать CSV: комментарии-метаданные и строки операций."""
    metadata: dict[str, str] = {}
    rows: list[dict[str, str]] = []
    with path.open(encoding="utf-8") as handle:
        lines = [line for line in handle if line.strip()]
    content = [line for line in lines if not line.startswith(METADATA_PREFIX)]
    for line in lines:
        if line.startswith(METADATA_PREFIX) and "=" in line:
            key, value = line[len(METADATA_PREFIX):].strip().split("=", 1)
            metadata[key] = value
    rows = list(csv.DictReader(content))
    return metadata, rows


def test_csv_created_with_all_operations(tmp_path: Path) -> None:
    """Файл создаётся, содержит метаданные и строку на каждую операцию."""
    output = tmp_path / "bench.csv"

    result = run_benchmark(output)

    assert result.returncode == 0, result.stderr
    assert output.exists(), "CSV не создан"

    metadata, rows = read_rows(output)
    assert metadata["runs"] == "5"
    assert metadata["python"]
    assert int(metadata["kb_drugs"]) >= 60
    assert {row["operation"] for row in rows} == OPERATIONS
    for row in rows:
        assert row["runs"] == "5"
        assert float(row["median_ms"]) > 0
        assert float(row["p95_ms"]) >= float(row["median_ms"]) >= 0


def test_benchmark_is_reproducible(tmp_path: Path) -> None:
    """Повторный замер даёт тот же состав операций и тот же порядок величин."""
    first, second = tmp_path / "first.csv", tmp_path / "second.csv"

    assert run_benchmark(first).returncode == 0
    assert run_benchmark(second).returncode == 0

    _, rows_first = read_rows(first)
    _, rows_second = read_rows(second)
    first_map = {row["operation"]: float(row["median_ms"]) for row in rows_first}
    second_map = {row["operation"]: float(row["median_ms"]) for row in rows_second}

    assert set(first_map) == set(second_map) == OPERATIONS
    for operation, value in first_map.items():
        other = second_map[operation]
        ratio = max(value, other) / min(value, other)
        assert ratio < 5, (
            f"{operation}: медианы различаются в {ratio:.1f} раза "
            f"({value:.3f} мс против {other:.3f} мс)"
        )