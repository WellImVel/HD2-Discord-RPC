"""Окно «Что-то сломалось»: программа поймала необработанную ошибку и предлагает сохранить журнал."""
from .uicommon import *  # noqa: F401,F403
from . import crash


class CrashMixin:
    """Подмешивается в App. Нужны self.root, self.t, self.cfg, self.log, self.save_log_file."""

    def _crash_setup(self) -> None:
        crash.hook_tk(self.root)
        crash.set_notify(lambda text: self.events.put(("crash", text)))

    def show_crash_dialog(self, text: str) -> None:
        if getattr(self, "crash_win", None) is not None and self.crash_win.winfo_exists():
            return
        last = [ln for ln in text.strip().splitlines() if ln.strip()][-1:] or [""]
        self.log(T("Необработанная ошибка: %s") % last[0][:200])
        win = self.crash_win = tk.Toplevel(self.root)
        win.title(T("Что-то сломалось"))
        win.configure(bg=self.t["bg"])
        try:
            hidden = self.root.state() in ("withdrawn", "iconic")
        except tk.TclError:
            hidden = False
        if not hidden:
            win.transient(self.root)        # у спрятанного в трей окна-родителя дочернее окно тоже не показывается
        win.resizable(False, False)
        body = ttk.Frame(win, padding=14)
        body.pack(fill="both", expand=True)
        ttk.Label(body, style="Title.TLabel", text=T("Что-то пошло не так")).pack(anchor="w")
        ttk.Label(body, style="Sub.TLabel", wraplength=460, justify="left",
                  text=T("Программа продолжает работать, ошибка записана в crash.log. "
                         "Если она повторяется, сохраните журнал и пришлите его разработчику.")
                  ).pack(anchor="w", pady=(6, 8))
        box = tk.Text(body, width=64, height=7, wrap="word", relief="flat", bd=0)
        box.pack(fill="x")
        self._style_text(box)
        box.insert("1.0", text.strip()[-1500:])
        box.configure(state="disabled")
        bar = ttk.Frame(body)
        bar.pack(fill="x", pady=(10, 0))
        ttk.Button(bar, text=T("Сохранить журнал…"), style="Accent.TButton",
                   command=lambda: (self.save_log_file(), win.destroy())).pack(side="left")
        ttk.Button(bar, text=T("Закрыть"), command=win.destroy).pack(side="right")
        win.update_idletasks()
        if hidden:
            win.geometry("+%d+%d" % ((win.winfo_screenwidth() - win.winfo_reqwidth()) // 2,
                                     (win.winfo_screenheight() - win.winfo_reqheight()) // 3))
            win.lift()
            try:
                win.attributes("-topmost", True)
                win.after(1500, lambda: win.winfo_exists() and win.attributes("-topmost", False))
            except tk.TclError:
                pass
        else:
            win.geometry("+%d+%d" % (self.root.winfo_rootx() + 60, self.root.winfo_rooty() + 80))
        self.crash_widgets = {"box": box, "window": win}
