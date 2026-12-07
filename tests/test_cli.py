"""Тесты консольного диалога проверки взаимодействий (задача 4.1).

Диалог проверяется без реального stdin/stdout: ``input_fn`` отдаёт заранее
заданную последовательность строк, ``output_fn`` собирает выведенные строки.
Большая часть тестов идёт с настоящей :class:`KnowledgeBase` на каталоге
``prolog``; группировка и разбор ответов проверяются на лёгкой замене БЗ.
"""

import sys
from pathlib import Path

import pytest

# При запуске консольного скрипта pytest каталог проекта не попадает в
# sys.path автоматически; добавляем его, чтобы пакет drugchecker был
# импортируем при запуске из Система/.
PROJECT_DIR = Path(__file__).resolve().parent.parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from drugchecker import (
    KnowledgeBase,
    UnknownDiseaseError,
    UnknownDrugError,
    Warning,
)
from drugchecker.cli import run_cli

PROLOG_DIR = PROJECT_DIR / "prolog"

# Начала текстов запросов: по ним считаем, сколько раз задан каждый вопрос.
AGE_PROMPT_PREFIX = "Возраст"
DISEASE_PROMPT_PREFIX = "Коды заболеваний"
DRUG_PROMPT_PREFIX = "Препараты"
SUBSTANCE_PROMPT_PREFIX = "Употребляемые вещества"

# Фрагмент сообщения об отсутствии предупреждений.
NO_WARNINGS_MARKER = "Предупреждений"

SEVERITIES = ("severe", "moderate", "minor")

# Идентификатор пациента, которым пользуется консольный диалог.
CLI_PATIENT_ID = 1

# Разделитель строки участников: «A + B — тип: ..., правило: ...».
PARTICIPANT_SEPARATOR = " — тип: "


def _participant_line(lines, rule):
    """Найти строку участников предупреждения с заданным правилом."""
    for line in lines:
        if PARTICIPANT_SEPARATOR in line and "правило: %s" % rule in line:
            return line
    raise AssertionError("нет строки участников для правила %r" % (rule,))


class FakeKnowledgeBase:
    """Лёгкая замена KnowledgeBase с известными названиями препаратов."""

    KNOWN_DRUGS = {"варфарин", "аспирин", "метформин", "симвастатин"}
    KNOWN_DISEASES = {"k25"}
    # Та же нормализация веществ, что и в настоящей БЗ.
    SUBSTANCES = {
        "алкоголь": "alcohol",
        "alcohol": "alcohol",
        "грейпфрут": "grapefruit",
        "grapefruit": "grapefruit",
    }

    def __init__(self, warnings=None):
        self._warnings = list(warnings or [])
        self.patient = None
        # История контекстов: диалог очищает пациента в конце, поэтому
        # переданные значения проверяются по последней записи.
        self.contexts = []

    def resolve_drugs(self, names):
        resolved = []
        for name in names:
            normalized = name.strip().casefold()
            if normalized not in self.KNOWN_DRUGS:
                raise UnknownDrugError(name)
            resolved.append(normalized)
        return resolved

    def resolve_diseases(self, codes):
        resolved = []
        for code in codes:
            normalized = code.strip().casefold()
            if normalized not in self.KNOWN_DISEASES:
                raise UnknownDiseaseError(code)
            resolved.append(code.strip())
        return resolved

    def set_patient(self, patient_id, age, diseases, drugs, consumes=None):
        self.resolve_diseases(diseases)
        self.resolve_drugs(drugs)
        self.patient = {
            "patient_id": patient_id,
            "age": age,
            "diseases": list(diseases),
            "drugs": list(drugs),
            "consumes": [
                self.SUBSTANCES.get(item.strip().casefold(), item.strip())
                for item in (consumes or [])
            ],
        }
        self.contexts.append(self.patient)

    def check(self, patient_id):
        return list(self._warnings)

    def label(self, subject):
        # Подменённые предупреждения уже содержат читаемые названия.
        return str(subject)

    def clear_patient(self, patient_id):
        self.patient = None


@pytest.fixture(scope="module")
def kb():
    """Одна настоящая база знаний на модуль; после тестов контекст очищен."""
    knowledge_base = KnowledgeBase(PROLOG_DIR)
    yield knowledge_base
    knowledge_base.clear_patient(CLI_PATIENT_ID)


def run_dialog(knowledge_base, answers):
    """Прогнать диалог на заданных ответах.

    Возвращает код возврата, список выведенных строк и список запросов
    (текстов, переданных в ``input_fn``).
    """
    remaining = iter(answers)
    prompts = []
    lines = []

    def fake_input(prompt=""):
        prompts.append(prompt)
        try:
            return next(remaining)
        except StopIteration as error:
            raise EOFError from error

    code = run_cli(knowledge_base, input_fn=fake_input, output_fn=lines.append)
    return code, lines, prompts


def _prompts_starting_with(prompts, prefix):
    return [prompt for prompt in prompts if prompt.startswith(prefix)]


def test_full_scenario_prints_severe_group_and_explanations(kb):
    """Сценарий: 70 лет, K25, «Варфарин, Аспирин», алкоголь — severe и объяснения."""
    code, lines, prompts = run_dialog(
        kb, ["70", "K25", "Варфарин, Аспирин", "алкоголь"]
    )
    text = "\n".join(lines)

    assert code == 0
    assert "severe" in text
    assert "Варфарин" in text
    assert "Аспирин" in text

    # Каждый вопрос задан ровно один раз.
    assert len(_prompts_starting_with(prompts, AGE_PROMPT_PREFIX)) == 1
    assert len(_prompts_starting_with(prompts, DISEASE_PROMPT_PREFIX)) == 1
    assert len(_prompts_starting_with(prompts, DRUG_PROMPT_PREFIX)) == 1
    assert len(_prompts_starting_with(prompts, SUBSTANCE_PROMPT_PREFIX)) == 1

    # Объяснение сверяем с тем, что ядро выдаёт для тех же данных на
    # отдельном пациенте: консоль обязана показать текст объяснения.
    kb.set_patient(
        9001, 70, ["K25"], ["Варфарин", "Аспирин"], consumes=["alcohol"]
    )
    expected = kb.check(9001)
    kb.clear_patient(9001)

    assert expected
    assert any(warning.explanation in text for warning in expected)


def test_full_scenario_prints_human_readable_participants(kb):
    """Сценарий: участники печатаются названиями, а не внутренними ID ядра."""
    code, lines, prompts = run_dialog(
        kb, ["70", "K25", "Варфарин, Аспирин", "алкоголь"]
    )

    assert code == 0
    participants = [line for line in lines if PARTICIPANT_SEPARATOR in line]
    assert participants
    for line in participants:
        assert "D_" not in line

    assert any(
        "Аспирин" in line and "Варфарин" in line for line in participants
    )
    # r4 — противопоказание при K25: код раскрыт в название болезни.
    r4_line = _participant_line(lines, "r4")
    assert "Язвенная болезнь желудка (K25)" in r4_line


def test_label_translates_core_identifiers(kb):
    """label: ID препарата, вещество, число и код МКБ-10."""
    assert kb.label("D_asp") == "Аспирин"
    assert kb.label("alcohol") == "алкоголь"
    assert kb.label("12") == "12"
    assert "язвенная" in kb.label("K25").casefold()
    assert kb.label("warfarin") == "Варфарин"


def test_empty_drug_list_finishes_without_warnings(kb):
    """Сценарий: пустой ответ о препаратах — сообщение об отсутствии и код 0."""
    code, lines, prompts = run_dialog(kb, ["70", "", ""])
    text = "\n".join(lines)

    assert code == 0
    assert NO_WARNINGS_MARKER in text
    for severity in SEVERITIES:
        assert severity not in text


def test_unknown_drug_name_is_reported_and_prompt_repeats(kb):
    """Сценарий: «Аспирино» — сообщение с названием и повторный запрос препаратов."""
    code, lines, prompts = run_dialog(
        kb, ["70", "K25", "Аспирино", "Варфарин, Аспирин", "алкоголь"]
    )
    text = "\n".join(lines)

    assert code == 0
    assert "Аспирино" in text
    assert len(_prompts_starting_with(prompts, DRUG_PROMPT_PREFIX)) == 2
    # После корректного повтора проверка всё-таки выполняется.
    assert "severe" in text


def test_three_unknown_drugs_finish_with_code_two(kb):
    """Сценарий: три ошибочных ввода препаратов подряд — код возврата 2."""
    code, lines, prompts = run_dialog(
        kb, ["70", "", "Аспирино", "Аспиринчик", "Ибупрофено"]
    )
    text = "\n".join(lines)

    assert code == 2
    assert len(_prompts_starting_with(prompts, DRUG_PROMPT_PREFIX)) == 3
    assert "Аспирино" in text


@pytest.mark.parametrize(
    "answers",
    [
        ["выход"],
        ["q"],
        ["70", "выход"],
        ["70", "", "выход"],
        ["70", "", "Варфарин", "выход"],
    ],
)
def test_exit_command_finishes_with_code_zero(kb, answers):
    """Сценарий: команда выхода на любом вопросе завершает диалог штатно."""
    code, lines, prompts = run_dialog(kb, answers)
    text = "\n".join(lines)

    assert code == 0
    for severity in SEVERITIES:
        assert severity not in text


def test_single_safe_drug_reports_absence_of_warnings(kb):
    """Сценарий: один препарат без ограничений — сообщение и никаких групп."""
    code, lines, prompts = run_dialog(kb, ["40", "", "Парацетамол", ""])
    text = "\n".join(lines)

    assert code == 0
    assert NO_WARNINGS_MARKER in text
    for severity in SEVERITIES:
        assert severity not in text


def test_invalid_age_is_reasked(kb):
    """Сценарий: нечисловой возраст — сообщение и повторный запрос возраста."""
    code, lines, prompts = run_dialog(kb, ["семьдесят", "70", "", ""])
    text = "\n".join(lines)

    assert code == 0
    assert len(_prompts_starting_with(prompts, AGE_PROMPT_PREFIX)) == 2
    assert "целым числом" in text


def test_warnings_are_grouped_from_severe_to_minor():
    """Сценарий: группы идут severe → moderate → minor с участниками и объяснениями."""
    warnings = [
        Warning(
            "interaction", "minor", "Метформин", "Аспирин", "r7",
            "Дублирование действующего вещества.",
        ),
        Warning(
            "interaction", "severe", "Варфарин", "Аспирин", "r1",
            "Риск кровотечения при совместном приёме.",
        ),
        Warning(
            "side_effect", "moderate", "Метформин", "Симвастатин", "r8",
            "Суммация побочного эффекта.",
        ),
    ]
    knowledge_base = FakeKnowledgeBase(warnings=warnings)

    code, lines, prompts = run_dialog(
        knowledge_base, ["70", "K25", "Варфарин, Аспирин", "алкоголь"]
    )
    text = "\n".join(lines)

    assert code == 0
    assert text.index("severe") < text.index("moderate") < text.index("minor")
    for warning in warnings:
        assert warning.explanation in text
        assert warning.subject_a in text
        assert warning.subject_b in text
        assert warning.type in text
        assert warning.rule in text

    # Введённые значения дошли до ядра как есть, вещество — атомом ядра.
    assert knowledge_base.contexts[-1]["age"] == 70
    assert knowledge_base.contexts[-1]["diseases"] == ["K25"]
    assert knowledge_base.contexts[-1]["drugs"] == ["Варфарин", "Аспирин"]
    assert knowledge_base.contexts[-1]["consumes"] == ["alcohol"]


def test_lists_are_split_trimmed_and_empties_dropped():
    """Сценарий: «,Варфарин , , Аспирин,» разбирается без пустых элементов."""
    knowledge_base = FakeKnowledgeBase()

    code, lines, prompts = run_dialog(
        knowledge_base, ["70", " K25 , ,", ",Варфарин , , Аспирин,", ""]
    )

    assert code == 0
    assert knowledge_base.contexts[-1]["diseases"] == ["K25"]
    assert knowledge_base.contexts[-1]["drugs"] == ["Варфарин", "Аспирин"]


def test_unknown_disease_code_is_reported_and_disease_prompt_repeats(kb):
    """Сценарий: K255 — сообщение о коде заболевания и повторный запрос кодов."""
    code, lines, prompts = run_dialog(
        kb, ["70", "K255, K25", "K25", "Аспирин", ""]
    )
    text = "\n".join(lines)

    assert code == 0
    assert "K255" in text
    assert "заболеван" in text.casefold()

    disease_prompts = [
        index
        for index, prompt in enumerate(prompts)
        if prompt.startswith(DISEASE_PROMPT_PREFIX)
    ]
    drug_prompts = [
        index
        for index, prompt in enumerate(prompts)
        if prompt.startswith(DRUG_PROMPT_PREFIX)
    ]
    assert len(disease_prompts) == 2
    # Препараты спрашиваются один раз и только после успешной валидации
    # заболеваний: код МКБ больше не выдаётся за неизвестный препарат.
    assert len(drug_prompts) == 1
    assert all(index < drug_prompts[0] for index in disease_prompts)


def test_three_unknown_diseases_finish_with_code_two(kb):
    """Сценарий: три неизвестных кода подряд — код возврата 2."""
    code, lines, prompts = run_dialog(kb, ["70", "K255", "K256", "K257"])
    text = "\n".join(lines)

    assert code == 2
    assert len(_prompts_starting_with(prompts, DISEASE_PROMPT_PREFIX)) == 3
    assert "K257" in text
    assert "Исчерпаны попытки" in text


def test_russian_alcohol_alias_produces_food_warning(kb):
    """Сценарий: «алкоголь» из CLI доходит до ядра как alcohol и даёт r9."""
    code, lines, prompts = run_dialog(kb, ["70", "", "Метформин", "алкоголь"])
    text = "\n".join(lines)

    assert code == 0
    assert "severe" in text
    r9_line = _participant_line(lines, "r9")
    assert "алкоголь" in r9_line

# ---------------------------------------------------------------------------
# Гибридное предупреждение (ML + правило r10)
# ---------------------------------------------------------------------------

MODEL_PATH = PROJECT_DIR / "models" / "model.pkl"


def test_hybrid_warning_is_printed_with_probability():
    """Строка r10 содержит тип hybrid, вероятность и пометку об оценке."""
    kb_ml = KnowledgeBase(PROLOG_DIR, model_path=MODEL_PATH)
    try:
        code, lines, _ = run_dialog(kb_ml, ["70", "K25", "Аспирин, Варфарин", ""])
        assert code == 0

        line = _participant_line(lines, "r10")
        assert "тип: hybrid" in line
        assert "вероятность:" in line
        assert "предварительная оценка" in line
        assert "Гибридная оценка" in line

        # Объяснение выводится строкой ниже и тоже говорит о характере оценки.
        index = lines.index(line)
        assert "предварительная" in lines[index + 1]
    finally:
        kb_ml.clear_patient(CLI_PATIENT_ID)


def test_no_model_prints_no_hybrid_lines():
    """Без файла модели гибридных строк и правила r10 нет."""
    kb_without_ml = KnowledgeBase(
        PROLOG_DIR,
        model_path=PROJECT_DIR / "models" / "absent.pkl",
    )
    try:
        code, lines, _ = run_dialog(kb_without_ml, ["70", "K25", "Аспирин", ""])
        text = "\n".join(lines)

        assert code == 0
        assert "hybrid" not in text
        assert "r10" not in text
    finally:
        kb_without_ml.clear_patient(CLI_PATIENT_ID)
