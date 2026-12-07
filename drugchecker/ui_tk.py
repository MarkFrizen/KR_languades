"""Графический интерфейс на tkinter: три экрана из п. 2.5 записки.

Экран 1 — ввод пациента, экран 2 — предупреждения с группировкой по
серьёзности, экран 3 — объяснение выбранного предупреждения. Вся логика
экранов вынесена в :mod:`drugchecker.ui_logic`, поэтому этот модуль остаётся
тонким слоем отрисовки.

Запуск::

    ../.venv/bin/python main.py --gui
"""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from . import ui_logic
from .integration import KnowledgeBase, Warning

PATIENT_ID = 1


class App(tk.Tk):
    """Окно приложения с переключением трёх кадров."""

    def __init__(self, kb: KnowledgeBase) -> None:
        super().__init__()
        self.kb = kb
        self.warnings: list[Warning] = []
        self.title("Проверка лекарственных взаимодействий")
        self.geometry("820x560")
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self.container = ttk.Frame(self, padding=12)
        self.container.pack(fill="both", expand=True)
        self.container.columnconfigure(0, weight=1)
        self.container.rowconfigure(0, weight=1)

        self.frames: dict[str, ttk.Frame] = {}
        self._build_input()
        self._build_results()
        self._build_explanation()
        self.show_frame("input")

    # ------------------------------------------------------------------
    # Экран 1: ввод
    # ------------------------------------------------------------------

    def _build_input(self) -> None:
        """Собрать экран 1: поля ввода и кнопку проверки."""
        frame = ttk.Frame(self.container)
        self.frames["input"] = frame

        ttk.Label(frame, text="Экран 1. Данные пациента", font=("TkDefaultFont", 14, "bold")).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 12)
        )

        ttk.Label(frame, text="Возраст, полных лет:").grid(row=1, column=0, sticky="w", pady=4)
        self.age_var = tk.StringVar(value="45")
        ttk.Entry(frame, textvariable=self.age_var, width=40).grid(row=1, column=1, sticky="ew", pady=4)

        ttk.Label(frame, text="Коды МКБ-10 (через запятую):").grid(row=2, column=0, sticky="w", pady=4)
        self.diseases_var = tk.StringVar()
        ttk.Entry(frame, textvariable=self.diseases_var, width=40).grid(row=2, column=1, sticky="ew", pady=4)

        ttk.Label(frame, text="Препараты (через запятую):").grid(row=3, column=0, sticky="w", pady=4)
        self.drugs_var = tk.StringVar(value="Аспирин, Варфарин")
        ttk.Entry(frame, textvariable=self.drugs_var, width=40).grid(row=3, column=1, sticky="ew", pady=4)

        self.input_message = ttk.Label(frame, text="", foreground="#b00020")
        self.input_message.grid(row=4, column=0, columnspan=2, sticky="w", pady=(8, 4))

        ttk.Button(frame, text="Проверить", command=self.on_check).grid(
            row=5, column=0, columnspan=2, sticky="ew", pady=(8, 0)
        )
        frame.columnconfigure(1, weight=1)

    def on_check(self) -> None:
        """Проверить ввод и перейти к результатам."""
        try:
            age, diseases, drugs = ui_logic.parse_patient_input(
                self.kb,
                self.age_var.get(),
                self.diseases_var.get(),
                self.drugs_var.get(),
            )
        except ValueError as error:
            self.input_message.configure(text=str(error))
            return

        self.input_message.configure(text="")
        self.kb.set_patient(PATIENT_ID, age, diseases, drugs)
        self.warnings = self.kb.check(PATIENT_ID)
        self._fill_results()
        self.show_frame("results")

    # ------------------------------------------------------------------
    # Экран 2: результаты
    # ------------------------------------------------------------------

    def _build_results(self) -> None:
        """Собрать экран 2: текст результатов, выбор предупреждения, кнопки."""
        frame = ttk.Frame(self.container)
        self.frames["results"] = frame

        ttk.Label(frame, text="Экран 2. Результаты проверки", font=("TkDefaultFont", 14, "bold")).pack(
            anchor="w", pady=(0, 8)
        )
        self.results_head = ttk.Label(frame, text="")
        self.results_head.pack(anchor="w", pady=(0, 8))

        self.results_text = tk.Text(frame, height=18, wrap="word", state="disabled")
        self.results_text.pack(fill="both", expand=True)

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(8, 0))
        ttk.Button(buttons, text="Назад", command=lambda: self.show_frame("input")).pack(side="left")
        ttk.Button(buttons, text="Объяснить выбранное", command=self.on_explain).pack(side="right")

        self.selector = ttk.Combobox(frame, state="readonly", values=[])
        self.selector.pack(fill="x", pady=(8, 0))

    def _fill_results(self) -> None:
        """Заполнить экран 2 по текущему списку предупреждений."""
        groups = ui_logic.group_warnings(self.warnings)
        self.results_text.configure(state="normal")
        self.results_text.delete("1.0", "end")

        if not groups:
            self.results_text.insert("end", ui_logic.empty_result_message())
        else:
            for severity, items in groups:
                title = ui_logic.SEVERITY_TITLES.get(severity, severity)
                self.results_text.insert("end", "=== %s (%s) ===\n" % (title, severity))
                for warning in items:
                    self.results_text.insert("end", "  " + ui_logic.warning_title(self.kb, warning) + "\n")
                self.results_text.insert("end", "\n")
        self.results_text.configure(state="disabled")

        self.results_head.configure(text="Найдено предупреждений: %d" % len(self.warnings))
        self.selector.configure(
            values=[ui_logic.warning_title(self.kb, warning) for warning in self.warnings]
        )
        if self.warnings:
            self.selector.current(0)
        else:
            self.selector.set("")

    def on_explain(self) -> None:
        """Открыть объяснение выбранного предупреждения."""
        index = self.selector.current()
        if index < 0 or index >= len(self.warnings):
            return
        self._fill_explanation(self.warnings[index])
        self.show_frame("explanation")

    # ------------------------------------------------------------------
    # Экран 3: объяснение
    # ------------------------------------------------------------------

    def _build_explanation(self) -> None:
        """Собрать экран 3: текст объяснения и возврат к результатам."""
        frame = ttk.Frame(self.container)
        self.frames["explanation"] = frame

        ttk.Label(frame, text="Экран 3. Объяснение", font=("TkDefaultFont", 14, "bold")).pack(
            anchor="w", pady=(0, 8)
        )
        self.explanation_text = tk.Text(frame, height=18, wrap="word", state="disabled")
        self.explanation_text.pack(fill="both", expand=True)
        ttk.Button(frame, text="К результатам", command=lambda: self.show_frame("results")).pack(
            anchor="w", pady=(8, 0)
        )

    def _fill_explanation(self, warning: Warning) -> None:
        """Заполнить экран 3 объяснением выбранного предупреждения."""
        text = ui_logic.warning_explanation(self.kb, warning)
        self.explanation_text.configure(state="normal")
        self.explanation_text.delete("1.0", "end")
        self.explanation_text.insert("end", ui_logic.warning_title(self.kb, warning) + "\n\n")
        self.explanation_text.insert("end", text)
        self.explanation_text.configure(state="disabled")

    # ------------------------------------------------------------------
    # Общее
    # ------------------------------------------------------------------

    def show_frame(self, name: str) -> None:
        """Показать кадр по имени, скрыв остальные."""
        for frame in self.frames.values():
            frame.pack_forget()
        self.frames[name].pack(fill="both", expand=True)

    def _on_close(self) -> None:
        try:
            self.kb.clear_patient(PATIENT_ID)
        except Exception:  # noqa: BLE001 - окно закрывается в любом случае
            pass
        self.destroy()


def run(kb: KnowledgeBase) -> int:
    """Запустить приложение; вернуть код возврата."""
    try:
        app = App(kb)
    except tk.TclError as error:  # нет графического дисплея
        messagebox_message = "не удалось открыть окно: %s" % error
        print(messagebox_message)
        return 1
    app.mainloop()
    return 0