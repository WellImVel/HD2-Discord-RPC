"""Автопереключение профиля: проверка правил по таймеру и окно, где их можно править."""
import threading
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

from . import autoswitch
from .autoswitch import HIDE, KIND_EXE, KIND_TIME
from .config import APP_TITLE, save_config
from .dpi import place_dialog
from .i18n import T

DAY_NAMES = ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")

AUTO_EVERY_MS = 15000       # как часто смотреть, подошло ли какое-то правило


class AutoSwitchMixin:
    """Подмешивается в App. Нужны self.root, self.cfg, self.events, self.switch_profile, self.log."""

    def _autoswitch_start(self) -> None:
        self._auto_seen = object()          # что подошло в прошлый раз; object() = ещё не проверяли
        self._auto_scanning = False
        self.rules_win = None
        self.root.after(5000, self._autoswitch_tick)

    def _autoswitch_tick(self) -> None:
        try:
            rules = self.cfg.get("auto_rules")
            if autoswitch.clean_rules(rules) or self.cfg.get("auto_base"):
                if autoswitch.needs_processes(rules):
                    if not self._auto_scanning:             # список процессов собираем в фоне, окно не зависает
                        self._auto_scanning = True
                        threading.Thread(target=self._autoswitch_scan, daemon=True).start()
                else:
                    self.autoswitch_apply(set())
        finally:
            self.root.after(AUTO_EVERY_MS, self._autoswitch_tick)

    def _autoswitch_scan(self) -> None:
        try:
            names = autoswitch.running_names()
        except Exception:
            names = set()
        self.events.put(("autoscan", names))

    def _window_busy(self) -> bool:
        """Окно открыто и в фокусе: человек что-то правит, профиль у него из-под рук не уводим."""
        try:
            return self.root.state() == "normal" and self.root.focus_displayof() is not None
        except tk.TclError:
            return False

    def autoswitch_apply(self, running, now=None, force=False) -> bool:
        """Применяет подошедшее правило. Действует только когда результат изменился с прошлой проверки:
        поэтому ручной выбор профиля держится, пока правила не поменяют своё мнение."""
        profiles = self.cfg.get("profiles", {})
        target = autoswitch.match_rule(self.cfg.get("auto_rules"), now or datetime.now(), running, profiles)
        if target == self._auto_seen:
            return False
        if not force and self._window_busy():
            return False                    # попробуем в следующий раз
        self._auto_seen = target
        self._autoswitch_hide(target == HIDE)
        if target == HIDE:
            target = None                   # скрытие не меняет профиль: возвращаем тот, что был до правил
        active = self.cfg.get("active_profile")
        if target:
            if target == active:
                return False
            if not self.cfg.get("auto_base"):
                self.cfg["auto_base"] = active          # куда вернуться, когда правила перестанут подходить
            self.log(T("Автопереключение: профиль «%s»") % target)
            self.switch_profile(target, auto=True)
            return True
        base = self.cfg.get("auto_base")
        if not base:
            return False
        self.cfg["auto_base"] = ""
        if base in profiles and base != active:
            self.log(T("Автопереключение: возврат к профилю «%s»") % base)
            self.switch_profile(base, auto=True)
        else:
            try:
                save_config(self.cfg)
            except OSError:
                pass
        return True

    def _autoswitch_hide(self, want: bool) -> None:
        """Правило «скрыть статус»: включает и выключает скрытие, не трогая ручную кнопку «Скрыть статус»."""
        if bool(self.cfg.get("auto_hide")) == want:
            return
        self.cfg["auto_hide"] = want
        try:
            save_config(self.cfg)
        except OSError:
            pass
        self.log(T("Автопереключение: статус скрыт") if want else T("Автопереключение: статус снова виден"))
        self.refresh_status()
        self._refresh_hide_btn()
        self._update_tray_menu()

    # ----- окно правил -----
    def _set_rules(self, rules: list) -> bool:
        self.cfg["auto_rules"] = rules
        try:
            save_config(self.cfg)
        except OSError as e:
            messagebox.showerror(APP_TITLE, T("Не удалось сохранить настройки:\n%s") % e)
            return False
        self._auto_seen = object()          # правила поменялись: проверим заново
        return True

    def rules_add(self, kind: str, value: str, profile: str, days: str = "") -> bool:
        if autoswitch.canonical_days(days) is None:
            messagebox.showerror(APP_TITLE, T("Дни писать так: пн-пт, сб,вс или 1-5. Пусто = каждый день."))
            return False
        rule = autoswitch.clean_rules([{"kind": kind, "value": value, "profile": profile, "days": days}])
        if not rule:
            if kind == KIND_TIME:
                messagebox.showerror(APP_TITLE, T("Время нужно писать так: 22:00-06:00"))
            else:
                messagebox.showerror(APP_TITLE, T("Впишите название программы, например game.exe"))
            return False
        if profile != HIDE and profile not in self.cfg.get("profiles", {}):
            messagebox.showerror(APP_TITLE, T("Выберите профиль."))
            return False
        return self._set_rules(autoswitch.clean_rules(self.cfg.get("auto_rules")) + rule)

    def show_rules_dialog(self) -> None:
        if self.rules_win is not None and self.rules_win.winfo_exists():
            self.rules_win.lift()
            return
        win = self.rules_win = tk.Toplevel(self.root)
        win.title(T("Автопереключение профилей"))
        win.configure(bg=self.t["bg"])
        win.transient(self.root)
        win.resizable(False, False)
        body = ttk.Frame(win, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(body, style="Sub.TLabel", wraplength=560, justify="left",
                  text=T("Правила смотрятся сверху вниз, работает первое подходящее. Когда не подходит ни одно, "
                         "возвращается профиль, выбранный вручную. Пока открыто окно программы, профиль не меняется.")
                  ).pack(anchor="w", pady=(0, 8))
        tv = ttk.Treeview(body, columns=("value", "days", "profile"), height=6, selectmode="browse")
        tv.heading("#0", text=T("Когда"))
        tv.heading("value", text=T("Условие"))
        tv.heading("days", text=T("Дни"))
        tv.heading("profile", text=T("Действие"))
        tv.column("#0", width=150)
        tv.column("value", width=140)
        tv.column("days", width=110)
        tv.column("profile", width=150)
        tv.pack(fill="x")
        hide_label = "⦸ " + T("Скрыть статус")
        day_names = [T(d) for d in DAY_NAMES]
        kinds = {T("По времени"): KIND_TIME, T("Когда запущена программа"): KIND_EXE}
        names = {v: k for k, v in kinds.items()}

        def fill() -> None:
            tv.delete(*tv.get_children())
            for r in autoswitch.clean_rules(self.cfg.get("auto_rules")):
                tv.insert("", "end", text=names[r["kind"]], values=(
                    r["value"], autoswitch.days_label(r["days"], day_names, T("каждый день")),
                    hide_label if r["profile"] == HIDE else r["profile"]))

        form = ttk.Frame(body)
        form.pack(fill="x", pady=(10, 0))
        kind_var, val_var, prof_var, days_var = (tk.StringVar(value=T("По времени")), tk.StringVar(),
                                                 tk.StringVar(), tk.StringVar())
        ttk.Combobox(form, state="readonly", width=22, values=list(kinds), textvariable=kind_var).grid(
            row=0, column=0, padx=(0, 6))
        ttk.Entry(form, textvariable=val_var, width=16).grid(row=0, column=1, padx=(0, 6))
        ttk.Entry(form, textvariable=days_var, width=10).grid(row=0, column=2, padx=(0, 6))
        profiles = list(self.cfg.get("profiles", {}))
        prof_box = ttk.Combobox(form, state="readonly", width=16, values=profiles + [hide_label], textvariable=prof_var)
        prof_box.grid(row=0, column=3, padx=(0, 6))
        if profiles:
            prof_var.set(self.cfg.get("active_profile") or profiles[0])
        hint = ttk.Label(body, style="Sub.TLabel", wraplength=560, justify="left",
                         text=T("Например: 22:00-06:00 (можно через полночь)"))
        hint.pack(anchor="w", pady=(4, 0))
        ttk.Label(body, style="Sub.TLabel", wraplength=560, justify="left",
                  text=T("Дни: пн-пт, сб,вс или 1-5 (пусто = каждый день). Действие «Скрыть статус» прячет статус из Discord, пока правило подходит.")
                  ).pack(anchor="w", pady=(2, 0))

        def on_kind(*_a) -> None:
            hint.configure(text=T("Например: 22:00-06:00 (можно через полночь)") if kinds[kind_var.get()] == KIND_TIME
                           else T("Например: game.exe (имя процесса в диспетчере задач)"))

        kind_var.trace_add("write", on_kind)

        def add() -> None:
            profile = HIDE if prof_var.get() == hide_label else prof_var.get()
            if self.rules_add(kinds[kind_var.get()], val_var.get(), profile, days_var.get()):
                val_var.set("")
                days_var.set("")
                fill()

        def selected_index():
            sel = tv.selection()
            return tv.index(sel[0]) if sel else None

        def remove() -> None:
            i = selected_index()
            rules = autoswitch.clean_rules(self.cfg.get("auto_rules"))
            if i is not None and self._set_rules(rules[:i] + rules[i + 1:]):
                fill()

        def move(d: int) -> None:
            i = selected_index()
            rules = autoswitch.clean_rules(self.cfg.get("auto_rules"))
            if i is None or not 0 <= i + d < len(rules):
                return
            rules[i], rules[i + d] = rules[i + d], rules[i]
            if self._set_rules(rules):
                fill()
                kids = tv.get_children()
                tv.selection_set(kids[i + d])

        ttk.Button(form, text=T("Добавить"), command=add, style="Accent.TButton").grid(row=0, column=4)
        bar = ttk.Frame(body)
        bar.pack(fill="x", pady=(10, 0))
        ttk.Button(bar, text=T("Удалить"), command=remove).pack(side="left")
        ttk.Button(bar, text="▲", style="Mini.TButton", command=lambda: move(-1)).pack(side="left", padx=(8, 0))
        ttk.Button(bar, text="▼", style="Mini.TButton", command=lambda: move(1)).pack(side="left", padx=4)
        ttk.Button(bar, text=T("Закрыть"), command=win.destroy).pack(side="right")
        fill()
        self.rules_widgets = {"tree": tv, "kind": kind_var, "value": val_var, "profile": prof_var, "days": days_var,
                              "hide_label": hide_label,
                              "add": add, "remove": remove, "move": move, "fill": fill}
        place_dialog(win, self.root)
