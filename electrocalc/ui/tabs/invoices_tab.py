"""تب فاکتور — فروش کالا و خدمات."""

import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

from electrocalc.core import invoices as inv
from electrocalc.ui.font_system import fa
from electrocalc.ui.font_system import fa, mono
from electrocalc.ui.design_system import fit_dialog, icon_button, pill_button
from electrocalc.ui.scrollable_frame import ScrollableFrame
from electrocalc.ui.premium_components import (
    KpiCard,
    PageHeader,
    SurfaceCard,
    compact_number,
    family_of,
    money_text,
)


def _monthly_series(rows, value_key="total", status=None):
    buckets = {}
    for row in rows:
        if status is not None and row.get("status") not in status:
            continue
        month = str(row.get("issue_date") or "")[:7]
        if not month:
            continue
        buckets[month] = buckets.get(month, 0.0) + float(row.get(value_key) or 0)
    months = sorted(buckets)[-8:]
    return [buckets[month] for month in months] or [0, 0]


class InvoicesTab(ScrollableFrame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=14, bg=app.palette["bg"])

        self.original_parent = parent
        self.app = app
        self.palette = app.palette
        self.current_user = dict(app.current_user) if app.current_user else {}
        self.username = self.current_user.get("username", "")

        self.current_invoice_id = None
        self.items = []
        self._kpi_cards = {}

        self._build_ui()
        self._refresh_list()

    # ====================================================
    # UI
    # ====================================================
    def _build_ui(self):
        host = self.inner
        p = self.palette
        family = family_of(p)

        header = PageHeader(
            host, p,
            title="فاکتورها",
            subtitle="فروش کالا و خدمات، وضعیت پرداخت و خروجی رسمی",
            eyebrow="فروش و تسویه",
        )
        header.pack(fill="x", pady=(0, 14))
        self._header = header

        toolbar = tk.Frame(header.actions, bg=p["bg"])
        toolbar.pack(side="left", padx=(4, 0))
        self._toolbar = toolbar

        icon_button(toolbar, "add", self._new_invoice, factory=tk.Button,
                    bg="#10b981",
                    relief="flat", padx=15, pady=6, cursor="hand2",
                    ).pack(side="right", padx=5)

        icon_button(toolbar, "refresh", self._refresh_list, factory=tk.Button,
                    bg="#06b6d4",
                    relief="flat", padx=15, pady=6, cursor="hand2",
                    ).pack(side="right", padx=5)

        search_box = tk.Frame(toolbar, bg=p["card"], padx=6, pady=2,
                              highlightthickness=1,
                              highlightbackground=p["border"],
                              highlightcolor=p["accent"])
        search_box.pack(side="right", padx=(10, 4))
        self._search_box = search_box
        tk.Label(search_box, text="🔍", bg=p["card"], fg=p["muted"],
                 font=fa(11, "regular")).pack(side="right", padx=(4, 2))
        self.search_var = tk.StringVar()
        self.search_var.trace("w", lambda *a: self._refresh_list())
        self._search_entry = ttk.Entry(
            search_box, textvariable=self.search_var,
            width=26, font=fa(10, "regular"),
        )
        self._search_entry.pack(side="right", padx=2)
        header.bind("<Configure>", self._fit_search_entry, add="+")

        kpi_grid = tk.Frame(host, bg=p["bg"])
        kpi_grid.pack(fill="x", pady=(0, 14))
        for column in range(4):
            kpi_grid.columnconfigure(column, weight=1)
        self._kpi_grid = kpi_grid
        self._kpi_columns = 4
        self._kpi_widgets = []

        cards = [
            ("count", "کل فاکتورها", "🧾", p["accent"]),
            ("total", "مبلغ کل", "💰", p["info"]),
            ("paid", "پرداخت‌شده", "✅", p["success"]),
            ("pending", "در انتظار پرداخت", "◷", p["warning"]),
        ]
        for column, (key, title, icon, accent) in enumerate(cards):
            card = KpiCard(kpi_grid, p, title=title, value="—",
                           caption="جاری", icon=icon, accent=accent,
                           series=[0, 0])
            card.grid(row=0, column=column, sticky="nsew",
                      padx=(0 if column == 3 else 6, 0))
            self._kpi_cards[key] = card
            self._kpi_widgets.append(card)
        kpi_grid.bind("<Configure>", self._layout_kpi_cards, add="+")

        list_card = SurfaceCard(
            host, p, title="فهرست فاکتورها",
            subtitle="برای ویرایش یا خروجی PDF روی ردیف موردنظر دوبار کلیک کنید",
        )
        list_card.pack(fill="both", expand=True, pady=(0, 12))

        columns = ("number", "customer", "date", "total", "status")
        self.tree = ttk.Treeview(list_card.body, columns=columns,
                                 show="headings", height=12)
        headings = {
            "number": "شماره",
            "customer": "مشتری",
            "date": "تاریخ",
            "total": "مبلغ",
            "status": "وضعیت",
        }
        for col, text in headings.items():
            self.tree.heading(col, text=text)
            self.tree.column(col, anchor="center",
                             width=150 if col != "customer" else 220,
                             stretch=(col == "customer"))

        self.tree.tag_configure("paid", foreground=p["success"])
        self.tree.tag_configure("sent", foreground=p["info"])
        self.tree.tag_configure("draft", foreground=p["muted"])
        self.tree.tag_configure("cancel", foreground=p["danger"])

        scroll = ttk.Scrollbar(list_card.body, orient="vertical",
                               command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="left", fill="y")
        self.tree.pack(side="right", fill="both", expand=True)

        self.tree.bind("<Double-1>", lambda e: self._edit_invoice())

        ops = tk.Frame(host, bg=p["bg"])
        ops.pack(fill="x")
        tk.Label(ops, text="عملیات ردیف انتخاب‌شده", bg=p["bg"],
                 fg=p["muted"], font=fa(8, "semibold")).pack(
            side="right", padx=(0, 8))

        icon_button(ops, "edit", self._edit_invoice, factory=tk.Button,
                    bg="#f59e0b",
                    relief="flat", padx=15, pady=6, cursor="hand2",
                    ).pack(side="right", padx=5)

        icon_button(ops, "pdf", self._export_pdf, factory=tk.Button,
                    bg="#ef4444",
                    relief="flat", padx=15, pady=6, cursor="hand2",
                    ).pack(side="right", padx=5)

        icon_button(ops, "delete", self._delete_invoice, factory=tk.Button,
                    bg="#6b7280",
                    relief="flat", padx=15, pady=6, cursor="hand2",
                    ).pack(side="right", padx=5)

        self.empty_hint = tk.Label(
            ops, text="", bg=p["bg"], fg=p["muted"], anchor="w",
            font=fa(8, "regular"),
        )
        self.empty_hint.pack(side="left", padx=12)

    def _layout_kpi_cards(self, event):
        """Reflow KPI cards to 2x2 when four columns would clip their content."""
        try:
            columns = 2 if event.width < 4 * 160 + 18 else 4
            if columns == self._kpi_columns:
                return
            self._kpi_columns = columns
            for column in range(4):
                self._kpi_grid.columnconfigure(column, weight=0)
            for column in range(columns):
                self._kpi_grid.columnconfigure(column, weight=1)
            for index, card in enumerate(self._kpi_widgets):
                row, column = divmod(index, columns)
                card.grid_configure(
                    row=row, column=column,
                    padx=(0 if column == columns - 1 else 6, 0),
                    pady=(0 if row == 0 else 10, 0),
                    sticky="nsew",
                )
        except tk.TclError:
            pass

    def _fit_search_entry(self, event):
        """Keep the search field from squeezing the page title on narrow widths."""
        try:
            siblings = [w for w in self._header.winfo_children()
                        if w is not self._header.actions]
            reserve = siblings[0].winfo_reqwidth() if siblings else 0
            fixed = (self._toolbar.winfo_reqwidth()
                     - self._search_box.winfo_reqwidth())
            overhead = (self._search_box.winfo_reqwidth()
                        - self._search_entry.winfo_reqwidth())
            target = event.width - reserve - fixed - overhead - 20
            current = int(self._search_entry.cget("width"))
            now_px = max(1, self._search_entry.winfo_reqwidth())
            chars = int(round(current * max(120, target) / now_px))
            chars = max(8, min(26, chars))
            if chars != current:
                self._search_entry.configure(width=chars)
        except (tk.TclError, ValueError):
            pass

    # ====================================================
    # لیست
    # ====================================================
    def _refresh_list(self):
        for item in self.tree.get_children():
            self.tree.delete(item)

        search = self.search_var.get().strip()
        try:
            rows = inv.list_invoices(search=search)
        except Exception as e:
            print(f"خطا در لیست فاکتورها: {e}")
            rows = []

        tag_by_status = {
            "پرداخت‌شده": "paid",
            "ارسال‌شده": "sent",
            "پیش‌نویس": "draft",
            "لغو‌شده": "cancel",
        }
        for r in rows:
            self.tree.insert("", "end", iid=str(r["id"]), values=(
                r["number"],
                r.get("customer_name") or "—",
                r["issue_date"],
                money_text(r['total']),
                r["status"],
            ), tags=(tag_by_status.get(r["status"], "draft"),))

        self._refresh_kpi(rows)
        self.empty_hint.configure(
            text="" if rows else "هیچ فاکتوری با این جست‌وجو یافت نشد."
        )

    def _refresh_kpi(self, rows):
        total = sum(float(r.get("total") or 0) for r in rows)
        paid = sum(float(r.get("total") or 0) for r in rows
                   if r.get("status") == "پرداخت‌شده")
        pending = sum(float(r.get("total") or 0) for r in rows
                      if r.get("status") in ("ارسال‌شده", "پیش‌نویس"))
        self._kpi_cards["count"].set_value(
            f"{len(rows):,}", "فاکتور ثبت‌شده",
            _monthly_series(rows, "total") and [len(rows), len(rows)])
        self._kpi_cards["total"].set_value(
            money_text(total), "مجموع مبالغ",
            _monthly_series(rows))
        self._kpi_cards["paid"].set_value(
            money_text(paid), "تسویه‌شده",
            _monthly_series(rows, status={"پرداخت‌شده"}))
        self._kpi_cards["pending"].set_value(
            money_text(pending), "در انتظار تسویه",
            _monthly_series(rows, status={"ارسال‌شده", "پیش‌نویس"}))

    # ====================================================
    # جدید / ویرایش
    # ====================================================
    def _new_invoice(self):
        InvoiceDialog(self.original_parent, self, invoice_id=None)

    def _edit_invoice(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("هشدار", "یه فاکتور انتخاب کن")
            return
        InvoiceDialog(self.original_parent, self, invoice_id=int(sel[0]))

    def _delete_invoice(self):
        sel = self.tree.selection()
        if not sel:
            return
        if not messagebox.askyesno("حذف", "مطمئنی؟"):
            return
        inv.delete_invoice(int(sel[0]))
        self._refresh_list()

    def _export_pdf(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("هشدار", "یه فاکتور انتخاب کن")
            return
        try:
            path = inv.build_invoice_pdf(int(sel[0]))
            messagebox.showinfo("موفق", f"PDF ساخته شد:\n{path}")
        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror("خطا", str(e))


# ========================================================
# دیالوگ فاکتور
# ========================================================
class InvoiceDialog:
    def __init__(self, parent, tab, invoice_id=None):
        self.tab = tab
        self.palette = tab.palette
        self.family = family_of(self.palette)
        self.invoice_id = invoice_id
        self.items = []
        self.customers = {}
        self.projects = {}

        self.win = tk.Toplevel(parent)
        self.win.title("فاکتور جدید" if not invoice_id else "ویرایش فاکتور")
        self.win.configure(bg=self.palette["bg"])
        fit_dialog(self.win, 920, 680, parent)

        self._build()

        if invoice_id:
            self._load()

    def _build(self):
        p = self.palette
        family = self.family

        header = tk.Frame(self.win, bg=p["card"])
        header.pack(fill="x")
        tk.Frame(header, bg=p["accent"], width=4).pack(side="right", fill="y")
        head_text = tk.Frame(header, bg=p["card"])
        head_text.pack(side="right", fill="x", expand=True, padx=16, pady=12)
        tk.Label(head_text, text="فاکتور فروش", bg=p["card"], fg=p["text"],
                 anchor="e", font=fa(15, "bold")).pack(anchor="e")
        tk.Label(head_text, text="اطلاعات مشتری، آیتم‌ها و مبالغ",
                 bg=p["card"], fg=p["muted"], anchor="e",
                 font=fa(8, "regular")).pack(anchor="e", pady=(2, 0))

        form_card = SurfaceCard(self.win, p, title="اطلاعات پایه")
        form_card.pack(fill="x", padx=16, pady=(12, 8))
        form = form_card.body

        row1 = tk.Frame(form, bg=p["card"])
        row1.pack(fill="x", pady=4)

        tk.Label(row1, text="مشتری:", bg=p["card"], fg=p["muted"],
                 font=fa(10, "regular"), width=9,
                 anchor="e").pack(side="right")
        self.customer_var = tk.StringVar()
        self.customer_combo = ttk.Combobox(
            row1, textvariable=self.customer_var,
            font=fa(10, "regular"), width=28, state="readonly")
        self.customer_combo.pack(side="right", padx=5)

        tk.Label(row1, text="پروژه:", bg=p["card"], fg=p["muted"],
                 font=fa(10, "regular"), width=9,
                 anchor="e").pack(side="right", padx=(20, 0))
        self.project_var = tk.StringVar()
        self.project_combo = ttk.Combobox(
            row1, textvariable=self.project_var,
            font=fa(10, "regular"), width=28, state="readonly")
        self.project_combo.pack(side="right", padx=5)

        self._load_customers()
        self._load_projects()

        row2 = tk.Frame(form, bg=p["card"])
        row2.pack(fill="x", pady=4)

        tk.Label(row2, text="تاریخ:", bg=p["card"], fg=p["muted"],
                 font=fa(10, "regular"), width=9,
                 anchor="e").pack(side="right")
        self.date_entry = ttk.Entry(row2, font=fa(10, "regular"), width=15)
        self.date_entry.insert(0, datetime.now().strftime("%Y-%m-%d"))
        self.date_entry.pack(side="right", padx=5)

        tk.Label(row2, text="وضعیت:", bg=p["card"], fg=p["muted"],
                 font=fa(10, "regular"), width=9,
                 anchor="e").pack(side="right", padx=(20, 0))
        self.status_var = tk.StringVar(value="پیش‌نویس")
        ttk.Combobox(row2, textvariable=self.status_var,
                     values=["پیش‌نویس", "ارسال‌شده", "پرداخت‌شده", "لغو‌شده"],
                     font=fa(10, "regular"), width=15,
                     state="readonly").pack(side="right", padx=5)

        items_card = SurfaceCard(self.win, p, title="آیتم‌ها")
        items_card.pack(fill="both", expand=True, padx=16, pady=8)
        items_frame = items_card.body

        columns = ("desc", "qty", "price", "total")
        self.items_tree = ttk.Treeview(items_frame, columns=columns,
                                       show="headings", height=8)
        headers = {
            "desc": "شرح",
            "qty": "تعداد",
            "price": "قیمت واحد",
            "total": "جمع",
        }
        for col, text in headers.items():
            self.items_tree.heading(col, text=text)
            self.items_tree.column(col, anchor="center",
                                   width=150 if col != "desc" else 300,
                                   stretch=(col == "desc"))
        scroll = ttk.Scrollbar(items_frame, orient="vertical",
                               command=self.items_tree.yview)
        self.items_tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="left", fill="y")
        self.items_tree.pack(side="right", fill="both", expand=True)

        add_row = tk.Frame(self.win, bg=p["bg"])
        add_row.pack(fill="x", padx=16)

        icon_button(add_row, "add", self._add_item, factory=tk.Button,
                    bg="#06b6d4",
                    relief="flat", padx=15, pady=6, cursor="hand2",
                    ).pack(side="right", padx=5)

        icon_button(add_row, "delete", self._remove_item, factory=tk.Button,
                    bg="#ef4444",
                    relief="flat", padx=15, pady=6, cursor="hand2",
                    ).pack(side="right", padx=5)

        sums_card = SurfaceCard(self.win, p)
        sums_card.pack(fill="x", padx=16, pady=8)
        sums = sums_card.body
        sums.pack_configure(pady=(0, 0))

        tk.Label(sums, text="جمع کل:", bg=p["card"], fg=p["muted"],
                 font=fa(10, "semibold")).pack(side="right")
        self.subtotal_lbl = tk.Label(sums, text="0",
                                     bg=p["card"], fg=p["accent"],
                                     font=fa(11, "semibold"))
        self.subtotal_lbl.pack(side="right", padx=8)

        tk.Label(sums, text="تخفیف (%):", bg=p["card"], fg=p["muted"],
                 font=fa(10, "regular")).pack(side="right", padx=(24, 4))
        self.discount_var = tk.StringVar(value="0")
        self.discount_var.trace("w", lambda *a: self._recalc())
        ttk.Entry(sums, textvariable=self.discount_var,
                  font=fa(10, "regular"), width=6).pack(side="right")

        tk.Label(sums, text="مالیات (%):", bg=p["card"], fg=p["muted"],
                 font=fa(10, "regular")).pack(side="right", padx=(16, 4))
        self.tax_var = tk.StringVar(value="9")
        self.tax_var.trace("w", lambda *a: self._recalc())
        ttk.Entry(sums, textvariable=self.tax_var,
                  font=fa(10, "regular"), width=6).pack(side="right")

        tk.Label(sums, text="قابل پرداخت:", bg=p["card"], fg=p["text"],
                 font=fa(11, "semibold")).pack(side="left", padx=8)
        self.total_lbl = tk.Label(sums, text="0",
                                  bg=p["card"], fg=p["success"],
                                  font=fa(12, "semibold"))
        self.total_lbl.pack(side="left")

        actions = tk.Frame(self.win, bg=p["bg"])
        actions.pack(fill="x", padx=16, pady=(4, 12))

        pill_button(actions, "ذخیره", command=self._save).pack(side="right", padx=5)

        pill_button(actions, "انصراف", command=self.win.destroy).pack(side="right", padx=5)

    def _load_customers(self):
        try:
            from electrocalc.data.database import get_connection
            conn = get_connection()
            cur = conn.cursor()
            cur.execute("SELECT id, name FROM customers ORDER BY name")
            self.customers = {r["name"]: r["id"] for r in cur.fetchall()}
            conn.close()
        except Exception as e:
            print(f"خطا در لود مشتریان: {e}")
            self.customers = {}
        self.customer_combo["values"] = list(self.customers.keys())

    def _load_projects(self):
        try:
            from electrocalc.data.database import get_connection
            conn = get_connection()
            cur = conn.cursor()
            cur.execute("SELECT id, name FROM projects ORDER BY name")
            self.projects = {r["name"]: r["id"] for r in cur.fetchall()}
            conn.close()
        except Exception as e:
            print(f"خطا در لود پروژه‌ها: {e}")
            self.projects = {}
        self.project_combo["values"] = ["—"] + list(self.projects.keys())

    def _add_item(self):
        ItemDialog(self.win, self)

    def _remove_item(self):
        sel = self.items_tree.selection()
        if not sel:
            return
        idx = int(sel[0])
        del self.items[idx]
        self._refresh_items()

    def _refresh_items(self):
        for item in self.items_tree.get_children():
            self.items_tree.delete(item)

        for i, it in enumerate(self.items):
            self.items_tree.insert("", "end", iid=str(i), values=(
                it["description"],
                f"{it['quantity']:,.2f}",
                money_text(it['unit_price']),
                money_text(it['quantity'] * it['unit_price']),
            ))
        self._recalc()

    def _recalc(self):
        subtotal = sum(it["quantity"] * it["unit_price"] for it in self.items)

        try:
            disc = float(self.discount_var.get() or 0)
            tax = float(self.tax_var.get() or 0)
        except ValueError:
            disc = tax = 0

        disc_amt = subtotal * (disc / 100)
        tax_amt = (subtotal - disc_amt) * (tax / 100)
        total = subtotal - disc_amt + tax_amt

        self.subtotal_lbl.config(text=money_text(subtotal))
        self.total_lbl.config(text=money_text(total))

    def _load(self):
        data, items = inv.get_invoice(self.invoice_id)
        if not data:
            return

        if data.get("customer_name"):
            self.customer_var.set(data["customer_name"])
        if data.get("project_name"):
            self.project_var.set(data["project_name"])

        self.date_entry.delete(0, "end")
        self.date_entry.insert(0, data["issue_date"])
        self.status_var.set(data["status"])
        self.discount_var.set(str(data["discount"]))
        self.tax_var.set(str(data["tax"]))

        self.items = [
            {
                "description": it["description"],
                "quantity": it["quantity"],
                "unit_price": it["unit_price"],
                "item_type": it.get("item_type", "کالا"),
            }
            for it in items
        ]
        self._refresh_items()

    def _save(self):
        if not self.items:
            messagebox.showwarning("هشدار", "حداقل یه آیتم اضافه کن")
            return

        customer_id = self.customers.get(self.customer_var.get())
        project_id = self.projects.get(self.project_var.get())

        try:
            disc = float(self.discount_var.get() or 0)
            tax = float(self.tax_var.get() or 0)
        except ValueError:
            disc = tax = 0

        try:
            if self.invoice_id:
                inv.update_invoice(
                    self.invoice_id, customer_id, project_id,
                    self.date_entry.get(), None, self.items,
                    discount=disc, tax=tax, status=self.status_var.get())
            else:
                inv.create_invoice(
                    customer_id, project_id,
                    self.date_entry.get(), None, self.items,
                    discount=disc, tax=tax,
                    created_by=self.tab.username,
                    status=self.status_var.get())

            messagebox.showinfo("موفق", "فاکتور ذخیره شد")
            self.tab._refresh_list()
            self.win.destroy()
        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror("خطا", str(e))


# ========================================================
# دیالوگ آیتم
# ========================================================
class ItemDialog:
    def __init__(self, parent, invoice_dialog):
        self.invoice_dialog = invoice_dialog
        self.palette = invoice_dialog.palette
        self.family = invoice_dialog.family
        p = self.palette

        self.win = tk.Toplevel(parent)
        self.win.title("آیتم جدید")
        fit_dialog(self.win, 430, 320, parent)
        self.win.configure(bg=p["bg"])

        header = tk.Frame(self.win, bg=p["card"])
        header.pack(fill="x")
        tk.Frame(header, bg=p["accent"], width=4).pack(side="right", fill="y")
        tk.Label(header, text="افزودن آیتم", bg=p["card"], fg=p["text"],
                 anchor="e", font=fa(13, "semibold")).pack(
            side="right", padx=14, pady=12)

        form = tk.Frame(self.win, bg=p["bg"])
        form.pack(fill="both", expand=True, padx=20, pady=14)
        form.columnconfigure(1, weight=1)

        tk.Label(form, text="شرح:", bg=p["bg"], fg=p["muted"],
                 font=fa(10, "regular")).grid(row=0, column=0,
                                              sticky="e", pady=6, padx=(0, 8))
        self.desc_entry = ttk.Entry(form, font=fa(10, "regular"), width=30)
        self.desc_entry.grid(row=0, column=1, pady=6, sticky="ew")

        tk.Label(form, text="نوع:", bg=p["bg"], fg=p["muted"],
                 font=fa(10, "regular")).grid(row=1, column=0,
                                              sticky="e", pady=6, padx=(0, 8))
        self.type_var = tk.StringVar(value="کالا")
        ttk.Combobox(form, textvariable=self.type_var,
                     values=["کالا", "خدمات"], width=27,
                     state="readonly").grid(row=1, column=1, pady=6,
                                            sticky="ew")

        tk.Label(form, text="تعداد:", bg=p["bg"], fg=p["muted"],
                 font=fa(10, "regular")).grid(row=2, column=0,
                                              sticky="e", pady=6, padx=(0, 8))
        self.qty_entry = ttk.Entry(form, font=mono(10, "regular"), width=30)
        self.qty_entry.insert(0, "1")
        self.qty_entry.grid(row=2, column=1, pady=6, sticky="ew")

        tk.Label(form, text="قیمت واحد:", bg=p["bg"], fg=p["muted"],
                 font=fa(10, "regular")).grid(row=3, column=0,
                                              sticky="e", pady=6, padx=(0, 8))
        self.price_entry = ttk.Entry(form, font=mono(10, "regular"), width=30)
        self.price_entry.insert(0, "0")
        self.price_entry.grid(row=3, column=1, pady=6, sticky="ew")

        icon_button(self.win, "add", self._save, factory=tk.Button,
                    bg="#10b981",
                    relief="flat", padx=25, pady=8, cursor="hand2",
                    ).pack(pady=10)

    def _save(self):
        try:
            qty = float(self.qty_entry.get())
            price = float(self.price_entry.get())
        except ValueError:
            messagebox.showerror("خطا", "عدد وارد کن")
            return

        desc = self.desc_entry.get().strip()
        if not desc:
            messagebox.showwarning("هشدار", "شرح رو وارد کن")
            return

        self.invoice_dialog.items.append({
            "description": desc,
            "quantity": qty,
            "unit_price": price,
            "item_type": self.type_var.get(),
        })
        self.invoice_dialog._refresh_items()
        self.win.destroy()
