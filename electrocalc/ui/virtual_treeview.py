"""نمایش مجازی (Windowed) برای ttk.Treeview.

فقط ردیف‌های داخل viewport در Treeview واقعی رندر می‌شوند؛ بقیه داده‌ها در
حافظه به‌صورت tuple نگهداری می‌شوند. این برای جدول‌هایی با هزاران ردیف
ضروری است تا هم RAM و هم زمان رندر کنترل شود.

API با زیرمجموعهٔ پرکاربرد Treeview سازگار است:

* ``set_rows(rows)`` — جایگزینی کامل داده‌ها؛ هر ردیف ``(iid, values)``
  یا ``(iid, values, tags)`` است.
* ``selection()`` / ``selection_set(iid)`` — انتخاب ردیف (iid واقعی حفظ می‌شود).
* ``item(iid, "values"|"tags"|"iid")`` — خواندن داده هر ردیف، حتی اگر رندر نشده.
* ``iter_values()`` —迭代 روی همهٔ values برای خروجی/گزارش.
* ``heading``/``column``/``tag_configure``/``bind`` و … از طریق ``__getattr__``
  به Treeview داخلی واگذار می‌شوند. ``pack``/``grid``/``place`` روی فریم بیرونی.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Iterable, Sequence

_Row = tuple[str, tuple, tuple]


class VirtualTreeview:
    """Treeview با رندر پنجره‌ای روی داده‌های بزرگ."""

    def __init__(
        self,
        parent: tk.Widget,
        columns: Sequence[str],
        headings: Sequence[str] | None = None,
        row_height: int = 22,
        **tree_kwargs: Any,
    ) -> None:
        self._columns = list(columns)
        self._row_height = max(1, int(row_height))
        self._rows: list[_Row] = []
        self._row_map: dict[str, _Row] = {}
        self._pos_map: dict[str, int] = {}
        self._top = 0
        self._page = 20
        # انتخاب منطقی: iidهای انتخاب‌شده حتی اگر خارج از پنجره رندر باشند.
        self._selected: list[str] = []
        self._rendered_iids: set[str] = set()
        self._rendering = False

        self._frame = tk.Frame(parent)
        self._tree = ttk.Treeview(
            self._frame,
            columns=self._columns,
            show="headings",
            height=self._page,
            **tree_kwargs,
        )
        self._vsb = ttk.Scrollbar(
            self._frame, orient="vertical", command=self._yscroll
        )
        self._hsb = ttk.Scrollbar(
            self._frame, orient="horizontal", command=self._tree.xview
        )
        self._tree.configure(yscrollcommand=lambda *_a: None)
        self._tree.configure(xscrollcommand=self._hsb.set)

        self._tree.grid(row=0, column=0, sticky="nsew")
        self._vsb.grid(row=0, column=1, sticky="ns")
        self._hsb.grid(row=1, column=0, sticky="ew")
        self._frame.grid_rowconfigure(0, weight=1)
        self._frame.grid_columnconfigure(0, weight=1)

        heads = list(headings) if headings is not None else self._columns
        for col, heading in zip(self._columns, heads):
            self._tree.heading(col, text=heading)
            self._tree.column(col, minwidth=40, width=120, stretch=True)

        self._tree.bind("<Configure>", self._on_configure)
        self._tree.bind("<MouseWheel>", self._on_mouse_wheel)
        self._tree.bind("<Button-4>", self._on_mouse_wheel)
        self._tree.bind("<Button-5>", self._on_mouse_wheel)
        # اسکرول با ماوس روی نوارهای اسکرول و هدر هم کار کند
        for w in (self._vsb, self._hsb):
            w.bind("<MouseWheel>", self._on_mouse_wheel)
            w.bind("<Button-4>", self._on_mouse_wheel)
            w.bind("<Button-5>", self._on_mouse_wheel)
        # انتخاب کاربر را در لایه داده دنبال می‌کنیم تا با اسکرول از دست نرود
        self._tree.bind("<<TreeviewSelect>>", self._on_tree_select)

    # ------------------------------------------------------------------
    # هندسه — روی فریم بیرونی
    # ------------------------------------------------------------------
    def pack(self, **kwargs: Any) -> None:
        self._frame.pack(**kwargs)

    def grid(self, **kwargs: Any) -> None:
        self._frame.grid(**kwargs)

    def place(self, **kwargs: Any) -> None:
        self._frame.place(**kwargs)

    def destroy(self) -> None:
        self._frame.destroy()

    # ------------------------------------------------------------------
    # داده‌ها
    # ------------------------------------------------------------------
    def set_rows(self, rows: Iterable[Sequence[Any]]) -> None:
        """جایگزینی کامل داده‌ها.

        هر ردیف: ``(iid, values)`` یا ``(iid, values, tags)``.
        """
        parsed: list[_Row] = []
        seen: set[str] = set()
        for row in rows:
            if len(row) >= 3:
                iid, values, tags = row[0], tuple(row[1]), tuple(row[2])
            else:
                iid, values, tags = row[0], tuple(row[1]), ()
            iid = str(iid)
            # جلوگیری از iid تکراری که باعث TclError و ردیف گمشده می‌شود
            if iid in seen:
                n = 2
                while f"{iid}~{n}" in seen:
                    n += 1
                iid = f"{iid}~{n}"
            seen.add(iid)
            parsed.append((iid, values, tags))
        self._rows = parsed
        self._row_map = {r[0]: r for r in parsed}
        self._pos_map = {r[0]: i for i, r in enumerate(parsed)}
        self._top = 0
        # انتخاب فقط برای iidهایی که هنوز وجود دارند حفظ می‌شود
        self._selected = [i for i in self._selected if i in self._row_map]
        self._render()

    def clear(self) -> None:
        self.set_rows(())

    def refresh(self, rows: Iterable[Sequence[Any]] | None = None) -> None:
        """سازگاری با الگوی قدیمی؛ در صورت دادن rows، set_rows صدا زده می‌شود."""
        if rows is not None:
            self.set_rows(rows)
        else:
            self._render()

    def iter_values(self):
        """迭یک روی ``values`` همه ردیف‌ها (ترتیب داده، نه فقط رندرشده)."""
        for _iid, values, _tags in self._rows:
            yield values

    def row_count(self) -> int:
        return len(self._rows)

    # ------------------------------------------------------------------
    # انتخاب و خواندن
    # ------------------------------------------------------------------
    def selection(self):
        """انتخاب منطقی — شامل ردیف‌های خارج از پنجرهٔ رندرشده هم می‌شود."""
        return tuple(self._selected)

    def _apply_selection_to_tree(self) -> None:
        """اعمال انتخاب منطقی روی آیتم‌های رندرشده (فقط داخل پنجره)."""
        wanted = [i for i in self._selected if i in self._rendered_iids]
        current = set(self._tree.selection())
        for iid in current - set(wanted):
            self._tree.selection_remove(iid)
        for iid in wanted:
            if iid not in current:
                self._tree.selection_add(iid)

    def selection_set(self, iid: str) -> None:
        iid = str(iid)
        if iid not in self._row_map:
            return
        self._selected = [iid]
        pos = self._pos_map.get(iid)
        if pos is not None:
            self._ensure_visible(pos)
        self._apply_selection_to_tree()

    def selection_remove(self, *iids: str) -> None:
        drop = {str(i) for i in iids}
        self._selected = [i for i in self._selected if i not in drop]
        rendered = [i for i in drop if i in self._rendered_iids]
        if rendered:
            self._tree.selection_remove(*rendered)

    def selection_add(self, iid: str) -> None:
        iid = str(iid)
        if iid not in self._row_map:
            return
        if iid not in self._selected:
            self._selected.append(iid)
        pos = self._pos_map.get(iid)
        if pos is not None:
            self._ensure_visible(pos)
        self._apply_selection_to_tree()

    def _on_tree_select(self, _event=None) -> None:
        """همگام‌سازی انتخاب منطقی با انتخاب واقعی Treeview.

        انتخاب‌های ردیف‌های خارج از پنجره حفظ می‌شوند؛ انتخاب‌های داخل
        پنجره از وضعیت فعلی Treeview خوانده می‌شوند.
        """
        if self._rendering:
            return
        offscreen = [
            i for i in self._selected
            if i not in self._rendered_iids and i in self._row_map
        ]
        visible_sel = [i for i in self._tree.selection()]
        self._selected = list(dict.fromkeys(offscreen + visible_sel))

    def item(self, iid: str, option: str | None = None, **_kw):
        row = self._row_map.get(str(iid))
        if row is None:
            return () if option == "values" else ""
        _rid, values, tags = row
        if option in (None, "values"):
            return values
        if option == "tags":
            return tags
        if option == "iid":
            return _rid
        return ""

    def exists(self, iid: str) -> bool:
        return str(iid) in self._row_map

    # ------------------------------------------------------------------
    # رندر پنجره‌ای
    # ------------------------------------------------------------------
    def _page_size(self) -> int:
        try:
            height = self._tree.winfo_height()
        except tk.TclError:
            height = 0
        if height <= 1:
            return self._page
        return max(3, height // self._row_height)

    def _clamp_top(self) -> None:
        total = len(self._rows)
        page = self._page_size()
        self._top = max(0, min(self._top, max(0, total - page)))

    def _ensure_visible(self, pos: int) -> None:
        page = self._page_size()
        if pos < self._top:
            self._top = pos
        elif pos >= self._top + page:
            self._top = pos - page + 1
        self._clamp_top()
        self._render()

    def _render(self) -> None:
        try:
            page = self._page_size()
            self._clamp_top()
            total = len(self._rows)
            focused = self._tree.focus()
            self._rendering = True
            try:
                self._tree.delete(*self._tree.get_children())
                end = min(total, self._top + page)
                rendered: list[str] = []
                for i in range(self._top, end):
                    iid, values, tags = self._rows[i]
                    if tags:
                        self._tree.insert("", "end", iid=iid, values=values,
                                          tags=tags)
                    else:
                        self._tree.insert("", "end", iid=iid, values=values)
                    rendered.append(iid)
                self._rendered_iids = set(rendered)
                self._tree.configure(height=max(1, end - self._top))
                self._apply_selection_to_tree()
                if focused in self._rendered_iids:
                    self._tree.focus(focused)
            finally:
                self._rendering = False
            if total <= page or total == 0:
                self._vsb.set(0.0, 1.0)
            else:
                first = self._top / total
                last = min(1.0, (self._top + page) / total)
                self._vsb.set(first, last)
        except tk.TclError:
            pass

    # ------------------------------------------------------------------
    # اسکرول
    # ------------------------------------------------------------------
    def _yscroll(self, *args) -> str:
        if not args:
            return ""
        total = len(self._rows)
        page = self._page_size()
        max_top = max(0, total - page)
        cmd = args[0]
        if cmd == "moveto":
            try:
                frac = float(args[1])
            except (TypeError, ValueError):
                return ""
            self._top = int(round(frac * max_top))
        elif cmd == "scroll":
            try:
                amount = int(args[1])
            except (TypeError, ValueError, IndexError):
                return ""
            unit = args[2] if len(args) > 2 else "units"
            if unit == "pages":
                step = amount * page
            elif unit == "mouseunits":
                step = amount // 2 or (1 if amount > 0 else -1 if amount < 0 else 0)
            else:
                step = amount
            self._top += step
        self._clamp_top()
        self._render()
        return ""

    def _on_configure(self, _event: tk.Event) -> None:
        old_page = self._page
        self._page = self._page_size()
        if self._page != old_page:
            self._clamp_top()
            self._render()

    def _on_mouse_wheel(self, event: tk.Event) -> str:
        delta = getattr(event, "delta", 0)
        if delta == 0:
            # دکمه‌های ۴/۵ لینوکس
            delta = -1 if getattr(event, "num", 0) == 5 else 1
        step = -3 if delta > 0 else 3
        self._top += step
        self._clamp_top()
        self._render()
        return "break"

    # ------------------------------------------------------------------
    # واگذاری صفت‌های رایج Treeview
    # ------------------------------------------------------------------
    def __getattr__(self, name: str):
        # فقط برای صفت‌هایی که تعریف نشده‌اند؛ از بازگشت بی‌نهایت جلوگیری می‌شود.
        if name.startswith("_"):
            raise AttributeError(name)
        tree = self.__dict__.get("_tree")
        if tree is None:
            raise AttributeError(name)
        return getattr(tree, name)
