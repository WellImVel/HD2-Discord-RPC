"""Рамка с прокруткой для окон, которые не помещаются на маленьком экране (ноутбук 1366x768 с масштабом 125-150%)."""
import tkinter as tk
from tkinter import ttk


class ScrollFrame(ttk.Frame):
    """Виджеты кладут в .body. Пока всё помещается, выглядит как обычная рамка; когда не помещается
    (после set_max_height), справа появляется полоса прокрутки, колесо мыши тоже работает."""

    def __init__(self, master, bg: str = "#000000") -> None:
        super().__init__(master)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.body = ttk.Frame(self.canvas)
        self._win = self.canvas.create_window((0, 0), window=self.body, anchor="nw")
        self._max = None
        self.scrolling = False
        self.body.bind("<Configure>", lambda _e: self.relayout())
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.canvas.bind("<Enter>", lambda _e: self.canvas.bind_all("<MouseWheel>", self._wheel))
        self.canvas.bind("<Leave>", lambda _e: self.canvas.unbind_all("<MouseWheel>"))
        self.canvas.bind("<Destroy>", self._on_destroy)

    def _on_destroy(self, event) -> None:
        if event.widget is self.canvas:         # <Leave> при закрытии окна под курсором не приходит
            try:
                self.canvas.unbind_all("<MouseWheel>")
            except tk.TclError:
                pass

    def _wheel(self, event) -> None:
        if not self.canvas.winfo_exists():
            return
        if self.scrolling:
            self.canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")

    def set_max_height(self, px: int) -> None:
        self._max = max(int(px), 120)
        self.relayout()

    def relayout(self) -> None:
        need_h, need_w = self.body.winfo_reqheight(), self.body.winfo_reqwidth()
        self.canvas.configure(scrollregion=(0, 0, need_w, need_h))
        self.scrolling = bool(self._max and need_h > self._max)
        self.canvas.configure(height=self._max if self.scrolling else need_h, width=need_w)
        if self.scrolling:
            self.bar.pack(side="right", fill="y")
        else:
            self.bar.pack_forget()
            self.canvas.yview_moveto(0)
