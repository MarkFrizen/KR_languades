"""Логика экранов интерфейса без зависимости от Tk.

Здесь формируются данные для трёх экранов: проверка ввода, группировка
предупреждений по серьёзности и текст объяснения. Модуль не импортирует
``tkinter``, поэтому его можно тестировать без графического сеанса.
"""

from __future__ import annotations

from .integration import KnowledgeBase, Warning, UnknownDiseaseError, UnknownDrugError

#: Порядок групп предупреждений на экране результатов.
SEVERITY_ORDER = ("severe", "moderate", "minor")

SEVERITY_TITLES = {
    "severe": "Критично",
    "moderate": "Умеренно",
    "minor": "Незначительно",
}


def parse_patient_input(
    kb: KnowledgeBase,
    age_text: str,
    diseases_text: str,
    drugs_text: str,
) -> tuple[int, list[str], list[str]]:
    """Проверить ввод экрана 1 и вернуть данные для ``set_patient``.

    Названия проверяются разрешением без изменения базы знаний (при ошибке
    поднимается исключение, состояние ядра не меняется), но возвращаются
    в исходном виде: ``set_patient`` разрешает их сам и не принимает
    внутренние идентификаторы вроде ``D_asp``.
    """
    age_text = age_text.strip()
    if not age_text:
        raise ValueError("укажите возраст пациента")
    try:
        age = int(age_text)
    except ValueError as error:
        raise ValueError("возраст должен быть целым числом") from error
    if age <= 0 or age > 120:
        raise ValueError("возраст должен быть в диапазоне 1–120 лет")

    diseases = _split(diseases_text)
    drugs = _split(drugs_text)

    try:
        kb.resolve_diseases(diseases)
        resolved_drugs = kb.resolve_drugs(drugs)
    except (UnknownDiseaseError, UnknownDrugError) as error:
        raise ValueError(str(error)) from error

    if not resolved_drugs:
        raise ValueError("укажите хотя бы один препарат")
    return age, diseases, drugs


def _split(text: str) -> list[str]:
    """Разобрать список через запятую, отбросив пустые элементы."""
    return [item.strip() for item in text.split(",") if item.strip()]


def group_warnings(warnings: list[Warning]) -> list[tuple[str, list[Warning]]]:
    """Сгруппировать предупреждения по серьёзности в порядке severe → minor.

    Пустые группы не возвращаются: экран показывает только то, что есть.
    """
    groups: list[tuple[str, list[Warning]]] = []
    for severity in SEVERITY_ORDER:
        items = [warning for warning in warnings if warning.severity == severity]
        if items:
            groups.append((severity, items))
    return groups


def warning_title(kb: KnowledgeBase, warning: Warning) -> str:
    """Краткая подпись предупреждения для списка на экране 2."""
    left = kb.label(warning.subject_a)
    right = kb.label(warning.subject_b)
    return "%s + %s — %s, %s (правило %s)" % (
        left,
        right,
        warning.type,
        warning.severity,
        warning.rule,
    )


def warning_explanation(kb: KnowledgeBase, warning: Warning) -> str:
    """Текст объяснения для экрана 3.

    Использует объяснение из ядра; если его нет, возвращает описание
    участников, чтобы экран не оставался пустым.
    """
    text = (warning.explanation or "").strip()
    if text:
        return text
    return "Предупреждение %s для пары «%s» и «%s» (правило %s)." % (
        warning.type,
        kb.label(warning.subject_a),
        kb.label(warning.subject_b),
        warning.rule,
    )


def empty_result_message() -> str:
    """Сообщение для случая, когда предупреждений нет."""
    return "Предупреждений не найдено: проверка не выявила рисков."