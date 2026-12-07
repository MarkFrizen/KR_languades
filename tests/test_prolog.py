"""Pytest-обёртка над plunit-тестами целостности базы знаний Prolog.

Тесты сами написаны на Prolog (prolog/tests.pl, библиотека plunit);
Python запускает SWI-Prolog и проверяет не только код возврата, но и то,
что plunit действительно обнаружил и выполнил тесты: `run_tests` успешно
завершается и при нуле найденных тестов.
"""

import re
import subprocess
from pathlib import Path

PROLOG_DIR = Path(__file__).resolve().parent.parent / "prolog"

# Итоговая строка plunit: "% All <N> tests passed". Число тестов намеренно
# не фиксируется — набор будет расти в задачах 2+.
ALL_TESTS_PASSED = re.compile(r"All (\d+) tests passed")


def test_prolog_unit():
    """Все проверки целостности knowledge.pl должны пройти."""
    result = subprocess.run(
        ["swipl", "-g", "run_tests", "-t", "halt", str(PROLOG_DIR / "tests.pl")],
        cwd=PROLOG_DIR,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output

    # plunit печатает отчёт в stderr (user_error), поэтому ищем в объединённом выводе.
    match = ALL_TESTS_PASSED.search(output)
    assert match is not None, (
        "plunit не сообщил об успешно прошедших тестах "
        "(возможно, тесты не найдены или не выполнены):\n" + output
    )
    assert int(match.group(1)) > 0, "plunit выполнил 0 тестов:\n" + output
