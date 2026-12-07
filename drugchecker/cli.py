"""Консольный диалог проверки взаимодействий лекарственных препаратов.

Весь диалог собран в :func:`run_cli`: ввод и вывод передаются функциями,
поэтому интерфейс тестируется без реального stdin/stdout. Модуль не
обращается к Prolog напрямую — только через ``KnowledgeBase``.
"""

from __future__ import annotations

from typing import Callable

from .integration import (
    KnowledgeBase,
    KnowledgeBaseError,
    UnknownDiseaseError,
    UnknownDrugError,
    Warning,
)

# Один консольный диалог — один контекст пациента.
PATIENT_ID = 1

# Сколько раз разрешено повторить ввод после ошибки валидации поля.
MAX_DISEASE_ATTEMPTS = 3
MAX_DRUG_ATTEMPTS = 3

# Команды штатного завершения диалога на любом вопросе.
EXIT_COMMANDS = frozenset({"выход", "q", "quit", "exit"})

# Порядок групп предупреждений: от самой серьёзной к самой мягкой.
SEVERITY_ORDER = ("severe", "moderate", "minor")

# Подписи групп; английское слово остаётся в выводе для однозначной проверки.
SEVERITY_TITLES = {
    "severe": "severe — критично",
    "moderate": "moderate — умеренно",
    "minor": "minor — незначительно",
}

# Ядро оперирует атомами alcohol/grapefruit; нормализация введённых веществ
# выполняется в KnowledgeBase, поэтому CLI передаёт введённое как есть.

# Единое сообщение об отсутствии предупреждений.
NO_WARNINGS_MESSAGE = "Предупреждений о несовместимости не обнаружено."

# Маркер штатного завершения ввода (EOF или None от подменённой функции).
_EXIT = object()


def _is_exit(text: str) -> bool:
    """Проверить, что введена команда выхода."""
    return text.strip().casefold() in EXIT_COMMANDS


def _parse_list(text: str) -> list[str]:
    """Разобрать список через запятую: обрезать пробелы, отбросить пустые."""
    return [item.strip() for item in text.split(",") if item.strip()]


def _read_line(input_fn: Callable[[str], str], prompt: str):
    """Прочитать строку; вернуть маркер выхода при EOF или None."""
    try:
        raw = input_fn(prompt)
    except EOFError:
        return _EXIT
    if raw is None:
        return _EXIT
    return str(raw).strip()


def _read_list(input_fn: Callable[[str], str], prompt: str) -> list[str] | None:
    """Прочитать список строк; None означает выход из диалога."""
    raw = _read_line(input_fn, prompt)
    if raw is _EXIT or _is_exit(raw):
        return None
    return _parse_list(raw)


def _ask_age(
    input_fn: Callable[[str], str],
    output_fn: Callable[[str], None],
) -> int | None:
    """Спросить возраст; None означает выход из диалога."""
    prompt = "Возраст пациента (полных лет): "
    while True:
        raw = _read_line(input_fn, prompt)
        if raw is _EXIT or _is_exit(raw):
            return None
        try:
            age = int(raw)
        except ValueError:
            output_fn("Возраст должен быть целым числом. Повторите ввод.")
            continue
        if age < 0:
            output_fn("Возраст не может быть отрицательным. Повторите ввод.")
            continue
        return age


def _ask_diseases(
    kb: KnowledgeBase,
    input_fn: Callable[[str], str],
    output_fn: Callable[[str], None],
) -> tuple[list[str] | None, int | None]:
    """Спросить коды заболеваний и проверить их по базе знаний.

    Возвращает пару ``(коды, None)`` при успехе либо ``(None, код)``,
    где код — код возврата диалога (0 при выходе, 2 при исчерпании попыток).
    """
    prompt = "Коды заболеваний (МКБ-10, через запятую; пусто — нет): "
    attempts_left = MAX_DISEASE_ATTEMPTS
    while True:
        diseases = _read_list(input_fn, prompt)
        if diseases is None:
            return None, 0
        try:
            kb.resolve_diseases(diseases)
            return diseases, None
        except UnknownDiseaseError as error:
            attempts_left -= 1
            output_fn(
                "Неизвестный код заболевания: %s — такого кода нет в базе знаний."
                % error.name
            )
            if attempts_left <= 0:
                output_fn(
                    "Исчерпаны попытки ввода кодов заболеваний. Завершение работы."
                )
                return None, 2
            output_fn("Повторите ввод кодов заболеваний.")


def _ask_drugs(
    kb: KnowledgeBase,
    input_fn: Callable[[str], str],
    output_fn: Callable[[str], None],
) -> tuple[list[str] | None, int | None]:
    """Спросить препараты и проверить названия по базе знаний.

    Возвращает пару ``(препараты, None)`` при успехе либо ``(None, код)``,
    где код — код возврата диалога (0 при выходе, 2 при исчерпании попыток).
    """
    prompt = "Препараты (торговые названия через запятую; пусто — завершить): "
    attempts_left = MAX_DRUG_ATTEMPTS
    while True:
        drugs = _read_list(input_fn, prompt)
        if drugs is None:
            return None, 0
        if not drugs:
            output_fn(NO_WARNINGS_MESSAGE)
            return None, 0
        try:
            kb.resolve_drugs(drugs)
            return drugs, None
        except UnknownDrugError as error:
            attempts_left -= 1
            output_fn(
                "Неизвестное название: %s — такого препарата нет в базе знаний."
                % error.name
            )
            if attempts_left <= 0:
                output_fn(
                    "Исчерпаны попытки ввода препаратов. Завершение работы."
                )
                return None, 2
            output_fn("Повторите ввод препаратов.")


def _print_warnings(
    kb: KnowledgeBase,
    warnings: list[Warning],
    output_fn: Callable[[str], None],
) -> None:
    """Вывести предупреждения группами severe → moderate → minor.

    Участники печатаются через :meth:`KnowledgeBase.label`: внутренние
    идентификаторы ядра (``D_asp``, ``K25``) заменяются торговыми
    названиями и названиями болезней.
    """
    if not warnings:
        output_fn(NO_WARNINGS_MESSAGE)
        return

    output_fn("Найдено предупреждений: %d." % len(warnings))
    for severity in SEVERITY_ORDER:
        group = [warning for warning in warnings if warning.severity == severity]
        if not group:
            continue
        output_fn("")
        output_fn("=== %s ===" % SEVERITY_TITLES[severity])
        for warning in group:
            if warning.type == "hybrid":
                participants = "Гибридная оценка"
            else:
                participants = "%s + %s" % (
                    kb.label(warning.subject_a),
                    kb.label(warning.subject_b),
                )
            line = "  %s — тип: %s, правило: %s" % (
                participants,
                warning.type,
                warning.rule,
            )
            if warning.type == "hybrid":
                if warning.confidence is not None:
                    line += ", вероятность: %.2f" % warning.confidence
                line += " — предварительная оценка"
            output_fn(line)
            output_fn("    %s" % warning.explanation)


def run_cli(
    kb: KnowledgeBase,
    input_fn: Callable[[str], str] = input,
    output_fn: Callable[[str], None] = print,
) -> int:
    """Провести консольный диалог и вернуть код возврата.

    Успешная проверка, пустой список препаратов, команда выхода и EOF дают
    код 0; исчерпание попыток ввода заболеваний или препаратов — код 2;
    ошибка базы знаний — код 1.
    """
    age = _ask_age(input_fn, output_fn)
    if age is None:
        return 0

    diseases, code = _ask_diseases(kb, input_fn, output_fn)
    if code is not None:
        return code

    drugs, code = _ask_drugs(kb, input_fn, output_fn)
    if code is not None:
        return code

    consumes = _read_list(
        input_fn,
        "Употребляемые вещества (алкоголь, грейпфрут; пусто — нет): ",
    )
    if consumes is None:
        return 0

    try:
        # Все поля проверены: контекст устанавливается ровно один раз.
        kb.set_patient(PATIENT_ID, age, diseases, drugs, consumes)
        warnings = kb.check(PATIENT_ID)
    except KnowledgeBaseError as error:
        output_fn("Ошибка базы знаний: %s" % error)
        return 1
    finally:
        # Контекст пациента больше не нужен: диалог завершён.
        kb.clear_patient(PATIENT_ID)

    _print_warnings(kb, warnings, output_fn)
    return 0