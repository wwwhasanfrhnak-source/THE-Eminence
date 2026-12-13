"""تب گزارش‌ها — با خروجی Excel و PDF."""

import os
import tkinter as tk
from tkinter import ttk, messagebox, StringVar
from pathlib import Path
from datetime import datetime

from electrocalc.config import constants as C
from electrocalc.core import reports as rp
from electrocalc.core import projects as proj
from electrocalc.ui.design_system import fit_dialog, icon_button, pill_button
from electrocalc.ui.premium_components import PageHeader, harmonize_dialog
from electrocalc.ui.scrollable_frame import ScrollableFrame
from electrocalc.ui.virtual_treeview import VirtualTreeview


class ReportsTab(ScrollableFrame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=20)
        self.app = app
        self.build_ui()
        self.refresh()

    def _can_see_all(self):
        return self._can("reports.approve")

    def _can(self, permission):
        if not self.app.current_user:
            return False
        from electrocalc.auth import permissions as perms_module
        return perms_module.has_permission(self.app.current_user, permission)

    def build_ui(self):
        parent = self.inner

        header = PageHeader(parent, self.app.palette, title="گزارش‌ها",
                            subtitle="ثبت و مدیریت گزارش‌های کار روزانه", eyebrow="مستندسازی")
        header.pack(fill="x", pady=(0, 14))

        toolbar = ttk.Frame(parent)
        toolbar.pack(fill="x", pady=(0, 15))

        if self._can("reports.create"):
            icon_button(toolbar, "add", self._new).pack(side="left")
        if self._can("reports.edit"):
            icon_button(toolbar, "edit", self._edit).pack(side="left", padx=5)
        if self._can("reports.delete"):
            icon_button(toolbar, "delete", self._delete).pack(side="left")

        if self._can("reports.approve"):
            icon_button(toolbar, "approve", self._approve).pack(side="left", padx=5)
            icon_button(toolbar, "reject", self._reject).pack(side="left")

        icon_button(toolbar, "refresh", self.refresh).pack(side="left", padx=5)

        # ⭐ دکمه‌های خروجی
        if self._can("reports.export"):
            icon_button(toolbar, "excel", self.export_excel).pack(side="left", padx=5)
            icon_button(toolbar, "pdf", self.export_pdf).pack(side="left")

        # جستجو + فیلتر وضعیت
        search_frame = ttk.Frame(parent)
        search_frame.pack(fill="x", pady=(0, 10))
        ttk.Label(search_frame, text="🔍 جستجو:",
                  font=C.FONT_BODY).pack(side="left", padx=(0, 8))
        self.search_var = StringVar()
        entry = ttk.Entry(search_frame, textvariable=self.search_var, width=25)
        entry.pack(side="left")
        entry.bind("<KeyRelease>", lambda e: self.refresh())

        ttk.Label(search_frame, text="وضعیت:",
                  font=C.FONT_BODY).pack(side="left", padx=(15, 8))
        self.status_var = StringVar(value="همه")
        status_combo = ttk.Combobox(search_frame, textvariable=self.status_var,
                                     values=["همه", "در انتظار تأیید",
                                             "تأیید شده", "رد شده"],
                                     state="readonly", width=15)
        status_combo.pack(side="left")
        status_combo.bind("<<ComboboxSelected>>", lambda e: self.refresh())

        # جدول — نمایش مجازی برای گزارش‌های زیاد
        cols = ("id", "project", "author", "date", "title", "hours", "status")
        headings = ["ID", "پروژه", "مهندس", "تاریخ", "عنوان", "ساعت", "وضعیت"]
        self.tree = VirtualTreeview(parent, columns=cols, headings=headings)

        self.tree.column("id", width=45, anchor="center")
        self.tree.column("project", width=140)
        self.tree.column("author", width=100)
        self.tree.column("date", width=90, anchor="center")
        self.tree.column("title", width=220)
        self.tree.column("hours", width=60, anchor="center")
        self.tree.column("status", width=110, anchor="center")

        self.tree.pack(fill="both", expand=True)

    def refresh(self):
        """پرس‌وجو گزارش‌ها در پس‌زمینه اجرا می‌شود."""
        search = self.search_var.get().strip()

        status_filter = None
        sel_status = self.status_var.get()
        for k, v in rp.STATUS_FA.items():
            if v == sel_status:
                status_filter = k
                break

        author_filter = None
        if not self._can_see_all() and self.app.current_user:
            author_filter = self.app.current_user["username"]

        def _worker():
            return rp.list_reports(search, author_filter, status_filter)

        def _callback(rows):
            table_rows = []
            for r in rows:
                status_fa = rp.STATUS_FA.get(r["status"], r["status"])
                table_rows.append((
                    str(r["id"]),
                    (r["id"], r["project_name"] or "-", r["author"],
                     r["report_date"] or "-", r["title"],
                     f"{r['hours']:.1f}", status_fa),
                ))
            self.tree.set_rows(table_rows)

        def _error_cb(exc):
            print(f"خطا در بازخوانی گزارش‌ها: {exc}")

        self.app.bg_processor.submit_io(
            _worker, callback=_callback, error_callback=_error_cb
        )

    def _selected_id(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("هشدار", "اول یک گزارش را انتخاب کنید.")
            return None
        return int(sel[0])

    def _new(self):
        if not self._can("reports.create"):
            messagebox.showerror("دسترسی", "مجوز ثبت گزارش را ندارید.")
            return
        if not proj.list_projects():
            messagebox.showwarning("هشدار",
                                   "اول باید حداقل یک پروژه بسازید.")
            return
        ReportDialog(self.winfo_toplevel(), on_done=self.refresh,
                     author=(self.app.current_user["username"]
                             if self.app.current_user else ""))

    def _edit(self):
        if not self._can("reports.edit"):
            messagebox.showerror("دسترسی", "مجوز ویرایش گزارش را ندارید.")
            return
        rid = self._selected_id()
        if not rid:
            return
        r = rp.get_report(rid)
        if r and not self._can_see_all() and r["author"] != (self.app.current_user or {}).get("username"):
            messagebox.showerror("خطا", "فقط می‌توانید گزارش‌های خودتان را ویرایش کنید.")
            return
        ReportDialog(self.winfo_toplevel(), on_done=self.refresh, report_id=rid)

    def _delete(self):
        if not self._can("reports.delete"):
            messagebox.showerror("دسترسی", "مجوز حذف گزارش را ندارید.")
            return
        rid = self._selected_id()
        if not rid:
            return
        if not messagebox.askyesno("تأیید", "این گزارش حذف شود؟"):
            return
        rp.delete_report(rid)
        self.refresh()

    def _approve(self):
        if not self._can("reports.approve"):
            messagebox.showerror("دسترسی", "مجوز تأیید گزارش را ندارید.")
            return
        rid = self._selected_id()
        if not rid:
            return
        username = (self.app.current_user["username"]
                    if self.app.current_user else "admin")
        rp.approve_report(rid, username)
        self.refresh()

    def _reject(self):
        if not self._can("reports.approve"):
            messagebox.showerror("دسترسی", "مجوز رد گزارش را ندارید.")
            return
        rid = self._selected_id()
        if not rid:
            return
        username = (self.app.current_user["username"]
                    if self.app.current_user else "admin")
        rp.reject_report(rid, username)
        self.refresh()

    # ========================================================
    # خروجی Excel
    # ========================================================
    def _get_export_data(self):
        """داده‌های جدول برای خروجی."""
        headers = ["پروژه", "مهندس", "تاریخ", "عنوان", "ساعت", "وضعیت"]

        rows = []
        for vals in self.tree.iter_values():
            # vals: (id, project, author, date, title, hours, status)
            rows.append((
                vals[1],  # project
                vals[2],  # author
                vals[3],  # date
                vals[4],  # title
                vals[5],  # hours
                vals[6],  # status
            ))
        return headers, rows

    def export_excel(self):
        if not self._can("reports.export"):
            messagebox.showerror("دسترسی", "مجوز خروجی گزارش را ندارید.")
            return
        try:
            from electrocalc.core import export

            headers, rows = self._get_export_data()
            if not rows:
                messagebox.showwarning("هشدار", "چیزی برای خروجی نیست.")
                return

            path = export.export_to_excel(
                headers, rows,
                title="گزارش‌ها",
                filename=f"reports_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx",
            )

            if messagebox.askyesno("موفق",
                                     f"فایل ذخیره شد:\n{path}\n\n"
                                     "پوشه باز شود؟"):
                os.startfile(str(Path(path).parent))
        except Exception as e:
            messagebox.showerror("خطا", str(e))

    # ========================================================
    # خروجی PDF
    # ========================================================
    def export_pdf(self):
        if not self._can("reports.export"):
            messagebox.showerror("دسترسی", "مجوز خروجی گزارش را ندارید.")
            return
        try:
            from electrocalc.core import export

            headers, rows = self._get_export_data()
            if not rows:
                messagebox.showwarning("هشدار", "چیزی برای خروجی نیست.")
                return

            path = export.export_to_pdf(
                headers, rows,
                title="گزارش‌ها",
                filename=f"reports_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf",
            )

            if messagebox.askyesno("موفق",
                                     f"فایل ذخیره شد:\n{path}\n\n"
                                     "فایل باز شود؟"):
                os.startfile(path)
        except Exception as e:
            messagebox.showerror("خطا", str(e))


# ========================================================
# پنجره ثبت/ویرایش گزارش
# ========================================================
class ReportDialog:
    def __init__(self, parent, on_done=None, report_id=None, author=""):
        self.on_done = on_done
        self.report_id = report_id
        self.author = author

        self.win = tk.Toplevel(parent)
        self.win.title("گزارش جدید" if not report_id else "ویرایش گزارش")
        fit_dialog(self.win, 520, 600, parent)
        self.win.configure(bg=C.COLOR_BG)
        self.win.transient(parent)
        self.win.grab_set()
        self._build_ui()
        harmonize_dialog(self.win)
        if report_id:
            self._load()

    def _build_ui(self):
        tk.Label(self.win,
                 text="➕ گزارش جدید" if not self.report_id else "✏️ ویرایش گزارش",
                 font=C.FONT_TITLE, bg=C.COLOR_BG,
                 fg=C.COLOR_HEADER_BG).pack(pady=(20, 15))

        f = tk.Frame(self.win, bg=C.COLOR_BG)
        f.pack(padx=30, fill="x")

        self.project_var = StringVar()
        self.date_var = StringVar()
        self.title_var = StringVar()
        self.hours_var = StringVar(value="0")

        # پروژه
        tk.Label(f, text="پروژه *:", font=C.FONT_BODY, bg=C.COLOR_BG).grid(
            row=0, column=0, sticky="w", pady=6)
        projects = proj.list_projects()
        self.project_map = {}
        project_display = []
        for p in projects:
            display = f"{p['id']} - {p['name']}"
            project_display.append(display)
            self.project_map[display] = p["id"]
        project_combo = ttk.Combobox(f, textvariable=self.project_var,
                                      values=project_display,
                                      state="readonly", width=30)
        project_combo.grid(row=0, column=1, pady=6, sticky="ew")
        if project_display:
            project_combo.current(0)

        # تاریخ
        tk.Label(f, text="تاریخ *:", font=C.FONT_BODY, bg=C.COLOR_BG).grid(
            row=1, column=0, sticky="w", pady=6)
        self.date_var.set(datetime.now().strftime("%Y-%m-%d"))
        ttk.Entry(f, textvariable=self.date_var, width=30).grid(
            row=1, column=1, pady=6, sticky="ew")

        # عنوان
        tk.Label(f, text="عنوان *:", font=C.FONT_BODY, bg=C.COLOR_BG).grid(
            row=2, column=0, sticky="w", pady=6)
        ttk.Entry(f, textvariable=self.title_var, width=30).grid(
            row=2, column=1, pady=6, sticky="ew")

        # ساعت
        tk.Label(f, text="ساعت کار:", font=C.FONT_BODY, bg=C.COLOR_BG).grid(
            row=3, column=0, sticky="w", pady=6)
        ttk.Entry(f, textvariable=self.hours_var, width=30).grid(
            row=3, column=1, pady=6, sticky="ew")

        # توضیحات
        tk.Label(f, text="توضیحات:", font=C.FONT_BODY, bg=C.COLOR_BG).grid(
            row=4, column=0, sticky="nw", pady=6)
        self.desc_text = tk.Text(f, width=30, height=10, font=C.FONT_BODY)
        self.desc_text.grid(row=4, column=1, pady=6, sticky="ew")

        f.columnconfigure(1, weight=1)

        btns = tk.Frame(self.win, bg=C.COLOR_BG)
        btns.pack(pady=20)
        pill_button(btns, "ذخیره", command=self._save).pack(
            side="left", padx=5, ipadx=20, ipady=4)
        pill_button(btns, "انصراف", command=self.win.destroy).pack(
            side="left", padx=5, ipadx=20, ipady=4)

    def _load(self):
        r = rp.get_report(self.report_id)
        if not r:
            return
        display = f"{r['project_id']} - {r['project_name']}"
        self.project_var.set(display)
        self.date_var.set(r["report_date"] or "")
        self.title_var.set(r["title"] or "")
        self.hours_var.set(str(r["hours"] or 0))
        self.desc_text.insert("1.0", r["description"] or "")

    def _save(self):
        try:
            project_id = self.project_map.get(self.project_var.get())
            if not project_id:
                raise ValueError("پروژه را انتخاب کنید.")

            try:
                hours = float(self.hours_var.get().strip() or "0")
            except ValueError:
                raise ValueError("ساعت کار باید عدد باشد.")

            desc = self.desc_text.get("1.0", "end").strip()

            if self.report_id:
                rp.update_report(self.report_id, project_id,
                                  self.date_var.get(), self.title_var.get(),
                                  desc, hours)
            else:
                rp.create_report(project_id, self.author,
                                  self.date_var.get(), self.title_var.get(),
                                  desc, hours)
            self.win.destroy()
            if self.on_done:
                self.on_done()
        except Exception as e:
            messagebox.showerror("خطا", str(e), parent=self.win)