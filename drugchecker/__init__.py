"""Пакет Python-слоя над Prolog-ядром проверки взаимодействий препаратов."""

from .integration import (
    KnowledgeBase,
    KnowledgeBaseError,
    UnknownDiseaseError,
    UnknownDrugError,
    Warning,
)

__all__ = [
    "KnowledgeBase",
    "KnowledgeBaseError",
    "UnknownDiseaseError",
    "UnknownDrugError",
    "Warning",
]