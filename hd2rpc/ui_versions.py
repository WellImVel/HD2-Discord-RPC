"""Окно «Версии программы»: вернуться на старую или снова поставить новую."""
import shutil

from .uicommon import *  # noqa: F401,F403
from .dpi import place_dialog
from .versions import fetch_releases, keep_copy, local_versions, merge, versions_dir


class VersionsMixin:
    """Подмешивается в App (gui.py)."""

    versions_win = None

    def keep_current_exe(self) -> None:
        """В фоне: копия работающего exe в папке настроек."""
        if not can_self_update():
            return

        def work() -> None:
            try:
                keep_copy(sys.executable)
            except OSError as e:
                self.events.put(("log", T("Не удалось сохранить копию этой версии: %s") % e))

        threading.Thread(target=work, daemon=True).start()

    def show_versions_dialog(self) -> None:
        if self.versions_win is not None:
            try:
                self.versions_win.lift()
                self.versions_win.focus_force()
                return
            except tk.TclError:
                self.versions_win = None
        win = self.versions_win = tk.Toplevel(self.root)
        win.title(T("Версии программы"))
        win.configure(bg=self.t["bg"])
        win.resizable(False, False)
        win.transient(self.root)
        f = ttk.Frame(win, padding=10)
        f.pack(fill="both", expand=True)
        tree = self.versions_tree = ttk.Treeview(f, columns=("version", "where"), show="headings", height=8,
                                                 selectmode="browse")
        tree.heading("version", text=T("Версия"))
        tree.heading("where", text=T("Откуда"))
        tree.column("version", width=110, anchor="w")
        tree.column("where", width=280, anchor="w")
        tree.pack(fill="both", expand=True)
        self.versions_note = ttk.Label(f, style="Hint.TLabel", wraplength=390, justify="left")
        self.versions_note.pack(anchor="w", pady=(6, 0))
        ttk.Label(f, style="Hint.TLabel", wraplength=390, justify="left",
                  text=T("Старая версия может не знать новых настроек и забыть их. Перед переключением делается копия "
                         "настроек, а автоустановка обновлений выключается.")).pack(anchor="w", pady=(4, 0))
        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=(8, 0))
        ttk.Button(bar, text=T("Переключиться"), style="Accent.TButton", command=self.switch_version).pack(side="left")
        ttk.Button(bar, text=T("Папка с копиями"), command=self.open_versions_folder).pack(side="left", padx=6)
        ttk.Button(bar, text=T("Закрыть"), command=win.destroy).pack(side="right")

        def closed(event) -> None:
            if event.widget is win:
                self.versions_win = None
        win.bind("<Destroy>", closed)
        self._fill_versions([], T("Ищу версии на GitHub…"))
        place_dialog(win, self.root, dx=60, dy=60)
        source = (self.cfg.get("update_url") or "").strip() or UPDATE_SOURCE

        def work() -> None:
            try:
                self.events.put(("releases", fetch_releases(source), None))
            except Exception as e:
                self.events.put(("releases", [], str(e)))

        threading.Thread(target=work, daemon=True).start()

    def _on_releases(self, releases, err) -> None:
        if self.versions_win is None:
            return
        note = T("GitHub недоступен: %s. Показаны только копии на компьютере.") % err if err else ""
        if not can_self_update():
            note = T("Переключать версии умеет только hd2_rpc.exe, а не запуск через python.")
        self._fill_versions(releases, note)

    def _fill_versions(self, releases, note: str) -> None:
        self.version_rows = merge(releases, local_versions())
        tree = self.versions_tree
        tree.delete(*tree.get_children())
        for i, row in enumerate(self.version_rows):
            places = [T("установлена сейчас")] if row["current"] else []
            if row["path"]:
                places.append(T("копия на компьютере"))
            if row["release"]:
                places.append("GitHub")
            tree.insert("", "end", iid=str(i), values=(row["version"], ", ".join(places)))
        self.versions_note.configure(text=note)

    def open_versions_folder(self) -> None:
        try:
            os.makedirs(versions_dir(), exist_ok=True)
            os.startfile(versions_dir())            # есть только на Windows
        except (OSError, AttributeError):
            self.versions_note.configure(text=versions_dir())

    def switch_version(self) -> None:
        picked = self.versions_tree.selection()
        if not picked:
            self.versions_note.configure(text=T("Выберите версию в списке."))
            return
        row = self.version_rows[int(picked[0])]
        if row["current"]:
            self.versions_note.configure(text=T("Эта версия уже установлена."))
            return
        if not can_self_update():
            self.versions_note.configure(text=T("Переключать версии умеет только hd2_rpc.exe, а не запуск через python."))
            return
        if not messagebox.askyesno(APP_TITLE, T("Переключиться на версию %s? Программа перезапустится.")
                                   % row["version"], parent=self.versions_win):
            return
        self.versions_win.destroy()
        info = dict(row["release"] or {}, version=row["version"], switch=True)
        if row["path"]:
            self.install_local(info, row["path"])
        else:
            self.install_update(info)

    def install_local(self, info: dict, path: str) -> None:
        cur = sys.executable
        new = os.path.join(os.path.dirname(cur), "hd2_rpc.update.exe")
        self.pending_update = info

        def work() -> None:
            try:
                shutil.copy2(path, new)
                self.events.put(("update_ready", new, cur, None))
            except OSError as e:
                self.events.put(("update_ready", new, cur, str(e)))

        threading.Thread(target=work, daemon=True).start()
