"""Вкладка «Другие игры»: список программ, обложки Steam, каталог Discord."""
from .uicommon import *  # noqa: F401,F403


class OtherTabMixin:
    """Подмешивается в App (hd2rpc/gui.py)."""

    def _other_tab(self, parent):
        """Любая игра, кроме Helldivers 2: название берётся из процесса."""
        pad = {"padx": 6, "pady": 2}
        f = ttk.Frame(parent, padding=(6, 4))
        f.columnconfigure(1, weight=1)
        self._check(f, "other_enabled", T("Показывать другие игры (когда Helldivers 2 не запущена)"), 0)
        self._check(f, "other_known", T("Узнавать игры по каталогу Discord"), 1)
        row = ttk.Frame(f)
        row.grid(row=2, column=0, columnspan=2, sticky="w", **pad)
        ttk.Button(row, text=T("Скачать / обновить каталог"), command=self.download_games).pack(side="left")
        ttk.Button(row, text=T("Свои тексты для игры…"), command=self.show_game_texts_dialog).pack(
            side="left", padx=(8, 0))
        self.games_info = ttk.Label(row, text="", style="Sub.TLabel")
        self.games_info.pack(side="left", padx=8)
        lists = ttk.Frame(f)
        lists.grid(row=3, column=0, columnspan=2, sticky="ew", **pad)
        lists.columnconfigure(0, weight=1)
        lists.columnconfigure(1, weight=1)
        for col, (kind, label) in enumerate((("manual", T("Свой список")),
                                             ("ignore", T("Не считать играми")))):
            head = ttk.Frame(lists)
            head.grid(row=0, column=col, sticky="ew", padx=(8 if col else 0, 0))
            ttk.Label(head, text=label).pack(side="left")
            ttk.Button(head, text=T("Выбрать…"), command=lambda k=kind: self.pick_programs(k)).pack(
                side="right")
        self.other_text = tk.Text(lists, height=3, width=30, wrap="none", relief="flat", bd=0,
                                  font=("Consolas", 9))
        self.other_text.grid(row=1, column=0, sticky="ew")
        self.other_text.insert("1.0", self.cfg.get("other_games", ""))
        self.other_text.bind("<KeyRelease>", lambda _e: self.refresh_preview())
        self.ignore_text = tk.Text(lists, height=3, width=30, wrap="none", relief="flat", bd=0,
                                   font=("Consolas", 9))
        self.ignore_text.grid(row=1, column=1, sticky="ew", padx=(8, 0))
        self.ignore_text.insert("1.0", self.cfg.get("other_ignore", ""))
        self._entry(f, "other_details", T("Первая строка ({game} = игра)"), 5, width=36)
        self._entry(f, "other_state", T("Вторая строка"), 6, width=36)
        ttk.Label(f, text=T("Большая картинка: ключ | подсказка")).grid(row=7, column=0, sticky="w", **pad)
        imgrow = ttk.Frame(f)
        imgrow.grid(row=7, column=1, sticky="w")
        for col, key in enumerate(("other_large_image", "other_large_text")):
            self.vars[key] = tk.StringVar(value=str(self.cfg.get(key, "")))
            ttk.Entry(imgrow, textvariable=self.vars[key], width=17).grid(row=0, column=col, padx=6)
        self._check_at(f, "other_show_timer", T("Показывать время игры"), 8, 0)
        self._check_at(f, "other_cover", T("Брать обложку игры (Steam)"), 8, 1)
        self._check(f, "other_auto", T("Угадывать игры по папкам Steam / Epic / GOG, если их нет в каталоге"), 9)
        self._refresh_games_info()
        return f

    def pick_programs(self, kind: str) -> None:
        """Окно выбора программ: игровые сервисы, запущенные сейчас (как в диспетчере задач), Unity,
        а также любой exe или папка по выбору человека."""
        dlg = tk.Toplevel(self.root)
        dlg.title(T("Выбор программ"))
        dlg.configure(bg=self.t["bg"])
        dlg.transient(self.root)
        dlg.geometry("+%d+%d" % (self.root.winfo_rootx() + 40, self.root.winfo_rooty() + 40))
        top = ttk.Frame(dlg, padding=8)
        top.pack(fill="both", expand=True)
        ttk.Label(top, text=T("Выберите программы (Ctrl или Shift для нескольких):")).grid(
            row=0, column=0, columnspan=3, sticky="w")
        flt = tk.StringVar()
        ttk.Entry(top, textvariable=flt).grid(row=1, column=0, sticky="ew", pady=4)
        views = {T("Всё"): None, T("Игровые сервисы"): ("Steam", "Epic", "GOG"),
                 T("Запущенные сейчас"): "running", T("Unity"): ("Unity",)}
        view = tk.StringVar(value=T("Всё"))
        ttk.Combobox(top, state="readonly", width=20, values=list(views), textvariable=view).grid(
            row=1, column=1, padx=6)
        all_procs = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text=T("Все процессы"), variable=all_procs).grid(row=1, column=2)
        top.columnconfigure(0, weight=1)
        tv = ttk.Treeview(top, columns=("exe", "src", "run"), selectmode="extended", height=11)
        tv.heading("#0", text=T("Название"))
        tv.heading("exe", text=T("Файл exe"))
        tv.heading("src", text=T("Источник"))
        tv.heading("run", text=T("Сейчас"))
        tv.column("#0", width=260)
        tv.column("exe", width=170)
        tv.column("src", width=80, anchor="center")
        tv.column("run", width=80, anchor="center")
        sb = ttk.Scrollbar(top, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.grid(row=2, column=0, columnspan=2, sticky="nsew")
        sb.grid(row=2, column=2, sticky="nsw")
        top.rowconfigure(2, weight=1)
        ttk.Label(top, style="Sub.TLabel", wraplength=600, justify="left",
                  text=T("Unity: собранные игры берут название из папки «…_Data», а проекты и окно редактора "
                         "идут как unity.exe с названием проекта (для всех окон Unity действует одно название)."
                         )).grid(row=3, column=0, columnspan=3, sticky="w", pady=(4, 0))
        empty = ttk.Label(top, style="Warn.TLabel", wraplength=600, justify="left")
        empty.grid(row=4, column=0, columnspan=3, sticky="w")
        labels = {"window": T("Окно"), "process": T("Процесс"), "file": T("Файл")}
        shown, extra, items = {}, [], []

        def load(*_a) -> None:
            items[:] = list(extra)
            have = {it["exe"] for it in extra}
            items.extend(it for it in list_programs(all_procs=all_procs.get()) if it.get("exe") not in have)
            fill()

        def fill(*_a, select=()) -> None:
            tv.delete(*tv.get_children())
            shown.clear()
            q = flt.get().strip().lower()
            want = views.get(view.get())
            for it in items:
                if q and q not in it["name"].lower() and q not in (it.get("exe") or ""):
                    continue
                if want == "running" and not it.get("running"):
                    continue
                if isinstance(want, tuple) and it.get("source") not in want:
                    continue
                iid = tv.insert("", "end", text=it["name"], values=(
                    it.get("exe") or "", labels.get(it.get("source"), it.get("source") or ""),
                    T("запущено") if it.get("running") else ""))
                shown[iid] = it
                if any(it is s for s in select):
                    tv.selection_add(iid)
            empty.configure(text=T("Проекты Unity не найдены. Откройте проект в редакторе (он появится в «Запущенные сейчас») "
                                   "или нажмите «Папка игры или проекта…» и выберите папку проекта или папку, где проекты лежат.")
                            if want == ("Unity",) and not shown else "")
            if select:
                sel = tv.selection()
                if sel:
                    tv.see(sel[0])

        def add_items(new: list) -> None:
            fresh = [it for it in new if it.get("exe")]
            if not fresh:
                self.log(T("В выбранном месте не нашёл подходящих программ"))
                return
            for it in fresh:
                extra[:] = [e for e in extra if e["exe"] != it["exe"]] + [it]
            view.set(T("Всё"))
            flt.set("")
            taken = {e["exe"] for e in extra}
            items[:] = list(extra) + [x for x in items if x not in extra and x.get("exe") not in taken]
            fill(select=fresh)

        def add_file() -> None:
            paths = filedialog.askopenfilenames(parent=dlg, title=T("Выберите программу"),
                                                filetypes=[(T("Программы"), "*.exe"), (T("Все файлы"), "*.*")])
            add_items([item_from_exe(pth) for pth in paths])

        def add_folder() -> None:
            folder = filedialog.askdirectory(parent=dlg, title=T("Папка игры или проекта Unity"))
            if folder:
                add_items(items_from_folder(folder))

        def ok() -> None:
            chosen = [shown[i] for i in tv.selection() if i in shown]
            dlg.destroy()
            self._apply_picked(kind, chosen)

        flt.trace_add("write", fill)
        view.trace_add("write", fill)
        all_procs.trace_add("write", load)
        load()
        bar = ttk.Frame(dlg, padding=(8, 0, 8, 8))
        bar.pack(fill="x")
        ttk.Button(bar, text=T("Добавить выбранные"), command=ok, style="Accent.TButton").pack(side="left")
        ttk.Button(bar, text=T("Файл .exe…"), command=add_file).pack(side="left", padx=(8, 0))
        ttk.Button(bar, text=T("Папка игры или проекта…"), command=add_folder).pack(side="left", padx=(8, 0))
        ttk.Button(bar, text=T("Обновить"), command=load).pack(side="left", padx=(8, 0))
        ttk.Button(bar, text=T("Отмена"), command=dlg.destroy).pack(side="left", padx=(8, 0))
        if not items:
            ttk.Label(bar, text=T("Ничего не найдено"), style="Warn.TLabel").pack(side="left", padx=8)
        self.picker = {"tree": tv, "shown": shown, "view": view, "views": views, "filter": flt,
                       "all": all_procs, "add_items": add_items, "ok": ok, "items": items, "dialog": dlg}
        dlg.grab_set()

    def _apply_picked(self, kind: str, chosen: list) -> None:
        box = self.ignore_text if kind == "ignore" else self.other_text
        have = {ln.strip().lower() for ln in box.get("1.0", "end").splitlines()}
        lines = []
        for it in chosen:
            if kind == "ignore":
                # и название, и exe: названия в каталоге Discord пишутся иначе, чем в Steam
                for extra in ([it["name"], exe_for(it)] if exe_for(it) else [it["name"]]):
                    if extra.lower() not in have:
                        lines.append(extra)
                        have.add(extra.lower())
                continue
            else:
                exe = exe_for(it)
                if not exe:
                    self.log(T("Не нашёл exe для «%s», впишите вручную") % it["name"])
                    continue
                # редактор Unity: название проекта берётся из заголовка окна и меняется вместе с проектом
                line = "unity.exe = *" if exe == "unity.exe" else "%s = %s" % (exe, it["name"])
            if line.lower() not in have:
                lines.append(line)
                have.add(line.lower())
        if lines:
            text = box.get("1.0", "end").rstrip("\n")
            box.delete("1.0", "end")
            box.insert("1.0", (text + "\n" if text else "") + "\n".join(lines))
            self.refresh_preview()
            self.save()             # выбранное должно сработать сразу, без отдельного нажатия «Сохранить»

    def _asset_photo(self, cid: str, key: str, size: int, circle: bool):
        """Картинка по ключу из приложения Discord для предпросмотра (грузится в фоне, пока None)."""
        if not cid.isdigit() or not HAVE_PIL:
            return None
        k = (cid, key)
        if k in self.asset_bytes:
            data = self.asset_bytes[k]
            if not data:
                return None
            pk = (cid, key, size, circle)
            if pk not in self.asset_photos:
                try:
                    im = Image.open(io.BytesIO(data)).convert("RGBA")
                    w, h = im.size
                    side = min(w, h)
                    im = im.crop(((w - side) // 2, (h - side) // 2, (w + side) // 2, (h + side) // 2))
                    im = im.resize((size, size), Image.LANCZOS)
                    if circle:
                        mask = Image.new("L", (size * 4, size * 4), 0)
                        ImageDraw.Draw(mask).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
                        im.putalpha(mask.resize((size, size), Image.LANCZOS))
                    buf = io.BytesIO()
                    im.save(buf, "PNG")
                    self.asset_photos[pk] = tk.PhotoImage(data=base64.b64encode(buf.getvalue()))
                except Exception:
                    self.asset_photos[pk] = None
            return self.asset_photos[pk]
        if k not in self.asset_pending:
            self.asset_pending.add(k)

            def work() -> None:
                data = None
                try:
                    ids = self.asset_ids_cache.get(cid)
                    if ids is None:
                        ids = self.asset_ids_cache[cid] = asset_ids(cid)
                    data = fetch_asset(cid, key, ids)
                except Exception:
                    data = None
                self.events.put(("assetimg", cid, key, data))

            threading.Thread(target=work, daemon=True).start()
        return None

    def _load_cover(self, url: str) -> None:
        """Качает обложку в фоне для предпросмотра."""
        self.cover_photo = None
        if not url or not HAVE_PIL:
            self.refresh_preview()
            return

        def work() -> None:
            try:
                self.events.put(("coverimg", download_image(url)))
            except Exception:
                self.events.put(("coverimg", b""))

        threading.Thread(target=work, daemon=True).start()

    def _set_cover_image(self, data: bytes) -> None:
        self.cover_photo = None
        if data and HAVE_PIL:
            try:
                im = Image.open(io.BytesIO(data)).convert("RGB")
                w, h = im.size
                side = min(w, h)                                    # по центру, как обрежет Discord
                im = im.crop(((w - side) // 2, (h - side) // 2, (w + side) // 2, (h + side) // 2))
                im = im.resize((72, 72), Image.LANCZOS)
                buf = io.BytesIO()
                im.save(buf, "PNG")
                self.cover_photo = tk.PhotoImage(data=base64.b64encode(buf.getvalue()))
            except Exception:
                self.cover_photo = None
        self.refresh_preview()

    def _refresh_games_info(self) -> None:
        n = len(load_known())
        self.games_info.configure(text=(T("В каталоге: %d программ") % n) if n else T("Каталог не скачан"))

    def download_games(self) -> None:
        self.games_info.configure(text=T("Скачиваю..."))

        def work() -> None:
            try:
                n = download_known()
                self.events.put(("games", n, None))
            except Exception as e:
                self.events.put(("games", 0, str(e)))

        threading.Thread(target=work, daemon=True).start()
