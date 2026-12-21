"""Мастер первого запуска: создать приложение в Discord и вписать его Application ID."""
import tkinter as tk
import webbrowser
from tkinter import ttk

from .config import save_config
from .i18n import T

DEV_URL = "https://discord.com/developers/applications"


def clean_app_id(text: str) -> str:
    """Application ID: только цифры, обычно 17–19. Пробелы по краям (из буфера обмена) убираются.
    Возвращает ID или пустую строку, если это не похоже на ID."""
    text = (text or "").strip()
    return text if text.isdigit() and 15 <= len(text) <= 21 else ""


class WizardMixin:
    """Подмешивается в App. Нужны self.root, self.cfg, self.t, self.vars, self.save(), self.log()."""

    def _maybe_wizard(self) -> None:
        """На первом запуске, когда Application ID ещё нет. Ждёт, пока закроется окно установки."""
        if self.cfg.get("wizard_done") or self.cfg.get("client_id"):
            return
        busy = getattr(self, "install_win", None)
        if busy is not None and busy.winfo_exists():
            self.root.after(800, self._maybe_wizard)
            return
        self.show_wizard()

    def _wizard_done(self) -> None:
        self.cfg["wizard_done"] = True
        try:
            save_config(self.cfg)
        except OSError:
            pass

    def show_wizard(self) -> None:
        win = getattr(self, "wizard_win", None)
        if win is not None and win.winfo_exists():
            win.lift()
            return
        win = self.wizard_win = tk.Toplevel(self.root)
        win.title(T("Мастер первого запуска"))
        win.configure(bg=self.t["bg"])
        win.transient(self.root)
        win.resizable(False, False)
        body = ttk.Frame(win, padding=14)
        body.pack(fill="both", expand=True)
        page_frame = ttk.Frame(body, width=520)
        page_frame.pack(fill="both", expand=True)
        page_frame.pack_propagate(False)      # высоту зададим ниже по самой длинной странице
        bar = ttk.Frame(body)
        bar.pack(fill="x", pady=(10, 0))
        state = {"page": 0}
        app_id = tk.StringVar(value=self.cfg.get("client_id", ""))
        steps = ttk.Label(bar, style="Sub.TLabel")
        steps.pack(side="left")
        back = ttk.Button(bar, text=T("Назад"))
        nxt = ttk.Button(bar, style="Accent.TButton")
        skip = ttk.Button(bar, text=T("Пропустить"))
        nxt.pack(side="right")
        back.pack(side="right", padx=8)
        skip.pack(side="right")
        pages = 5

        def text(parent, title, body_text):
            ttk.Label(parent, text=title, style="Title.TLabel").pack(anchor="w")
            ttk.Label(parent, text=body_text, wraplength=500, justify="left").pack(anchor="w", pady=(8, 8))

        def page0(f):
            text(f, T("Добро пожаловать"),
                 T("Чтобы статус появился в Discord, один раз нужно создать своё приложение на сайте Discord. "
                   "Это бесплатно и занимает пару минут. Мастер проведёт по шагам.\n\n"
                   "Пароль от Discord программе не нужен: от вас потребуется только номер приложения."))

        def page1(f):
            text(f, T("Шаг 1. Создайте приложение"),
                 T("1. Нажмите кнопку ниже и войдите в свой аккаунт Discord.\n"
                   "2. Нажмите «New Application» и введите название. Оно покажется в статусе после «Играет в».\n"
                   "3. Согласитесь с условиями и нажмите «Create»."))
            ttk.Button(f, text=T("Открыть сайт Discord"), command=lambda: webbrowser.open(DEV_URL)).pack(anchor="w")

        def page2(f):
            text(f, T("Шаг 2. Скопируйте Application ID"),
                 T("На странице приложения, на вкладке «General Information», найдите «Application ID» "
                   "и нажмите «Copy». Вставьте число сюда:"))
            ttk.Entry(f, textvariable=app_id, width=34).pack(anchor="w")
            mark = ttk.Label(f, style="Sub.TLabel")
            mark.pack(anchor="w", pady=(6, 0))

            def check(*_a) -> None:
                ok = bool(clean_app_id(app_id.get()))
                mark.configure(text=T("✓ Похоже на правду") if ok else T("Нужно число из цифр (обычно 18–19), без пробелов"))
                nxt.state(["!disabled"] if ok else ["disabled"])

            app_id.trace_add("write", check)
            check()

        def page3(f):
            text(f, T("Шаг 3. Картинки (по желанию)"),
                 T("Чтобы в статусе была картинка, на странице приложения откройте «Rich Presence» → «Art Assets» "
                   "и загрузите изображения. Имя файла и есть «ключ»: его вписывают в поля «Большая картинка» "
                   "и «Малая картинка». Без картинок статус тоже работает. Новые картинки Discord показывает "
                   "не сразу, иногда через несколько минут."))
            ttk.Button(f, text=T("Открыть страницу приложения"),
                       command=lambda: webbrowser.open("%s/%s" % (DEV_URL, clean_app_id(app_id.get())))
                       ).pack(anchor="w")

        def page4(f):
            text(f, T("Готово"),
                 T("Application ID сохранится, когда вы нажмёте «Готово». Дальше запустите игру: статус появится сам. "
                   "Тексты, кнопки, профили и темы можно менять в окне программы. "
                   "Этот мастер можно открыть снова на вкладке «Программа»."))

        builders = [page0, page1, page2, page3, page4]

        def clear_page() -> None:
            for old in app_id.trace_info():        # проверка ID со страницы 3 не должна жить дольше самой страницы
                app_id.trace_remove("write", old[1])
            for w in page_frame.winfo_children():
                w.destroy()

        def show() -> None:
            clear_page()
            builders[state["page"]](page_frame)
            steps.configure(text=T("Шаг %d из %d") % (state["page"] + 1, pages))
            back.state(["disabled"] if state["page"] == 0 else ["!disabled"])
            last = state["page"] == pages - 1
            nxt.configure(text=T("Готово") if last else T("Далее"))
            if state["page"] != 2:
                nxt.state(["!disabled"])

        def go_next() -> None:
            if state["page"] == pages - 1:
                finish()
                return
            state["page"] += 1
            show()

        def go_back() -> None:
            state["page"] = max(0, state["page"] - 1)
            show()

        def finish() -> None:
            cid = clean_app_id(app_id.get())
            if cid:
                self.vars["client_id"].set(cid)
                self.save()
                self.log(T("Мастер: Application ID сохранён"))
            self._wizard_done()
            win.destroy()

        def close() -> None:
            self._wizard_done()
            win.destroy()

        nxt.configure(command=go_next)
        back.configure(command=go_back)
        skip.configure(command=close)
        win.protocol("WM_DELETE_WINDOW", close)
        # Высота по самой длинной странице: при крупном шрифте или масштабе экрана Windows текст выше, и фиксированная
        # высота обрезала кнопки. Каждую страницу строим один раз, меряем и стираем.
        need = 0
        for build in builders:
            clear_page()
            build(page_frame)
            page_frame.update_idletasks()
            need = max(need, sum(w.winfo_reqheight() + 16 for w in page_frame.winfo_children()))
        page_frame.configure(height=need + 8)
        show()
        win.minsize(win.winfo_reqwidth(), win.winfo_reqheight())
        self.wizard_widgets = {"id": app_id, "next": go_next, "back": go_back, "state": state, "skip": close}
        win.update_idletasks()
        win.geometry("+%d+%d" % (self.root.winfo_rootx() + 50, self.root.winfo_rooty() + 50))
