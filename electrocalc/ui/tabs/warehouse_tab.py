"""تب انبار — مدیریت کالا، ورود و خروج، هشدار کمبود."""

import os
import tkinter as tk
from tkinter import ttk, messagebox, StringVar
from pathlib import Path
from datetime import datetime

from electrocalc.ui.font_system import fa
from electrocalc.config import constants as C
from electrocalc.auth import security
from electrocalc.core import warehouse as wh
from electrocalc.core import projects as proj
from electrocalc.ui.design_system import fit_dialog, icon_button, pill_button
from electrocalc.ui.premium_components import (
    KpiCard, PageHeader, SurfaceCard, harmonize_dialog, money_text,
)
from electrocalc.ui.scrollable_frame import ScrollableFrame


class WarehouseTab(ScrollableFrame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=18)
        self.app = app
        self.palette = app.palette
        self._kpi_cards = {}
        self.build_ui()
        self.refresh()

    def _can(self, permission):
        user = getattr(self.app, "current_user", None)
        if not user:
            return False
        from electrocalc.auth import permissions as perms_module
        return perms_module.has_permission(user, permission)

    def build_ui(self):
        parent = self.inner
        palette = self.palette

        header = PageHeader(
            parent, palette,
            title="انبار",
            subtitle="موجودی کالا، گردش ورود و خروج و هشدار کمبود",
            eyebrow="مدیریت موجودی",
        )
        header.pack(fill="x", pady=(0, 14))

        # دکمه‌ها
        bar = tk.Frame(header.actions, bg=palette["bg"])
        bar.pack(fill="x", pady=(4, 0))

        if self._can("warehouse.create"):
            icon_button(bar, "add", self._new_item).pack(side="left")
        if self._can("warehouse.edit"):
            icon_button(bar, "edit", self._edit_item).pack(side="left", padx=5)
        if self._can("warehouse.stock_in"):
            icon_button(bar, "stock_in",
                        lambda: self._transaction("in")).pack(side="left")
        if self._can("warehouse.stock_out"):
            icon_button(bar, "stock_out",
                        lambda: self._transaction("out")).pack(side="left", padx=5)
        if self._can("warehouse.view"):
            icon_button(bar, "view", self._show_transactions).pack(side="left")
        if self._can("warehouse.delete"):
            icon_button(bar, "delete", self._delete_item).pack(side="left", padx=5)
        icon_button(bar, "refresh", self.refresh).pack(side="left", padx=5)

        self.stats_frame = tk.Frame(parent, bg=palette["bg"])
        self.stats_frame.pack(fill="x", pady=(0, 12))
        for column in range(4):
            self.stats_frame.columnconfigure(column, weight=1)

        # فیلترها
        filter_box = ttk.LabelFrame(parent, text="🔍 فیلتر", padding=10)
        filter_box.pack(fill="x", pady=(0, 12))

        row1 = ttk.Frame(filter_box)
        row1.pack(fill="x")

        ttk.Label(row1, text="جستجو:",
                  font=C.FONT_BODY).pack(side="right", padx=(0, 5))
        self.search_var = StringVar()
        e = ttk.Entry(row1, textvariable=self.search_var, width=20)
        e.pack(side="right", padx=(0, 15))
        e.bind("<KeyRelease>", lambda ev: self.refresh())

        ttk.Label(row1, text="دسته:",
                  font=C.FONT_BODY).pack(side="right", padx=(0, 5))
        self.category_var = StringVar(value="همه")
        cat_combo = ttk.Combobox(row1, textvariable=self.category_var,
                                   values=["همه"] + wh.CATEGORIES,
                                   state="readonly", width=18)
        cat_combo.pack(side="right", padx=(0, 15))
        cat_combo.bind("<<ComboboxSelected>>", lambda ev: self.refresh())

        self.low_stock_var = tk.BooleanVar(value=False)
        tk.Checkbutton(row1, text="فقط کمبود موجودی",
                       variable=self.low_stock_var,
                       bg=C.COLOR_BG, fg=C.COLOR_TEXT,
                       activebackground=C.COLOR_BG,
                       font=C.FONT_BODY,
                       command=self.refresh).pack(side="right", padx=(0, 15))

        # جدول
        table_card = SurfaceCard(
            parent, palette, title="موجودی انبار",
            subtitle="ردیف‌های زرد و قرمز به‌ترتیب کمبود و اتمام موجودی هستند",
        )
        table_card.pack(fill="both", expand=True)
        tree_parent = table_card.body

        cols = ("id", "name", "category", "quantity", "unit",
                "min_qty", "purchase", "sale", "supplier", "value")
        self.tree = ttk.Treeview(tree_parent, columns=cols, show="headings", height=15)

        headers = {
            "id": "ID", "name": "نام کالا", "category": "دسته",
            "quantity": "موجودی", "unit": "واحد",
            "min_qty": "حداقل", "purchase": "خرید",
            "sale": "فروش", "supplier": "تأمین‌کننده", "value": "ارزش",
        }
        widths = {
            "id": 40, "name": 180, "category": 130,
            "quantity": 80, "unit": 60, "min_qty": 70,
            "purchase": 90, "sale": 90, "supplier": 130, "value": 100,
        }

        for c in cols:
            self.tree.heading(c, text=headers[c])
            self.tree.column(c, width=widths[c],
                              anchor="w" if c in ("name", "category", "supplier")
                              else "center")

        tree_scroll = ttk.Scrollbar(tree_parent, orient="vertical",
                                    command=self.tree.yview)
        self.tree.configure(yscrollcommand=tree_scroll.set)
        tree_scroll.pack(side="left", fill="y")
        self.tree.pack(side="right", fill="both", expand=True)

        # رنگ‌بندی هشدار
        self.tree.tag_configure(
            "low", background=palette.get("warning_soft", "#fff3cd"),
            foreground=palette.get("warning", C.COLOR_TEXT))
        self.tree.tag_configure(
            "out", background=palette.get("danger_soft", "#f8d7da"),
            foreground=palette.get("danger", C.COLOR_DANGER))

        # دابل کلیک
        self.tree.bind("<Double-1>", lambda e: self._edit_item())

    # ========================================================
    def refresh(self):
        # آمار
        for w in self.stats_frame.winfo_children():
            w.destroy()

        stats = wh.get_stats()

        cards = [
            ("📦", "کالاها", stats["total_items"], C.COLOR_HEADER_BG),
            ("💰", "ارزش انبار",
             money_text(stats['total_value']), C.COLOR_SUCCESS),
            ("⚠️", "کمبود", stats["low_stock"],
             C.COLOR_ACCENT if stats["low_stock"] else C.COLOR_MUTED),
            ("❌", "تمام‌شده", stats["out_of_stock"],
             C.COLOR_DANGER if stats["out_of_stock"] else C.COLOR_MUTED),
        ]

        palette = self.palette
        colors = [palette["accent"], palette["success"],
                  palette["warning"], palette["danger"]]
        for column, ((icon, title, value, _color), accent) in enumerate(
                zip(cards, colors)):
            card = KpiCard(self.stats_frame, palette, title=title,
                           value=str(value), caption="وضعیت فعلی",
                           icon=icon, accent=accent, series=[0, 0])
            card.grid(row=0, column=column, sticky="nsew",
                      padx=(0 if column == 3 else 6, 0))

        # جدول
        for i in self.tree.get_children():
            self.tree.delete(i)

        search = self.search_var.get().strip()
        category = None if self.category_var.get() == "همه" else self.category_var.get()

        items = wh.list_items(search, category,
                                low_stock_only=self.low_stock_var.get())

        for item in items:
            qty = item["quantity"] or 0
            min_qty = item["min_quantity"] or 0
            purchase = item["purchase_price"] or 0
            value = qty * purchase

            # tag بر اساس موجودی
            tags = ()
            if qty <= 0:
                tags = ("out",)
            elif min_qty > 0 and qty <= min_qty:
                tags = ("low",)

            self.tree.insert("", "end", iid=str(item["id"]),
                              values=(item["id"], item["name"],
                                       item["category"] or "-",
                                       f"{qty:,.2f}",
                                       item["unit"] or "-",
                                       f"{min_qty:,.2f}",
                                       money_text(purchase),
                                       money_text(item['sale_price'] or 0),
                                       item["supplier"] or "-",
                                       money_text(value)),
                              tags=tags)

    # ========================================================
    def _selected_id(self):
        s = self.tree.selection()
        if not s:
            messagebox.showwarning("هشدار", "اول یک کالا انتخاب کن.")
            return None
        return int(s[0])

    def _new_item(self):
        if not self._can("warehouse.create"):
            messagebox.showerror("دسترسی", "مجوز ثبت کالا را ندارید.")
            return
        ItemDialog(self.winfo_toplevel(), on_done=self.refresh)

    def _edit_item(self):
        if not self._can("warehouse.edit"):
            messagebox.showerror("دسترسی", "مجوز ویرایش کالا را ندارید.")
            return
        item_id = self._selected_id()
        if not item_id:
            return
        ItemDialog(self.winfo_toplevel(), on_done=self.refresh,
                    item_id=item_id)

    def _delete_item(self):
        if not self._can("warehouse.delete"):
            messagebox.showerror("دسترسی", "مجوز حذف کالا را ندارید.")
            return
        item_id = self._selected_id()
        if not item_id:
            return
        if not messagebox.askyesno("تأیید",
                                     "این کالا و همه تراکنش‌هاش حذف شوند؟"):
            return
        try:
            wh.delete_item(item_id)
        except ValueError as exc:
            messagebox.showerror("خطا", str(exc), parent=self.winfo_toplevel())
            return
        self.refresh()

    def _transaction(self, trans_type):
        permission = ("warehouse.stock_in" if trans_type == "in"
                      else "warehouse.stock_out")
        if not self._can(permission):
            messagebox.showerror("دسترسی", "مجوز ثبت این تراکنش را ندارید.")
            return
        item_id = self._selected_id()
        if not item_id:
            return
        item = wh.get_item(item_id)
        if not item:
            return
        TransactionDialog(self.winfo_toplevel(), item, trans_type,
                           on_done=self.refresh,
                           user=(self.app.current_user["username"]
                                 if self.app.current_user else ""))

    def _show_transactions(self):
        if not self._can("warehouse.view"):
            messagebox.showerror("دسترسی", "مجوز مشاهده تراکنش‌ها را ندارید.")
            return
        item_id = self._selected_id()
        if not item_id:
            return
        item = wh.get_item(item_id)
        if not item:
            return
        TransactionsListDialog(self.winfo_toplevel(), item,
                                on_done=self.refresh)


# ========================================================
class ItemDialog:
    """پنجره کالای جدید/ویرایش."""

    def __init__(self, parent, on_done=None, item_id=None):
        self.on_done = on_done
        self.item_id = item_id
        self.win = tk.Toplevel(parent)
        self.win.title("کالای جدید" if not item_id else "ویرایش کالا")
        fit_dialog(self.win, 500, 620, parent)
        self.win.configure(bg=C.COLOR_BG)
        self.win.transient(parent)
        self.win.grab_set()
        self._build_ui()
        harmonize_dialog(self.win)
        if item_id:
            self._load()

    def _build_ui(self):
        tk.Label(self.win,
                 text="➕ کالای جدید" if not self.item_id else "✏️ ویرایش کالا",
                 font=C.FONT_TITLE, bg=C.COLOR_BG,
                 fg=C.COLOR_HEADER_BG).pack(pady=(20, 15))

        f = tk.Frame(self.win, bg=C.COLOR_BG)
        f.pack(padx=30, fill="both", expand=True)

        self.vars = {}
        # نام
        self.vars["name"] = StringVar()
        # دسته
        self.vars["category"] = StringVar(value="کابل و سیم")
        # واحد
        self.vars["unit"] = StringVar(value="عدد")
        # موجودی
        self.vars["quantity"] = StringVar(value="0")
        # حداقل
        self.vars["min_quantity"] = StringVar(value="0")
        # قیمت خرید
        self.vars["purchase_price"] = StringVar(value="0")
        # قیمت فروش
        self.vars["sale_price"] = StringVar(value="0")
        # تأمین‌کننده
        self.vars["supplier"] = StringVar()
        # محل
        self.vars["location"] = StringVar()
        # توضیحات
        self.vars["description"] = StringVar()

        row = 0

        # نام
        tk.Label(f, text="نام کالا *:", font=C.FONT_BODY,
                 bg=C.COLOR_BG).grid(row=row, column=0, sticky="w", pady=5)
        ttk.Entry(f, textvariable=self.vars["name"], width=30).grid(
            row=row, column=1, sticky="ew", pady=5)
        row += 1

        # دسته
        tk.Label(f, text="دسته:", font=C.FONT_BODY,
                 bg=C.COLOR_BG).grid(row=row, column=0, sticky="w", pady=5)
        ttk.Combobox(f, textvariable=self.vars["category"],
                      values=wh.CATEGORIES, width=28).grid(
            row=row, column=1, sticky="ew", pady=5)
        row += 1

        # واحد
        tk.Label(f, text="واحد:", font=C.FONT_BODY,
                 bg=C.COLOR_BG).grid(row=row, column=0, sticky="w", pady=5)
        ttk.Combobox(f, textvariable=self.vars["unit"],
                      values=["عدد", "متر", "کیلوگرم", "بسته",
                              "حلقه", "لیتر", "متر مربع"],
                      width=28).grid(row=row, column=1, sticky="ew", pady=5)
        row += 1

        # موجودی + حداقل — کنار هم
        row_frame = tk.Frame(f, bg=C.COLOR_BG)
        row_frame.grid(row=row, column=0, columnspan=2, sticky="ew", pady=5)

        tk.Label(row_frame, text="موجودی:", font=C.FONT_BODY,
                 bg=C.COLOR_BG).pack(side="right", padx=(0, 5))
        ttk.Entry(row_frame, textvariable=self.vars["quantity"],
                  width=10).pack(side="right", padx=(0, 20))
        tk.Label(row_frame, text="حداقل موجودی:", font=C.FONT_BODY,
                 bg=C.COLOR_BG).pack(side="right", padx=(0, 5))
        ttk.Entry(row_frame, textvariable=self.vars["min_quantity"],
                  width=10).pack(side="right")
        row += 1

        # قیمت خرید + فروش
        row_frame2 = tk.Frame(f, bg=C.COLOR_BG)
        row_frame2.grid(row=row, column=0, columnspan=2, sticky="ew", pady=5)

        tk.Label(row_frame2, text="قیمت خرید:", font=C.FONT_BODY,
                 bg=C.COLOR_BG).pack(side="right", padx=(0, 5))
        ttk.Entry(row_frame2, textvariable=self.vars["purchase_price"],
                  width=12).pack(side="right", padx=(0, 20))
        tk.Label(row_frame2, text="قیمت فروش:", font=C.FONT_BODY,
                 bg=C.COLOR_BG).pack(side="right", padx=(0, 5))
        ttk.Entry(row_frame2, textvariable=self.vars["sale_price"],
                  width=12).pack(side="right")
        row += 1

        # تأمین‌کننده
        tk.Label(f, text="تأمین‌کننده:", font=C.FONT_BODY,
                 bg=C.COLOR_BG).grid(row=row, column=0, sticky="w", pady=5)
        ttk.Entry(f, textvariable=self.vars["supplier"], width=30).grid(
            row=row, column=1, sticky="ew", pady=5)
        row += 1

        # محل نگهداری
        tk.Label(f, text="محل نگهداری:", font=C.FONT_BODY,
                 bg=C.COLOR_BG).grid(row=row, column=0, sticky="w", pady=5)
        ttk.Entry(f, textvariable=self.vars["location"], width=30).grid(
            row=row, column=1, sticky="ew", pady=5)
        row += 1

        # توضیحات
        tk.Label(f, text="توضیحات:", font=C.FONT_BODY,
                 bg=C.COLOR_BG).grid(row=row, column=0, sticky="nw", pady=5)
        self.desc_text = tk.Text(f, width=30, height=4, font=C.FONT_BODY)
        self.desc_text.grid(row=row, column=1, sticky="ew", pady=5)

        f.columnconfigure(1, weight=1)

        btns = tk.Frame(self.win, bg=C.COLOR_BG)
        btns.pack(pady=20)
        pill_button(btns, "ذخیره", command=self._save).pack(
            side="left", padx=5, ipadx=20, ipady=4)
        pill_button(btns, "انصراف", command=self.win.destroy).pack(
            side="left", padx=5, ipadx=20, ipady=4)

    def _load(self):
        item = wh.get_item(self.item_id)
        if not item:
            return
        for k in ["name", "category", "unit", "supplier", "location"]:
            self.vars[k].set(item[k] or "")

        self.vars["quantity"].set(str(item["quantity"] or 0))
        self.vars["min_quantity"].set(str(item["min_quantity"] or 0))
        self.vars["purchase_price"].set(str(item["purchase_price"] or 0))
        self.vars["sale_price"].set(str(item["sale_price"] or 0))
        self.desc_text.insert("1.0", item["description"] or "")

    def _save(self):
        try:
            def to_float(s):
                return float(str(s).replace(",", "").strip() or "0")

            desc = self.desc_text.get("1.0", "end").strip()

            data = dict(
                name=self.vars["name"].get(),
                category=self.vars["category"].get(),
                unit=self.vars["unit"].get(),
                quantity=to_float(self.vars["quantity"].get()),
                min_quantity=to_float(self.vars["min_quantity"].get()),
                purchase_price=to_float(self.vars["purchase_price"].get()),
                sale_price=to_float(self.vars["sale_price"].get()),
                supplier=self.vars["supplier"].get(),
                location=self.vars["location"].get(),
                description=desc,
            )

            if self.item_id:
                wh.update_item(self.item_id, **data)
            else:
                wh.create_item(**data)

            self.win.destroy()
            if self.on_done:
                self.on_done()
        except Exception as e:
            messagebox.showerror("خطا", str(e), parent=self.win)


# ========================================================
class TransactionDialog:
    """پنجره ورود/خروج کالا."""

    def __init__(self, parent, item, trans_type, on_done=None, user=""):
        self.item = item
        self.trans_type = trans_type
        self.on_done = on_done
        self.user = user

        self.win = tk.Toplevel(parent)
        title = "📥 ورود کالا" if trans_type == "in" else "📤 خروج کالا"
        self.win.title(title)
        fit_dialog(self.win, 480, 520, parent)
        self.win.configure(bg=C.COLOR_BG)
        self.win.transient(parent)
        self.win.grab_set()
        self._build_ui()
        harmonize_dialog(self.win)

    def _build_ui(self):
        icon = "📥" if self.trans_type == "in" else "📤"
        title = "ورود کالا" if self.trans_type == "in" else "خروج کالا"

        tk.Label(self.win, text=f"{icon}  {title}",
                 font=C.FONT_TITLE, bg=C.COLOR_BG,
                 fg=C.COLOR_HEADER_BG).pack(pady=(20, 5))

        tk.Label(self.win, text=self.item["name"],
                 font=fa(12, "semibold"),
                 bg=C.COLOR_BG, fg=C.COLOR_ACCENT).pack()

        tk.Label(self.win,
                 text=f"موجودی فعلی: {self.item['quantity']:,.2f} {self.item['unit']}",
                 font=C.FONT_BODY, bg=C.COLOR_BG,
                 fg=C.COLOR_MUTED).pack(pady=(0, 15))

        f = tk.Frame(self.win, bg=C.COLOR_BG)
        f.pack(padx=30, fill="x")

        self.quantity_var = StringVar()
        self.unit_price_var = StringVar(
            value=str(self.item["purchase_price"] or 0))
        self.project_var = StringVar()
        self.supplier_var = StringVar(value=self.item["supplier"] or "")
        self.note_var = StringVar()

        row = 0
        tk.Label(f, text="تعداد *:", font=C.FONT_BODY,
                 bg=C.COLOR_BG).grid(row=row, column=0, sticky="w", pady=6)
        ttk.Entry(f, textvariable=self.quantity_var, width=25).grid(
            row=row, column=1, sticky="ew", pady=6)
        row += 1

        if self.trans_type == "in":
            tk.Label(f, text="قیمت واحد:", font=C.FONT_BODY,
                     bg=C.COLOR_BG).grid(row=row, column=0, sticky="w", pady=6)
            ttk.Entry(f, textvariable=self.unit_price_var, width=25).grid(
                row=row, column=1, sticky="ew", pady=6)
            row += 1

            tk.Label(f, text="تأمین‌کننده:", font=C.FONT_BODY,
                     bg=C.COLOR_BG).grid(row=row, column=0, sticky="w", pady=6)
            ttk.Entry(f, textvariable=self.supplier_var, width=25).grid(
                row=row, column=1, sticky="ew", pady=6)
            row += 1
        else:
            # خروج → پروژه
            tk.Label(f, text="پروژه:", font=C.FONT_BODY,
                     bg=C.COLOR_BG).grid(row=row, column=0, sticky="w", pady=6)
            projects = proj.list_projects()
            self.project_map = {"(بدون پروژه)": None}
            for p in projects:
                d = f"{p['id']} - {p['name']}"
                self.project_map[d] = p["id"]

            combo = ttk.Combobox(f, textvariable=self.project_var,
                                   values=list(self.project_map.keys()),
                                   state="readonly", width=23)
            combo.grid(row=row, column=1, sticky="ew", pady=6)
            combo.current(0)
            row += 1

        tk.Label(f, text="توضیحات:", font=C.FONT_BODY,
                 bg=C.COLOR_BG).grid(row=row, column=0, sticky="w", pady=6)
        ttk.Entry(f, textvariable=self.note_var, width=25).grid(
            row=row, column=1, sticky="ew", pady=6)

        f.columnconfigure(1, weight=1)

        btns = tk.Frame(self.win, bg=C.COLOR_BG)
        btns.pack(pady=20)
        pill_button(btns, "ذخیره", command=self._save).pack(
            side="left", padx=5, ipadx=20, ipady=4)
        pill_button(btns, "انصراف", command=self.win.destroy).pack(
            side="left", padx=5, ipadx=20, ipady=4)

    def _save(self):
        try:
            qty_text = self.quantity_var.get().strip()
            if not qty_text:
                raise ValueError("تعداد الزامی است.")
            qty = float(qty_text.replace(",", ""))

            if qty <= 0:
                raise ValueError("تعداد باید بزرگ‌تر از صفر باشد.")

            # اگه خروج
            if self.trans_type == "out":
                current = self.item["quantity"] or 0
                if qty > current:
                    messagebox.showerror("خطا",
                        f"موجودی کافی نیست.\nموجودی فعلی: {current}",
                        parent=self.win)
                    return

            unit_price = 0
            if self.trans_type == "in":
                try:
                    unit_price = float(self.unit_price_var.get().replace(",", "") or 0)
                except Exception:
                    unit_price = 0

            project_id = None
            if self.trans_type == "out":
                project_id = self.project_map.get(self.project_var.get())

            wh.add_transaction(
                item_id=self.item["id"],
                trans_type=self.trans_type,
                quantity=qty,
                unit_price=unit_price,
                project_id=project_id,
                supplier=self.supplier_var.get(),
                note=self.note_var.get(),
                created_by=self.user,
            )

            # اگه بعد از خروج، موجودی کم شد → هشدار
            if self.trans_type == "out":
                updated = wh.get_item(self.item["id"])
                if updated and updated["min_quantity"] > 0:
                    if updated["quantity"] <= updated["min_quantity"]:
                        try:
                            from electrocalc.core import notifications as notif
                            notif.notify_admins(
                                title=f"⚠️ کمبود انبار: {updated['name']}",
                                message=f"موجودی الان: {updated['quantity']} {updated['unit']}",
                                category="warning",
                                permission="warehouse.edit",
                            )
                        except Exception:
                            pass

            self.win.destroy()
            if self.on_done:
                self.on_done()

        except ValueError as e:
            messagebox.showerror("خطا", str(e), parent=self.win)
        except Exception as e:
            messagebox.showerror("خطا", str(e), parent=self.win)


# ========================================================
class TransactionsListDialog:
    """پنجره لیست تراکنش‌های یک کالا."""

    def __init__(self, parent, item, on_done=None):
        self.item = item
        self.on_done = on_done

        self.win = tk.Toplevel(parent)
        self.win.title(f"تراکنش‌های {item['name']}")
        fit_dialog(self.win, 800, 500, parent)
        self.win.configure(bg=C.COLOR_BG)
        self.win.transient(parent)
        self.win.grab_set()
        self._build_ui()
        harmonize_dialog(self.win)

    def _build_ui(self):
        tk.Label(self.win, text=f"📋  تراکنش‌های {self.item['name']}",
                 font=C.FONT_TITLE, bg=C.COLOR_BG,
                 fg=C.COLOR_HEADER_BG).pack(pady=(20, 10))

        cols = ("id", "date", "type", "qty", "price", "total",
                "project", "supplier", "note")
        tree = ttk.Treeview(self.win, columns=cols, show="headings", height=10)
        self.tree = tree

        headers = {
            "id": "ID", "date": "تاریخ", "type": "نوع",
            "qty": "تعداد", "price": "قیمت", "total": "جمع",
            "project": "پروژه", "supplier": "تأمین‌کننده", "note": "توضیح",
        }
        widths = {
            "id": 40, "date": 90, "type": 70, "qty": 70,
            "price": 90, "total": 100, "project": 130,
            "supplier": 110, "note": 150,
        }

        for c in cols:
            tree.heading(c, text=headers[c])
            tree.column(c, width=widths[c],
                         anchor="w" if c in ("project", "supplier", "note")
                         else "center")

        tree.pack(fill="both", expand=True, padx=20, pady=(0, 15))
        tree.tag_configure("in", foreground=C.COLOR_SUCCESS)
        tree.tag_configure("out", foreground=C.COLOR_DANGER)

        self._load_rows()

        btns = tk.Frame(self.win, bg=C.COLOR_BG)
        btns.pack(pady=(0, 12))
        if security.has("warehouse.manage"):
            ttk.Button(btns, text="🗑 حذف تراکنش انتخاب‌شده",
                       command=self._delete_selected).pack(side="right",
                                                           padx=6, ipadx=10)
        ttk.Button(btns, text="بستن",
                   command=self.win.destroy).pack(side="right",
                                                  padx=6, ipadx=20)

    def _load_rows(self):
        tree = self.tree
        tree.delete(*tree.get_children())
        for t in wh.list_transactions(item_id=self.item["id"]):
            t_type = "📥 ورود" if t["type"] == "in" else "📤 خروج"
            tree.insert("", "end", values=(
                t["id"], t["trans_date"] or "-",
                t_type,
                f"{t['quantity']:,.2f}",
                money_text(t['unit_price'] or 0),
                money_text(t['total_price'] or 0),
                t["project_name"] or "-",
                t["supplier"] or "-",
                t["note"] or "-",
            ), tags=(t["type"],))

    def _delete_selected(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning(
                "انتخاب نشده",
                "برای حذف، ابتدا یک تراکنش را از جدول انتخاب کنید.",
                parent=self.win)
            return
        trans_id = self.tree.item(selection[0], "values")[0]
        if not messagebox.askyesno(
                "حذف تراکنش",
                f"تراکنش {trans_id} حذف شود؟ موجودی کالا به حالت قبل "
                "برمی‌گردد.",
                parent=self.win):
            return
        try:
            wh.delete_transaction(int(trans_id))
        except Exception as exc:
            messagebox.showerror("خطا", str(exc), parent=self.win)
            return
        self._load_rows()
        if self.on_done:
            self.on_done()