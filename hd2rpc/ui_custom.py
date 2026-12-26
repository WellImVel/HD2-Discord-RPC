"""Окно «Кастомизация»: название, значок программы, картинка персонажа."""
from .uicommon import *  # noqa: F401,F403
from .dpi import place_dialog
from .scrollframe import ScrollFrame


class CustomizeMixin:
    """Подмешивается в App (hd2rpc/gui.py)."""

    char_source = None

    # ----- иконка программы -----
    def show_custom_dialog(self) -> None:
        """Окно «Кастомизация»: тема, картинка персонажа, иконка программы."""
        if self.custom_win is not None:
            try:
                self.custom_win.lift()
                self.custom_win.focus_force()
                return
            except tk.TclError:
                self.custom_win = None
        win = tk.Toplevel(self.root)
        self.custom_win = win
        win.title(T("Кастомизация"))
        win.configure(bg=self.t["bg"])
        win.resizable(False, False)
        win.transient(self.root)
        pad = {"padx": 8, "pady": 5}
        sf = ScrollFrame(win, bg=self.t["bg"])
        sf.pack(fill="both", expand=True)
        f = sf.body
        f.configure(padding=14)
        self.custom_scroll = sf

        ttk.Label(f, text=T("Тема")).grid(row=0, column=0, sticky="w", **pad)
        self.theme_box = ttk.Combobox(f, state="readonly", width=24,
                                      values=[T(t["name"]) for t in THEMES.values()])
        self.theme_box.set(T(self.t["name"]))
        self.theme_box.grid(row=0, column=1, sticky="w", **pad)
        self.theme_box.bind("<<ComboboxSelected>>", self._on_theme_selected)

        nb = ttk.LabelFrame(f, text=T("Название"), padding=(10, 8))
        nb.grid(row=1, column=0, columnspan=2, sticky="ew", padx=8, pady=(6, 4))
        ttk.Label(nb, text=T("Заголовок")).grid(row=0, column=0, sticky="w", padx=(0, 10), pady=3)
        ttk.Entry(nb, textvariable=self.vars["app_title"], width=30).grid(row=0, column=1, sticky="w")
        ttk.Label(nb, text=T("Подпись")).grid(row=1, column=0, sticky="w", padx=(0, 10), pady=3)
        ttk.Entry(nb, textvariable=self.vars["app_subtitle"], width=30).grid(row=1, column=1, sticky="w")
        ttk.Button(nb, text=T("Сбросить"), command=self.reset_titles).grid(row=0, column=2, rowspan=2, padx=(12, 0))
        ttk.Label(nb, style="Hint.TLabel", justify="left", wraplength=340,
                  text=T("Видно в шапке окна, в заголовке окна и в подсказке значка трея. "
                         "Пусто = стандартное. Не влияет на то, что видят в Discord.")).grid(
            row=2, column=0, columnspan=3, sticky="w", pady=(6, 0))

        if HAVE_PIL:
            ttk.Label(f, text=T("Персонаж")).grid(row=2, column=0, sticky="w", **pad)
            cb = ttk.Frame(f)
            cb.grid(row=2, column=1, sticky="w", **pad)
            ttk.Button(cb, text=T("Выбрать картинку…"), command=self.choose_character).pack(side="left")
            ttk.Button(cb, text=T("Убрать"), command=self.remove_character).pack(side="left", padx=6)

            sizes = {"compact": T("Компактный"), "medium": T("Средний"), "large": T("Крупный")}
            ttk.Label(cb, text=T("Размер")).pack(side="left", padx=(8, 6))
            size_box = ttk.Combobox(cb, state="readonly", width=12, values=list(sizes.values()))
            size_box.set(sizes.get(self.cfg.get("char_size"), sizes["compact"]))
            size_box.pack(side="left")
            size_box.bind("<<ComboboxSelected>>", lambda _e: self.set_char_size(
                next(k for k, v in sizes.items() if v == size_box.get())))

            box = ttk.LabelFrame(f, text=T("Иконка программы"), padding=(10, 8))
            box.grid(row=3, column=0, columnspan=2, sticky="ew", padx=8, pady=(10, 4))
            self.icon_prev = tk.Label(box, image=self.app64, bd=0, bg=self.t["entry"], width=76, height=76)
            self.icon_prev.grid(row=0, column=0, rowspan=2, padx=(0, 14))
            ttk.Button(box, text=T("Выбрать…"), command=self.choose_app_icon).grid(row=0, column=1, sticky="ew")
            ttk.Button(box, text=T("Сбросить"), command=self.reset_app_icon).grid(
                row=1, column=1, sticky="ew", pady=(6, 0))
            ttk.Label(box, justify="left", style="Hint.TLabel", wraplength=300,
                      text=T("Значок окна, трея и ярлыка в меню Пуск. "
                             "Файл hd2_rpc.exe в Проводнике свою иконку не меняет: она вшита при сборке.")).grid(
                row=2, column=0, columnspan=2, sticky="w", pady=(8, 0))
        mb = ttk.LabelFrame(f, text=T("Режимы"), padding=(10, 8))
        mb.grid(row=4, column=0, columnspan=2, sticky="ew", padx=8, pady=(6, 4))
        ttk.Checkbutton(mb, text=T("Вкладка и режим Helldivers 2"), variable=self.bools["hd2_enabled"]).grid(
            row=0, column=0, sticky="w")
        ttk.Label(mb, style="Hint.TLabel", justify="left", wraplength=340,
                  text=T("Выключено: вкладки «Helldivers 2» и «Экран» скрыты, игру программа не отслеживает. "
                         "Остальное (VRChat, другие игры, «Без игры») работает как раньше. "
                         "Не забудьте «Сохранить».")).grid(row=1, column=0, sticky="w", pady=(6, 0))
        ttk.Button(f, text=T("Закрыть"), command=win.destroy).grid(row=5, column=0, columnspan=2, sticky="e", **pad)

        def closed(event) -> None:
            if event.widget is win:
                self.custom_win = self.theme_box = self.icon_prev = None
        win.bind("<Destroy>", closed)
        place_dialog(win, self.root, dx=80, dy=90, scroll=sf)

    def _load_app_icons(self) -> None:
        """Готовит значки окна: свой (если выбран) или стандартный."""
        custom = appicon.load_custom()
        try:
            if custom is not None:
                self.app48 = tk.PhotoImage(data=base64.b64encode(appicon.to_png_bytes(custom, 48)))
                self.app64 = tk.PhotoImage(data=base64.b64encode(appicon.to_png_bytes(custom, 64)))
                self.app128 = tk.PhotoImage(data=base64.b64encode(appicon.to_png_bytes(custom, 128)))
            else:
                self.app48, self.app128 = self.icon48, self.icon128
                self.app64 = self.icon48
        except (tk.TclError, OSError):
            self.app48, self.app128, self.app64 = self.icon48, self.icon128, self.icon48
        try:    # уменьшенный значок для компактной шапки
            if custom is not None:
                self.app32 = tk.PhotoImage(data=base64.b64encode(appicon.to_png_bytes(custom, 32)))
            else:
                self.app32 = self.icon48.zoom(2).subsample(3) if self.icon48 is not None else None
        except (tk.TclError, OSError):
            self.app32 = self.app48

    def window_title(self) -> str:
        title = self.vars["app_title"].get().strip() or DEFAULT_HEADER[0]
        sub = self.vars["app_subtitle"].get().strip() or DEFAULT_HEADER[1]
        return "%s - %s" % (title, sub)

    def apply_titles(self) -> None:
        """Название в шапке, в заголовке окна и в подсказке значка трея."""
        title = self.vars["app_title"].get().strip() or DEFAULT_HEADER[0]
        sub = self.vars["app_subtitle"].get().strip() or DEFAULT_HEADER[1]
        self.header_title.configure(text=title)
        self.header_sub.configure(text=sub)
        self.root.title(self.window_title())
        if self.tray is not None:
            try:
                self.tray.title = self.window_title()
            except Exception:
                pass

    def reset_titles(self) -> None:
        self.vars["app_title"].set("")
        self.vars["app_subtitle"].set("")

    def apply_app_icon(self) -> None:
        self._load_app_icons()
        if self.app128 is not None:
            try:
                self.root.iconphoto(True, self.app128)
            except tk.TclError:
                pass
        if self.header_icon is not None and self.app32 is not None:
            self.header_icon.configure(image=self.app32)
        if self.icon_prev is not None and self.app64 is not None:
            self.icon_prev.configure(image=self.app64)
        if self.tray is not None:
            try:
                self.tray.icon = tray_image()
            except Exception:
                pass

    def _refresh_shortcut(self) -> None:
        """Если ярлык в меню Пуск уже есть, пересоздаём его с новой иконкой (в фоне)."""
        if not (getattr(sys, "frozen", False) and self.cfg.get("start_menu")):
            return
        icon = appicon.ico_path() if appicon.has_custom() else ""
        threading.Thread(target=create_shortcut, args=(sys.executable,),
                         kwargs={"icon": icon}, daemon=True).start()

    def choose_app_icon(self) -> None:
        path = filedialog.askopenfilename(
            title=T("Иконка программы"),
            filetypes=[(T("Изображения"), "*.png *.jpg *.jpeg *.webp *.bmp *.gif *.ico"), (T("Все файлы"), "*.*")])
        if not path:
            return
        try:
            appicon.set_custom(path)
        except Exception as e:
            messagebox.showerror(APP_TITLE, T("Не удалось открыть картинку:\n%s") % e)
            return
        self.apply_app_icon()
        self._refresh_shortcut()
        self.log(T("Иконка программы обновлена"))

    def reset_app_icon(self) -> None:
        appicon.clear_custom()
        self.apply_app_icon()
        self._refresh_shortcut()
        self.log(T("Иконка программы сброшена"))

    # ----- картинка персонажа -----
    def _char_limits(self):
        """Сколько места можно отдать картинке персонажа: окно растёт вместе с ней, но не выходит за экран."""
        self.root.update_idletasks()
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        rest_w = self.main.winfo_reqwidth() + self.side.winfo_reqwidth() + 24     # окно без картинки + рамки
        widest, taller = CHAR_SIZES.get(self.cfg.get("char_size"), CHAR_SIZES["compact"])
        max_w = max(min(widest, sw - rest_w - 40), 160)
        fit = sh - 90 - self.header.winfo_reqheight() - 4 - 30
        # компактный не растягивает окно по высоте, крупный занимает всю высоту экрана
        max_h = max(min(fit, round((self.main.winfo_reqheight() - 20) * taller)), 200)
        return max_w, max_h

    def load_character(self) -> None:
        try:
            if HAVE_PIL:
                im = Image.open(character_path()).convert("RGBA")
                mw, mh = self._char_limits()
                k = min(mw / im.width, mh / im.height)       # вписываем по ширине и высоте (и растягиваем маленькую)
                im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
                self.char_source = im
                self.char_img = self._flat_photo(im)
            else:
                self.char_img = tk.PhotoImage(file=character_path())
            self.char_lbl.configure(image=self.char_img)
            self.char_lbl.pack(padx=(14, 0), pady=10)
            if not self.cfg.get("mini_mode"):
                self.left.grid()
        except (tk.TclError, OSError):
            self.char_img = None
            self.char_lbl.pack_forget()
            self.left.grid_remove()        # пустая колонка не должна занимать место

    def set_char_size(self, size: str) -> None:
        self.set_program_option("char_size", size)
        if not self.cfg.get("mini_mode"):
            self.load_character()
            self._refit_window()

    def _flat_photo(self, im):
        """Картинка сразу на фоне темы: полупрозрачную Windows перерисовывает заметно медленнее."""
        flat = Image.new("RGB", im.size, self.t["bg"])
        flat.paste(im, (0, 0), im)
        buf = io.BytesIO()
        flat.save(buf, "PNG", compress_level=1)
        return tk.PhotoImage(data=base64.b64encode(buf.getvalue()))

    def recolor_character(self) -> None:
        if HAVE_PIL and self.char_img is not None and self.char_source is not None:
            self.char_img = self._flat_photo(self.char_source)
            self.char_lbl.configure(image=self.char_img)

    def _refit_window(self) -> None:
        """Окно подстраивается под размер картинки."""
        x, y = self.root.winfo_x(), self.root.winfo_y()
        self.log_frame.grid()
        self.root.geometry("")
        self._place_window()
        self.root.update_idletasks()
        w, h = self.root.winfo_reqwidth(), self.root.winfo_reqheight()
        x = min(max(x, 0), max(self.root.winfo_screenwidth() - w, 0))     # окно остаётся на месте, если помещается
        y = min(max(y, 0), max(self.root.winfo_screenheight() - h - 60, 0))
        self.root.geometry("+%d+%d" % (x, y))

    def choose_character(self) -> None:
        path = filedialog.askopenfilename(
            title=T("Картинка персонажа"),
            filetypes=[(T("Изображения"), "*.png *.jpg *.jpeg *.webp *.bmp *.gif"), (T("Все файлы"), "*.*")])
        if not path:
            return
        try:
            im = Image.open(path).convert("RGBA")
            im.thumbnail(CHAR_STORE, Image.LANCZOS)
            im.save(character_path(), "PNG")
        except Exception as e:
            messagebox.showerror(APP_TITLE, T("Не удалось открыть картинку:\n%s") % e)
            return
        self.load_character()
        self._refit_window()
        self.log(T("Картинка персонажа обновлена"))

    def remove_character(self) -> None:
        try:
            os.remove(character_path())
        except OSError:
            pass
        self.load_character()
        self._refit_window()
