"""После обновления: окно «Что нового», сообщение об откате, отметка «новая версия запустилась»."""
import webbrowser

from .uicommon import *  # noqa: F401,F403
from .config import save_config
from .updates import clean_notes, mark_started, parse_version, take_failed_update


class WhatsNewMixin:
    """Подмешивается в App. Нужны self.root, self.cfg, self.t, self.log, self.tray."""

    def _after_update_checks(self) -> None:
        mark_started()                              # bat-файл обновления ждёт этот флаг, иначе вернёт старую версию
        failed = take_failed_update()
        if failed:
            text = T("Обновление до версии %s не запустилось, возвращена прежняя версия (%s). Настройки не тронуты.") % (
                failed, APP_VERSION)
            self.log(text)
            if self.root.state() == "normal":
                messagebox.showwarning(APP_TITLE, text)
        self._maybe_whatsnew()

    def _maybe_whatsnew(self) -> None:
        info = self.cfg.get("whatsnew")
        if not isinstance(info, dict) or not info:
            return
        if parse_version(info.get("version", "")) != parse_version(APP_VERSION):
            self.cfg["whatsnew"] = {}               # запись от другой версии (например, откат): не показываем
            self._save_quietly()
            return
        if self.root.state() != "normal":           # программа запущена свёрнутой в трей: покажем, когда окно откроют
            self.root.after(5000, self._maybe_whatsnew)
            return
        self.cfg["whatsnew"] = {}
        self._save_quietly()
        self.show_whatsnew(info)

    def _save_quietly(self) -> None:
        try:
            save_config(self.cfg)
        except OSError:
            pass

    def show_whatsnew(self, info: dict) -> None:
        win = tk.Toplevel(self.root)
        win.title(T("Что нового"))
        win.configure(bg=self.t["bg"])
        win.transient(self.root)
        body = ttk.Frame(win, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(body, style="Title.TLabel", text=T("Версия %s установлена") % APP_VERSION).pack(anchor="w")
        box = tk.Text(body, width=64, height=14, wrap="word", relief="flat", bd=0)
        box.pack(fill="both", expand=True, pady=(8, 8))
        self._style_text(box)
        notes = clean_notes(info.get("notes", ""))
        box.insert("1.0", notes or T("Заметок о версии у этого релиза нет."))
        box.configure(state="disabled")
        bar = ttk.Frame(body)
        bar.pack(fill="x")
        url = str(info.get("url") or "")
        if url.lower().startswith("https://"):
            ttk.Button(bar, text=T("Страница релиза"), command=lambda: webbrowser.open(url)).pack(side="left")
        ttk.Button(bar, text=T("Закрыть"), command=win.destroy, style="Accent.TButton").pack(side="right")
        win.update_idletasks()
        win.geometry("+%d+%d" % (self.root.winfo_rootx() + 40, self.root.winfo_rooty() + 40))
        self.whatsnew_win = win
