"""Замер производительности основных операций системы.
Измеряются четыре операции: загрузка базы знаний вместе с ML-моделью
(``init``), проверка уже установленного пациента (``check_only``),
установка контекста вместе с проверкой (``set_patient_and_check``) и прямой
вывод ядра (``materialize``). Для каждой операции считаются медиана, p95,
максимум и среднее; результаты печатаются таблицей и сохраняются в CSV
вместе с метаданными окружения и базы знаний.
"""
from __future__ import annotations
import argparse
import csv
import json
import platform
import statistics
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable
from pyswip import Prolog
from drugchecker.integration import KNOWLEDGE_FILES, KnowledgeBase

# Пути вычисляются от расположения файла: замер работает из любой копии дерева.
PROJECT_DIR = Path(__file__).resolve().parent
PROLOG_DIR = PROJECT_DIR / "prolog"
MODEL_CARD = PROJECT_DIR / "models" / "model_card.json"

DEFAULT_MODEL = Path("models/model.pkl")
DEFAULT_OUTPUT = Path("data/benchmark_results.csv")

# Демонстрационный пациент для операций check_only и set_patient_and_check.
DEMO_PATIENT_ID = 1
DEMO_AGE = 45
DEMO_DRUGS = ("Варфарин", "Аспирин")

CSV_HEADER = ("operation", "runs", "median_ms", "p95_ms", "max_ms", "mean_ms")


@dataclass(frozen=True)
class Stats:
    """Сводка времени одной операции, в миллисекундах."""

    operation: str
    runs: int
    median_ms: float
    p95_ms: float
    max_ms: float
    mean_ms: float

    def as_csv_row(self) -> list[str]:
        """Строка CSV без заголовка."""
        return [
            self.operation,
            str(self.runs),
            "%.3f" % self.median_ms,
            "%.3f" % self.p95_ms,
            "%.3f" % self.max_ms,
            "%.3f" % self.mean_ms,
        ]


def _resolve(path: Path) -> Path:
    """Развернуть относительный путь от каталога проекта."""
    return path if path.is_absolute() else PROJECT_DIR / path


def _time_operation(
    operation: str,
    action: Callable[[], object],
    runs: int,
) -> Stats:
    """Выполнить ``action`` ``runs`` раз и вернуть сводку времени.

    Время снимается через :func:`time.perf_counter` и переводится в
    миллисекунды. p95 берётся по отсортированному ряду с индексом
    ``int(0.95 * (n - 1))``.
    """
    samples: list[float] = []
    for _ in range(runs):
        started = time.perf_counter()
        action()
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        samples.append(elapsed_ms)

    ordered = sorted(samples)
    p95_index = int(0.95 * (runs - 1))
    return Stats(
        operation=operation,
        runs=runs,
        median_ms=statistics.median(ordered),
        p95_ms=ordered[p95_index],
        max_ms=ordered[-1],
        mean_ms=statistics.fmean(ordered),
    )


def _set_patient_and_check(knowledge_base: KnowledgeBase, patient_id: int) -> None:
    """Установить демонстрационный контекст и сразу выполнить проверку."""
    knowledge_base.set_patient(patient_id, DEMO_AGE, [], list(DEMO_DRUGS))
    knowledge_base.check(patient_id)


def _make_materialize_prolog() -> Prolog:
    """Отдельное Prolog-ядро для прямого вывода ``materialize/0``."""
    prolog = Prolog()
    for filename in KNOWLEDGE_FILES:
        prolog.consult(str(PROLOG_DIR / filename))
    return prolog


def _count_facts(prolog: Prolog, goal: str) -> int:
    """Число решений цели через Prolog-``findall/3``."""
    query = "findall(X, (%s), Xs)" % goal
    for row in prolog.query(query):
        return len(list(row["Xs"]))
    return 0


def _knowledge_counts() -> dict[str, str]:
    """Количество фактов базы знаний, полученное запросами Prolog."""
    prolog = Prolog()
    prolog.consult(str(PROLOG_DIR / "knowledge.pl"))
    return {
        "kb_ingredients": str(
            _count_facts(prolog, "active_ingredient(_, _, _, _)")
        ),
        "kb_drugs": str(_count_facts(prolog, "drug(_, _, _, _, _)")),
        "kb_enzymes": str(_count_facts(prolog, "enzyme(_, _, _)")),
        "kb_interactions": str(_count_facts(prolog, "interaction(_, _, _, _, _)")),
    }


def _swipl_version() -> str:
    """Версия SWI-Prolog из ``swipl --version`` либо ``unknown``."""
    try:
        completed = subprocess.run(
            ["swipl", "--version"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return "unknown"
    output = (completed.stdout or completed.stderr).strip()
    lines = output.splitlines()
    return lines[0].strip() if lines else "unknown"


def _model_family() -> str:
    """Семейство модели из ``models/model_card.json`` либо ``unknown``."""
    try:
        card = json.loads(MODEL_CARD.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "unknown"
    model = card.get("model")
    if not isinstance(model, dict):
        return "unknown"
    family = model.get("family")
    return str(family) if family else "unknown"


def _collect_metadata(runs: int) -> dict[str, str]:
    """Метаданные прогона: окружение, размер базы знаний, модель."""
    metadata = {
        "runs": str(runs),
        "python": platform.python_version(),
        "swipl": _swipl_version(),
    }
    metadata.update(_knowledge_counts())
    metadata["model_family"] = _model_family()
    metadata["measured_at"] = datetime.now().astimezone().isoformat(
        timespec="seconds"
    )
    return metadata


def _print_table(stats: list[Stats], metadata: dict[str, str]) -> None:
    """Напечатать таблицу результатов в stdout."""
    print("Замер производительности: runs=%s, python=%s" % (
        metadata["runs"], metadata["python"]
    ))
    print("SWI-Prolog: %s" % metadata["swipl"])
    print(
        "%-24s %6s %12s %12s %12s %12s"
        % ("operation", "runs", "median_ms", "p95_ms", "max_ms", "mean_ms")
    )
    for item in stats:
        print(
            "%-24s %6d %12.3f %12.3f %12.3f %12.3f"
            % (
                item.operation,
                item.runs,
                item.median_ms,
                item.p95_ms,
                item.max_ms,
                item.mean_ms,
            )
        )


def _write_csv(path: Path, stats: list[Stats], metadata: dict[str, str]) -> None:
    """Записать CSV: строки-комментарии ``#``, заголовок и результаты."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        for key, value in metadata.items():
            handle.write("# %s=%s\n" % (key, value))
        writer = csv.writer(handle)
        writer.writerow(CSV_HEADER)
        for item in stats:
            writer.writerow(item.as_csv_row())


def _benchmark(runs: int, model_path: Path | None) -> list[Stats]:
    """Выполнить замер всех четырёх операций."""
    results = [
        _time_operation(
            "init",
            lambda: KnowledgeBase(PROLOG_DIR, model_path),
            runs,
        )
    ]

    knowledge_base = KnowledgeBase(PROLOG_DIR, model_path)
    knowledge_base.set_patient(DEMO_PATIENT_ID, DEMO_AGE, [], list(DEMO_DRUGS))
    try:
        results.append(
            _time_operation(
                "check_only",
                lambda: knowledge_base.check(DEMO_PATIENT_ID),
                runs,
            )
        )
        results.append(
            _time_operation(
                "set_patient_and_check",
                lambda: _set_patient_and_check(knowledge_base, DEMO_PATIENT_ID),
                runs,
            )
        )
    finally:
        knowledge_base.clear_patient(DEMO_PATIENT_ID)

    materialize_prolog = _make_materialize_prolog()
    results.append(
        _time_operation(
            "materialize",
            lambda: list(materialize_prolog.query("materialize")),
            runs,
        )
    )
    return results


def build_parser() -> argparse.ArgumentParser:
    """Собрать парсер аргументов командной строки."""
    parser = argparse.ArgumentParser(
        description="Замер производительности ядра и Python-слоя системы.",
    )
    parser.add_argument(
        "--runs",
        type=int,
        default=100,
        help="число прогонов каждой операции (по умолчанию 100)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="файл CSV с результатами (по умолчанию data/benchmark_results.csv)",
    )
    parser.add_argument(
        "--model",
        type=Path,
        default=DEFAULT_MODEL,
        help="файл ML-модели (по умолчанию models/model.pkl)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Выполнить замер и вернуть код возврата."""
    args = build_parser().parse_args(argv)
    if args.runs < 1:
        print("--runs должен быть положительным числом", file=sys.stderr)
        return 2

    model_path: Path | None = _resolve(args.model)
    if model_path is not None and not model_path.is_file():
        print(
            "Модель не найдена: %s; ML-оценка выполняться не будет." % model_path,
            file=sys.stderr,
        )
        model_path = None

    output_path = _resolve(args.output)
    stats = _benchmark(args.runs, model_path)
    metadata = _collect_metadata(args.runs)
    _print_table(stats, metadata)
    _write_csv(output_path, stats, metadata)
    print("CSV сохранён: %s" % output_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())