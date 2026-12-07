"""Точка входа системы проверки взаимодействий лекарственных препаратов.
Без флага ``--cli`` программа показывает краткую справку и завершается
с кодом 2; с флагом — запускает консольный диалог.
"""
from __future__ import annotations
import argparse
import sys
from pathlib import Path
from drugchecker import KnowledgeBase, KnowledgeBaseError
from drugchecker.cli import run_cli

# Каталог Prolog-ядра вычисляется от расположения файла, а не хардкодится:
# проект должен работать из любой копии дерева.
PROLOG_DIR = Path(__file__).resolve().parent / "prolog"
MODEL_PATH = Path(__file__).resolve().parent / "models" / "model.pkl"


def build_parser() -> argparse.ArgumentParser:
    """Собрать парсер аргументов командной строки."""
    parser = argparse.ArgumentParser(
        description=(
            "Проверка взаимодействий лекарственных препаратов "
            "по возрасту, заболеваниям и принимаемым веществам."
        )
    )
    parser.add_argument(
        "--cli",
        action="store_true",
        help="запустить консольный диалог ввода данных пациента",
    )
    parser.add_argument(
        "--gui",
        action="store_true",
        help="запустить графический интерфейс (три экрана)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Выполнить программу и вернуть код возврата."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.cli and not args.gui:
        parser.print_help()
        return 2

    try:
        kb = KnowledgeBase(PROLOG_DIR, model_path=MODEL_PATH)
    except KnowledgeBaseError as error:
        print("Ошибка базы знаний: %s" % error, file=sys.stderr)
        return 1

    for message in kb.ml_diagnostics:
        print("ML-модуль недоступен: %s" % message, file=sys.stderr)

    if args.gui:
        from drugchecker.ui_tk import run as run_gui

        return run_gui(kb)

    return run_cli(kb)


if __name__ == "__main__":
    sys.exit(main())