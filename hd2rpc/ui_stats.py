"""Окно «Статистика»: время в играх и недавние миры VRChat."""
import webbrowser

from .uicommon import *  # noqa: F401,F403
from .dpi import place_dialog


def duration(sec: float) -> str:
    minutes = int(sec) // 60
    if not sec:
        return "—"
    if minutes < 1:
        return T("< 1 мин")
    return T("%d ч %02d мин") % divmod(minutes, 60) if minutes >= 60 else T("%d мин") % minutes


class StatsMixin:
    """Подмешивается в App (gui.py)."""

    stats_win = None

    def show_stats_dialog(self) -> None:
        if self.stats_win is not None:
            try:
                self.stats_win.lift()
                self.stats_win.focus_force()
                self.refresh_stats()
                return
            except tk.TclError:
                self.stats_win = None
        win = self.stats_win = tk.Toplevel(self.root)
        win.title(T("Статистика"))
        win.configure(bg=self.t["bg"])
        win.resizable(False, False)
        win.transient(self.root)
        f = ttk.Frame(win, padding=10)
        f.pack(fill="both", expand=True)
        nb = ttk.Notebook(f)
        nb.pack(fill="both", expand=True)

        def table(title, columns):
            page = ttk.Frame(nb, padding=4)
            nb.add(page, text=title)
            tree = ttk.Treeview(page, columns=[c[0] for c in columns], show="headings", height=10,
                                selectmode="browse")
            for key, text, width in columns:
                tree.heading(key, text=text)
                tree.column(key, width=width, anchor="w")
            bar = ttk.Scrollbar(page, orient="vertical", command=tree.yview)
            tree.configure(yscrollcommand=bar.set)
            tree.grid(row=0, column=0, sticky="nsew")
            bar.grid(row=0, column=1, sticky="ns")
            return page, tree

        _, self.stats_time = table(T("Время"), [("name", T("Игра"), 220), ("today", T("Сегодня"), 100),
                                                ("week", T("7 дней"), 100), ("all", T("90 дней"), 100)])
        page, self.stats_worlds = table(T("Миры VRChat"), [("name", T("Мир"), 250), ("last", T("Был"), 110),
                                                           ("time", T("Времени"), 100), ("visits", T("Заходов"), 70)])
        ttk.Button(page, text=T("Открыть страницу мира"), command=self.open_world_page).grid(
            row=1, column=0, sticky="w", pady=(6, 0))
        self.stats_worlds.bind("<Double-1>", lambda _e: self.open_world_page())

        low = ttk.Frame(f)
        low.pack(fill="x", pady=(8, 0))
        var = self.stats_var = tk.BooleanVar(value=bool(self.cfg.get("stats_enabled", True)))
        ttk.Checkbutton(low, text=T("Вести статистику"), variable=var,
                        command=lambda: self.set_program_option("stats_enabled", var.get())).pack(side="left")
        ttk.Button(low, text=T("Закрыть"), command=win.destroy).pack(side="right")
        ttk.Button(low, text=T("Очистить"), command=self.clear_stats).pack(side="right", padx=6)
        ttk.Button(low, text=T("Обновить"), command=self.refresh_stats).pack(side="right")
        ttk.Label(f, style="Hint.TLabel", text=T("Хранится только на этом компьютере.")).pack(anchor="w", pady=(4, 0))

        def closed(event) -> None:
            if event.widget is win:
                self.stats_win = None
        win.bind("<Destroy>", closed)
        self.refresh_stats()
        place_dialog(win, self.root, dx=60, dy=60)

    def refresh_stats(self) -> None:
        stats = self.worker.stats
        self.stats_time.delete(*self.stats_time.get_children())
        for name, today, week, total in stats.totals():
            self.stats_time.insert("", "end", values=(name, duration(today), duration(week), duration(total)))
        self.stats_worlds.delete(*self.stats_worlds.get_children())
        for w in stats.worlds():
            self.stats_worlds.insert("", "end", iid=w["id"], values=(
                w["name"] or T("Мир без названия"), time.strftime("%d.%m %H:%M", time.localtime(w["last"])),
                duration(w["seconds"]), w["visits"]))

    def open_world_page(self) -> None:
        picked = self.stats_worlds.selection()
        if picked:
            webbrowser.open("https://vrchat.com/home/world/" + picked[0])

    def clear_stats(self) -> None:
        if messagebox.askyesno(APP_TITLE, T("Удалить всю статистику и историю миров?"), parent=self.stats_win):
            self.worker.stats.clear()
            self.refresh_stats()
