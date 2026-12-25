"""Свои тексты для каждой игры во вкладке «Другие игры»."""
import tkinter as tk
from tkinter import messagebox, ttk

from .config import APP_TITLE, save_config
from .games import AUTO_NAME, parse_manual
from .i18n import T

KEYS = ("details", "state", "large_image", "large_text")


def field_labels() -> list:
    return [("details", T("Первая строка")), ("state", T("Вторая строка")),
            ("large_image", T("Большая картинка (ключ)")), ("large_text", T("Подсказка большой"))]


class GameTextsMixin:
    """Подмешивается в App. Нужны self.root, self.cfg, self.t, self.other_text, self.detected_other."""

    def known_game_names(self) -> list:
        """Игры, для которых уже есть тексты, плюс из своего списка и та, что запущена сейчас."""
        names = []
        for row in (self.cfg.get("other_game_texts") or {}).values():
            if isinstance(row, dict) and row.get("name"):
                names.append(row["name"])
        names += [n for n in parse_manual(self.other_text.get("1.0", "end")).values() if n != AUTO_NAME]
        if self.detected_other and self.detected_other != "VRChat":
            names.append(self.detected_other)
        seen, out = set(), []
        for n in names:
            if n.lower() not in seen:
                seen.add(n.lower())
                out.append(n)
        return out

    def game_texts_set(self, game: str, fields: dict) -> bool:
        """Сохраняет тексты игры. Если все поля пустые, запись удаляется."""
        game = (game or "").strip()
        if not game:
            messagebox.showerror(APP_TITLE, T("Впишите название игры."))
            return False
        table = dict(self.cfg.get("other_game_texts") or {})
        row = {k: (fields.get(k) or "").strip() for k in KEYS}
        if any(row.values()):
            table[game.lower()] = dict(row, name=game)
        else:
            table.pop(game.lower(), None)
        return self._save_game_texts(table)

    def game_texts_delete(self, game: str) -> bool:
        table = dict(self.cfg.get("other_game_texts") or {})
        if table.pop((game or "").strip().lower(), None) is None:
            return False
        return self._save_game_texts(table)

    def _save_game_texts(self, table: dict) -> bool:
        self.cfg["other_game_texts"] = table
        try:
            save_config(self.cfg)
        except OSError as e:
            messagebox.showerror(APP_TITLE, T("Не удалось сохранить настройки:\n%s") % e)
            return False
        self.refresh_preview()
        return True

    def show_game_texts_dialog(self) -> None:
        win = tk.Toplevel(self.root)
        win.title(T("Свои тексты для игры"))
        win.configure(bg=self.t["bg"])
        win.transient(self.root)
        win.resizable(False, False)
        body = ttk.Frame(win, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(body, style="Sub.TLabel", wraplength=460, justify="left",
                  text=T("Эти тексты показываются только для выбранной игры и главнее общих. "
                         "Пустое поле берётся из общих настроек вкладки. {game} заменяется названием игры.")
                  ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        game_var = tk.StringVar(value=self.detected_other if self.detected_other not in (None, "VRChat") else "")
        ttk.Label(body, text=T("Игра")).grid(row=1, column=0, sticky="w", pady=2)
        game_box = ttk.Combobox(body, width=42, values=self.known_game_names(), textvariable=game_var)
        game_box.grid(row=1, column=1, sticky="w", pady=2)
        vars_ = {}
        for i, (key, label) in enumerate(field_labels(), start=2):
            vars_[key] = tk.StringVar()
            ttk.Label(body, text=label).grid(row=i, column=0, sticky="w", pady=2, padx=(0, 10))
            ttk.Entry(body, textvariable=vars_[key], width=45).grid(row=i, column=1, sticky="w", pady=2)

        def load(*_a) -> None:
            row = (self.cfg.get("other_game_texts") or {}).get(game_var.get().strip().lower())
            row = row if isinstance(row, dict) else {}
            for key in KEYS:
                vars_[key].set(str(row.get(key, "")))

        def fill_list() -> None:
            game_box.configure(values=self.known_game_names())

        def save() -> None:
            if self.game_texts_set(game_var.get(), {k: v.get() for k, v in vars_.items()}):
                fill_list()

        def delete() -> None:
            if self.game_texts_delete(game_var.get()):
                load()
                fill_list()

        game_box.bind("<<ComboboxSelected>>", load)
        game_box.bind("<FocusOut>", load)
        load()
        bar = ttk.Frame(body)
        bar.grid(row=7, column=0, columnspan=2, sticky="w", pady=(10, 0))
        ttk.Button(bar, text=T("Сохранить"), command=save, style="Accent.TButton").pack(side="left")
        ttk.Button(bar, text=T("Удалить тексты игры"), command=delete).pack(side="left", padx=8)
        ttk.Button(bar, text=T("Закрыть"), command=win.destroy).pack(side="left")
        self.game_texts_widgets = {"game": game_var, "fields": vars_, "save": save, "delete": delete,
                                   "load": load}
        win.update_idletasks()
        win.geometry("+%d+%d" % (self.root.winfo_rootx() + 50, self.root.winfo_rooty() + 60))
