"""Тема окна: применение цветов ко всем виджетам."""
from .uicommon import *  # noqa: F401,F403
from . import widgetstyle


class ThemeMixin:
    """Подмешивается в App (gui.py)."""

    # ----- тема -----
    def _on_theme_selected(self, _event=None) -> None:
        if self.theme_box is None:
            return
        key = {T(t["name"]): k for k, t in THEMES.items()}.get(self.theme_box.get())
        if key:
            self.apply_theme(key)

    def apply_theme(self, key: str) -> None:
        t = THEMES.get(key, THEMES["gold"])
        self.t, self.theme_key = t, key if key in THEMES else "gold"
        st = self.style
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        self.root.configure(bg=t["bg"])
        st.configure(".", background=t["bg"], foreground=t["fg"], fieldbackground=t["entry"],
                     bordercolor=t["border"], lightcolor=t["border"], darkcolor=t["border"],
                     troughcolor=t["entry"], focuscolor=t["accent"], insertcolor=t["fg"],
                     font=("Segoe UI", 10))
        st.configure("TFrame", background=t["bg"])
        st.configure("TLabel", background=t["bg"], foreground=t["fg"])
        st.configure("Title.TLabel", background=t["bg"], foreground=t["accent"],
                     font=("Segoe UI Semibold", 13))
        st.configure("Sub.TLabel", background=t["bg"], foreground=t["muted"])
        st.configure("Warn.TLabel", background=t["bg"], foreground=t["accent2"])
        st.configure("Hint.TLabel", background=t["bg"], foreground=t["muted"], font=("Segoe UI", 8))
        st.configure("TLabelframe", background=t["bg"], bordercolor=t["border"])
        st.configure("TLabelframe.Label", background=t["bg"], foreground=t["accent"],
                     font=("Segoe UI Semibold", 10))
        st.configure("TCheckbutton", background=t["bg"], foreground=t["fg"],
                     indicatorbackground=t["entry"], indicatorforeground=t["accent"])
        st.map("TCheckbutton", background=[("active", t["bg"])],
               foreground=[("active", t["accent"])],
               indicatorbackground=[("pressed", t["border"]), ("active", t["entry"])])
        st.configure("TNotebook", background=t["bg"], bordercolor=t["border"],
                     lightcolor=t["border"], darkcolor=t["border"])
        widgetstyle.apply(self.root, st, self.theme_key, t)        # скруглённые кнопки и вкладки
        self.recolor_character()
        st.configure("TSpinbox", fieldbackground=t["entry"], foreground=t["fg"],
                     background=t["btn"], arrowcolor=t["accent"], bordercolor=t["border"],
                     insertcolor=t["fg"])
        st.configure("TEntry", fieldbackground=t["entry"], foreground=t["fg"],
                     insertcolor=t["fg"], bordercolor=t["border"])
        st.map("TEntry", fieldbackground=[("readonly", t["entry"])],
               bordercolor=[("focus", t["accent"])])
        st.configure("TCombobox", fieldbackground=t["entry"], background=t["btn"],
                     foreground=t["fg"], arrowcolor=t["accent"], bordercolor=t["border"],
                     selectbackground=t["entry"], selectforeground=t["fg"])
        st.map("TCombobox", fieldbackground=[("readonly", t["entry"])],
               foreground=[("readonly", t["fg"])], bordercolor=[("focus", t["accent"])])
        st.configure("Treeview", background=t["entry"], fieldbackground=t["entry"], foreground=t["fg"],
                     bordercolor=t["border"], lightcolor=t["border"], darkcolor=t["border"],
                     rowheight=24, borderwidth=1)
        st.map("Treeview", background=[("selected", t["accent"])], foreground=[("selected", t["accent_fg"])])
        st.configure("Treeview.Heading", background=t["btn"], foreground=t["accent"], relief="flat",
                     bordercolor=t["border"], padding=(6, 4), font=("Segoe UI Semibold", 9))
        st.map("Treeview.Heading", background=[("active", t["border"])])
        st.configure("Vertical.TScrollbar", background=t["btn"], troughcolor=t["bg"], bordercolor=t["border"],
                     arrowcolor=t["accent"], lightcolor=t["btn"], darkcolor=t["btn"])
        st.map("Vertical.TScrollbar", background=[("active", t["border"])])
        self.root.option_add("*TCombobox*Listbox.background", t["entry"])
        self.root.option_add("*TCombobox*Listbox.foreground", t["fg"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", t["accent"])
        self.root.option_add("*TCombobox*Listbox.selectForeground", t["accent_fg"])

        self.stripe.configure(bg=t["bg"])
        self.stripe_a.configure(bg=t["accent"])
        self.stripe_b.configure(bg=t["accent2"])
        if self.header_icon is not None:
            self.header_icon.configure(bg=t["bg"])
        self.char_lbl.configure(bg=t["bg"])
        self.log_box.configure(bg=t["log_bg"], fg=t["fg"], insertbackground=t["fg"],
                               highlightthickness=1, highlightbackground=t["border"],
                               highlightcolor=t["border"])
        for box in (getattr(self, "other_text", None), getattr(self, "ignore_text", None)):
            if box is not None:
                self._style_text(box)
        self.game_lbl.configure(bg=t["bg"])
        self.discord_lbl.configure(bg=t["bg"])
        self.party_lbl.configure(bg=t["bg"], fg=t["muted"])
        self.refresh_status()
        self.refresh_preview()
        if self.theme_box is not None and self.theme_box.get() != T(t["name"]):
            self.theme_box.set(T(t["name"]))
        if self.custom_win is not None:
            self.custom_win.configure(bg=t["bg"])
            if getattr(self, "custom_scroll", None) is not None:
                self.custom_scroll.canvas.configure(bg=t["bg"])
            if self.icon_prev is not None:
                self.icon_prev.configure(bg=t["entry"])
