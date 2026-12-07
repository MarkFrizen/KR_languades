"""Интеграция Python-слоя с Prolog-ядром через PySWIP.

Модуль — единственная точка доступа к Prolog. Здесь живут загрузка ядра,
разрешение названий препаратов и кодов заболеваний, установка контекста
пациента и получение объяснённых предупреждений.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from pyswip import Prolog

if TYPE_CHECKING:
    from .ml_model import KnowledgeFacts, PatientSample

# Порядок важен: knowledge.pl задаёт факты, rules.pl — динамические
# предикаты и warning/2, explain.pl — текстовые объяснения.
KNOWLEDGE_FILES = ("knowledge.pl", "rules.pl", "explain.pl")

# Динамические предикаты контекста пациента (объявлены dynamic в rules.pl).
DYNAMIC_PREDICATES = ("patient_age", "patient_disease", "prescribed", "consumes")

# Атомы веществ ядра и их русские подписи для вывода пользователю.
SUBSTANCE_LABELS = {
    "alcohol": "алкоголь",
    "grapefruit": "грейпфрут",
}

# Алиасы веществ: русские и английские варианты сводятся к атомам ядра.
# Ключи хранятся в нижнем регистре — сравнение идёт по casefold().
SUBSTANCE_ALIASES = {
    "алкоголь": "alcohol",
    "alcohol": "alcohol",
    "грейпфрут": "grapefruit",
    "grapefruit": "grapefruit",
}


class UnknownDrugError(Exception):
    """Название препарата не найдено в справочнике БЗ.

    Атрибут ``name`` хранит исходную строку ввода — до нормализации.
    """

    def __init__(self, name: str) -> None:
        self.name = name
        super().__init__("неизвестное название препарата в базе знаний: %r" % (name,))


class UnknownDiseaseError(Exception):
    """Код заболевания не найден в справочнике БЗ.

    Атрибут ``name`` хранит исходный код ввода — до нормализации.
    """

    def __init__(self, name: str) -> None:
        self.name = name
        super().__init__("неизвестный код заболевания в базе знаний: %r" % (name,))


class KnowledgeBaseError(Exception):
    """Каталог базы знаний отсутствует или в нём нет нужных файлов."""


@dataclass
class Warning:
    """Предупреждение ядра с русским объяснением."""

    type: str
    severity: str
    subject_a: str
    subject_b: str
    rule: str
    explanation: str
    confidence: float | None = None


def _normalize(value: object) -> str:
    """Нормализовать название: схлопнуть пробелы и понизить регистр."""
    return " ".join(str(value).split()).casefold()


def _atom(value: object) -> str:
    """Экранировать значение как Prolog-атом в одинарных кавычках."""
    text = str(value).replace("\\", "\\\\").replace("'", "''")
    return "'%s'" % text


class KnowledgeBase:
    """Обёртка над Prolog-ядром системы проверки взаимодействий."""

    def __init__(self, prolog_dir: Path, model_path: Path | None = None) -> None:
        self._prolog_dir = Path(prolog_dir)
        if not self._prolog_dir.is_dir():
            raise KnowledgeBaseError(
                "каталог базы знаний не найден: %s" % self._prolog_dir
            )

        self._prolog = Prolog()
        for filename in KNOWLEDGE_FILES:
            path = self._prolog_dir / filename
            if not path.is_file():
                raise KnowledgeBaseError(
                    "файл базы знаний не найден: %s" % path
                )
            # Абсолютный путь: кириллица и пробелы в пути не мешают consult/1.
            self._prolog.consult(str(path))

        self._drugs_by_name: dict[str, str] = {}
        self._drug_labels: dict[str, str] = {}
        self._drug_names: list[str] = []
        for row in self._prolog.query("drug(Id, Name, _, _, _)"):
            drug_id = str(row["Id"])
            trade_name = str(row["Name"])
            self._drugs_by_name[_normalize(trade_name)] = drug_id
            self._drug_labels[drug_id] = trade_name
            self._drug_names.append(trade_name)

        self._diseases_by_code: dict[str, str] = {}
        self._disease_labels: dict[str, str] = {}
        self._disease_names: list[tuple[str, str]] = []
        for row in self._prolog.query("disease(Code, Name)"):
            code = str(row["Code"])
            disease_name = str(row["Name"])
            self._diseases_by_code[_normalize(code)] = code
            self._disease_labels[code] = disease_name
            self._disease_names.append((code, disease_name))

        # Действующие вещества: ядро может вернуть атом (warfarin, aspirin, ...)
        # вместо торгового названия — тогда показываем его русское имя.
        self._ingredient_labels: dict[str, str] = {}
        for row in self._prolog.query("active_ingredient(Id, Name, _, _)"):
            self._ingredient_labels[_normalize(row["Id"])] = str(row["Name"])

        # Контекст пациентов в Python-представлении — для ML-признаков.
        self._patient_samples: dict[int, object] = {}
        self._knowledge_facts: object | None = None

        # ML-модуль опционален: без пути к модели система работает как раньше.
        self._predictor: object | None = None
        self._ml_diagnostics: list[str] = []
        if model_path is not None:
            from .hybrid import try_load_predictor

            self._predictor = try_load_predictor(
                Path(model_path),
                self.knowledge_facts(),
                self._ml_diagnostics,
            )

    @property
    def ml_available(self) -> bool:
        """Загружена ли ML-модель."""
        return self._predictor is not None

    @property
    def ml_diagnostics(self) -> list[str]:
        """Причины, по которым ML-модуль недоступен (для диагностики)."""
        return list(self._ml_diagnostics)

    # ------------------------------------------------------------------
    # Разрешение названий
    # ------------------------------------------------------------------

    def _resolve_drug(self, name: object) -> str:
        drug_id = self._drugs_by_name.get(_normalize(name))
        if drug_id is None:
            raise UnknownDrugError(name)
        return drug_id

    def _resolve_disease(self, code: object) -> str:
        canonical = self._diseases_by_code.get(_normalize(code))
        if canonical is None:
            raise UnknownDiseaseError(code)
        return canonical

    def _resolve_consumes(self, substance: object) -> str:
        """Нормализовать вещество до атома ядра.

        Пробелы по краям отбрасываются, регистр не важен. Известные алиасы
        (``алкоголь``/``alcohol``, ``грейпфрут``/``grapefruit``) приводятся
        к каноническим атомам ядра. Неизвестное вещество остаётся атомом
        как есть — с исходным регистром, — чтобы вызывающая сторона могла
        передать собственное имя вещества.
        """
        text = str(substance).strip()
        return SUBSTANCE_ALIASES.get(text.casefold(), text)

    def resolve_drugs(self, names: list[str]) -> list[str]:
        """Проверить торговые названия и вернуть их идентификаторы в БЗ.

        Метод только читает справочник и ничего не меняет в базе знаний.
        При первом неизвестном названии поднимается :class:`UnknownDrugError`,
        атрибут ``name`` хранит исходную строку ввода.
        """
        return [self._resolve_drug(name) for name in names]

    def resolve_diseases(self, codes: list[str]) -> list[str]:
        """Проверить коды МКБ-10 и вернуть их канонические записи.

        Метод только читает справочник и ничего не меняет в базе знаний.
        При первом неизвестном коде поднимается :class:`UnknownDiseaseError`,
        атрибут ``name`` хранит исходный код ввода.
        """
        return [self._resolve_disease(code) for code in codes]

    # ------------------------------------------------------------------
    # Работа с контекстом пациента
    # ------------------------------------------------------------------

    def _clear_facts(self, patient_id: int) -> None:
        """Удалить все факты контекста пациента по каждому динамическому предикату."""
        for predicate in DYNAMIC_PREDICATES:
            self._prolog.retractall("%s(%d, _)" % (predicate, patient_id))

    def _clear_ml_facts(self, patient_id: int) -> None:
        """Удалить ML-оценку пациента и общий порог.

        Арности отличаются от контекстных предикатов, поэтому очистка
        выполняется отдельно, а не через ``DYNAMIC_PREDICATES``.
        """
        self._prolog.retractall("ml_risk(%d, _, _)" % patient_id)
        self._prolog.retractall("ml_threshold(_)")

    def set_patient(
        self,
        patient_id: int,
        age: int,
        diseases: list[str],
        drugs: list[str],
        consumes: list[str] | None = None,
    ) -> None:
        """Заменить контекст пациента целиком.

        Сначала разрешаются все названия и коды; при неизвестном препарате
        поднимается :class:`UnknownDrugError`, при неизвестном коде МКБ-10 —
        :class:`UnknownDiseaseError`. Оба исключения возникают до изменения
        базы знаний, поэтому прежний контекст остаётся нетронутым.
        """
        resolved_diseases = self.resolve_diseases(diseases)
        resolved_drugs = self.resolve_drugs(drugs)
        resolved_consumes = [
            self._resolve_consumes(substance) for substance in (consumes or [])
        ]

        self._clear_facts(patient_id)
        self._clear_ml_facts(patient_id)
        self._prolog.assertz("patient_age(%d, %d)" % (patient_id, int(age)))
        for code in resolved_diseases:
            self._prolog.assertz(
                "patient_disease(%d, %s)" % (patient_id, _atom(code))
            )
        for drug_id in resolved_drugs:
            self._prolog.assertz(
                "prescribed(%d, %s)" % (patient_id, _atom(drug_id))
            )
        for substance in resolved_consumes:
            self._prolog.assertz(
                "consumes(%d, %s)" % (patient_id, _atom(substance))
            )

        from .ml_model import PatientSample

        self._patient_samples[patient_id] = PatientSample(
            age=int(age),
            drug_ids=tuple(resolved_drugs),
            disease_codes=tuple(resolved_diseases),
            # Дозы интерфейс не собирает: используется референсная (1.0).
            dose_ratios=tuple(1.0 for _ in resolved_drugs),
            consumes=tuple(resolved_consumes),
        )

    def clear_patient(self, patient_id: int) -> None:
        """Удалить контекст пациента из базы знаний."""
        self._clear_facts(patient_id)
        self._clear_ml_facts(patient_id)
        self._patient_samples.pop(patient_id, None)

    # ------------------------------------------------------------------
    # Предупреждения и справочники
    # ------------------------------------------------------------------

    def set_ml_assessment(
        self,
        patient_id: int,
        high_risk_probability: float,
        severity: str,
        threshold: float,
    ) -> None:
        """Передать ML-оценку пациента в Prolog, заменив предыдущую."""
        self._clear_ml_facts(patient_id)
        self._prolog.assertz("ml_threshold(%r)" % float(threshold))
        self._prolog.assertz(
            "ml_risk(%d, %r, %s)"
            % (patient_id, float(high_risk_probability), severity)
        )

    def check(self, patient_id: int) -> list[Warning]:
        """Вернуть предупреждения пациента в порядке ядра, без пересортировки."""
        prediction = None
        if self._predictor is not None:
            sample = self._patient_samples.get(patient_id)
            if sample is not None:
                try:
                    prediction = self._predictor.predict(sample)
                except (ValueError, KeyError, TypeError) as error:
                    self._ml_diagnostics.append(str(error))

        if prediction is not None:
            self.set_ml_assessment(
                patient_id,
                prediction.high_risk_probability,
                prediction.severity,
                prediction.threshold,
            )

        warnings: list[Warning] = []
        query = (
            "warning(%d, w(Type, Severity, A, B, Rule)), "
            "( explain_warning_text("
            "%d, w(Type, Severity, A, B, Rule), Text) -> true ; Text = '' )"
        ) % (patient_id, patient_id)
        for row in self._prolog.query(query):
            warning = Warning(
                type=str(row["Type"]),
                severity=str(row["Severity"]),
                subject_a=str(row["A"]),
                subject_b=str(row["B"]),
                rule=str(row["Rule"]),
                explanation=str(row["Text"]),
            )
            if warning.type == "hybrid" and prediction is not None:
                warning.confidence = float(prediction.high_risk_probability)
            warnings.append(warning)
        return warnings

    def label(self, subject: str) -> str:
        """Человекочитаемое название участника предупреждения.

        Внутренние идентификаторы ядра заменяются на понятные подписи:
        ``D_asp`` → название препарата, ``K25`` → «Название (K25)»,
        ``alcohol`` → «алкоголь», `warfarin` → имя действующего вещества.
        Числа и неизвестные строки возвращаются как есть.
        """
        text = str(subject)
        normalized = _normalize(text)

        trade_name = self._drug_labels.get(text)
        if trade_name is not None:
            return trade_name

        canonical = self._diseases_by_code.get(normalized)
        if canonical is not None:
            return "%s (%s)" % (self._disease_labels[canonical], canonical)

        substance = SUBSTANCE_LABELS.get(normalized)
        if substance is not None:
            return substance

        ingredient = self._ingredient_labels.get(normalized)
        if ingredient is not None:
            return ingredient

        return text

    def drug_names(self) -> list[str]:
        """Все торговые названия препаратов из БЗ, без дублей."""
        return sorted(set(self._drug_names))

    def disease_names(self) -> list[tuple[str, str]]:
        """Пары «код заболевания — название» из БЗ."""
        return sorted(self._disease_names)

    def enzymes(self) -> list[tuple[str, str, str]]:
        """Ферменты, мишени и транспортёры: ``(id, название, вид)``.

        Вид — одно из ``enzyme``, ``target``, ``transporter``; используется
        модулями визуализации и онтологии.
        """
        rows = self._prolog.query("enzyme(Id, Name, Kind)")
        return sorted(
            (str(row["Id"]), str(row["Name"]), str(row["Kind"])) for row in rows
        )

    # ------------------------------------------------------------------
    # Метаданные для ML-модуля
    # ------------------------------------------------------------------

    def knowledge_facts(self) -> "KnowledgeFacts":
        """Снимок фактов БЗ для построения ML-признаков (только чтение)."""
        if self._knowledge_facts is None:
            from .ml_model import load_knowledge

            self._knowledge_facts = load_knowledge(
                self._prolog_dir,
                prolog=self._prolog,
            )
        return self._knowledge_facts

    def patient_sample(self, patient_id: int) -> "PatientSample | None":
        """Разрешённый контекст пациента в виде, пригодном для ML."""
        return self._patient_samples.get(patient_id)