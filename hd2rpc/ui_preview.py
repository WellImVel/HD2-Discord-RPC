"""Предпросмотр статуса в стиле карточки Discord."""
from .uicommon import *  # noqa: F401,F403


class PreviewMixin:
    """Подмешивается в App (hd2rpc/gui.py)."""

    # ----- предпросмотр -----
    def _build_preview(self, parent) -> None:
        self.pv_frame = ttk.LabelFrame(parent, text=T("Предпросмотр: так увидят другие"))
        self.pv_frame.pack(fill="x")
        card = self.pv_card = tk.Frame(self.pv_frame, bd=0, highlightthickness=1)
        card.pack(fill="x", padx=8, pady=8)
        self.pv_spacer = tk.Frame(card, width=340, height=1, bd=0)   # минимальная ширина карточки
        self.pv_spacer.pack()
        self.pv_head = tk.Label(card, text=T("Играет в"), anchor="w", font=("Segoe UI Semibold", 9))
        self.pv_head.pack(fill="x", padx=12, pady=(10, 8))
        self.pv_row = tk.Frame(card, bd=0)
        self.pv_row.pack(fill="x", padx=12)
        self.pv_img = tk.Canvas(self.pv_row, width=72, height=72, bd=0, highlightthickness=0)
        self.pv_img.pack(side="left", anchor="n")
        self.pv_col = tk.Frame(self.pv_row, bd=0)
        self.pv_col.pack(side="left", fill="x", expand=True, padx=(10, 0))
        self.pv_name = tk.Label(self.pv_col, anchor="w", justify="left", wraplength=214,
                                font=("Segoe UI Semibold", 11))
        self.pv_details = tk.Label(self.pv_col, anchor="w", justify="left", wraplength=214,
                                   font=("Segoe UI", 10))
        self.pv_state = tk.Label(self.pv_col, anchor="w", justify="left", wraplength=214,
                                 font=("Segoe UI", 10))
        self.pv_time = tk.Label(self.pv_col, anchor="w", font=("Segoe UI Semibold", 10))
        self.pv_btns = tk.Frame(card, bd=0)
        self.pv_btns.pack(fill="x", padx=12, pady=(10, 0))
        self.pv_btn_labels = [tk.Label(self.pv_btns, width=30, pady=6, bd=0, font=("Segoe UI Semibold", 10))
                              for _ in range(2)]
        self.pv_warn = tk.Label(card, anchor="w", justify="left", wraplength=310,
                                font=("Segoe UI", 8))
        self.pv_hint = tk.Label(card, anchor="w", justify="left", wraplength=310,
                                font=("Segoe UI", 8),
                                text=T("Кнопки видят только другие люди: в своём профиле вы их не увидите."))
        self.pv_hint.pack(fill="x", padx=12, pady=(10, 10))
        # как показать карточку: профиль целиком, строка в списке друзей или так, как видите вы сами
        self.vars["preview_mode"] = tk.StringVar(value=self.cfg.get("preview_mode") or "card")
        modes = ttk.Frame(self.pv_frame)
        modes.pack(fill="x", padx=8, pady=(0, 6))
        for value, text in (("card", T("Карточка")), ("list", T("Список друзей")), ("self", T("Как у вас"))):
            ttk.Radiobutton(modes, text=text, value=value, variable=self.vars["preview_mode"]).pack(side="left", padx=(0, 10))
        self.cover_photo = None         # настоящая обложка игры (если нашли)
        self.pv_t0 = time.time()
        self.pv_start = self.pv_t0      # с какого момента считать время в предпросмотре
        self.sent_start = {}            # prefix -> время старта, которое реально отправлено в Discord
        self.asset_bytes = {}           # (id приложения, ключ) -> PNG из Discord (None = нет такой картинки)
        self.asset_ids_cache = {}       # id приложения -> {ключ: id файла}
        self.asset_pending = set()
        self.asset_photos = {}
        self.pv_timer = False
        self.pv_prefix = ""
        self._tick_preview()

    def current_cfg(self) -> dict:
        """Настройки так, как они сейчас в полях окна (ещё не обязательно сохранённые)."""
        cfg = dict(self.cfg)
        for key, var in self.vars.items():
            cfg[key] = var.get().strip()
        for key, var in self.bools.items():
            cfg[key] = var.get()
        if hasattr(self, "other_text"):
            cfg["other_games"] = self.other_text.get("1.0", "end").strip()
            cfg["other_ignore"] = self.ignore_text.get("1.0", "end").strip()
        for key, default in (("party_current", 1), ("party_max", 4)):
            try:
                cfg[key] = int(self.vars[key].get())
            except (ValueError, KeyError):
                cfg[key] = default
        if cfg.get("party_auto") and self.detected_party:
            cfg["party_current"] = self.detected_party
            cfg["party_max"] = max(cfg["party_max"], self.detected_party)
        return cfg

    @staticmethod
    def _fmt_elapsed(sec: int) -> str:
        h, rem = divmod(max(sec, 0), 3600)
        m, s = divmod(rem, 60)
        return "%d:%02d:%02d" % (h, m, s) if h else "%d:%02d" % (m, s)     # как в Discord

    def _tick_preview(self) -> None:
        if self.pv_timer:
            self.pv_time.configure(text="\U0001F3AE " + self._fmt_elapsed(int(time.time() - self.pv_start)))
        self.root.after(1000, self._tick_preview)

    def refresh_preview(self) -> None:
        if not hasattr(self, "pv_card"):
            return
        t = self.t
        nb = getattr(self, "nb", None)
        if nb is not None:
            try:                                # на остальных вкладках оставляем прошлый профиль
                self.pv_prefix = self.tab_prefix.get(nb.select(), self.pv_prefix)
            except tk.TclError:
                pass
        if self.pv_prefix == "" and not self.bools["hd2_enabled"].get():
            self.pv_prefix = "idle_"
        prefix = self.pv_prefix
        cfg = self.current_cfg()
        ctx = None
        sample = False
        if prefix == "":
            ctx = {"place": None, "missions": 0}
            if self.detected_ctx and self.status_state[0]:
                ctx["place"], ctx["missions"] = self.detected_ctx
            elif cfg.get("place_auto") or cfg.get("mission_counter"):
                ctx = {"place": "mission", "missions": 3}      # пример для показа
                sample = True
        if prefix == "other_":
            sample = False
            ctx = {"cover": self.detected_cover if self.detected_other else "",
                   "game": self.detected_other
                   or (parse_manual(cfg.get("other_games", "")) or {"": "Elden Ring"}).popitem()[1]}
        self.pv_start = self.sent_start.get(prefix) or self.pv_t0   # то же время, что ушло в Discord
        if prefix == "vrc_":
            running = self.detected_other == "VRChat"
            snap = self.detected_vrc if running else self.VRC_SAMPLE
            sample = not running
            if running and snap and cfg.get("vrc_media") and not is_hidden(cfg, snap):
                media = media_for(snap)
                if media:
                    snap = dict(snap, media=media)
            elif sample and cfg.get("vrc_media"):
                snap = dict(snap, media={"kind": "watch", "title": T("Название видео"), "author": "",
                                         "thumb": "", "host": "youtube.com"})
            if running and snap and cfg.get("vrc_world_image") and not is_hidden(cfg, snap):
                info = vrcapi.client().cached(snap["world_id"])        # максимум игроков из аккаунта VRChat
                if info:
                    snap = dict(snap, capacity=info["capacity"], world_name=snap["world_name"] or info["name"])
            args = vrchat_args(cfg, snap, int(self.pv_start), self.detected_cover if running else "",
                               self.detected_platform if running else "Desktop")
            if args.get("start") and snap is not None and snap.get("since"):
                self.pv_start = args["start"]
        else:
            args = presence_args(cfg, prefix, int(self.pv_start), ctx)  # ровно то, что уйдёт в Discord
        head = {"watching": T("Смотрит"), "listening": T("Слушает")}.get(args.get("activity_type"))
        mode = self.vars["preview_mode"].get() if "preview_mode" in self.vars else "card"
        if mode not in ("card", "list", "self"):
            mode = "card"
        compact = mode == "list"
        if mode in ("list", "self"):
            args = dict(args)
            args.pop("buttons", None)           # в списке кнопок нет, а в своём профиле вы их не видите
        self.pv_head.configure(text=head or T("Играет в"))
        self.pv_head.pack_forget()
        if not compact:
            self.pv_head.pack(fill="x", padx=12, pady=(10, 8), before=self.pv_row)
        self.pv_hint.configure(text={"card": T("Кнопки видят только другие люди: в своём профиле вы их не увидите."),
                                     "list": T("Так статус выглядит в списке участников сервера и в личных сообщениях."),
                                     "self": T("Так выглядит у вас: кнопок нет, их видят только другие.")}[mode])
        name_text = args.get("name") or T("(имя вашего приложения)")

        # цвета: карточка Discord всегда тёмная, независимо от темы программы
        dc = self.DISCORD
        for w in (self.pv_card, self.pv_spacer, self.pv_row, self.pv_col, self.pv_btns, self.pv_head,
                  self.pv_name, self.pv_details, self.pv_state, self.pv_time, self.pv_warn, self.pv_hint,
                  self.pv_img):
            w.configure(bg=dc["card"])
        self.pv_card.configure(highlightbackground=dc["line"], highlightcolor=dc["line"])
        self.pv_head.configure(fg=dc["text"])
        self.pv_name.configure(fg=dc["text"])
        self.pv_details.configure(fg=dc["sub"])
        self.pv_state.configure(fg=dc["sub"])
        self.pv_time.configure(fg=dc["green"])
        self.pv_warn.configure(fg=t["accent2"])
        self.pv_hint.configure(fg=dc["sub"])

        # картинки: настоящие из вашего приложения Discord (по ключу), у других игр ещё и обложка
        c = self.pv_img
        size = 40 if compact else 72            # в списке друзей картинка мельче
        mid = size // 2
        c.configure(width=size, height=size)
        c.delete("all")
        c.create_rectangle(0, 0, size, size, fill=dc["art"], outline=dc["line"])
        cid = (cfg.get("client_id") or "").strip()
        large = args.get("large_image") or ""
        photo = None
        if large.startswith("http"):
            photo = self.cover_photo if prefix in ("other_", "vrc_") else None
            if photo is not None and compact:
                photo = self._small_cover(photo)
        elif large:
            photo = self._asset_photo(cid, large, size, False)
        if photo is not None:
            c.create_image(mid, mid, image=photo)
        elif large and self.icon48 is not None and not large.startswith("http"):
            c.create_image(mid, mid, image=self.icon48)      # пока картинка грузится или ключа нет в Discord
        else:
            c.create_text(mid, mid, text=T("нет\nкартинки") if not compact else "", fill=dc["sub"],
                          font=("Segoe UI", 8), justify="center")
        small = args.get("small_image") or ""
        if small and not compact:
            c.create_oval(46, 46, 72, 72, fill=dc["card"], outline=dc["card"])
            sp = self._asset_photo(cid, small, 22, True) if not small.startswith("http") else None
            if sp is not None:
                c.create_image(59, 59, image=sp)
            else:
                c.create_oval(48, 48, 70, 70, fill=t["accent"], outline=dc["card"])

        # тексты
        state = args.get("state") or ""
        if args.get("party_size"):
            state = (state + " " if state else "") + T("(%d из %d)") % tuple(args["party_size"])
        self.pv_timer = "start" in args
        for lbl in (self.pv_name, self.pv_details, self.pv_state, self.pv_time):
            lbl.pack_forget()
        clip = (lambda x: x if len(x) <= 34 else x[:33].rstrip() + "…") if compact else (lambda x: x)
        for lbl, text in ((self.pv_name, clip(name_text)), (self.pv_details, clip(args.get("details") or "")),
                          (self.pv_state, clip(state)),
                          (self.pv_time, "\U0001F3AE " + self._fmt_elapsed(int(time.time() - self.pv_start))
                           if self.pv_timer else "")):
            if text:
                lbl.configure(text=text)
                lbl.pack(fill="x")

        # кнопки
        for lbl in self.pv_btn_labels:
            lbl.pack_forget()
        for lbl, b in zip(self.pv_btn_labels, args.get("buttons", [])):
            lbl.configure(text=b["label"], bg=dc["button"], fg=dc["text"])
            lbl.pack(fill="x", pady=2)

        # подсказки, почему что-то не покажется
        notes = []
        if prefix == "idle_" and not cfg.get("idle_enabled"):
            notes.append(T("Профиль выключен: без игры статуса не будет."))
        if sample and prefix == "vrc_":
            notes.append(T("Пример: когда запустите VRChat, здесь будет ваш настоящий мир."))
        elif sample:
            notes.append(T("Здесь показан пример «в миссии, 3 миссии»: в игре всё определится по экрану."))
        for i in (1, 2) if prefix != "vrc_" else ():
            label, url = cfg.get("%sb%d_label" % (prefix, i)), cfg.get("%sb%d_url" % (prefix, i))
            if bool(label) != bool(url):
                notes.append(T("Кнопка %d не покажется: нужны и текст, и ссылка.") % i)
            elif url and not url.startswith(("http://", "https://")):
                notes.append(T("Кнопка %d: ссылка должна начинаться с http:// или https://.") % i)
        if not cfg.get(prefix + "show_buttons") and any(
                cfg.get("%sb%d_label" % (prefix, i)) and cfg.get("%sb%d_url" % (prefix, i))
                for i in (1, 2)):
            notes.append(T("Кнопки выключены галочкой «Показывать кнопки»."))
        self.pv_warn.pack_forget()
        if notes:
            self.pv_warn.configure(text="\n".join(notes))
            self.pv_warn.pack(fill="x", padx=12, pady=(6, 0), before=self.pv_hint)

    def _small_cover(self, photo):
        """Обложка вдвое меньше для строки в списке друзей (сохраняется, чтобы не пересоздавать каждый раз)."""
        cache = getattr(self, "_small_cover_cache", None)
        if cache is None or cache[0] is not photo:
            try:
                cache = self._small_cover_cache = (photo, photo.subsample(2, 2))
            except tk.TclError:
                return None
        return cache[1]

    VRC_SAMPLE = {"world_id": "wrld_sample", "instance_id": "12345~region(eu)", "world_name": "The Black Cat",
                  "type": "Public", "number": "12345", "region": "EU", "public": True, "players": 12,
                  "since": None}

    DISCORD = {"card": "#1e1f22", "line": "#2e2f34", "text": "#f2f3f5", "sub": "#b5bac1",
               "green": "#23a559", "button": "#4e5058", "art": "#2b2d31"}
