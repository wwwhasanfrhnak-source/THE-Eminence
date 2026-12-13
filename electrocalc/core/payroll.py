"""ماژول مدیریت پرسنل، تنظیمات مالیات و بیمه، محاسبه حقوق و صدور فیش."""

import ast
import json
import math
import os
import sqlite3
from collections.abc import Mapping
from datetime import date, datetime, timedelta
from typing import Any

try:
    import jdatetime
except ImportError:  # pragma: no cover - dependency declared in requirements.txt
    jdatetime = None
from electrocalc.data.database import get_connection
from electrocalc.core.audit import log_action
from electrocalc.utils.paths import exports_dir


def _now():
    return datetime.now().isoformat()


def _actor_username(user):
    """نام کاربری را از دیکشنری/ردیف کاربر یا رشته استخراج می‌کند."""
    if isinstance(user, Mapping):
        return str(user.get("username") or "")
    return str(user or "")


def _authorize(user, *permissions):
    """کنترل دسترسی در لایه سرویس.

    وقتی شیء کاربر (دیکشنری/ردیف احراز هویت‌شده) داده شود، مجوز به‌صورت
    واقعی بررسی می‌شود. رشته ساده فقط برای فراخوانی‌های سیستمی/تست‌های
    قدیمی پذیرفته می‌شود و کنترل دسترسی UI جایگزین آن نیست.
    """
    if user is None or isinstance(user, str):
        return
    from electrocalc.auth import permissions as perm_module

    if not perm_module.has_any_permission(user, permissions):
        raise PermissionError(
            "مجوز لازم برای این عملیات حقوق و دستمزد را ندارید."
        )


def _number(value, field, default=0.0, minimum=0.0):
    """تبدیل و اعتبارسنجی عددی؛ مقادیر منفی/غیرمتناهی رد می‌شوند."""
    if value is None or value == "":
        value = default
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"مقدار «{field}» باید عددی باشد.")
    if not math.isfinite(number):
        raise ValueError(f"مقدار «{field}» باید عددی متناهی باشد.")
    if minimum is not None and number < minimum:
        raise ValueError(f"مقدار «{field}» نمی‌تواند کمتر از {minimum} باشد.")
    return number


# نرخ‌های قانونی در این ماژول تعریف نمی‌شوند؛ مدیر باید آن‌ها را در
# «تنظیمات مالیات و بیمه» ثبت کند. این مقدار فقط برای سازگاری امضای توابع
# باقی مانده و هرگز به‌عنوان نرخ واقعی استفاده نمی‌شود.
DEFAULT_TAX_BRACKETS_IR1403 = []


def get_payroll_config(country="IR", year=1403, user=None):
    """دریافت تنظیمات از دیتابیس؛ نبود تنظیمات یک خطای صریح است."""
    _authorize(user, "payroll.view")
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT * FROM payroll_configs WHERE country = ? AND year = ? AND is_active = 1",
            (country, year),
        )
        row = cur.fetchone()
        if not row:
            raise ValueError(
                f"تنظیمات حقوق برای کشور {country} و سال {year} ثبت نشده است. "
                "ابتدا در بخش «تنظیمات مالیات و بیمه» نرخ‌ها و پله‌های مالیاتی را ثبت کنید."
            )

        res = dict(row)
        try:
            res["tax_brackets"] = json.loads(res.get("tax_brackets_json") or "[]")
        except (TypeError, ValueError):
            res["tax_brackets"] = []
        return res
    finally:
        conn.close()


def save_payroll_config(data, user=None):
    """ذخیره‌سازی تنظیمات مالیات و بیمه با اعتبارسنجی کامل."""
    _authorize(user, "payroll.settings")

    country = str(data.get("country", "IR")).upper().strip() or "IR"
    try:
        year = int(data.get("year", 1403))
    except (TypeError, ValueError):
        raise ValueError("سال تنظیمات باید عدد صحیح باشد.")
    if not 1300 <= year <= 1600:
        raise ValueError("سال تنظیمات خارج از بازه معتبر است.")

    title = str(data.get("title", f"قوانین حقوق {country} {year}")).strip()
    tax_exemption = _number(
        data.get("tax_exemption_monthly"), "سقف معافیت مالیاتی", 0.0, 0.0
    )
    emp_ins = _number(
        data.get("employee_insurance_rate"), "نرخ بیمه کارمند", 0.0, 0.0
    )
    empr_ins = _number(
        data.get("employer_insurance_rate"), "نرخ بیمه کارفرما", 0.0, 0.0
    )
    overtime_rate = _number(
        data.get("overtime_rate"), "ضریب اضافه‌کاری", 1.4, 0.0
    )
    work_hours = _number(
        data.get("work_hours_monthly"), "ساعات کار ماهانه", 176.0, 1.0
    )
    housing = _number(
        data.get("housing_allowance_default"), "حق مسکن پیش‌فرض", 0.0, 0.0
    )
    food = _number(
        data.get("food_allowance_default"), "بن کارگری پیش‌فرض", 0.0, 0.0
    )
    child = _number(
        data.get("child_allowance_per_child"), "حق اولاد پیش‌فرض", 0.0, 0.0
    )

    for rate, label in ((emp_ins, "بیمه کارمند"), (empr_ins, "بیمه کارفرما")):
        if rate > 1:
            raise ValueError(f"نرخ {label} باید بین ۰ و ۱ (یا ۰ تا ۱۰۰ درصد) باشد.")

    tax_brackets = data.get("tax_brackets", DEFAULT_TAX_BRACKETS_IR1403)
    if not isinstance(tax_brackets, list):
        raise ValueError("پله‌های مالیاتی باید یک فهرست JSON باشند.")
    normalized_brackets = []
    for index, bracket in enumerate(tax_brackets, 1):
        if not isinstance(bracket, dict):
            raise ValueError(f"پله مالیاتی شماره {index} نامعتبر است.")
        b_min = _number(bracket.get("min"), f"حد پایین پله {index}", 0.0, 0.0)
        b_max = _number(
            bracket.get("max"),
            f"حد بالای پله {index}",
            999_999_999_999.0,
            b_min,
        )
        b_rate = _number(bracket.get("rate"), f"نرخ پله {index}", 0.0, 0.0)
        if b_rate > 1:
            raise ValueError(f"نرخ پله {index} باید بین ۰ و ۱ باشد.")
        if b_max < b_min:
            raise ValueError(f"حد بالای پله {index} نباید کمتر از حد پایین باشد.")
        normalized_brackets.append({"min": b_min, "max": b_max, "rate": b_rate})

    brackets_json = json.dumps(normalized_brackets, ensure_ascii=False)
    now_str = _now()

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO payroll_configs (
                title, country, year, tax_exemption_monthly, tax_brackets_json,
                employee_insurance_rate, employer_insurance_rate, overtime_rate,
                work_hours_monthly, housing_allowance_default, food_allowance_default,
                child_allowance_per_child, is_active, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            ON CONFLICT(country, year) DO UPDATE SET
                title = excluded.title,
                tax_exemption_monthly = excluded.tax_exemption_monthly,
                tax_brackets_json = excluded.tax_brackets_json,
                employee_insurance_rate = excluded.employee_insurance_rate,
                employer_insurance_rate = excluded.employer_insurance_rate,
                overtime_rate = excluded.overtime_rate,
                work_hours_monthly = excluded.work_hours_monthly,
                housing_allowance_default = excluded.housing_allowance_default,
                food_allowance_default = excluded.food_allowance_default,
                child_allowance_per_child = excluded.child_allowance_per_child,
                is_active = 1,
                updated_at = excluded.updated_at
            """,
            (
                title, country, year, tax_exemption, brackets_json,
                emp_ins, empr_ins, overtime_rate, work_hours,
                housing, food, child, now_str, now_str,
            ),
        )
        conn.commit()

        username = _actor_username(user)
        try:
            log_action(
                username=username,
                action="payroll_config_save",
                object_type="payroll_config",
                description=f"تنظیمات مالیاتی/بیمه‌ای {country}-{year} به‌روزرسانی شد.",
            )
        except Exception:
            pass
        return get_payroll_config(country, year)
    finally:
        conn.close()



# ========================================================
# ۲) مدیریت پرسنل (Employees)
# ========================================================
def create_employee(data, user=None):
    """ثبت پرونده جدید برای پرسنل."""
    _authorize(user, "payroll.employees.manage")
    conn = get_connection()
    try:
        cur = conn.cursor()
        personnel_code = str(data.get("personnel_code", "")).strip()
        full_name = str(data.get("full_name", "")).strip()
        if not personnel_code or not full_name:
            raise ValueError("کد پرسنلی و نام کامل الزامی هستند.")

        base_salary = _number(data.get("base_salary"), "حقوق پایه", 0.0, 0.0)
        daily_rate = _number(data.get("daily_rate"), "دستمزد روزانه", 0.0, 0.0)
        hourly_rate = _number(data.get("hourly_rate"), "دستمزد ساعتی", 0.0, 0.0)

        existing = cur.execute(
            "SELECT 1 FROM employees WHERE personnel_code = ?",
            (personnel_code,),
        ).fetchone()
        if existing:
            raise ValueError(
                f"کد پرسنلی «{personnel_code}» قبلاً برای پرسنل دیگری ثبت شده است."
            )

        now_str = _now()
        cur.execute(
            """
            INSERT INTO employees (
                user_id, username, personnel_code, national_id, full_name,
                job_title, department, phone, base_salary, daily_rate, hourly_rate,
                employment_type, bank_name, bank_account, iban, insurance_no,
                tax_country, tax_year, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data.get("user_id"),
                data.get("username"),
                personnel_code,
                data.get("national_id"),
                full_name,
                data.get("job_title", "کارمند"),
                data.get("department", "عمومی"),
                data.get("phone"),
                base_salary,
                daily_rate,
                hourly_rate,
                data.get("employment_type", "full_time"),
                data.get("bank_name"),
                data.get("bank_account"),
                data.get("iban"),
                data.get("insurance_no"),
                data.get("tax_country", "IR"),
                int(data.get("tax_year", 1403)),
                data.get("status", "active"),
                now_str,
                now_str,
            ),
        )
        conn.commit()
        emp_id = cur.lastrowid

        username = _actor_username(user)
        try:
            log_action(
                username=username,
                action="employee_create",
                object_type="employee",
                object_id=emp_id,
                description=f"پرونده پرسنلی {full_name} ({personnel_code}) ایجاد شد.",
            )
        except Exception:
            pass
        return get_employee(emp_id)
    finally:
        conn.close()


def update_employee(employee_id, data, user=None):
    """ویرایش پرونده پرسنلی؛ فیلدهای ارسال‌نشده مقدار قبلی خود را حفظ می‌کنند."""
    _authorize(user, "payroll.employees.manage")
    current = get_employee(employee_id)
    if not current:
        raise ValueError(f"پرسنل با شناسه {employee_id} یافت نشد.")
    conn = get_connection()
    try:
        cur = conn.cursor()
        merged = dict(current)
        for key, value in data.items():
            if value is not None:
                merged[key] = value
        personnel_code = str(merged.get("personnel_code") or "").strip()
        full_name = str(merged.get("full_name") or "").strip()
        if not personnel_code or not full_name:
            raise ValueError("کد پرسنلی و نام کامل الزامی هستند.")
        duplicate = cur.execute(
            "SELECT 1 FROM employees WHERE personnel_code = ? AND id <> ?",
            (personnel_code, employee_id),
        ).fetchone()
        if duplicate:
            raise ValueError(
                f"کد پرسنلی «{personnel_code}» قبلاً برای پرسنل دیگری ثبت شده است."
            )
        try:
            tax_year = int(merged.get("tax_year", 1403))
        except (TypeError, ValueError):
            raise ValueError("سال مالی پرسنل باید عدد صحیح باشد.")
        now_str = _now()
        cur.execute(
            """
            UPDATE employees SET
                user_id = ?,
                username = ?,
                personnel_code = ?,
                national_id = ?,
                full_name = ?,
                job_title = ?,
                department = ?,
                phone = ?,
                base_salary = ?,
                daily_rate = ?,
                hourly_rate = ?,
                employment_type = ?,
                bank_name = ?,
                bank_account = ?,
                iban = ?,
                insurance_no = ?,
                tax_country = ?,
                tax_year = ?,
                status = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                merged.get("user_id"),
                merged.get("username"),
                personnel_code,
                merged.get("national_id"),
                full_name,
                merged.get("job_title"),
                merged.get("department"),
                merged.get("phone"),
                _number(merged.get("base_salary"), "حقوق پایه", 0.0, 0.0),
                _number(merged.get("daily_rate"), "دستمزد روزانه", 0.0, 0.0),
                _number(merged.get("hourly_rate"), "دستمزد ساعتی", 0.0, 0.0),
                merged.get("employment_type"),
                merged.get("bank_name"),
                merged.get("bank_account"),
                merged.get("iban"),
                merged.get("insurance_no"),
                merged.get("tax_country", "IR"),
                tax_year,
                merged.get("status", "active"),
                now_str,
                employee_id,
            ),
        )
        conn.commit()

        username = _actor_username(user)
        try:
            log_action(
                username=username,
                action="employee_update",
                object_type="employee",
                object_id=employee_id,
                description=f"ویرایش پرونده پرسنل شناسه {employee_id}.",
            )
        except Exception:
            pass
        return get_employee(employee_id)
    finally:
        conn.close()


def get_employee(employee_id, user=None):
    """دریافت مشخصات پرسنل با شناسه."""
    _authorize(user, "payroll.view")
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM employees WHERE id = ?", (employee_id,))
        row = cur.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def list_employees(search="", status="all", user=None):
    """لیست پرسنل با امکان فیلتر و جست‌وجو."""
    _authorize(user, "payroll.view")
    conn = get_connection()
    try:
        cur = conn.cursor()
        query = "SELECT * FROM employees WHERE 1=1"
        params = []
        if status and status != "all":
            query += " AND status = ?"
            params.append(status)

        if search:
            query += " AND (full_name LIKE ? OR personnel_code LIKE ? OR national_id LIKE ? OR department LIKE ?)"
            s = f"%{search}%"
            params.extend([s, s, s, s])

        query += " ORDER BY id DESC"
        cur.execute(query, params)
        return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()


def delete_employee(employee_id, user=None):
    """حذف/بایگانی پرونده پرسنل با حفظ سابقه فیش‌های حقوقی."""
    _authorize(user, "payroll.employees.manage")
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT COUNT(*) FROM payroll_slips WHERE employee_id = ?",
            (employee_id,),
        )
        has_slips = int(cur.fetchone()[0]) > 0
        if has_slips:
            # سابقه حقوق نباید با حذف پرسنل از بین برود؛ پرونده بایگانی می‌شود.
            cur.execute(
                "UPDATE employees SET status = 'archived', updated_at = ? WHERE id = ?",
                (_now(), employee_id),
            )
        else:
            cur.execute("DELETE FROM employees WHERE id = ?", (employee_id,))
        conn.commit()

        username = _actor_username(user)
        try:
            log_action(
                username=username,
                action="employee_delete",
                object_type="employee",
                object_id=employee_id,
                description=(
                    f"پرونده پرسنلی شناسه {employee_id} بایگانی شد (سابقه حقوق دارد)."
                    if has_slips
                    else f"پرونده پرسنلی شناسه {employee_id} حذف شد."
                ),
            )
        except Exception:
            pass
        return True
    finally:
        conn.close()


def _employee_exists(cur, employee_id):
    row = cur.execute("SELECT id FROM employees WHERE id = ?", (employee_id,)).fetchone()
    if not row:
        raise ValueError(f"پرسنل با شناسه {employee_id} یافت نشد.")


def _history_values(data, employee=None):
    source = dict(employee or {})
    source.update(data or {})
    return (
        _number(source.get("base_salary"), "حقوق پایه", 0.0, 0.0),
        _number(source.get("daily_rate"), "دستمزد روزانه", 0.0, 0.0),
        _number(source.get("hourly_rate"), "دستمزد ساعتی", 0.0, 0.0),
    )


def record_employee_salary_change(employee_id, data, user=None):
    """ثبت تغییر حقوق با تاریخ اعتبار؛ رکوردهای قبلی دست‌نخورده می‌مانند."""
    _authorize(user, "payroll.employees.manage")
    effective_date = str((data or {}).get("effective_date") or date.today().isoformat()).strip()
    try:
        date.fromisoformat(effective_date)
    except ValueError:
        raise ValueError("تاریخ اعتبار حقوق باید به قالب YYYY-MM-DD باشد.")
    conn = get_connection()
    try:
        cur = conn.cursor()
        _employee_exists(cur, employee_id)
        base_salary, daily_rate, hourly_rate = _history_values(data, get_employee(employee_id))
        now_str = _now()
        cur.execute(
            """
            INSERT INTO employee_salary_history (
                employee_id, effective_date, base_salary, daily_rate, hourly_rate,
                change_reason, created_by, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                employee_id,
                effective_date,
                base_salary,
                daily_rate,
                hourly_rate,
                str((data or {}).get("change_reason") or "").strip(),
                _actor_username(user) or "system",
                now_str,
            ),
        )
        conn.commit()
        return dict(cur.execute(
            "SELECT * FROM employee_salary_history WHERE id = ?", (cur.lastrowid,)
        ).fetchone())
    finally:
        conn.close()


def get_employee_salary_history(employee_id, user=None):
    """تاریخچه تغییرات حقوق یک پرسنل."""
    _authorize(user, "payroll.view")
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT * FROM employee_salary_history WHERE employee_id = ? ORDER BY effective_date DESC, id DESC",
            (employee_id,),
        )
        return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()


def _service_period(employee, on_date=None):
    """سابقه خدمت بر اساس hire_date تا تاریخ محاسبه؛ بدون نرخ قانونی."""
    hire = str((employee or {}).get("hire_date") or "").strip()
    if not hire:
        return {"hire_date": None, "service_years": 0.0, "service_months": 0}
    try:
        start = date.fromisoformat(hire)
    except ValueError:
        return {"hire_date": hire, "service_years": 0.0, "service_months": 0}
    end_text = str(on_date or date.today().isoformat()).strip()
    try:
        end = date.fromisoformat(end_text)
    except ValueError:
        end = date.today()
    if end < start:
        return {"hire_date": hire, "service_years": 0.0, "service_months": 0}
    months = (end.year - start.year) * 12 + (end.month - start.month)
    if end.day < start.day:
        months -= 1
    months = max(0, months)
    return {
        "hire_date": hire,
        "service_years": round(months / 12.0, 4),
        "service_months": months,
    }


def _active_salary_history(employee, on_date=None):
    on_date = on_date or date.today().isoformat()
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT * FROM employee_salary_history
            WHERE employee_id = ? AND effective_date <= ?
            ORDER BY effective_date DESC, id DESC LIMIT 1
            """,
            (employee["id"], on_date),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


# ========================================================
# ۳) قواعد قابل تنظیم، فرمول‌ها و حضور/شیفت
# ========================================================
_ALLOWED_RULE_CATEGORIES = {"earning", "deduction", "tax", "insurance", "bonus", "commission"}
_ALLOWED_RULE_TYPES = {"fixed", "percentage", "bracket", "formula"}
_ALLOWED_ATTENDANCE_TYPES = {"", "paid", "unpaid", "absence", "leave"}


def _rule_date(value, field="تاریخ"):
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        raise ValueError(f"{field} باید به قالب YYYY-MM-DD باشد.")


def _validate_formula(expression):
    """اعتبارسنجی نحوی فرمول بدون اجرای آن؛ مقادیر هرگز hard-code نیستند."""
    if expression is None:
        return
    text = str(expression).strip()
    if not text:
        return
    if len(text) > 1000:
        raise ValueError("طول فرمول بیش از حد مجاز است.")
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"فرمول نامعتبر است: {exc.msg}") from exc
    allowed_nodes = (
        ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Name,
        ast.Load, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.Pow,
        ast.USub, ast.UAdd, ast.FloorDiv,
    )
    for node in ast.walk(tree):
        if not isinstance(node, allowed_nodes):
            raise ValueError("فرمول فقط می‌تواند شامل اعداد، متغیرها و عملیات حسابی باشد.")


def _safe_formula(expression, variables):
    """ارزیابی فرمول حسابی محدود؛ بدون دسترسی به builtins یا فایل‌سیستم."""
    expression = str(expression or "").strip()
    if not expression:
        raise ValueError("عبارت فرمول خالی است.")
    _validate_formula(expression)
    tree = ast.parse(expression, mode="eval")

    def _number(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.Name) and node.id in variables:
            return float(variables[node.id])
        raise ValueError(f"متغیر یا مقدار نامعتبر در فرمول: {getattr(node, 'id', 'expression')}")

    def _eval(node):
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant):
            return _number(node)
        if isinstance(node, ast.Name):
            return _number(node)
        if isinstance(node, ast.UnaryOp):
            value = _eval(node.operand)
            if isinstance(node.op, ast.USub):
                return -value
            if isinstance(node.op, ast.UAdd):
                return value
        if isinstance(node, ast.BinOp):
            left, right = _eval(node.left), _eval(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                if right == 0:
                    raise ValueError("تقسیم بر صفر در فرمول مجاز نیست.")
                return left / right
            if isinstance(node.op, ast.Mod):
                if right == 0:
                    raise ValueError("باقیمانده بر صفر در فرمول مجاز نیست.")
                return left % right
            if isinstance(node.op, ast.FloorDiv):
                if right == 0:
                    raise ValueError("تقسیم صحیح بر صفر در فرمول مجاز نیست.")
                return left // right
            if isinstance(node.op, ast.Pow):
                # توان‌های بزرگ می‌توانند OverflowError یا اعداد نجومی تولید
                # کنند؛ نتیجه باید متناهی بماند تا موتور حقوق پایدار باشد.
                if abs(right) > 128:
                    raise ValueError("توان در فرمول بیش از حد مجاز است.")
                try:
                    powered = left ** right
                except OverflowError as exc:
                    raise ValueError("نتیجه توان در فرمول بیش از حد بزرگ است.") from exc
                if isinstance(powered, complex):
                    raise ValueError("نتیجه فرمول باید عددی حقیقی باشد.")
                return powered
        raise ValueError("عبارت فرمول پشتیبانی نمی‌شود.")

    try:
        result = _eval(tree)
    except OverflowError as exc:
        raise ValueError("نتیجه فرمول بیش از حد بزرگ است.") from exc
    if not isinstance(result, (int, float)) or isinstance(result, bool):
        raise ValueError("نتیجه فرمول باید عددی باشد.")
    if not math.isfinite(result):
        raise ValueError("نتیجه فرمول باید عددی متناهی باشد.")
    return float(result)


def _rule_applies(rule, employee, on_date=None):
    on_date = on_date or date.today().isoformat()
    if not rule.get("is_enabled", 1):
        return False
    start = rule.get("start_date")
    end = rule.get("end_date")
    if start and on_date < str(start):
        return False
    if end and on_date > str(end):
        return False
    target = str(rule.get("target_type") or "all").lower()
    if target == "all":
        return True
    if target == "employee":
        return str(employee.get("id")) == str(rule.get("target_value") or "")
    if target == "department":
        return str(employee.get("department") or "") == str(rule.get("target_value") or "")
    if target == "employment_type":
        return str(employee.get("employment_type") or "") == str(rule.get("target_value") or "")
    return False


def _rule_amount(rule, variables):
    rule_type = str(rule.get("rule_type") or "fixed").lower()
    if rule_type == "fixed":
        return _number(rule.get("fixed_amount"), "مبلغ ثابت قاعده", 0.0, 0.0)
    if rule_type == "percentage":
        base = _number(variables.get(rule.get("base_variable") or "base_salary"), "متغیر پایه قاعده", 0.0, 0.0)
        rate = _number(rule.get("percentage_rate"), "درصد قاعده", 0.0, 0.0)
        return base * rate
    if rule_type == "formula":
        return _safe_formula(rule.get("formula_expression"), variables)
    if rule_type == "bracket":
        try:
            brackets = json.loads(rule.get("brackets_json") or "[]")
        except (TypeError, ValueError):
            raise ValueError("پله‌های قاعده JSON معتبر نیست.")
        amount = _number(variables.get(rule.get("base_variable") or "base_salary"), "متغیر پایه قاعده", 0.0, 0.0)
        exemption = _number(rule.get("exemption_amount"), "معافیت قاعده", 0.0, 0.0)
        taxable = max(0.0, amount - exemption)
        total = 0.0
        for bracket in brackets:
            if not isinstance(bracket, dict):
                continue
            minimum = _number(bracket.get("min"), "حد پایین پله", 0.0, 0.0)
            maximum = _number(bracket.get("max"), "حد بالای پله", 999_999_999_999.0, minimum)
            rate = _number(bracket.get("rate"), "نرخ پله", 0.0, 0.0)
            if taxable > minimum:
                total += (min(taxable, maximum) - minimum) * rate
        return total
    raise ValueError(f"نوع قاعده «{rule_type}» پشتیبانی نمی‌شود.")


def list_payroll_rules(include_inactive=False, user=None):
    _authorize(user, "payroll.view")
    conn = get_connection()
    try:
        query = "SELECT * FROM payroll_rules"
        if not include_inactive:
            query += " WHERE is_enabled = 1"
        query += " ORDER BY category, title, id"
        return [dict(row) for row in conn.execute(query).fetchall()]
    finally:
        conn.close()


def get_payroll_rule(rule_id, user=None):
    _authorize(user, "payroll.view")
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM payroll_rules WHERE id = ?", (rule_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def save_payroll_rule(data, user=None):
    """ایجاد/ویرایش قانون؛ هیچ نرخ یا فرمولی به‌صورت پیش‌فرض درج نمی‌شود."""
    _authorize(user, "payroll.rules.manage")
    data = dict(data or {})
    rule_code = str(data.get("rule_code") or "").strip()
    title = str(data.get("title") or "").strip()
    category = str(data.get("category") or "earning").strip().lower()
    rule_type = str(data.get("rule_type") or "fixed").strip().lower()
    if not rule_code or not title:
        raise ValueError("کد و عنوان قاعده الزامی هستند.")
    if category not in _ALLOWED_RULE_CATEGORIES:
        raise ValueError("دسته‌بندی قاعده نامعتبر است.")
    if rule_type not in _ALLOWED_RULE_TYPES:
        raise ValueError("نوع قاعده نامعتبر است.")
    formula = data.get("formula_expression")
    _validate_formula(formula)
    start_date = _rule_date(data.get("start_date"), "تاریخ شروع")
    end_date = _rule_date(data.get("end_date"), "تاریخ پایان")
    if start_date and end_date and end_date < start_date:
        raise ValueError("تاریخ پایان نمی‌تواند قبل از تاریخ شروع باشد.")

    conn = get_connection()
    try:
        cur = conn.cursor()
        now_str = _now()
        rule_id = data.get("id")
        fields = (
            rule_code, title, category, rule_type,
            _number(data.get("fixed_amount"), "مبلغ ثابت", 0.0, 0.0),
            _number(data.get("percentage_rate"), "درصد", 0.0, 0.0),
            str(data.get("base_variable") or "base_salary").strip() or "base_salary",
            str(formula or "").strip() or None,
            json.dumps(data.get("brackets") or json.loads(data.get("brackets_json") or "[]"), ensure_ascii=False),
            _number(data.get("exemption_amount"), "معافیت", 0.0, 0.0),
            1 if data.get("is_enabled", True) else 0,
            1 if data.get("is_taxable") else 0,
            1 if data.get("is_insurable") else 0,
            str(data.get("target_type") or "all").strip() or "all",
            str(data.get("target_value") or "").strip() or None,
            start_date,
            end_date,
            now_str,
            now_str,
        )
        if rule_id:
            update_fields = fields[:-2] + (now_str, rule_id)
            cur.execute(
                """
                UPDATE payroll_rules SET rule_code=?, title=?, category=?, rule_type=?,
                fixed_amount=?, percentage_rate=?, base_variable=?, formula_expression=?,
                brackets_json=?, exemption_amount=?, is_enabled=?, is_taxable=?,
                is_insurable=?, target_type=?, target_value=?, start_date=?, end_date=?,
                updated_at=? WHERE id=?
                """,
                update_fields,
            )
            if cur.rowcount == 0:
                raise ValueError("قاعده موردنظر یافت نشد.")
        else:
            cur.execute(
                """
                INSERT INTO payroll_rules (
                    rule_code, title, category, rule_type, fixed_amount,
                    percentage_rate, base_variable, formula_expression, brackets_json,
                    exemption_amount, is_enabled, is_taxable, is_insurable,
                    target_type, target_value, start_date, end_date,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                fields,
            )
            rule_id = cur.lastrowid
        conn.commit()
        row = conn.execute("SELECT * FROM payroll_rules WHERE id = ?", (rule_id,)).fetchone()
        return dict(row) if row else None
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def delete_payroll_rule(rule_id, user=None):
    _authorize(user, "payroll.rules.manage")
    conn = get_connection()
    try:
        cur = conn.execute("DELETE FROM payroll_rules WHERE id = ?", (rule_id,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def _template_rules(template):
    raw = (template or {}).get("rules_json")
    if isinstance(raw, str):
        try:
            return json.loads(raw or "[]")
        except json.JSONDecodeError:
            return []
    return raw if isinstance(raw, list) else []


def list_payroll_templates(user=None):
    """فهرست الگوهای حقوق؛ برای هر الگو تعداد قواعد هم برمی‌گردد."""
    _authorize(user, "payroll.view")
    conn = get_connection()
    try:
        rows = [dict(row) for row in conn.execute(
            "SELECT * FROM payroll_templates ORDER BY title, id"
        ).fetchall()]
    finally:
        conn.close()
    for row in rows:
        row["rules"] = _template_rules(row)
        row["rules_count"] = len(row["rules"])
    return rows


def get_payroll_template(template_id, user=None):
    _authorize(user, "payroll.view")
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM payroll_templates WHERE id = ?", (template_id,)
        ).fetchone()
        row = dict(row) if row else None
    finally:
        conn.close()
    if row:
        row["rules"] = _template_rules(row)
        row["rules_count"] = len(row["rules"])
    return row


def save_payroll_template(data, user=None):
    """ایجاد/ویرایش الگوی حقوق؛ قواعد داخل الگو همان قرارداد payroll_rules است."""
    _authorize(user, "payroll.rules.manage")
    data = dict(data or {})
    title = str(data.get("title") or "").strip()
    if not title:
        raise ValueError("عنوان الگوی حقوق الزامی است.")
    if "rules" in data:
        rules = data.get("rules")
    else:
        try:
            rules = json.loads(data.get("rules_json") or "[]")
        except json.JSONDecodeError as exc:
            raise ValueError("قواعد الگو باید JSON معتبر باشد.") from exc
    if rules is None:
        rules = []
    if not isinstance(rules, list) or any(not isinstance(rule, dict) for rule in rules):
        raise ValueError("قواعد الگو باید فهرستی از اشیاء قاعده باشد.")
    for rule in rules:
        if not str(rule.get("rule_code") or "").strip() or not str(rule.get("title") or "").strip():
            raise ValueError("هر قاعده در الگو باید rule_code و title داشته باشد.")

    conn = get_connection()
    try:
        cur = conn.cursor()
        now_str = _now()
        payload = json.dumps(rules, ensure_ascii=False)
        template_id = data.get("id")
        description = str(data.get("description") or "").strip() or None
        if template_id:
            cur.execute(
                """
                UPDATE payroll_templates SET title=?, description=?, rules_json=?, updated_at=?
                WHERE id=?
                """,
                (title, description, payload, now_str, template_id),
            )
            if cur.rowcount == 0:
                raise ValueError("الگوی حقوق موردنظر یافت نشد.")
        else:
            cur.execute(
                """
                INSERT INTO payroll_templates (title, description, rules_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (title, description, payload, now_str, now_str),
            )
            template_id = cur.lastrowid
        conn.commit()
        row = conn.execute(
            "SELECT * FROM payroll_templates WHERE id = ?", (template_id,)
        ).fetchone()
        row = dict(row) if row else None
        if row:
            row["rules"] = _template_rules(row)
            row["rules_count"] = len(row["rules"])
        return row
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def delete_payroll_template(template_id, user=None):
    _authorize(user, "payroll.rules.manage")
    conn = get_connection()
    try:
        cur = conn.execute("DELETE FROM payroll_templates WHERE id = ?", (template_id,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def copy_payroll_template(template_id, title=None, user=None):
    """کپی امن یک الگو با عنوان جدید؛ قواعد کپی می‌شوند و مبدأ دست‌نخورده می‌ماند."""
    _authorize(user, "payroll.rules.manage")
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM payroll_templates WHERE id = ?", (template_id,)
        ).fetchone()
        if not row:
            raise ValueError("الگوی حقوق موردنظر یافت نشد.")
        row = dict(row)
    finally:
        conn.close()
    new_title = str(title or "").strip() or f"کپی از {row.get('title') or 'الگو'}"
    return save_payroll_template(
        {
            "title": new_title,
            "description": row.get("description"),
            "rules": _template_rules(row),
        },
        user=user,
    )


def apply_payroll_template(template_id, user=None):
    """اعمال قواعد یک الگو روی payroll_rules؛ upsert بر اساس rule_code انجام می‌شود."""
    _authorize(user, "payroll.rules.manage")
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM payroll_templates WHERE id = ?", (template_id,)
        ).fetchone()
        if not row:
            raise ValueError("الگوی حقوق موردنظر یافت نشد.")
        row = dict(row)
        existing = {
            item["rule_code"]: item["id"]
            for item in conn.execute("SELECT id, rule_code FROM payroll_rules").fetchall()
        }
    finally:
        conn.close()

    applied = []
    for rule in _template_rules(row):
        payload = dict(rule)
        payload.pop("id", None)
        code = str(payload.get("rule_code") or "").strip()
        if code in existing:
            payload["id"] = existing[code]
        saved = save_payroll_rule(payload, user=user)
        applied.append({
            "rule_code": saved.get("rule_code"),
            "id": saved.get("id"),
            "updated": code in existing,
        })
    try:
        log_action(
            username=_actor_username(user) or "system",
            action="payroll_template_apply",
            object_type="payroll_template",
            object_id=template_id,
            description=f"الگوی حقوق «{row.get('title')}» با {len(applied)} قاعده اعمال شد.",
        )
    except Exception:
        pass
    return {"template_id": template_id, "title": row.get("title"), "applied": applied, "count": len(applied)}


def _active_rules(on_date=None, user=None):
    rules = list_payroll_rules(include_inactive=True, user=user)
    return [rule for rule in rules if rule.get("is_enabled", 1)]


def _attendance_period_range(year, month):
    """تبدیل دوره شمسی به بازه میلادی برای مقایسه با work_date."""
    try:
        year, month = int(year), int(month)
    except (TypeError, ValueError):
        raise ValueError("سال و ماه باید عدد صحیح باشند.")
    if not 1300 <= year <= 1600 or not 1 <= month <= 12:
        raise ValueError("بازه سال/ماه نامعتبر است.")
    if jdatetime is not None:
        try:
            start_j = jdatetime.date(year, month, 1)
            if month <= 6:
                days = 31
            elif month <= 11:
                days = 30
            else:
                days = 30 if start_j.isleap() else 29
            end_j = jdatetime.date(year, month, days)
            return start_j.togregorian().isoformat(), end_j.togregorian().isoformat()
        except (ValueError, OverflowError):
            raise ValueError("سال/ماه شمسی نامعتبر است.") from None
    # در صورت نبود کتابخانه تقویم، بازه عددی حفظ می‌شود تا رفتار
    # سرویس قابل‌پیش‌بینی بماند.
    start = date(year, month, 1).isoformat()
    if month == 12:
        end = date(year, 12, 31).isoformat()
    else:
        end = date.fromordinal(date(year, month + 1, 1).toordinal() - 1).isoformat()
    return start, end


def list_attendance_records(employee_id=None, start_date=None, end_date=None, user=None):
    _authorize(user, "payroll.view")
    query = "SELECT * FROM attendance_records WHERE 1=1"
    params = []
    if employee_id:
        query += " AND employee_id = ?"
        params.append(employee_id)
    if start_date:
        query += " AND work_date >= ?"
        params.append(_rule_date(start_date, "تاریخ شروع"))
    if end_date:
        query += " AND work_date <= ?"
        params.append(_rule_date(end_date, "تاریخ پایان"))
    query += " ORDER BY work_date DESC, id DESC"
    conn = get_connection()
    try:
        return [dict(row) for row in conn.execute(query, params).fetchall()]
    finally:
        conn.close()


def save_attendance_record(data, user=None):
    _authorize(user, "payroll.attendance.manage")
    data = dict(data or {})
    employee_id = data.get("employee_id")
    if not employee_id:
        raise ValueError("شناسه پرسنل برای ثبت حضور الزامی است.")
    work_date = _rule_date(data.get("work_date"), "تاریخ کارکرد")
    if not work_date:
        raise ValueError("تاریخ کارکرد الزامی است.")
    leave_type = str(data.get("leave_type") or "").strip()
    if leave_type not in _ALLOWED_ATTENDANCE_TYPES:
        raise ValueError("نوع مرخصی نامعتبر است.")
    conn = get_connection()
    try:
        cur = conn.cursor()
        _employee_exists(cur, employee_id)
        now_str = _now()
        cur.execute(
            """
            INSERT INTO attendance_records (
                employee_id, work_date, entry_time, exit_time, worked_hours,
                delay_minutes, early_leave_minutes, absence_hours, leave_hours,
                leave_type, overtime_hours, night_hours, holiday_hours,
                mission_hours, notes, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(employee_id, work_date) DO UPDATE SET
                entry_time=excluded.entry_time, exit_time=excluded.exit_time,
                worked_hours=excluded.worked_hours, delay_minutes=excluded.delay_minutes,
                early_leave_minutes=excluded.early_leave_minutes,
                absence_hours=excluded.absence_hours, leave_hours=excluded.leave_hours,
                leave_type=excluded.leave_type, overtime_hours=excluded.overtime_hours,
                night_hours=excluded.night_hours, holiday_hours=excluded.holiday_hours,
                mission_hours=excluded.mission_hours, notes=excluded.notes,
                updated_at=excluded.updated_at
            """,
            (
                employee_id, work_date, str(data.get("entry_time") or "").strip() or None,
                str(data.get("exit_time") or "").strip() or None,
                _number(data.get("worked_hours"), "ساعات کارکرد", 0.0, 0.0),
                _number(data.get("delay_minutes"), "تأخیر", 0.0, 0.0),
                _number(data.get("early_leave_minutes"), "تعجیل خروج", 0.0, 0.0),
                _number(data.get("absence_hours"), "ساعات غیبت", 0.0, 0.0),
                _number(data.get("leave_hours"), "ساعات مرخصی", 0.0, 0.0),
                leave_type or "paid",
                _number(data.get("overtime_hours"), "ساعات اضافه‌کاری", 0.0, 0.0),
                _number(data.get("night_hours"), "ساعات شب‌کاری", 0.0, 0.0),
                _number(data.get("holiday_hours"), "ساعات تعطیلی", 0.0, 0.0),
                _number(data.get("mission_hours"), "ساعات ماموریت", 0.0, 0.0),
                str(data.get("notes") or "").strip() or None,
                now_str,
                now_str,
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM attendance_records WHERE employee_id = ? AND work_date = ? ORDER BY id DESC LIMIT 1",
            (employee_id, work_date),
        ).fetchone()
        return dict(row) if row else None
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_attendance_record(record_id, user=None):
    _authorize(user, "payroll.view")
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM attendance_records WHERE id = ?", (record_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def delete_attendance_record(record_id, user=None):
    _authorize(user, "payroll.attendance.manage")
    conn = get_connection()
    try:
        cur = conn.execute("DELETE FROM attendance_records WHERE id = ?", (record_id,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def list_shifts(user=None):
    _authorize(user, "payroll.view")
    conn = get_connection()
    try:
        return [dict(row) for row in conn.execute("SELECT * FROM shifts ORDER BY start_time, title").fetchall()]
    finally:
        conn.close()


def save_shift(data, user=None):
    _authorize(user, "payroll.attendance.manage")
    data = dict(data or {})
    title = str(data.get("title") or "").strip()
    start_time = str(data.get("start_time") or "").strip()
    end_time = str(data.get("end_time") or "").strip()
    if not title or not start_time or not end_time:
        raise ValueError("عنوان، ساعت شروع و پایان شیفت الزامی هستند.")
    conn = get_connection()
    try:
        cur = conn.cursor()
        shift_id = data.get("id")
        values = (
            title, start_time, end_time,
            _number(data.get("standard_hours"), "ساعات استاندارد شیفت", 8.0, 0.0),
            1 if data.get("is_night_shift") else 0,
            _now(),
        )
        if shift_id:
            cur.execute(
                "UPDATE shifts SET title=?, start_time=?, end_time=?, standard_hours=?, is_night_shift=?, created_at=? WHERE id=?",
                values + (shift_id,),
            )
            if cur.rowcount == 0:
                raise ValueError("شیفت موردنظر یافت نشد.")
        else:
            cur.execute(
                "INSERT INTO shifts (title, start_time, end_time, standard_hours, is_night_shift, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                values,
            )
            shift_id = cur.lastrowid
        conn.commit()
        row = conn.execute("SELECT * FROM shifts WHERE id = ?", (shift_id,)).fetchone()
        return dict(row)
    finally:
        conn.close()


def delete_shift(shift_id, user=None):
    _authorize(user, "payroll.attendance.manage")
    conn = get_connection()
    try:
        cur = conn.execute("DELETE FROM shifts WHERE id = ?", (shift_id,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def _attendance_totals(employee_id, year, month):
    start, end = _attendance_period_range(year, month)
    rows = list_attendance_records(employee_id=employee_id, start_date=start, end_date=end)
    keys = (
        "worked_hours", "absence_hours", "leave_hours", "overtime_hours",
        "night_hours", "holiday_hours", "mission_hours", "delay_minutes",
        "early_leave_minutes",
    )
    totals = {key: sum(float(row.get(key) or 0) for row in rows) for key in keys}
    # مرخصی با حقوق در کارکرد روزانه حساب می‌شود؛ مرخصی بدون حقوق نه.
    totals["paid_leave_hours"] = sum(
        float(row.get("leave_hours") or 0) for row in rows
        if str(row.get("leave_type") or "paid") in ("", "paid", "leave")
    )
    totals["unpaid_leave_hours"] = sum(
        float(row.get("leave_hours") or 0) for row in rows
        if str(row.get("leave_type") or "") == "unpaid"
    )
    totals["records"] = len(rows)
    totals["start_date"], totals["end_date"] = start, end
    return totals


def apply_employee_rules(employee, values, config, year, month, on_date=None, user=None):
    """اعمال قواعد فعال و معتبر بر مقادیر حقوق بدون درج نرخ ثابت."""
    _authorize(user, "payroll.view")
    on_date = on_date or date.today().isoformat()
    variables = {
        "base_salary": float(employee.get("base_salary") or 0),
        "daily_rate": float(employee.get("daily_rate") or 0),
        "hourly_rate": float(employee.get("hourly_rate") or 0),
        "worked_days": float(values.get("worked_days") or 0),
        "overtime_hours": float(values.get("overtime_hours") or 0),
        "night_hours": float(values.get("night_hours") or 0),
        "holiday_hours": float(values.get("holiday_hours") or 0),
        "mission_hours": float(values.get("mission_hours") or 0),
        "year": float(year or 0),
        "month": float(month or 0),
        "gross_salary": float(values.get("gross_salary") or 0),
        "allowances": float(values.get("allowances") or 0),
        "deductions": float(values.get("deductions") or 0),
        "worked_hours": float(values.get("worked_hours") or 0),
        "absence_hours": float(values.get("absence_hours") or 0),
        "leave_hours": float(values.get("leave_hours") or 0),
        "paid_leave_hours": float(values.get("paid_leave_hours") or 0),
        "unpaid_leave_hours": float(values.get("unpaid_leave_hours") or 0),
    }
    if config:
        variables.update({
            "work_hours_monthly": float(config.get("work_hours_monthly") or 0),
            "overtime_rate": float(config.get("overtime_rate") or 0),
            "tax_exemption_monthly": float(config.get("tax_exemption_monthly") or 0),
            "employee_insurance_rate": float(config.get("employee_insurance_rate") or 0),
            "employer_insurance_rate": float(config.get("employer_insurance_rate") or 0),
        })
    rules = list_payroll_rules(include_inactive=False, user=user)
    adjustments = {"allowances": [], "deductions": [], "tax": [], "insurance": [], "bonus": [], "commission": []}
    for rule in rules:
        if not _rule_applies(rule, employee, on_date):
            continue
        try:
            amount = round(_rule_amount(rule, variables), 2)
        except (TypeError, ValueError, ZeroDivisionError) as exc:
            raise ValueError(f"محاسبه قاعده «{rule.get('title') or rule.get('rule_code')}» ناموفق بود: {exc}") from exc
        category = str(rule.get("category") or "earning").lower()
        bucket = "allowances" if category == "earning" else ("deductions" if category == "deduction" else category)
        if bucket in adjustments:
            adjustments[bucket].append({
                "rule_id": rule.get("id"),
                "rule_code": rule.get("rule_code"),
                "title": rule.get("title"),
                "amount": amount,
                "is_taxable": bool(rule.get("is_taxable")),
                "is_insurable": bool(rule.get("is_insurable")),
            })
        variables["allowances"] = sum(item["amount"] for item in adjustments["allowances"])
        variables["deductions"] = sum(item["amount"] for item in adjustments["deductions"])
    return adjustments


# ========================================================
# ۳) موتور محاسبات حقوق و مالیات
# ========================================================
def calculate_tax(gross_income, tax_brackets, exemption_monthly):
    """محاسبه دقیق و پله‌ای مالیات حقوق."""
    gross_income = _number(gross_income, "درآمد مشمول مالیات", 0.0, 0.0)
    exemption_monthly = _number(
        exemption_monthly, "سقف معافیت مالیاتی", 0.0, 0.0
    )
    if gross_income <= exemption_monthly:
        return 0.0
    if not isinstance(tax_brackets, list):
        raise ValueError("پله‌های مالیاتی نامعتبر است.")

    total_tax = 0.0

    # محاسبه بر اساس پله‌های تعریف‌شده
    for bracket in tax_brackets:
        if not isinstance(bracket, dict):
            continue
        b_min = _number(bracket.get("min"), "حد پایین پله", 0.0, 0.0)
        b_max = _number(
            bracket.get("max"), "حد بالای پله", 999_999_999_999.0, b_min
        )
        rate = _number(bracket.get("rate"), "نرخ پله", 0.0, 0.0)
        if b_max < b_min:
            continue

        if b_min < exemption_monthly:
            # پله‌هایی که زیر سقف معافیت هستند نادیده گرفته می‌شوند
            if b_max <= exemption_monthly:
                continue
            b_min = exemption_monthly

        if gross_income > b_min:
            taxable_in_bracket = min(gross_income, b_max) - b_min
            if taxable_in_bracket > 0:
                total_tax += taxable_in_bracket * rate

    return round(total_tax, 2)


def calculate_payroll_slip_values(
    employee,
    worked_days=30,
    overtime_hours=0,
    housing_allowance=0,
    food_allowance=0,
    child_allowance=0,
    other_allowances=0,
    advance_deduction=0,
    loan_deduction=0,
    other_deductions=0,
    config=None,
    attendance=None,
    on_date=None,
    rules=None,
    custom_items=None,
):
    """محاسبه کامل یک فیش حقوقی با مقادیر قابل تنظیم مدیر."""
    if not employee:
        raise ValueError("اطلاعات پرسنل برای محاسبه حقوق الزامی است.")

    worked_days = _number(worked_days, "روز کارکرد", 30.0, 0.0)
    if worked_days > 31:
        raise ValueError("روز کارکرد نمی‌تواند بیشتر از ۳۱ باشد.")
    overtime_hours = _number(overtime_hours, "ساعات اضافه‌کاری", 0.0, 0.0)
    housing_allowance = _number(housing_allowance, "حق مسکن", 0.0, 0.0)
    food_allowance = _number(food_allowance, "بن کارگری", 0.0, 0.0)
    child_allowance = _number(child_allowance, "حق اولاد", 0.0, 0.0)
    other_allowances = _number(other_allowances, "سایر مزایا", 0.0, 0.0)
    advance_deduction = _number(advance_deduction, "مساعده حقوق", 0.0, 0.0)
    loan_deduction = _number(loan_deduction, "اقساط وام", 0.0, 0.0)
    other_deductions = _number(other_deductions, "سایر کسورات", 0.0, 0.0)
    night_hours = _number((attendance or {}).get("night_hours"), "ساعات شب‌کاری", 0.0, 0.0)
    holiday_hours = _number((attendance or {}).get("holiday_hours"), "ساعات تعطیلی", 0.0, 0.0)
    mission_hours = _number((attendance or {}).get("mission_hours"), "ساعات ماموریت", 0.0, 0.0)
    worked_hours = _number((attendance or {}).get("worked_hours"), "ساعات کارکرد", 0.0, 0.0)
    absence_hours = _number((attendance or {}).get("absence_hours"), "ساعات غیبت", 0.0, 0.0)
    leave_hours = _number((attendance or {}).get("leave_hours"), "ساعات مرخصی", 0.0, 0.0)

    if config is None:
        country = employee.get("tax_country", "IR")
        year = employee.get("tax_year", 1403)
        config = get_payroll_config(country, year)

    # آخرین تغییر ثبت‌شده حقوق تا تاریخ محاسبه، بدون بازنویسی سابقه قبلی.
    salary_snapshot = _active_salary_history(employee, on_date=on_date)
    effective_employee = dict(employee)
    if salary_snapshot:
        for key in ("base_salary", "daily_rate", "hourly_rate"):
            effective_employee[key] = salary_snapshot.get(key, effective_employee.get(key, 0))

    base_salary = _number(
        effective_employee.get("base_salary", 0), "حقوق پایه", 0.0, 0.0
    )
    # نسبت کارکرد بر مبنای ۳۰ روز ماه؛ مقیاس دوره توسط مدیر قابل تنظیم نیست،
    # اما روزهای واقعی در ورودی کنترل می‌شوند.
    actual_base = round(base_salary * (worked_days / 30.0), 2)

    work_hours_monthly = _number(
        config.get("work_hours_monthly", 176), "ساعات کار ماهانه", 176.0, 1.0
    )
    overtime_rate = _number(
        config.get("overtime_rate", 1.4), "ضریب اضافه‌کاری", 1.4, 0.0
    )

    hourly_rate = _number(
        effective_employee.get("hourly_rate", 0), "دستمزد ساعتی", 0.0, 0.0
    )
    if hourly_rate <= 0 and work_hours_monthly > 0:
        hourly_rate = base_salary / work_hours_monthly

    overtime_amount = round(hourly_rate * overtime_hours * overtime_rate, 2)
    night_amount = round(hourly_rate * night_hours, 2)
    holiday_amount = round(hourly_rate * holiday_hours, 2)
    mission_amount = round(hourly_rate * mission_hours, 2)

    # مزایای ثابتِ پیکربندی‌شده توسط مدیر؛ هیچ مبلغ پیش‌فرضی ساخته نمی‌شود.
    allowance_items = [
        ("housing", "حق مسکن", housing_allowance),
        ("food", "بن کارگری / غذا", food_allowance),
        ("child", "حق اولاد", child_allowance),
        ("other", "سایر مزایا", other_allowances),
    ]
    allowance_total = round(sum(value for _, _, value in allowance_items), 2)

    # قواعد فعال؛ اگر rules پاس داده شود از همان استفاده می‌شود تا تست و
    # اجرای دوره بدون کوئری تکراری ممکن باشد. در غیر این صورت از سرویس می‌خوانیم.
    if rules is None:
        rules = list_payroll_rules(include_inactive=False)
    service = _service_period(effective_employee, on_date or date.today().isoformat())
    variables = {
        "base_salary": base_salary,
        "daily_rate": _number(effective_employee.get("daily_rate"), "دستمزد روزانه", 0.0, 0.0),
        "hourly_rate": hourly_rate,
        "worked_days": worked_days,
        "service_years": service["service_years"],
        "service_months": service["service_months"],
        "hire_date": service["hire_date"] or "",
        "overtime_hours": overtime_hours,
        "night_hours": night_hours,
        "holiday_hours": holiday_hours,
        "mission_hours": mission_hours,
        "worked_hours": worked_hours,
        "absence_hours": absence_hours,
        "leave_hours": leave_hours,
        "paid_leave_hours": _number(
            (attendance or {}).get("paid_leave_hours"), "ساعات مرخصی با حقوق", 0.0, 0.0
        ),
        "unpaid_leave_hours": _number(
            (attendance or {}).get("unpaid_leave_hours"), "ساعات مرخصی بدون حقوق", 0.0, 0.0
        ),
        "work_hours_monthly": work_hours_monthly,
        "overtime_rate": overtime_rate,
        "allowances": allowance_total,
        "deductions": 0.0,
    }
    rule_allowances = 0.0
    rule_deductions = 0.0
    rule_details = []
    for rule in rules:
        if not _rule_applies(rule, effective_employee, on_date or date.today().isoformat()):
            continue
        variables["allowances"] = allowance_total + rule_allowances
        variables["deductions"] = rule_deductions
        amount = round(_rule_amount(rule, variables), 2)
        category = str(rule.get("category") or "earning").lower()
        if category == "earning":
            rule_allowances += amount
        elif category == "deduction":
            rule_deductions += amount
        elif category == "bonus" or category == "commission":
            rule_allowances += amount
        rule_details.append({
            "rule_id": rule.get("id"),
            "rule_code": rule.get("rule_code"),
            "title": rule.get("title"),
            "category": category,
            "amount": amount,
            "is_taxable": bool(rule.get("is_taxable")),
            "is_insurable": bool(rule.get("is_insurable")),
        })

    # آیتم‌های دلخواه مدیر در فرم فیش؛ مقادیر منفی مجاز نیستند و نوع آن‌ها
    # باید به‌صورت صریح earning/deduction مشخص شود.
    custom_earnings = 0.0
    custom_deductions = 0.0
    for item in custom_items or []:
        if not isinstance(item, Mapping):
            continue
        title = str(item.get("title") or item.get("name") or "").strip()
        kind = str(item.get("type") or item.get("category") or "earning").lower()
        amount = _number(item.get("amount"), "مبلغ آیتم سفارشی", 0.0, 0.0)
        if not title or amount == 0:
            continue
        if kind in {"deduction", "tax", "insurance"}:
            custom_deductions += amount
            rule_details.append({"title": title, "category": "deduction", "amount": amount})
        else:
            custom_earnings += amount
            rule_details.append({"title": title, "category": "earning", "amount": amount})

    rule_allowances = round(rule_allowances + custom_earnings, 2)
    rule_deductions = round(rule_deductions + custom_deductions, 2)
    total_allowances = round(allowance_total + rule_allowances, 2)

    # ناخالص حقوق: پایه متناسب با کارکرد + اضافه‌کاری/شب/تعطیلی/مأموریت + مزایا.
    gross_salary = round(
        actual_base
        + overtime_amount
        + night_amount
        + holiday_amount
        + mission_amount
        + total_allowances,
        2,
    )

    # بیمه و مالیات: مبنا به‌صورت قابل تنظیم از پیکربندی خوانده می‌شود؛
    # فقط مقادیر صریح مدیر در محاسبه دخالت دارند.
    insurance_base = actual_base + housing_allowance + food_allowance
    emp_ins_rate = _number(
        config.get("employee_insurance_rate", 0), "نرخ بیمه کارمند", 0.0, 0.0
    )
    empr_ins_rate = _number(
        config.get("employer_insurance_rate", 0), "نرخ بیمه کارفرما", 0.0, 0.0
    )

    employee_insurance = round(insurance_base * emp_ins_rate, 2)
    employer_insurance = round(insurance_base * empr_ins_rate, 2)

    taxable_income = max(0.0, gross_salary - employee_insurance - rule_deductions)
    # کسر معافیت‌های مالیاتی فعال پرسنل (در صورت وجود) از درآمد مشمول.
    # تاریخ مرجع همان تاریخ دوره است تا معافیت‌های منقضی/آینده اعمال نشوند.
    if employee.get("id") is not None:
        exemptions_total = employee_tax_exemption_total(
            employee["id"], as_of=on_date or date.today().isoformat()
        )
        taxable_income = max(0.0, taxable_income - exemptions_total)
    tax_brackets = config.get("tax_brackets", DEFAULT_TAX_BRACKETS_IR1403)
    exemption = _number(
        config.get("tax_exemption_monthly", 0),
        "سقف معافیت مالیاتی",
        0.0,
        0.0,
    )

    tax_amount = calculate_tax(taxable_income, tax_brackets, exemption)

    total_deductions = round(
        employee_insurance
        + tax_amount
        + advance_deduction
        + loan_deduction
        + other_deductions
        + rule_deductions,
        2,
    )

    net_salary = round(gross_salary - total_deductions, 2)

    return {
        "personnel_code": employee.get("personnel_code"),
        "full_name": employee.get("full_name"),
        "salary_effective_date": salary_snapshot.get("effective_date") if salary_snapshot else None,
        "base_salary": actual_base,
        "worked_days": worked_days,
        "worked_hours": worked_hours,
        "absence_hours": absence_hours,
        "leave_hours": leave_hours,
        "paid_leave_hours": _number(
            (attendance or {}).get("paid_leave_hours"), "ساعات مرخصی با حقوق", 0.0, 0.0
        ),
        "unpaid_leave_hours": _number(
            (attendance or {}).get("unpaid_leave_hours"), "ساعات مرخصی بدون حقوق", 0.0, 0.0
        ),
        "overtime_hours": overtime_hours,
        "overtime_amount": overtime_amount,
        "night_hours": night_hours,
        "night_amount": night_amount,
        "holiday_hours": holiday_hours,
        "holiday_amount": holiday_amount,
        "mission_hours": mission_hours,
        "mission_amount": mission_amount,
        "housing_allowance": housing_allowance,
        "food_allowance": food_allowance,
        "child_allowance": child_allowance,
        "other_allowances": other_allowances,
        "rule_allowances": rule_allowances,
        "rule_deductions": rule_deductions,
        "rule_details": rule_details,
        "custom_items": list(custom_items or []),
        "total_allowances": total_allowances,
        "gross_salary": gross_salary,
        "employee_insurance": employee_insurance,
        "employer_insurance": employer_insurance,
        "tax_amount": tax_amount,
        "advance_deduction": advance_deduction,
        "loan_deduction": loan_deduction,
        "other_deductions": other_deductions,
        "total_deductions": total_deductions,
        "net_salary": net_salary,
    }


# ========================================================
# ۴) مدیریت دوره‌ها و فیش‌های حقوقی (Payroll Runs & Slips)
# ========================================================
def create_payroll_run(
    period_name,
    year,
    month,
    start_date=None,
    end_date=None,
    notes=None,
    created_by="system",
    project_id=None,
    user=None,
):
    """ایجاد دوره جدید محاسبات حقوق و دستمزد."""
    _authorize(user, "payroll.create", "payroll.calculate")
    period_name = str(period_name or "").strip()
    if not period_name:
        raise ValueError("عنوان دوره حقوق الزامی است.")
    try:
        year = int(year)
        month = int(month)
    except (TypeError, ValueError):
        raise ValueError("سال و ماه دوره باید عدد صحیح باشند.")
    if not 1300 <= year <= 1600:
        raise ValueError("سال دوره خارج از بازه معتبر است.")
    if not 1 <= month <= 12:
        raise ValueError("ماه دوره باید بین ۱ تا ۱۲ باشد.")
    if project_id:
        project_id = int(project_id)

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT id FROM payroll_runs WHERE year = ? AND month = ?",
            (year, month),
        )
        if cur.fetchone():
            raise ValueError(
                f"برای سال {year} و ماه {month} قبلاً یک دوره حقوق ثبت شده است."
            )
        if project_id:
            if not cur.execute(
                "SELECT 1 FROM projects WHERE id = ?", (project_id,)
            ).fetchone():
                raise ValueError(f"پروژه با شناسه {project_id} یافت نشد.")

        now_str = _now()
        cur.execute(
            """
            INSERT INTO payroll_runs (
                period_name, year, month, start_date, end_date,
                project_id, status, notes, created_by, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'draft', ?, ?, ?, ?)
            """,
            (period_name, year, month, start_date, end_date, project_id, notes, created_by, now_str, now_str),
        )
        conn.commit()
        run_id = cur.lastrowid

        try:
            log_action(
                username=created_by,
                action="payroll_run_create",
                object_type="payroll_run",
                object_id=run_id,
                description=f"دوره حقوق «{period_name}» سال {year} ماه {month} ایجاد شد.",
            )
        except Exception:
            pass
        return get_payroll_run(run_id)
    finally:
        conn.close()


def save_slip_in_run(payroll_run_id, employee_id, slip_data, user=None):
    """محاسبه و ذخیره/ویرایش فیش حقوقی در یک دوره پیش‌نویس."""
    _authorize(user, "payroll.edit", "payroll.calculate")

    run = get_payroll_run(payroll_run_id)
    if not run:
        raise ValueError(f"دوره حقوق با شناسه {payroll_run_id} یافت نشد.")
    if run.get("status") in ("approved", "paid"):
        raise PermissionError(
            "این دوره تأیید/پرداخت شده است و فیش‌های آن قابل تغییر نیستند."
        )

    employee = get_employee(employee_id)
    if not employee:
        raise ValueError(f"پرسنل با شناسه {employee_id} یافت نشد.")
    if employee.get("status") not in (None, "active"):
        raise ValueError("برای پرسنل غیرفعال/بایگانی نمی‌توان فیش حقوقی صادر کرد.")

    period_on_date = None
    period_end = None
    try:
        period_start, period_end = _attendance_period_range(run.get("year"), run.get("month"))
        period_on_date = period_start
    except (TypeError, ValueError):
        period_on_date = None
        period_end = None
    attendance = _attendance_totals(employee_id, run.get("year"), run.get("month")) if period_on_date else None
    # مرخصی با حقوقِ تأییدشده جزو کارکرد روزانه است؛ مرخصی بدون حقوق و
    # غیبت در worked_hours نیستند و حقوق را متناسب کم می‌کنند.
    worked_hours_total = (
        float((attendance or {}).get("worked_hours") or 0)
        + float((attendance or {}).get("paid_leave_hours") or 0)
    )
    default_worked_days = min(31.0, max(0.0, round(worked_hours_total / 8.0, 2))) if worked_hours_total > 0 else 30.0

    # کسر خودکار اقساط وام/مساعده: اگر کاربر loan_deduction را دستی وارد
    # نکرده باشد، همه اقساط سررسیدشده تا پایان دوره (شامل معوقات) کسر و در
    # items_detail_json ثبت می‌شود تا هنگام پرداخت دوره تسویه گردند.
    loan_allocations = []
    auto_loan_deduction = 0.0
    if period_end and "loan_deduction" not in slip_data:
        try:
            auto_loan_deduction, loan_allocations = _loan_auto_deduction(
                employee_id, period_end
            )
        except Exception:
            auto_loan_deduction, loan_allocations = 0.0, []
    loan_deduction_value = (
        slip_data["loan_deduction"] if "loan_deduction" in slip_data
        else auto_loan_deduction
    )

    calculated = calculate_payroll_slip_values(
        employee=employee,
        worked_days=slip_data.get("worked_days", default_worked_days),
        overtime_hours=slip_data.get("overtime_hours", attendance.get("overtime_hours", 0) if attendance else 0),
        housing_allowance=slip_data.get("housing_allowance", 0),
        food_allowance=slip_data.get("food_allowance", 0),
        child_allowance=slip_data.get("child_allowance", 0),
        other_allowances=slip_data.get("other_allowances", 0),
        advance_deduction=slip_data.get("advance_deduction", 0),
        loan_deduction=loan_deduction_value,
        other_deductions=slip_data.get("other_deductions", 0),
        attendance=attendance,
        on_date=period_on_date,
        custom_items=slip_data.get("custom_items") or slip_data.get("items"),
    )

    conn = get_connection()
    try:
        cur = conn.cursor()
        now_str = _now()

        # بررسی وجود فیش قبلی
        cur.execute(
            "SELECT id FROM payroll_slips WHERE payroll_run_id = ? AND employee_id = ?",
            (payroll_run_id, employee_id),
        )
        existing = cur.fetchone()

        if existing:
            slip_id = existing[0]
            cur.execute(
                """
                UPDATE payroll_slips SET
                    base_salary = ?, worked_days = ?, overtime_hours = ?, overtime_amount = ?,
                    night_hours = ?, night_amount = ?, holiday_hours = ?, holiday_amount = ?,
                    mission_hours = ?, mission_amount = ?, bonus_amount = ?, commission_amount = ?,
                    housing_allowance = ?, food_allowance = ?, child_allowance = ?, other_allowances = ?,
                    gross_salary = ?, employee_insurance = ?, employer_insurance = ?, tax_amount = ?,
                    advance_deduction = ?, loan_deduction = ?, other_deductions = ?, total_deductions = ?,
                    net_salary = ?, items_detail_json = ?, notes = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    calculated["base_salary"], calculated["worked_days"], calculated["overtime_hours"], calculated["overtime_amount"],
                    calculated["night_hours"], calculated["night_amount"], calculated["holiday_hours"], calculated["holiday_amount"],
                    calculated["mission_hours"], calculated["mission_amount"], 0.0, 0.0,
                    calculated["housing_allowance"], calculated["food_allowance"], calculated["child_allowance"], calculated["other_allowances"],
                    calculated["gross_salary"], calculated["employee_insurance"], calculated["employer_insurance"], calculated["tax_amount"],
                    calculated["advance_deduction"], calculated["loan_deduction"], calculated["other_deductions"], calculated["total_deductions"],
                    calculated["net_salary"], json.dumps({
                        "rule_details": calculated.get("rule_details") or [],
                        "custom_items": calculated.get("custom_items") or [],
                        "worked_hours": calculated.get("worked_hours"),
                        "absence_hours": calculated.get("absence_hours"),
                        "leave_hours": calculated.get("leave_hours"),
                        "paid_leave_hours": calculated.get("paid_leave_hours"),
                        "unpaid_leave_hours": calculated.get("unpaid_leave_hours"),
                        "rule_allowances": calculated.get("rule_allowances"),
                        "rule_deductions": calculated.get("rule_deductions"),
                        "salary_effective_date": calculated.get("salary_effective_date"),
                        "loan_installments": loan_allocations,
                    }, ensure_ascii=False), slip_data.get("notes"), now_str, slip_id,
                ),
            )
        else:
            cur.execute(
                """
                INSERT INTO payroll_slips (
                    payroll_run_id, employee_id, personnel_code, full_name,
                    base_salary, worked_days, overtime_hours, overtime_amount,
                    night_hours, night_amount, holiday_hours, holiday_amount,
                    mission_hours, mission_amount, bonus_amount, commission_amount,
                    housing_allowance, food_allowance, child_allowance, other_allowances,
                    gross_salary, employee_insurance, employer_insurance, tax_amount,
                    advance_deduction, loan_deduction, other_deductions, total_deductions,
                    net_salary, items_detail_json, status, notes, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'draft', ?, ?, ?)
                """,
                (
                    payroll_run_id, employee_id, employee["personnel_code"], employee["full_name"],
                    calculated["base_salary"], calculated["worked_days"], calculated["overtime_hours"], calculated["overtime_amount"],
                    calculated["night_hours"], calculated["night_amount"], calculated["holiday_hours"], calculated["holiday_amount"],
                    calculated["mission_hours"], calculated["mission_amount"], 0.0, 0.0,
                    calculated["housing_allowance"], calculated["food_allowance"], calculated["child_allowance"], calculated["other_allowances"],
                    calculated["gross_salary"], calculated["employee_insurance"], calculated["employer_insurance"], calculated["tax_amount"],
                    calculated["advance_deduction"], calculated["loan_deduction"], calculated["other_deductions"], calculated["total_deductions"],
                    calculated["net_salary"], json.dumps({
                        "rule_details": calculated.get("rule_details") or [],
                        "custom_items": calculated.get("custom_items") or [],
                        "worked_hours": calculated.get("worked_hours"),
                        "absence_hours": calculated.get("absence_hours"),
                        "leave_hours": calculated.get("leave_hours"),
                        "paid_leave_hours": calculated.get("paid_leave_hours"),
                        "unpaid_leave_hours": calculated.get("unpaid_leave_hours"),
                        "rule_allowances": calculated.get("rule_allowances"),
                        "rule_deductions": calculated.get("rule_deductions"),
                        "salary_effective_date": calculated.get("salary_effective_date"),
                        "loan_installments": loan_allocations,
                    }, ensure_ascii=False), slip_data.get("notes"), now_str, now_str,
                ),
            )
            slip_id = cur.lastrowid

        # به‌روزرسانی جمع کل‌های دوره
        _recalculate_run_totals(cur, payroll_run_id)
        conn.commit()

        username = _actor_username(user)
        try:
            log_action(
                username=username,
                action="payroll_slip_save",
                object_type="payroll_slip",
                object_id=slip_id,
                description=f"فیش حقوقی {employee['full_name']} در دوره {payroll_run_id} ثبت شد.",
            )
        except Exception:
            pass
        return get_slip(slip_id)
    finally:
        conn.close()


def _recalculate_run_totals(cur, payroll_run_id):
    """محاسبه مجدد جمع ناخالص، خالص، بیمه و مالیات کل دوره."""
    cur.execute(
        """
        SELECT
            COALESCE(SUM(gross_salary), 0),
            COALESCE(SUM(net_salary), 0),
            COALESCE(SUM(tax_amount), 0),
            COALESCE(SUM(employee_insurance), 0),
            COALESCE(SUM(employer_insurance), 0)
        FROM payroll_slips
        WHERE payroll_run_id = ?
        """,
        (payroll_run_id,),
    )
    row = cur.fetchone()
    total_gross, total_net, total_tax, total_emp_ins, total_empr_ins = row
    now_str = _now()

    cur.execute(
        """
        UPDATE payroll_runs SET
            total_gross = ?,
            total_net = ?,
            total_tax = ?,
            total_insurance_employee = ?,
            total_insurance_employer = ?,
            updated_at = ?
        WHERE id = ?
        """,
        (total_gross, total_net, total_tax, total_emp_ins, total_empr_ins, now_str, payroll_run_id),
    )


def approve_payroll_run(payroll_run_id, approved_by="admin", user=None):
    """تأیید نهایی دوره حقوق؛ فقط دوره پیش‌نویس و دارای فیش."""
    _authorize(user, "payroll.approve")
    run = get_payroll_run(payroll_run_id)
    if not run:
        raise ValueError(f"دوره حقوق با شناسه {payroll_run_id} یافت نشد.")
    if run.get("status") != "draft":
        raise PermissionError("فقط دوره پیش‌نویس قابل تأیید است.")

    conn = get_connection()
    try:
        cur = conn.cursor()
        slip_count = int(
            cur.execute(
                "SELECT COUNT(*) FROM payroll_slips WHERE payroll_run_id = ?",
                (payroll_run_id,),
            ).fetchone()[0]
        )
        if slip_count == 0:
            raise ValueError("برای تأیید دوره، حداقل یک فیش حقوقی ثبت کنید.")

        now_str = _now()
        cur.execute(
            """
            UPDATE payroll_runs SET
                status = 'approved',
                approved_by = ?,
                approved_at = ?,
                updated_at = ?
            WHERE id = ? AND status = 'draft'
            """,
            (approved_by, now_str, now_str, payroll_run_id),
        )
        if cur.rowcount == 0:
            conn.rollback()
            raise PermissionError("وضعیت دوره هم‌زمان تغییر کرده است؛ دوباره تلاش کنید.")

        cur.execute(
            "UPDATE payroll_slips SET status = 'approved', updated_at = ? WHERE payroll_run_id = ?",
            (now_str, payroll_run_id),
        )
        conn.commit()

        try:
            log_action(
                username=approved_by,
                action="payroll_run_approve",
                object_type="payroll_run",
                object_id=payroll_run_id,
                description=f"دوره حقوق شناسه {payroll_run_id} توسط {approved_by} تأیید شد.",
            )
        except Exception:
            pass
        return get_payroll_run(payroll_run_id)
    finally:
        conn.close()


def mark_payroll_run_paid(payroll_run_id, payment_date=None, payment_ref=None, user=None):
    """ثبت وضعیت پرداخت‌شده؛ فقط برای دوره تأییدشده و یک‌بار."""
    _authorize(user, "payroll.pay")
    run = get_payroll_run(payroll_run_id)
    if not run:
        raise ValueError(f"دوره حقوق با شناسه {payroll_run_id} یافت نشد.")
    if run.get("status") == "paid":
        raise PermissionError("این دوره قبلاً به‌عنوان پرداخت‌شده ثبت شده است.")
    if run.get("status") != "approved":
        raise PermissionError("پیش از ثبت پرداخت باید دوره تأیید شود.")

    if not payment_date:
        payment_date = datetime.now().strftime("%Y-%m-%d")

    conn = get_connection()
    try:
        cur = conn.cursor()
        now_str = _now()

        cur.execute(
            """
            UPDATE payroll_runs SET
                status = 'paid',
                paid_at = ?,
                payment_ref = ?,
                updated_at = ?
            WHERE id = ? AND status = 'approved'
            """,
            (payment_date, payment_ref, now_str, payroll_run_id),
        )
        if cur.rowcount == 0:
            conn.rollback()
            raise PermissionError("وضعیت دوره هم‌زمان تغییر کرده است؛ دوباره تلاش کنید.")

        cur.execute(
            """
            UPDATE payroll_slips SET
                status = 'paid',
                payment_date = ?,
                payment_ref = ?,
                updated_at = ?
            WHERE payroll_run_id = ?
            """,
            (payment_date, payment_ref, now_str, payroll_run_id),
        )

        # تسویه اقساط وام/مساعده‌ای که در فیش‌های این دوره کسر شده‌اند.
        slip_rows = cur.execute(
            "SELECT id, items_detail_json FROM payroll_slips WHERE payroll_run_id = ?",
            (payroll_run_id,),
        ).fetchall()
        _settle_loan_allocations(cur, payroll_run_id, slip_rows, payment_date, payment_ref)
        conn.commit()

        username = _actor_username(user)
        try:
            log_action(
                username=username,
                action="payroll_run_paid",
                object_type="payroll_run",
                object_id=payroll_run_id,
                description=f"دوره حقوق شناسه {payroll_run_id} به وضعیت پرداخت‌شده تغییر یافت.",
            )
        except Exception:
            pass
        return get_payroll_run(payroll_run_id)
    finally:
        conn.close()


def get_payroll_run(run_id, user=None):
    """دریافت دوره حقوق با شناسه."""
    _authorize(user, "payroll.view")
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM payroll_runs WHERE id = ?", (run_id,))
        row = cur.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def list_payroll_runs(year=None, status=None, user=None):
    """لیست دوره‌های حقوق و دستمزد."""
    _authorize(user, "payroll.view")
    conn = get_connection()
    try:
        cur = conn.cursor()
        query = "SELECT * FROM payroll_runs WHERE 1=1"
        params = []
        if year:
            query += " AND year = ?"
            params.append(year)
        if status and status != "all":
            query += " AND status = ?"
            params.append(status)

        query += " ORDER BY year DESC, month DESC, id DESC"
        cur.execute(query, params)
        return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()


def _slip_with_details(row):
    slip = dict(row)
    try:
        details = json.loads(slip.get("items_detail_json") or "{}")
    except (TypeError, ValueError):
        details = {}
    if isinstance(details, dict):
        slip.setdefault("rule_details", details.get("rule_details") or [])
        slip.setdefault("custom_items", details.get("custom_items") or [])
        slip.setdefault("loan_installments", details.get("loan_installments") or [])
        for key in (
            "worked_hours", "absence_hours", "leave_hours",
            "paid_leave_hours", "unpaid_leave_hours",
            "rule_allowances", "rule_deductions", "salary_effective_date",
        ):
            if key in details:
                slip.setdefault(key, details.get(key))
    return slip


def list_slips_for_run(run_id, user=None):
    """لیست فیش‌های حقوقی یک دوره."""
    _authorize(user, "payroll.view")
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT * FROM payroll_slips WHERE payroll_run_id = ? ORDER BY id ASC",
            (run_id,),
        )
        return [_slip_with_details(row) for row in cur.fetchall()]
    finally:
        conn.close()


def get_slip(slip_id, user=None):
    """دریافت مشخصات یک فیش حقوقی."""
    _authorize(user, "payroll.view")
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM payroll_slips WHERE id = ?", (slip_id,))
        row = cur.fetchone()
        if not row:
            return None
        return _slip_with_details(row)
    finally:
        conn.close()


def delete_payroll_run(run_id, user=None):
    """حذف دوره حقوق پیش‌نویس؛ دوره تأیید/پرداخت‌شده حذف نمی‌شود."""
    # «محاسبه» مجوز حذف نیست؛ حذف فقط با مجوز مستقل خودش.
    _authorize(user, "payroll.delete")
    run = get_payroll_run(run_id)
    if not run:
        raise ValueError(f"دوره حقوق با شناسه {run_id} یافت نشد.")
    if run.get("status") != "draft":
        raise PermissionError(
            "دوره‌های تأییدشده یا پرداخت‌شده قابل حذف نیستند."
        )

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM payroll_slips WHERE payroll_run_id = ?", (run_id,))
        cur.execute("DELETE FROM payroll_runs WHERE id = ? AND status = 'draft'", (run_id,))
        conn.commit()

        username = _actor_username(user)
        try:
            log_action(
                username=username,
                action="payroll_run_delete",
                object_type="payroll_run",
                object_id=run_id,
                description=f"دوره حقوق شناسه {run_id} حذف شد.",
            )
        except Exception:
            pass
        return True
    finally:
        conn.close()


# ========================================================
# ۵) خروجی فیش حقوقی PDF و فایل Excel
# ========================================================
def _reshape_fa(text):
    """اصلاح متن فارسی برای PDF."""
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
        if not text:
            return ""
        return get_display(arabic_reshaper.reshape(str(text)))
    except Exception:
        return str(text) if text else ""


def _get_persian_pdf_font():
    """یافتن فونت فارسی متناسب برای ReportLab (اولویت: فونت همراه برنامه)."""
    try:
        from electrocalc.ui.font_system import font_dir

        bundled = font_dir() / "Vazirmatn-Regular.ttf"
        if bundled.is_file():
            return str(bundled)
    except Exception:
        pass
    candidates = [
        r"C:\Windows\Fonts\tahoma.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\segoeui.ttf",
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return None


def export_payslip_pdf(slip_id, filename=None, user=None):
    """تولید و دانلود فیش حقوقی تک‌برگی شکیل فارسی در قالب PDF."""
    _authorize(user, "payroll.export")
    slip = get_slip(slip_id)
    if not slip:
        raise ValueError(f"فیش حقوقی شناسه {slip_id} یافت نشد.")

    run = get_payroll_run(slip["payroll_run_id"])
    period_title = run["period_name"] if run else "دوره حقوق"

    # نرخ‌های بیمه از تنظیمات ثبت‌شده خوانده می‌شوند تا برچسب فیش با اعداد
    # واقعی مطابقت داشته باشد (هیچ نرخ قانونی در کد ثابت نمی‌شود).
    emp_ins_rate = None
    empr_ins_rate = None
    try:
        employee = get_employee(slip["employee_id"])
        if employee:
            cfg = get_payroll_config(
                employee.get("tax_country", "IR"),
                employee.get("tax_year", 1403),
            )
            emp_ins_rate = float(cfg.get("employee_insurance_rate") or 0)
            empr_ins_rate = float(cfg.get("employer_insurance_rate") or 0)
    except Exception:
        pass

    def rate_label(title, rate):
        if rate is None:
            return title
        return f"{title} ({rate * 100:g}٪)"

    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.platypus import (
            SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, HRFlowable
        )
    except ImportError:
        raise ValueError("کتابخانه reportlab نصب نیست.")

    font_path = _get_persian_pdf_font()
    font_name = "PersianFont"
    if font_path:
        try:
            pdfmetrics.registerFont(TTFont(font_name, font_path))
        except Exception:
            font_name = "Helvetica"
    else:
        font_name = "Helvetica"

    if not filename:
        filename = f"Payslip_{slip['personnel_code']}_{slip['payroll_run_id']}.pdf"

    dest_dir = exports_dir()
    file_path = os.path.join(str(dest_dir), filename)

    doc = SimpleDocTemplate(
        file_path,
        pagesize=A4,
        rightMargin=12 * mm,
        leftMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
        title=f"فیش حقوقی - {slip['full_name']}",
    )

    styles = getSampleStyleSheet()

    header_title_style = ParagraphStyle(
        "HeaderTitle",
        parent=styles["Title"],
        fontName=font_name,
        fontSize=16,
        alignment=1, # Center
        textColor=colors.HexColor("#1e3a8a"),
        spaceAfter=4,
    )

    sub_title_style = ParagraphStyle(
        "SubTitle",
        fontName=font_name,
        fontSize=11,
        alignment=1,
        textColor=colors.HexColor("#475569"),
        spaceAfter=10,
    )

    cell_style_right = ParagraphStyle(
        "CellRight",
        fontName=font_name,
        fontSize=9,
        alignment=2, # Right
        leading=12,
        textColor=colors.HexColor("#1e293b"),
    )

    cell_style_center = ParagraphStyle(
        "CellCenter",
        fontName=font_name,
        fontSize=9,
        alignment=1, # Center
        leading=12,
        textColor=colors.HexColor("#1e293b"),
    )

    cell_bold_center = ParagraphStyle(
        "CellBoldCenter",
        fontName=font_name,
        fontSize=10,
        alignment=1,
        leading=13,
        textColor=colors.HexColor("#0f172a"),
    )

    elements = []

    # سربرگ
    elements.append(Paragraph(_reshape_fa("فیش حقوق و دستمزد پرسنل"), header_title_style))
    elements.append(Paragraph(_reshape_fa(f"دوره: {period_title}"), sub_title_style))
    elements.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#2563eb"), spaceAfter=10))

    # مشخصات پرسنلی
    emp_info_data = [
        [
            Paragraph(_reshape_fa(f"نام و خانوادگی: {slip['full_name']}"), cell_style_right),
            Paragraph(_reshape_fa(f"کد پرسنلی: {slip['personnel_code']}"), cell_style_right),
        ],
        [
            Paragraph(_reshape_fa(f"کارکرد (روز): {slip['worked_days']}"), cell_style_right),
            Paragraph(_reshape_fa(f"ساعات اضافه‌کاری: {slip['overtime_hours']}"), cell_style_right),
        ],
        [
            Paragraph(_reshape_fa(f"وضعیت فیش: {slip.get('status', 'پیش‌نویس')}"), cell_style_right),
            Paragraph(_reshape_fa(f"تاریخ صدور: {slip.get('created_at', '')[:10]}"), cell_style_right),
        ],
    ]
    info_table = Table(emp_info_data, colWidths=[90 * mm, 90 * mm])
    info_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f0")),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))
    elements.append(info_table)
    elements.append(Spacer(1, 10 * mm))

    # جدول دریافت‌ها و کسورات
    def fmt(val):
        return f"{int(round(float(val))):,}"

    def _item_title(kind, label, value):
        if float(value or 0) == 0:
            return None
        return (kind, _reshape_fa(label), fmt(value))

    earning_rows = [
        _item_title("earning", "حقوق پایه کارکرد", slip.get("base_salary")),
        _item_title("earning", "مبلغ اضافه‌کاری", slip.get("overtime_amount")),
        _item_title("earning", "حق مسکن", slip.get("housing_allowance")),
        _item_title("earning", "بن کارگری / غذا", slip.get("food_allowance")),
        _item_title("earning", "حق اولاد و عائله‌مندی", slip.get("child_allowance")),
        _item_title("earning", "سایر مزایا و پاداش", slip.get("other_allowances")),
    ]
    deduction_rows = [
        _item_title("deduction", rate_label("بیمه سهم کارمند", emp_ins_rate), slip.get("employee_insurance")),
        _item_title("deduction", "مالیات بر درآمد", slip.get("tax_amount")),
        _item_title("deduction", "مساعده حقوق", slip.get("advance_deduction")),
        _item_title("deduction", "اقساط وام / جریمه", slip.get("loan_deduction")),
        _item_title("deduction", "سایر کسورات", slip.get("other_deductions")),
    ]
    earning_rows = [row for row in earning_rows if row]
    deduction_rows = [row for row in deduction_rows if row]
    earning_rows.append(("total", "جمع ناخالص حقوق و مزایا", fmt(slip["gross_salary"])))
    deduction_rows.append(("total", "جمع کل کسورات", fmt(slip["total_deductions"])))
    row_count = max(len(earning_rows), len(deduction_rows))
    earning_rows.extend([("blank", "-", "-")] * (row_count - len(earning_rows)))
    deduction_rows.extend([("blank", "-", "-")] * (row_count - len(deduction_rows)))
    rows_table = [[
        Paragraph(_reshape_fa("عناوین کسورات"), cell_bold_center),
        Paragraph(_reshape_fa("مبلغ کسورات (تومان)"), cell_bold_center),
        Paragraph(_reshape_fa("عناوین مزایا و حقوق"), cell_bold_center),
        Paragraph(_reshape_fa("مبلغ مزایا (تومان)"), cell_bold_center),
    ]]
    for (ded_kind, ded_label, ded_amount), (earn_kind, earn_label, earn_amount) in zip(deduction_rows, earning_rows):
        ded_bold = ded_kind == "total"
        earn_bold = earn_kind == "total"
        ded_style = cell_bold_center if ded_bold else cell_style_right
        earn_style = cell_bold_center if earn_bold else cell_style_right
        ded_cell_style = cell_bold_center if ded_bold else cell_style_center
        earn_cell_style = cell_bold_center if earn_bold else cell_style_center
        rows_table.append([
            Paragraph(ded_label, ded_style), Paragraph(ded_amount, ded_cell_style),
            Paragraph(earn_label, earn_style), Paragraph(earn_amount, earn_cell_style),
        ])

    main_table = Table(rows_table, colWidths=[45 * mm, 45 * mm, 45 * mm, 45 * mm])
    main_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dbeafe")),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#94a3b8")),
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#f1f5f9")),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    elements.append(main_table)
    elements.append(Spacer(1, 10 * mm))

    # خلاصه خالص پرداختی
    net_summary_data = [
        [
            Paragraph(_reshape_fa("خالص پرداختی به پرسنل:"), ParagraphStyle("NetLbl", parent=styles["Normal"], fontName=font_name, fontSize=12, alignment=2, textColor=colors.HexColor("#065f46"))),
            Paragraph(_reshape_fa(f"{fmt(slip['net_salary'])}  تومان"), ParagraphStyle("NetVal", parent=styles["Normal"], fontName=font_name, fontSize=14, alignment=1, textColor=colors.HexColor("#047857"))),
        ],
        [
            Paragraph(_reshape_fa(rate_label("بیمه سهم کارفرما - جهت اطلاع", empr_ins_rate)), cell_style_right),
            Paragraph(fmt(slip["employer_insurance"]), cell_style_center),
        ]
    ]
    net_table = Table(net_summary_data, colWidths=[90 * mm, 90 * mm])
    net_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#ecfdf5")),
        ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#10b981")),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(net_table)
    elements.append(Spacer(1, 15 * mm))

    # امضاها
    sign_data = [
        [
            Paragraph(_reshape_fa("امضاء و اثر انگشت دریافت‌کننده"), cell_style_center),
            Paragraph(_reshape_fa("مهر و امضاء مدیریت مالی / کارفرما"), cell_style_center),
        ]
    ]
    sign_table = Table(sign_data, colWidths=[90 * mm, 90 * mm])
    sign_table.setStyle(TableStyle([
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
    ]))
    elements.append(sign_table)

    doc.build(elements)
    return file_path


def export_payroll_excel(run_id, filename=None, user=None):
    """خروجی اکسل کامل کلیه فیش‌های یک دوره حقوق."""
    _authorize(user, "payroll.export")
    run = get_payroll_run(run_id)
    if not run:
        raise ValueError(f"دوره حقوق شناسه {run_id} یافت نشد.")

    slips = list_slips_for_run(run_id)

    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, Alignment, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError:
        raise ValueError("کتابخانه openpyxl نصب نیست.")

    wb = Workbook()
    ws = wb.active
    ws.title = "حقوق و دستمزد"
    ws.sheet_view.rightToLeft = True

    # عنوان
    ws.merge_cells("A1:Q1")
    title_cell = ws.cell(row=1, column=1, value=f"لیست حقوق و دستمزد دوره: {run['period_name']} (سال {run['year']} ماه {run['month']})")
    title_cell.font = Font(size=14, bold=True, color="FFFFFF")
    title_cell.alignment = Alignment(horizontal="center", vertical="center")
    title_cell.fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    ws.row_dimensions[1].height = 32

    headers = [
        "کد پرسنلی", "نام و خانوادگی", "حقوق پایه", "روز کارکرد", "ساعت اضافه‌کار",
        "مبلغ اضافه‌کار", "شب‌کاری", "تعطیلی", "ماموریت", "حق مسکن", "بن کارگری",
        "حق اولاد", "سایر مزایا", "جمع ناخالص", "بیمه کارمند", "مالیات",
        "مساعده", "سایر کسورات", "جمع کسورات", "خالص پرداختی"
    ]

    header_fill = PatternFill(start_color="2563EB", end_color="2563EB", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=10)

    for col_idx, h in enumerate(headers, 1):
        cell = ws.cell(row=3, column=col_idx, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[3].height = 24

    data_font = Font(size=9)
    for row_idx, s in enumerate(slips, 4):
        vals = [
            s["personnel_code"], s["full_name"], s["base_salary"], s["worked_days"], s["overtime_hours"],
            s["overtime_amount"], s.get("night_amount", 0), s.get("holiday_amount", 0), s.get("mission_amount", 0),
            s["housing_allowance"], s["food_allowance"], s["child_allowance"], s["other_allowances"],
            s["gross_salary"], s["employee_insurance"], s["tax_amount"], s["advance_deduction"],
            s["loan_deduction"] + s["other_deductions"], s["total_deductions"], s["net_salary"]
        ]
        for col_idx, val in enumerate(vals, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            cell.font = data_font
            cell.alignment = Alignment(horizontal="right" if col_idx > 2 else "center", vertical="center")

    # عرض ستون‌ها
    for col_idx in range(1, len(headers) + 1):
        letter = get_column_letter(col_idx)
        ws.column_dimensions[letter].width = 18

    if not filename:
        filename = f"Payroll_{run['year']}_{run['month']}.xlsx"

    dest_dir = exports_dir()
    file_path = os.path.join(str(dest_dir), filename)
    wb.save(file_path)
    return file_path


# ========================================================
# ۶) گزارش‌های مدیریتی و سوابق پرداخت
# ========================================================
def payroll_summary(year=None, user=None):
    """گزارش خلاصه مدیریتی حقوق: جمع‌ها، تعداد پرسنل و تفکیک وضعیت."""
    _authorize(user, "payroll.view")
    conn = get_connection()
    try:
        cur = conn.cursor()
        where = ""
        params = []
        if year:
            where = " WHERE year = ?"
            params.append(int(year))

        cur.execute(
            "SELECT COUNT(*) AS runs,"
            " COALESCE(SUM(total_gross), 0) AS gross,"
            " COALESCE(SUM(total_net), 0) AS net,"
            " COALESCE(SUM(total_tax), 0) AS tax,"
            " COALESCE(SUM(total_insurance_employee), 0) AS employee_insurance,"
            " COALESCE(SUM(total_insurance_employer), 0) AS employer_insurance"
            " FROM payroll_runs" + where,
            params,
        )
        totals = dict(cur.fetchone())

        cur.execute(
            "SELECT status, COUNT(*) AS count FROM payroll_runs"
            + where
            + " GROUP BY status",
            params,
        )
        totals["by_status"] = {row["status"]: row["count"] for row in cur.fetchall()}

        cur.execute(
            "SELECT COUNT(*) AS active_employees FROM employees WHERE status = 'active'"
        )
        totals["active_employees"] = int(cur.fetchone()["active_employees"])
        return totals
    finally:
        conn.close()


def list_payment_records(year=None, user=None):
    """فهرست دوره‌های تأیید/پرداخت‌شده به‌عنوان سوابق پرداخت."""
    _authorize(user, "payroll.view")
    conn = get_connection()
    try:
        cur = conn.cursor()
        query = (
            "SELECT id, period_name, year, month, status, total_net, "
            "approved_by, approved_at, paid_at, payment_ref "
            "FROM payroll_runs WHERE status IN ('approved', 'paid')"
        )
        params = []
        if year:
            query += " AND year = ?"
            params.append(int(year))
        query += " ORDER BY year DESC, month DESC, id DESC"
        cur.execute(query, params)
        return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()


def get_employee_slip_history(employee_id, user=None):
    """سابقه فیش‌های حقوقی یک پرسنل."""
    _authorize(user, "payroll.view")
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT s.*, r.period_name, r.year, r.month, r.status AS run_status "
            "FROM payroll_slips s "
            "JOIN payroll_runs r ON r.id = s.payroll_run_id "
            "WHERE s.employee_id = ? "
            "ORDER BY r.year DESC, r.month DESC, s.id DESC",
            (employee_id,),
        )
        return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()


# ========================================================
# ۷) وام و مساعده پرسنل (Loans & Advances)
# ========================================================
_LOAN_TYPES = {"loan", "advance"}
_LOAN_TYPE_LABELS = {"loan": "وام", "advance": "مساعده"}
_LOAN_STATUSES = {"active", "completed", "cancelled"}
_INSTALLMENT_OPEN_STATUSES = ("pending", "partial")


def _add_months_iso(date_text, months):
    """افزودن ماه به تاریخ ISO میلادی با اصلاح خودکار انتهای ماه."""
    base = date.fromisoformat(str(date_text)[:10])
    total = base.month - 1 + int(months)
    year = base.year + total // 12
    month = total % 12 + 1
    if month == 12:
        next_month = date(year + 1, 1, 1)
    else:
        next_month = date(year, month + 1, 1)
    last_day = (next_month - timedelta(days=1)).day
    return date(year, month, min(base.day, last_day)).isoformat()


def _loan_schedule(principal, count, first_due):
    """تولید جدول اقساط؛ قسط آخر باقی‌مانده رُند را جذب می‌کند."""
    base = round(principal / count, 2)
    rows = []
    for index in range(1, count + 1):
        amount = base if index < count else round(principal - base * (count - 1), 2)
        rows.append({
            "installment_no": index,
            "due_date": _add_months_iso(first_due, index - 1),
            "amount": amount,
        })
    return rows


def _loan_row(cur, loan_id):
    row = cur.execute("SELECT * FROM payroll_loans WHERE id = ?", (loan_id,)).fetchone()
    return dict(row) if row else None


def _installment_row(cur, installment_id):
    row = cur.execute(
        "SELECT * FROM payroll_loan_installments WHERE id = ?", (installment_id,)
    ).fetchone()
    return dict(row) if row else None


def _loan_has_settled_payments(cur, loan_id):
    """آیا برای این وام قسطی پرداخت/تسویه شده است؟"""
    row = cur.execute(
        "SELECT 1 FROM payroll_loan_installments "
        "WHERE loan_id = ? AND (paid_amount > 0 OR payroll_run_id IS NOT NULL "
        "OR payroll_slip_id IS NOT NULL) LIMIT 1",
        (loan_id,),
    ).fetchone()
    return row is not None


def _refresh_loan_status(cur, loan_id):
    """به‌روزرسانی وضعیت وام بر اساس اقساط تسویه‌نشده."""
    loan = _loan_row(cur, loan_id)
    if not loan or loan["status"] != "active":
        return
    open_count = int(cur.execute(
        "SELECT COUNT(*) FROM payroll_loan_installments "
        "WHERE loan_id = ? AND status IN ('pending', 'partial')",
        (loan_id,),
    ).fetchone()[0])
    if open_count == 0:
        cur.execute(
            "UPDATE payroll_loans SET status = 'completed', updated_at = ? WHERE id = ?",
            (_now(), loan_id),
        )


def _loan_totals(cur, loan_ids):
    """جمع مانده و قسط‌های باز برای فهرستی از وام‌ها."""
    totals = {}
    for loan_id in loan_ids:
        row = cur.execute(
            "SELECT COALESCE(SUM(amount - paid_amount), 0) AS outstanding, "
            "COUNT(*) AS open_count, "
            "MIN(CASE WHEN status IN ('pending','partial') THEN due_date END) AS next_due "
            "FROM payroll_loan_installments "
            "WHERE loan_id = ? AND status IN ('pending', 'partial')",
            (loan_id,),
        ).fetchone()
        totals[loan_id] = {
            "outstanding": round(float(row["outstanding"] or 0), 2),
            "open_installments": int(row["open_count"] or 0),
            "next_due_date": row["next_due"],
        }
    return totals


def _serialize_loan(row, totals=None, with_installments=False):
    loan = dict(row)
    loan["loan_type_label"] = _LOAN_TYPE_LABELS.get(loan.get("loan_type"), loan.get("loan_type"))
    info = (totals or {}).get(loan.get("id"), {})
    loan["outstanding"] = info.get("outstanding", 0.0)
    loan["open_installments"] = info.get("open_installments", 0)
    loan["next_due_date"] = info.get("next_due_date")
    return loan


def create_loan(data, user=None):
    """ثبت وام یا مساعده جدید برای پرسنل به‌همراه جدول اقساط."""
    _authorize(user, "payroll.loans.manage")
    data = dict(data or {})

    employee_id = data.get("employee_id")
    if not employee_id:
        raise ValueError("شناسه پرسنل برای ثبت وام الزامی است.")
    loan_type = str(data.get("loan_type") or "loan").strip().lower()
    if loan_type not in _LOAN_TYPES:
        raise ValueError("نوع باید «loan» (وام) یا «advance» (مساعده) باشد.")

    title = str(data.get("title") or "").strip()
    if not title:
        title = "مساعده" if loan_type == "advance" else "وام"

    principal = _number(data.get("principal", data.get("amount")), "مبلغ وام/مساعده", 0.0, 0.01)
    try:
        installment_count = int(data.get("installment_count", data.get("installments", 1)))
    except (TypeError, ValueError):
        raise ValueError("تعداد اقساط باید عدد صحیح باشد.")
    if not 1 <= installment_count <= 360:
        raise ValueError("تعداد اقساط باید بین ۱ تا ۳۶۰ باشد.")

    first_due = _rule_date(data.get("first_due_date"), "سررسید اولین قسط")
    if not first_due:
        first_due = _add_months_iso(date.today().isoformat(), 1)

    schedule = _loan_schedule(principal, installment_count, first_due)
    if any(row["amount"] <= 0 for row in schedule):
        raise ValueError("مبلغ اقساط باید مثبت باشد؛ تعداد اقساط یا مبلغ را اصلاح کنید.")

    now_str = _now()
    conn = get_connection()
    try:
        cur = conn.cursor()
        _employee_exists(cur, employee_id)
        employee = cur.execute(
            "SELECT status FROM employees WHERE id = ?", (employee_id,)
        ).fetchone()
        if employee and employee["status"] not in (None, "", "active"):
            raise ValueError("برای پرسنل غیرفعال/بایگانی نمی‌توان وام ثبت کرد.")

        cur.execute(
            """
            INSERT INTO payroll_loans (
                employee_id, loan_type, title, principal, installment_count,
                installment_amount, first_due_date, status, notes,
                created_by, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?, ?)
            """,
            (
                employee_id, loan_type, title, principal, installment_count,
                schedule[0]["amount"], first_due,
                str(data.get("notes") or "").strip() or None,
                _actor_username(user) or None, now_str, now_str,
            ),
        )
        loan_id = cur.lastrowid
        for row in schedule:
            cur.execute(
                """
                INSERT INTO payroll_loan_installments (
                    loan_id, installment_no, due_date, amount, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, 'pending', ?, ?)
                """,
                (loan_id, row["installment_no"], row["due_date"], row["amount"], now_str, now_str),
            )
        conn.commit()

        username = _actor_username(user)
        try:
            log_action(
                username=username,
                action="payroll_loan_create",
                object_type="payroll_loan",
                object_id=loan_id,
                description=(
                    f"{_LOAN_TYPE_LABELS[loan_type]} «{title}» به مبلغ "
                    f"{principal:,.0f} با {installment_count} قسط برای پرسنل "
                    f"شناسه {employee_id} ثبت شد."
                ),
            )
        except Exception:
            pass
        return get_loan(loan_id, user=user)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def list_loans(employee_id=None, status=None, loan_type=None, user=None):
    """فهرست وام‌ها و مساعده‌ها با مانده و سررسید بعدی."""
    _authorize(user, "payroll.view", "payroll.loans.manage")
    query = (
        "SELECT l.*, e.full_name, e.personnel_code "
        "FROM payroll_loans l JOIN employees e ON e.id = l.employee_id "
        "WHERE 1=1"
    )
    params = []
    if employee_id:
        query += " AND l.employee_id = ?"
        params.append(employee_id)
    if status and status != "all":
        query += " AND l.status = ?"
        params.append(status)
    if loan_type and loan_type != "all":
        query += " AND l.loan_type = ?"
        params.append(loan_type)
    query += " ORDER BY l.status = 'active' DESC, l.id DESC"

    conn = get_connection()
    try:
        cur = conn.cursor()
        rows = [dict(row) for row in cur.execute(query, params).fetchall()]
        totals = _loan_totals(cur, [row["id"] for row in rows])
        return [_serialize_loan(row, totals) for row in rows]
    finally:
        conn.close()


def get_loan(loan_id, user=None):
    """مشخصات یک وام به‌همراه اقساط آن."""
    _authorize(user, "payroll.view", "payroll.loans.manage")
    conn = get_connection()
    try:
        cur = conn.cursor()
        row = cur.execute(
            "SELECT l.*, e.full_name, e.personnel_code "
            "FROM payroll_loans l JOIN employees e ON e.id = l.employee_id "
            "WHERE l.id = ?",
            (loan_id,),
        ).fetchone()
        if not row:
            return None
        totals = _loan_totals(cur, [loan_id])
        loan = _serialize_loan(dict(row), totals)
        installments = [
            dict(item)
            for item in cur.execute(
                "SELECT * FROM payroll_loan_installments WHERE loan_id = ? "
                "ORDER BY installment_no ASC",
                (loan_id,),
            ).fetchall()
        ]
        for item in installments:
            item["remaining"] = round(item["amount"] - item["paid_amount"], 2)
        loan["installments"] = installments
        return loan
    finally:
        conn.close()


def update_loan(loan_id, data, user=None):
    """ویرایش وام؛ تغییر جدول اقساط فقط تا قبل از اولین تسویه مجاز است."""
    _authorize(user, "payroll.loans.manage")
    data = dict(data or {})
    conn = get_connection()
    try:
        cur = conn.cursor()
        loan = _loan_row(cur, loan_id)
        if not loan:
            raise ValueError(f"وام با شناسه {loan_id} یافت نشد.")
        if loan["status"] != "active":
            raise PermissionError("فقط وام فعال قابل ویرایش است.")

        title = str(data.get("title") or loan["title"]).strip() or loan["title"]
        notes = str(data.get("notes") or "").strip() or None
        now_str = _now()

        schedule_changed = any(
            key in data for key in ("principal", "amount", "installment_count", "installments", "first_due_date")
        )
        if schedule_changed and _loan_has_settled_payments(cur, loan_id):
            raise PermissionError(
                "برای این وام قسطی تسویه شده است؛ تغییر مبلغ/تعداد اقساط مجاز نیست."
            )

        if schedule_changed:
            principal = _number(
                data.get("principal", data.get("amount", loan["principal"])),
                "مبلغ وام/مساعده", 0.0, 0.01,
            )
            try:
                count = int(data.get("installment_count", data.get("installments", loan["installment_count"])))
            except (TypeError, ValueError):
                raise ValueError("تعداد اقساط باید عدد صحیح باشد.")
            if not 1 <= count <= 360:
                raise ValueError("تعداد اقساط باید بین ۱ تا ۳۶۰ باشد.")
            first_due = _rule_date(data.get("first_due_date"), "سررسید اولین قسط") or loan["first_due_date"]
            schedule = _loan_schedule(principal, count, first_due)
            if any(row["amount"] <= 0 for row in schedule):
                raise ValueError("مبلغ اقساط باید مثبت باشد.")

            cur.execute("DELETE FROM payroll_loan_installments WHERE loan_id = ?", (loan_id,))
            for row in schedule:
                cur.execute(
                    """
                    INSERT INTO payroll_loan_installments (
                        loan_id, installment_no, due_date, amount, status, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, 'pending', ?, ?)
                    """,
                    (loan_id, row["installment_no"], row["due_date"], row["amount"], now_str, now_str),
                )
            cur.execute(
                """
                UPDATE payroll_loans SET title = ?, notes = ?, principal = ?,
                    installment_count = ?, installment_amount = ?, first_due_date = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (title, notes, principal, count, schedule[0]["amount"], first_due, now_str, loan_id),
            )
        else:
            cur.execute(
                "UPDATE payroll_loans SET title = ?, notes = ?, updated_at = ? WHERE id = ?",
                (title, notes, now_str, loan_id),
            )
        conn.commit()

        try:
            log_action(
                username=_actor_username(user),
                action="payroll_loan_update",
                object_type="payroll_loan",
                object_id=loan_id,
                description=f"وام شناسه {loan_id} ویرایش شد.",
            )
        except Exception:
            pass
        return get_loan(loan_id, user=user)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def cancel_loan(loan_id, user=None):
    """لغو وام فعال؛ اقساط تسویه‌نشده باطل و مانده آن‌ها بخشیده می‌شود."""
    _authorize(user, "payroll.loans.manage")
    conn = get_connection()
    try:
        cur = conn.cursor()
        loan = _loan_row(cur, loan_id)
        if not loan:
            raise ValueError(f"وام با شناسه {loan_id} یافت نشد.")
        if loan["status"] != "active":
            raise PermissionError("فقط وام فعال قابل لغو است.")

        now_str = _now()
        cur.execute(
            """
            UPDATE payroll_loan_installments
            SET status = 'cancelled', updated_at = ?
            WHERE loan_id = ? AND status IN ('pending', 'partial')
            """,
            (now_str, loan_id),
        )
        cur.execute(
            "UPDATE payroll_loans SET status = 'cancelled', updated_at = ? WHERE id = ?",
            (now_str, loan_id),
        )
        conn.commit()

        try:
            log_action(
                username=_actor_username(user),
                action="payroll_loan_cancel",
                object_type="payroll_loan",
                object_id=loan_id,
                description=f"{_LOAN_TYPE_LABELS.get(loan['loan_type'], 'وام')} «{loan['title']}» لغو شد.",
            )
        except Exception:
            pass
        return get_loan(loan_id, user=user)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def delete_loan(loan_id, user=None):
    """حذف وام فقط تا قبل از اولین پرداخت/تسویه."""
    _authorize(user, "payroll.loans.manage")
    conn = get_connection()
    try:
        cur = conn.cursor()
        loan = _loan_row(cur, loan_id)
        if not loan:
            raise ValueError(f"وام با شناسه {loan_id} یافت نشد.")
        if _loan_has_settled_payments(cur, loan_id):
            raise PermissionError("وام دارای قسط تسویه‌شده قابل حذف نیست؛ آن را لغو کنید.")
        cur.execute("DELETE FROM payroll_loan_installments WHERE loan_id = ?", (loan_id,))
        cur.execute("DELETE FROM payroll_loans WHERE id = ?", (loan_id,))
        conn.commit()
        try:
            log_action(
                username=_actor_username(user),
                action="payroll_loan_delete",
                object_type="payroll_loan",
                object_id=loan_id,
                description=f"وام شناسه {loan_id} («{loan['title']}») حذف شد.",
            )
        except Exception:
            pass
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def settle_loan(loan_id, payment_date=None, payment_ref=None, user=None):
    """تسویه زودهنگام کامل مانده وام؛ همه اقساط باز پرداخت‌شده ثبت می‌شوند."""
    _authorize(user, "payroll.loans.manage")
    conn = get_connection()
    try:
        cur = conn.cursor()
        loan = _loan_row(cur, loan_id)
        if not loan:
            raise ValueError(f"وام با شناسه {loan_id} یافت نشد.")
        if loan["status"] != "active":
            raise PermissionError("فقط وام فعال قابل تسویه است.")

        now_str = _now()
        pay_date = _rule_date(payment_date, "تاریخ پرداخت") or date.today().isoformat()
        rows = cur.execute(
            "SELECT * FROM payroll_loan_installments WHERE loan_id = ? AND status IN ('pending', 'partial')",
            (loan_id,),
        ).fetchall()
        if not rows:
            raise ValueError("قسط تسویه‌نشده‌ای برای این وام وجود ندارد.")
        for row in rows:
            remaining = round(float(row["amount"]) - float(row["paid_amount"]), 2)
            new_paid = round(float(row["paid_amount"]) + remaining, 2)
            new_status = "paid" if new_paid >= float(row["amount"]) - 0.005 else "partial"
            cur.execute(
                """
                UPDATE payroll_loan_installments SET
                    paid_amount = ?, status = ?, paid_at = ?, payment_ref = ?, updated_at = ?
                WHERE id = ?
                """,
                (new_paid, new_status, pay_date if new_status == "paid" else None,
                 payment_ref, now_str, row["id"]),
            )
        _refresh_loan_status(cur, loan_id)
        conn.commit()

        try:
            log_action(
                username=_actor_username(user),
                action="payroll_loan_settle",
                object_type="payroll_loan",
                object_id=loan_id,
                description=f"وام «{loan['title']}» به‌صورت کامل تسویه شد.",
            )
        except Exception:
            pass
        return get_loan(loan_id, user=user)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def record_loan_payment(installment_id, amount=None, payment_date=None, payment_ref=None, user=None):
    """ثبت پرداخت دستی (نقد/واریز) برای یک قسط وام."""
    _authorize(user, "payroll.loans.manage")
    conn = get_connection()
    try:
        cur = conn.cursor()
        inst = _installment_row(cur, installment_id)
        if not inst:
            raise ValueError(f"قسط با شناسه {installment_id} یافت نشد.")
        if inst["status"] not in _INSTALLMENT_OPEN_STATUSES:
            raise PermissionError("این قسط قبلاً تسویه یا باطل شده است.")
        loan = _loan_row(cur, inst["loan_id"])
        if not loan or loan["status"] != "active":
            raise PermissionError("فقط اقساط وام فعال قابل پرداخت است.")

        remaining = round(float(inst["amount"]) - float(inst["paid_amount"]), 2)
        pay = remaining if amount is None or amount == "" else _number(amount, "مبلغ پرداختی", 0.0, 0.01)
        if pay > remaining + 0.005:
            raise ValueError("مبلغ پرداختی نمی‌تواند بیشتر از مانده قسط باشد.")

        new_paid = round(float(inst["paid_amount"]) + pay, 2)
        new_status = "paid" if new_paid >= float(inst["amount"]) - 0.005 else "partial"
        pay_date = _rule_date(payment_date, "تاریخ پرداخت") or date.today().isoformat()
        now_str = _now()
        cur.execute(
            """
            UPDATE payroll_loan_installments SET
                paid_amount = ?, status = ?, paid_at = ?, payment_ref = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                new_paid, new_status,
                pay_date if new_status == "paid" else inst["paid_at"],
                payment_ref if payment_ref is not None else inst["payment_ref"],
                now_str, installment_id,
            ),
        )
        _refresh_loan_status(cur, inst["loan_id"])
        conn.commit()

        try:
            log_action(
                username=_actor_username(user),
                action="payroll_loan_payment",
                object_type="payroll_loan_installment",
                object_id=installment_id,
                description=(
                    f"پرداخت {pay:,.0f} برای قسط {inst['installment_no']} "
                    f"وام «{loan['title']}» ثبت شد."
                ),
            )
        except Exception:
            pass
        return get_loan(inst["loan_id"], user=user)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_due_loan_installments(employee_id=None, due_before=None, user=None):
    """اقساط باز (سررسید گذشته/جاری) برای کسر از فیش یا پیگیری."""
    _authorize(user, "payroll.view", "payroll.loans.manage")
    query = (
        "SELECT i.*, l.employee_id, l.loan_type, l.title AS loan_title, "
        "e.full_name, e.personnel_code "
        "FROM payroll_loan_installments i "
        "JOIN payroll_loans l ON l.id = i.loan_id "
        "JOIN employees e ON e.id = l.employee_id "
        "WHERE l.status = 'active' AND i.status IN ('pending', 'partial')"
    )
    params = []
    if employee_id:
        query += " AND l.employee_id = ?"
        params.append(employee_id)
    if due_before:
        query += " AND i.due_date IS NOT NULL AND i.due_date <= ?"
        params.append(_rule_date(due_before, "تاریخ سررسید"))
    query += " ORDER BY i.due_date IS NULL, i.due_date ASC, i.id ASC"

    conn = get_connection()
    try:
        rows = [dict(row) for row in conn.execute(query, params).fetchall()]
        for row in rows:
            row["remaining"] = round(float(row["amount"]) - float(row["paid_amount"]), 2)
        return rows
    finally:
        conn.close()


def get_employee_loan_balance(employee_id, on_date=None, user=None):
    """مانده بدهی، اقساط معوق و سررسید بعدی یک پرسنل."""
    _authorize(user, "payroll.view", "payroll.loans.manage")
    reference = _rule_date(on_date, "تاریخ مبنا") or date.today().isoformat()
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id FROM employees WHERE id = ?", (employee_id,))
        if not cur.fetchone():
            raise ValueError(f"پرسنل با شناسه {employee_id} یافت نشد.")
        row = cur.execute(
            """
            SELECT
                COALESCE(SUM(CASE WHEN i.status IN ('pending','partial') THEN i.amount - i.paid_amount ELSE 0 END), 0) AS outstanding,
                COALESCE(SUM(CASE WHEN i.status IN ('pending','partial') AND i.due_date IS NOT NULL AND i.due_date < ? THEN i.amount - i.paid_amount ELSE 0 END), 0) AS overdue,
                SUM(CASE WHEN i.status IN ('pending','partial') THEN 1 ELSE 0 END) AS open_installments,
                MIN(CASE WHEN i.status IN ('pending','partial') THEN i.due_date END) AS next_due_date
            FROM payroll_loan_installments i
            JOIN payroll_loans l ON l.id = i.loan_id
            WHERE l.employee_id = ? AND l.status = 'active'
            """,
            (reference, employee_id),
        ).fetchone()
        next_due_amount = 0.0
        if row["next_due_date"]:
            amount_row = cur.execute(
                """
                SELECT COALESCE(SUM(i.amount - i.paid_amount), 0) AS amount
                FROM payroll_loan_installments i
                JOIN payroll_loans l ON l.id = i.loan_id
                WHERE l.employee_id = ? AND l.status = 'active'
                  AND i.status IN ('pending','partial') AND i.due_date = ?
                """,
                (employee_id, row["next_due_date"]),
            ).fetchone()
            next_due_amount = round(float(amount_row["amount"] or 0), 2)
        return {
            "employee_id": employee_id,
            "outstanding": round(float(row["outstanding"] or 0), 2),
            "overdue": round(float(row["overdue"] or 0), 2),
            "open_installments": int(row["open_installments"] or 0),
            "active_loans": len([
                loan for loan in list_loans(employee_id=employee_id, status="active", user=user)
            ]),
            "next_due_date": row["next_due_date"],
            "next_due_amount": next_due_amount,
        }
    finally:
        conn.close()


def loan_summary(user=None):
    """خلاصه مدیریتی پرتفوی وام/مساعده برای گزارش‌ها."""
    _authorize(user, "payroll.view", "payroll.loans.manage")
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT status, COUNT(*) AS count FROM payroll_loans GROUP BY status")
        by_status = {row["status"]: int(row["count"]) for row in cur.fetchall()}
        row = cur.execute(
            """
            SELECT
                COALESCE(SUM(CASE WHEN i.status IN ('pending','partial') THEN i.amount - i.paid_amount ELSE 0 END), 0) AS outstanding,
                COALESCE(SUM(CASE WHEN i.status IN ('pending','partial') AND i.due_date IS NOT NULL AND i.due_date < ? THEN i.amount - i.paid_amount ELSE 0 END), 0) AS overdue,
                COALESCE(SUM(i.paid_amount), 0) AS collected
            FROM payroll_loan_installments i
            JOIN payroll_loans l ON l.id = i.loan_id
            WHERE l.status = 'active'
            """,
            (date.today().isoformat(),),
        ).fetchone()
        return {
            "by_status": by_status,
            "active_loans": by_status.get("active", 0),
            "outstanding": round(float(row["outstanding"] or 0), 2),
            "overdue": round(float(row["overdue"] or 0), 2),
            "collected": round(float(row["collected"] or 0), 2),
        }
    finally:
        conn.close()


def _loan_auto_deduction(employee_id, period_end):
    """مجموع اقساط سررسیدشده تا پایان دوره + جزئیات برای تسویه هنگام پرداخت.

    اقساط معوق (سررسید گذشته اما تسویه‌نشده) هم در دوره جاری کسر می‌شوند تا
    مانده بدهی هرگز از فیش حقوقی جا نماند.
    """
    conn = get_connection()
    try:
        cur = conn.cursor()
        rows = cur.execute(
            """
            SELECT i.id AS installment_id, i.loan_id, i.installment_no,
                   i.due_date, i.amount, i.paid_amount, l.title AS loan_title
            FROM payroll_loan_installments i
            JOIN payroll_loans l ON l.id = i.loan_id
            WHERE l.employee_id = ? AND l.status = 'active'
              AND i.status IN ('pending', 'partial')
              AND i.due_date IS NOT NULL AND i.due_date <= ?
            ORDER BY i.due_date ASC, i.id ASC
            """,
            (employee_id, period_end),
        ).fetchall()
        total = 0.0
        allocations = []
        for row in rows:
            remaining = round(float(row["amount"]) - float(row["paid_amount"]), 2)
            if remaining <= 0:
                continue
            total = round(total + remaining, 2)
            allocations.append({
                "installment_id": row["installment_id"],
                "loan_id": row["loan_id"],
                "installment_no": row["installment_no"],
                "due_date": row["due_date"],
                "loan_title": row["loan_title"],
                "amount": remaining,
            })
        return total, allocations
    finally:
        conn.close()


def _settle_loan_allocations(cur, payroll_run_id, slip_rows, payment_date, payment_ref):
    """تسویه اقساطی که در فیش‌های دوره پرداخت‌شده کسر شده‌اند."""
    touched_loans = set()
    for slip in slip_rows:
        try:
            details = json.loads(slip["items_detail_json"] or "{}")
        except (TypeError, ValueError):
            continue
        if not isinstance(details, dict):
            continue
        for alloc in details.get("loan_installments") or []:
            if not isinstance(alloc, dict):
                continue
            installment_id = alloc.get("installment_id")
            amount = alloc.get("amount")
            try:
                amount = float(amount)
            except (TypeError, ValueError):
                continue
            if not installment_id or amount <= 0:
                continue
            inst = cur.execute(
                "SELECT * FROM payroll_loan_installments WHERE id = ?",
                (installment_id,),
            ).fetchone()
            if not inst or inst["status"] not in _INSTALLMENT_OPEN_STATUSES:
                continue
            new_paid = min(
                float(inst["amount"]), round(float(inst["paid_amount"]) + amount, 2)
            )
            new_status = "paid" if new_paid >= float(inst["amount"]) - 0.005 else "partial"
            cur.execute(
                """
                UPDATE payroll_loan_installments SET
                    paid_amount = ?, status = ?, paid_at = ?,
                    payroll_run_id = ?, payroll_slip_id = ?, payment_ref = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    new_paid, new_status,
                    payment_date if new_status == "paid" else inst["paid_at"],
                    payroll_run_id, slip["id"], payment_ref, _now(), installment_id,
                ),
            )
            touched_loans.add(inst["loan_id"])
    for loan_id in touched_loans:
        _refresh_loan_status(cur, loan_id)


# ========================================================
# ۹) مرخصی، غیبت و مأموریت پرسنل
# ========================================================
LEAVE_HOURS_PER_DAY = 8.0

# نوع مرخصی ← رفتار سیستم. «balance» یعنی از مانده استحقاقی کم شود،
# «attendance_field» ستونی از attendance_records که ساعت‌ها در آن جمع می‌شود
# و «attendance_leave_type» مقدار leave_type رکورد حضور است.
LEAVE_TYPES = {
    "annual": {
        "label": "مرخصی استحقاقی",
        "paid": True,
        "balance": True,
        "attendance_field": "leave_hours",
        "attendance_leave_type": "paid",
    },
    "sick": {
        "label": "مرخصی استعلاجی",
        "paid": True,
        "balance": True,
        "attendance_field": "leave_hours",
        "attendance_leave_type": "paid",
    },
    "excuse": {
        "label": "مأذونیت / مرخصی ساعتی",
        "paid": True,
        "balance": True,
        "attendance_field": "leave_hours",
        "attendance_leave_type": "paid",
    },
    "unpaid": {
        "label": "مرخصی بدون حقوق",
        "paid": False,
        "balance": True,
        "attendance_field": "leave_hours",
        "attendance_leave_type": "unpaid",
    },
    "mission": {
        "label": "مأموریت",
        "paid": True,
        "balance": False,
        "attendance_field": "mission_hours",
        "attendance_leave_type": "",
    },
    "absence": {
        "label": "غیبت",
        "paid": False,
        "balance": False,
        "attendance_field": "absence_hours",
        "attendance_leave_type": "absence",
    },
}

_LEAVE_REQUEST_STATUSES = {"pending", "approved", "rejected", "cancelled"}


def leave_type_catalog(user=None):
    """فهرست انواع مرخصی پشتیبانی‌شده برای UI و اعتبارسنجی."""
    _authorize(user, "payroll.view")
    return {
        key: dict(spec, key=key)
        for key, spec in LEAVE_TYPES.items()
    }


def _leave_balance_year(on_date=None):
    """سال مبنای مانده مرخصی؛ در صورت وجود jdatetime سال شمسی."""
    day = date.today()
    if on_date:
        try:
            day = date.fromisoformat(str(on_date)[:10])
        except ValueError:
            pass
    if jdatetime is not None:
        try:
            return jdatetime.date.fromgregorian(date=day).year
        except Exception:
            pass
    return day.year


def _leave_dates(start_value, end_value):
    start_d = _rule_date(start_value, "تاریخ شروع مرخصی")
    end_d = _rule_date(end_value, "تاریخ پایان مرخصی")
    if not start_d or not end_d:
        raise ValueError("تاریخ شروع و پایان مرخصی الزامی است.")
    start = date.fromisoformat(start_d)
    end = date.fromisoformat(end_d)
    if end < start:
        raise ValueError("تاریخ پایان نمی‌تواند قبل از تاریخ شروع باشد.")
    if (end - start).days > 370:
        raise ValueError("بازه زمانی مرخصی بیش از حد طولانی است.")
    return start, end


def _leave_days_hours(data, start, end, leave_type):
    """محاسبه روز/ساعت مصرفی؛ مرخصی ساعتی فقط یک روز را پوشش می‌دهد."""
    is_hourly = bool(data.get("is_hourly"))
    if is_hourly or start == end:
        hours = _number(data.get("hours"), "ساعات مرخصی", 0.0, 0.0)
        if hours <= 0:
            raise ValueError("برای مرخصی ساعتی باید ساعت مثبت وارد شود.")
        if hours > 24:
            raise ValueError("ساعات مرخصی نمی‌تواند بیشتر از ۲۴ باشد.")
        if start != end:
            raise ValueError("مرخصی ساعتی باید در یک روز ثبت شود.")
        return round(hours / LEAVE_HOURS_PER_DAY, 4), hours, True
    total_days = (end - start).days + 1
    days = _number(data.get("days"), "روزهای مرخصی", float(total_days), 0.0)
    if days <= 0 or days > total_days + 0.001:
        raise ValueError(
            f"روزهای مرخصی باید بین ۱ و {total_days} (بازه انتخابی) باشد."
        )
    hours = _number(
        data.get("hours"), "ساعات مرخصی", days * LEAVE_HOURS_PER_DAY, 0.0
    )
    if hours <= 0:
        raise ValueError("ساعات مرخصی باید مثبت باشد.")
    return round(days, 4), hours, False


def _leave_overlap(cur, employee_id, start, end, exclude_id=None):
    """بررسی تداخل با درخواست‌های در انتظار/تأییدشده همان پرسنل."""
    query = (
        "SELECT id FROM leave_requests "
        "WHERE employee_id = ? AND status IN ('pending', 'approved') "
        "AND start_date <= ? AND end_date >= ?"
    )
    params = [employee_id, end.isoformat(), start.isoformat()]
    if exclude_id:
        query += " AND id != ?"
        params.append(exclude_id)
    row = cur.execute(query, params).fetchone()
    if row:
        row_id = row["id"] if isinstance(row, sqlite3.Row) else row[0]
        raise ValueError(
            f"این بازه با درخواست مرخصی دیگری (شناسه {row_id}) تداخل دارد."
        )


def _serialize_leave(row):
    data = dict(row)
    spec = LEAVE_TYPES.get(data.get("leave_type"), {})
    data["leave_type_label"] = spec.get("label", data.get("leave_type"))
    data["is_paid"] = bool(spec.get("paid"))
    data["status_label"] = {
        "pending": "در انتظار", "approved": "تأییدشده",
        "rejected": "ردشده", "cancelled": "لغوشده",
    }.get(data.get("status"), data.get("status"))
    return data


def get_leave_request(request_id, user=None):
    _authorize(user, "payroll.view")
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM leave_requests WHERE id = ?", (request_id,)
        ).fetchone()
        return _serialize_leave(row) if row else None
    finally:
        conn.close()


def list_leave_requests(
    employee_id=None, status=None, start_date=None, end_date=None,
    leave_type=None, user=None,
):
    _authorize(user, "payroll.view")
    query = "SELECT * FROM leave_requests WHERE 1=1"
    params = []
    if employee_id:
        query += " AND employee_id = ?"
        params.append(employee_id)
    if status:
        status = str(status).strip()
        if status not in _LEAVE_REQUEST_STATUSES:
            raise ValueError("وضعیت درخواست مرخصی نامعتبر است.")
        query += " AND status = ?"
        params.append(status)
    if leave_type:
        if leave_type not in LEAVE_TYPES:
            raise ValueError("نوع مرخصی نامعتبر است.")
        query += " AND leave_type = ?"
        params.append(leave_type)
    if start_date:
        query += " AND end_date >= ?"
        params.append(_rule_date(start_date, "تاریخ شروع"))
    if end_date:
        query += " AND start_date <= ?"
        params.append(_rule_date(end_date, "تاریخ پایان"))
    query += " ORDER BY start_date DESC, id DESC"
    conn = get_connection()
    try:
        return [
            _serialize_leave(row)
            for row in conn.execute(query, params).fetchall()
        ]
    finally:
        conn.close()


def create_leave_request(data, user=None):
    """ثبت درخواست مرخصی/غیبت/مأموریت در وضعیت «در انتظار»."""
    _authorize(user, "payroll.leave.manage")
    data = dict(data or {})
    employee_id = data.get("employee_id")
    if not employee_id:
        raise ValueError("شناسه پرسنل برای درخواست مرخصی الزامی است.")
    leave_type = str(data.get("leave_type") or "").strip()
    if leave_type not in LEAVE_TYPES:
        raise ValueError("نوع مرخصی نامعتبر است.")
    start, end = _leave_dates(data.get("start_date"), data.get("end_date"))
    days, hours, is_hourly = _leave_days_hours(data, start, end, leave_type)
    title = str(data.get("title") or "").strip() or None
    reason = str(data.get("reason") or "").strip() or None

    conn = get_connection()
    try:
        cur = conn.cursor()
        _employee_exists(cur, employee_id)
        _leave_overlap(cur, employee_id, start, end)
        now_str = _now()
        cur.execute(
            """
            INSERT INTO leave_requests (
                employee_id, leave_type, title, start_date, end_date,
                hours, days, is_hourly, status, reason, created_by,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?, ?)
            """,
            (
                employee_id, leave_type, title, start.isoformat(),
                end.isoformat(), hours, days, 1 if is_hourly else 0,
                reason, _actor_username(user) or None, now_str, now_str,
            ),
        )
        request_id = cur.lastrowid
        conn.commit()
        try:
            log_action(
                username=_actor_username(user),
                action="leave_request_create",
                object_type="leave_request",
                object_id=request_id,
                description=(
                    f"درخواست {LEAVE_TYPES[leave_type]['label']} برای "
                    f"پرسنل #{employee_id} ثبت شد."
                ),
            )
        except Exception:
            pass
        return get_leave_request(request_id)
    finally:
        conn.close()


def update_leave_request(request_id, data, user=None):
    """ویرایش درخواست فقط تا وقتی در وضعیت «در انتظار» است."""
    _authorize(user, "payroll.leave.manage")
    data = dict(data or {})
    conn = get_connection()
    try:
        cur = conn.cursor()
        row = cur.execute(
            "SELECT * FROM leave_requests WHERE id = ?", (request_id,)
        ).fetchone()
        if not row:
            raise ValueError(f"درخواست مرخصی با شناسه {request_id} یافت نشد.")
        if row["status"] != "pending":
            raise PermissionError(
                "فقط درخواست‌های در انتظار قابل ویرایش هستند."
            )
        leave_type = str(data.get("leave_type") or row["leave_type"]).strip()
        if leave_type not in LEAVE_TYPES:
            raise ValueError("نوع مرخصی نامعتبر است.")
        start, end = _leave_dates(
            data.get("start_date") or row["start_date"],
            data.get("end_date") or row["end_date"],
        )
        merged = {
            "is_hourly": data.get("is_hourly", bool(row["is_hourly"])),
            "hours": data.get("hours", row["hours"]),
            "days": data.get("days", row["days"]),
        }
        days, hours, is_hourly = _leave_days_hours(merged, start, end, leave_type)
        employee_id = data.get("employee_id") or row["employee_id"]
        _employee_exists(cur, employee_id)
        _leave_overlap(cur, employee_id, start, end, exclude_id=request_id)
        now_str = _now()
        cur.execute(
            """
            UPDATE leave_requests SET
                employee_id = ?, leave_type = ?, title = ?,
                start_date = ?, end_date = ?, hours = ?, days = ?,
                is_hourly = ?, reason = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                employee_id, leave_type,
                str(data.get("title") or row["title"] or "").strip() or None,
                start.isoformat(), end.isoformat(), hours, days,
                1 if is_hourly else 0,
                str(data.get("reason") or row["reason"] or "").strip() or None,
                now_str, request_id,
            ),
        )
        conn.commit()
        return get_leave_request(request_id)
    finally:
        conn.close()


def delete_leave_request(request_id, user=None):
    """حذف فقط درخواست‌های در انتظار؛ سوابق تأییدشده حذف نمی‌شوند."""
    _authorize(user, "payroll.leave.manage")
    conn = get_connection()
    try:
        cur = conn.cursor()
        row = cur.execute(
            "SELECT status FROM leave_requests WHERE id = ?", (request_id,)
        ).fetchone()
        if not row:
            raise ValueError(f"درخواست مرخصی با شناسه {request_id} یافت نشد.")
        if row["status"] != "pending":
            raise PermissionError(
                "فقط درخواست‌های در انتظار قابل حذف هستند؛ "
                "برای لغو تأییدشده از «لغو درخواست» استفاده کنید."
            )
        cur.execute("DELETE FROM leave_requests WHERE id = ?", (request_id,))
        conn.commit()
        try:
            log_action(
                username=_actor_username(user),
                action="leave_request_delete",
                object_type="leave_request",
                object_id=request_id,
                description=f"درخواست مرخصی #{request_id} حذف شد.",
            )
        except Exception:
            pass
        return True
    finally:
        conn.close()


def _leave_date_span(request):
    start = date.fromisoformat(str(request["start_date"])[:10])
    end = date.fromisoformat(str(request["end_date"])[:10])
    count = (end - start).days + 1
    hours = float(request["hours"] or 0)
    per_day = hours / count if count > 0 and hours > 0 else 0.0
    return [
        (start + timedelta(days=offset)).isoformat()
        for offset in range(count)
    ], per_day


def _apply_leave_to_attendance(cur, request):
    """ثبت ساعت‌های مرخصی/مأموریت/غیبت روی رکوردهای حضور هر روز."""
    spec = LEAVE_TYPES[request["leave_type"]]
    field = spec["attendance_field"]
    leave_type = spec["attendance_leave_type"]
    dates, per_day = _leave_date_span(request)
    if per_day <= 0:
        return
    marker = f"[leave:{request['id']}]"
    now_str = _now()
    for work_date in dates:
        row = cur.execute(
            "SELECT * FROM attendance_records WHERE employee_id = ? AND work_date = ?",
            (request["employee_id"], work_date),
        ).fetchone()
        if row:
            new_value = round(float(row[field] or 0) + per_day, 4)
            notes = str(row["notes"] or "")
            sets = f"{field} = ?, updated_at = ?"
            params = [new_value, now_str]
            if leave_type:
                sets += ", leave_type = ?"
                params.append(leave_type)
            if not row["leave_request_id"]:
                sets += ", leave_request_id = ?"
                params.append(request["id"])
            if marker not in notes:
                notes = (notes + " | " + marker).strip(" |")
                sets += ", notes = ?"
                params.append(notes)
            params.append(row["id"])
            cur.execute(
                f"UPDATE attendance_records SET {sets} WHERE id = ?", params
            )
        else:
            values = {
                "employee_id": request["employee_id"],
                "work_date": work_date,
                field: per_day,
                "notes": marker,
                "created_at": now_str,
                "updated_at": now_str,
            }
            if leave_type:
                values["leave_type"] = leave_type
            values["leave_request_id"] = request["id"]
            columns = ", ".join(values.keys())
            placeholders = ", ".join("?" for _ in values)
            cur.execute(
                f"INSERT INTO attendance_records ({columns}) VALUES ({placeholders})",
                tuple(values.values()),
            )


def _revert_leave_from_attendance(cur, request):
    """کسر دقیق ساعت‌هایی که هنگام تأیید به حضور اضافه شده بود."""
    spec = LEAVE_TYPES[request["leave_type"]]
    field = spec["attendance_field"]
    dates, per_day = _leave_date_span(request)
    if per_day <= 0:
        return
    now_str = _now()
    marker = f"[leave:{request['id']}]"
    for work_date in dates:
        row = cur.execute(
            "SELECT * FROM attendance_records WHERE employee_id = ? AND work_date = ?",
            (request["employee_id"], work_date),
        ).fetchone()
        if not row:
            continue
        new_value = max(0.0, round(float(row[field] or 0) - per_day, 4))
        leave_request_id = (
            None if row["leave_request_id"] == request["id"]
            else row["leave_request_id"]
        )
        notes = str(row["notes"] or "")
        if marker in notes:
            notes = notes.replace(marker, "").strip(" |")
        cur.execute(
            f"""
            UPDATE attendance_records SET
                {field} = ?, leave_request_id = ?, notes = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_value, leave_request_id, notes or None, now_str, row["id"]),
        )


def _leave_balance_year_for(request):
    return _leave_balance_year(request["start_date"])


def _adjust_leave_balance(cur, request, sign):
    """افزایش/کاهش مانده استفاده‌شده یک نوع مرخصی برای سال شروع."""
    if not LEAVE_TYPES[request["leave_type"]]["balance"]:
        return
    year = _leave_balance_year_for(request)
    cur.execute(
        """
        INSERT INTO leave_balances (
            employee_id, leave_type, year, entitled_days, used_days,
            created_at, updated_at
        ) VALUES (?, ?, ?, 0, ?, ?, ?)
        ON CONFLICT(employee_id, leave_type, year) DO UPDATE SET
            used_days = MAX(0, leave_balances.used_days + excluded.used_days),
            updated_at = excluded.updated_at
        """,
        (
            request["employee_id"], request["leave_type"], year,
            sign * float(request["days"] or 0), _now(), _now(),
        ),
    )


def _leave_balance_state(cur, employee_id, leave_type, year):
    row = cur.execute(
        """
        SELECT * FROM leave_balances
        WHERE employee_id = ? AND leave_type = ? AND year = ?
        """,
        (employee_id, leave_type, year),
    ).fetchone()
    if row:
        return dict(row)
    return {
        "employee_id": employee_id,
        "leave_type": leave_type,
        "year": year,
        "entitled_days": 0.0,
        "used_days": 0.0,
    }


def approve_leave_request(request_id, user=None):
    """تأیید درخواست؛ ساعت‌ها به حضور و مانده استحقاقی اعمال می‌شود."""
    _authorize(user, "payroll.leave.manage")
    conn = get_connection()
    try:
        cur = conn.cursor()
        row = cur.execute(
            "SELECT * FROM leave_requests WHERE id = ?", (request_id,)
        ).fetchone()
        if not row:
            raise ValueError(f"درخواست مرخصی با شناسه {request_id} یافت نشد.")
        request = dict(row)
        if request["status"] != "pending":
            raise ValueError("فقط درخواست‌های در انتظار قابل تأیید هستند.")

        # اگر برای این نوع/سال مانده تعریف شده باشد، سقف آن رعایت می‌شود؛
        # بدون مانده تعریف‌شده، استفاده ثبت ولی محدود نمی‌شود.
        if LEAVE_TYPES[request["leave_type"]]["balance"]:
            year = _leave_balance_year_for(request)
            balance = _leave_balance_state(
                cur, request["employee_id"], request["leave_type"], year
            )
            entitled = float(balance.get("entitled_days") or 0)
            if entitled > 0:
                remaining = entitled - float(balance.get("used_days") or 0)
                if float(request["days"] or 0) > remaining + 0.001:
                    raise PermissionError(
                        "مانده {} برای این پرسنل کافی نیست "
                        "(مانده: {} روز).".format(
                            LEAVE_TYPES[request["leave_type"]]["label"],
                            round(remaining, 2),
                        )
                    )

        now_str = _now()
        actor = _actor_username(user) or None
        cur.execute(
            """
            UPDATE leave_requests SET
                status = 'approved', approved_by = ?, approved_at = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (actor, now_str, now_str, request_id),
        )
        _apply_leave_to_attendance(cur, request)
        cur.execute(
            "UPDATE leave_requests SET applied_to_attendance = 1 WHERE id = ?",
            (request_id,),
        )
        _adjust_leave_balance(cur, request, +1)
        conn.commit()
        try:
            log_action(
                username=actor or "system",
                action="leave_request_approve",
                object_type="leave_request",
                object_id=request_id,
                description=(
                    f"درخواست {LEAVE_TYPES[request['leave_type']]['label']} "
                    f"پرسنل #{request['employee_id']} تأیید شد."
                ),
            )
        except Exception:
            pass
        return get_leave_request(request_id)
    finally:
        conn.close()


def reject_leave_request(request_id, reason=None, user=None):
    """رد درخواست در انتظار؛ بدون اثر روی حضور یا مانده."""
    _authorize(user, "payroll.leave.manage")
    reason = str(reason or "").strip() or None
    conn = get_connection()
    try:
        cur = conn.cursor()
        row = cur.execute(
            "SELECT * FROM leave_requests WHERE id = ?", (request_id,)
        ).fetchone()
        if not row:
            raise ValueError(f"درخواست مرخصی با شناسه {request_id} یافت نشد.")
        if row["status"] != "pending":
            raise ValueError("فقط درخواست‌های در انتظار قابل رد هستند.")
        now_str = _now()
        cur.execute(
            """
            UPDATE leave_requests SET
                status = 'rejected', rejection_reason = ?,
                approved_by = ?, approved_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (reason, _actor_username(user) or None, now_str, now_str, request_id),
        )
        conn.commit()
        try:
            log_action(
                username=_actor_username(user),
                action="leave_request_reject",
                object_type="leave_request",
                object_id=request_id,
                description=f"درخواست مرخصی #{request_id} رد شد.",
            )
        except Exception:
            pass
        return get_leave_request(request_id)
    finally:
        conn.close()


def cancel_leave_request(request_id, user=None):
    """لغو درخواست؛ در صورت تأیید بودن، اثر حضور و مانده برگردانده می‌شود."""
    _authorize(user, "payroll.leave.manage")
    conn = get_connection()
    try:
        cur = conn.cursor()
        row = cur.execute(
            "SELECT * FROM leave_requests WHERE id = ?", (request_id,)
        ).fetchone()
        if not row:
            raise ValueError(f"درخواست مرخصی با شناسه {request_id} یافت نشد.")
        request = dict(row)
        if request["status"] in ("rejected", "cancelled"):
            raise ValueError("این درخواست قبلاً بسته شده است.")
        now_str = _now()
        if request["status"] == "approved":
            _revert_leave_from_attendance(cur, request)
            _adjust_leave_balance(cur, request, -1)
        cur.execute(
            """
            UPDATE leave_requests SET
                status = 'cancelled', updated_at = ?
            WHERE id = ?
            """,
            (now_str, request_id),
        )
        conn.commit()
        try:
            log_action(
                username=_actor_username(user),
                action="leave_request_cancel",
                object_type="leave_request",
                object_id=request_id,
                description=f"درخواست مرخصی #{request_id} لغو شد.",
            )
        except Exception:
            pass
        return get_leave_request(request_id)
    finally:
        conn.close()


def set_leave_balance(data, user=None):
    """تعریف/ویرایش سقف استحقاقی یک نوع مرخصی برای پرسنل در یک سال."""
    _authorize(user, "payroll.leave.manage")
    data = dict(data or {})
    employee_id = data.get("employee_id")
    if not employee_id:
        raise ValueError("شناسه پرسنل الزامی است.")
    leave_type = str(data.get("leave_type") or "").strip()
    if leave_type not in LEAVE_TYPES:
        raise ValueError("نوع مرخصی نامعتبر است.")
    if not LEAVE_TYPES[leave_type]["balance"]:
        raise ValueError("این نوع مرخصی مانده استحقاقی ندارد.")
    entitled = _number(
        data.get("entitled_days"), "روزهای استحقاقی", 0.0, 0.0
    )
    year_value = data.get("year")
    if year_value in (None, ""):
        year = _leave_balance_year()
    else:
        try:
            year = int(year_value)
        except (TypeError, ValueError):
            raise ValueError("سال مانده مرخصی باید عدد صحیح باشد.")
        if not 1300 <= year <= 1600:
            raise ValueError("سال مانده مرخصی خارج از بازه معتبر است.")
    notes = str(data.get("notes") or "").strip() or None

    conn = get_connection()
    try:
        cur = conn.cursor()
        _employee_exists(cur, employee_id)
        now_str = _now()
        cur.execute(
            """
            INSERT INTO leave_balances (
                employee_id, leave_type, year, entitled_days, used_days,
                notes, created_at, updated_at
            ) VALUES (?, ?, ?, ?, 0, ?, ?, ?)
            ON CONFLICT(employee_id, leave_type, year) DO UPDATE SET
                entitled_days = excluded.entitled_days,
                notes = excluded.notes,
                updated_at = excluded.updated_at
            """,
            (employee_id, leave_type, year, entitled, notes, now_str, now_str),
        )
        conn.commit()
        try:
            log_action(
                username=_actor_username(user),
                action="leave_balance_set",
                object_type="leave_balance",
                object_id=f"{employee_id}:{leave_type}:{year}",
                description=(
                    f"مانده {LEAVE_TYPES[leave_type]['label']} پرسنل "
                    f"#{employee_id} برای سال {year} = {entitled} روز."
                ),
            )
        except Exception:
            pass
        return _leave_balance_state(cur, employee_id, leave_type, year)
    finally:
        conn.close()


def list_leave_balances(employee_id=None, year=None, user=None):
    _authorize(user, "payroll.view")
    query = "SELECT * FROM leave_balances WHERE 1=1"
    params = []
    if employee_id:
        query += " AND employee_id = ?"
        params.append(employee_id)
    if year:
        query += " AND year = ?"
        params.append(int(year))
    query += " ORDER BY employee_id, leave_type"
    conn = get_connection()
    try:
        rows = [dict(row) for row in conn.execute(query, params).fetchall()]
    finally:
        conn.close()
    for row in rows:
        spec = LEAVE_TYPES.get(row.get("leave_type"), {})
        row["leave_type_label"] = spec.get("label", row.get("leave_type"))
        row["remaining_days"] = round(
            float(row.get("entitled_days") or 0)
            - float(row.get("used_days") or 0),
            2,
        )
    return rows


def leave_balance_summary(employee_id=None, year=None, user=None):
    """مانده همه انواع مرخصی برای یک پرسنل (برای نمایش در پرونده/فرم)."""
    _authorize(user, "payroll.view")
    year = int(year) if year else _leave_balance_year()
    balances = {
        row["leave_type"]: row
        for row in list_leave_balances(
            employee_id=employee_id, year=year, user=user
        )
    }
    result = []
    for key, spec in LEAVE_TYPES.items():
        if not spec["balance"]:
            continue
        row = balances.get(key) or {
            "employee_id": employee_id,
            "leave_type": key,
            "year": year,
            "entitled_days": 0.0,
            "used_days": 0.0,
        }
        result.append(dict(
            row,
            leave_type_label=spec["label"],
            remaining_days=round(
                float(row.get("entitled_days") or 0)
                - float(row.get("used_days") or 0), 2
            ),
        ))
    return result


# ========================================================
# ۱۰) کارگاه‌ها، ردیف‌های پیمان و تخصیص کارکنان
# ========================================================
_WORKSHOP_STATUSES = {"active", "inactive"}
_CONTRACT_STATUSES = {"active", "completed", "cancelled"}


def list_workshops(status=None, user=None):
    _authorize(user, "payroll.view")
    query = "SELECT * FROM workshops WHERE 1=1"
    params = []
    if status:
        status = str(status).strip()
        if status not in _WORKSHOP_STATUSES:
            raise ValueError("وضعیت کارگاه نامعتبر است.")
        query += " AND status = ?"
        params.append(status)
    query += " ORDER BY title"
    conn = get_connection()
    try:
        return [dict(row) for row in conn.execute(query, params).fetchall()]
    finally:
        conn.close()


def get_workshop(workshop_id, user=None):
    _authorize(user, "payroll.view")
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM workshops WHERE id = ?", (workshop_id,)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def save_workshop(data, user=None):
    """ایجاد یا ویرایش کارگاه؛ بدون حذف اطلاعات موجود."""
    _authorize(user, "payroll.workshops.manage")
    data = dict(data or {})
    title = str(data.get("title") or "").strip()
    if not title:
        raise ValueError("عنوان کارگاه الزامی است.")
    status = str(data.get("status") or "active").strip()
    if status not in _WORKSHOP_STATUSES:
        raise ValueError("وضعیت کارگاه نامعتبر است.")
    now_str = _now()
    conn = get_connection()
    try:
        cur = conn.cursor()
        workshop_id = data.get("id")
        fields = (
            str(data.get("code") or "").strip() or None,
            title,
            str(data.get("location") or "").strip() or None,
            str(data.get("manager_name") or "").strip() or None,
            status,
            str(data.get("notes") or "").strip() or None,
        )
        if workshop_id:
            cur.execute(
                """
                UPDATE workshops SET code=?, title=?, location=?,
                    manager_name=?, status=?, notes=?, updated_at=?
                WHERE id=?
                """,
                (*fields, now_str, workshop_id),
            )
            if cur.rowcount == 0:
                raise ValueError(f"کارگاه با شناسه {workshop_id} یافت نشد.")
        else:
            cur.execute(
                """
                INSERT INTO workshops (
                    code, title, location, manager_name, status, notes,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (*fields, now_str, now_str),
            )
            workshop_id = cur.lastrowid
        conn.commit()
        try:
            log_action(
                username=_actor_username(user),
                action="workshop_save",
                object_type="workshop",
                object_id=workshop_id,
                description=f"کارگاه «{title}» ثبت شد.",
            )
        except Exception:
            pass
        return get_workshop(workshop_id)
    finally:
        conn.close()


def delete_workshop(workshop_id, user=None):
    """حذف کارگاه فقط وقتی ردیف پیمان یا تخصیص کارکنان نداشته باشد."""
    _authorize(user, "payroll.workshops.manage")
    conn = get_connection()
    try:
        cur = conn.cursor()
        if not cur.execute(
            "SELECT 1 FROM workshops WHERE id = ?", (workshop_id,)
        ).fetchone():
            raise ValueError(f"کارگاه با شناسه {workshop_id} یافت نشد.")
        contracts = cur.execute(
            "SELECT COUNT(*) FROM contract_items WHERE workshop_id = ?",
            (workshop_id,),
        ).fetchone()[0]
        assigns = cur.execute(
            "SELECT COUNT(*) FROM employee_work_assignments WHERE workshop_id = ?",
            (workshop_id,),
        ).fetchone()[0]
        if contracts or assigns:
            raise PermissionError(
                "کارگاه دارای ردیف پیمان یا تخصیص کارکنان است و حذف نمی‌شود؛ "
                "وضعیت آن را غیرفعال کنید."
            )
        cur.execute("DELETE FROM workshops WHERE id = ?", (workshop_id,))
        conn.commit()
        try:
            log_action(
                username=_actor_username(user),
                action="workshop_delete",
                object_type="workshop",
                object_id=workshop_id,
                description=f"کارگاه #{workshop_id} حذف شد.",
            )
        except Exception:
            pass
        return True
    finally:
        conn.close()


def list_contract_items(workshop_id=None, status=None, user=None):
    _authorize(user, "payroll.view")
    query = "SELECT * FROM contract_items WHERE 1=1"
    params = []
    if workshop_id:
        query += " AND workshop_id = ?"
        params.append(workshop_id)
    if status:
        status = str(status).strip()
        if status not in _CONTRACT_STATUSES:
            raise ValueError("وضعیت ردیف پیمان نامعتبر است.")
        query += " AND status = ?"
        params.append(status)
    query += " ORDER BY id DESC"
    conn = get_connection()
    try:
        rows = [dict(row) for row in conn.execute(query, params).fetchall()]
    finally:
        conn.close()
    for row in rows:
        row["total_amount"] = round(
            float(row.get("quantity") or 0) * float(row.get("unit_price") or 0), 2
        )
        ws = get_workshop(row.get("workshop_id"), user=user) if row.get("workshop_id") else None
        row["workshop_title"] = ws.get("title") if ws else None
    return rows


def save_contract_item(data, user=None):
    """ایجاد/ویرایش ردیف پیمان متعلق به یک کارگاه."""
    _authorize(user, "payroll.workshops.manage")
    data = dict(data or {})
    title = str(data.get("title") or "").strip()
    if not title:
        raise ValueError("عنوان ردیف پیمان الزامی است.")
    workshop_id = data.get("workshop_id")
    if not workshop_id:
        raise ValueError("انتخاب کارگاه برای ردیف پیمان الزامی است.")
    status = str(data.get("status") or "active").strip()
    if status not in _CONTRACT_STATUSES:
        raise ValueError("وضعیت ردیف پیمان نامعتبر است.")
    start_date = _rule_date(data.get("start_date"), "تاریخ شروع پیمان") if data.get("start_date") else None
    end_date = _rule_date(data.get("end_date"), "تاریخ پایان پیمان") if data.get("end_date") else None
    if start_date and end_date and end_date < start_date:
        raise ValueError("تاریخ پایان نمی‌تواند قبل از شروع باشد.")
    quantity = _number(data.get("quantity"), "مقدار", 0.0, 0.0)
    unit_price = _number(data.get("unit_price"), "فی", 0.0, 0.0)
    now_str = _now()
    conn = get_connection()
    try:
        cur = conn.cursor()
        if not cur.execute(
            "SELECT 1 FROM workshops WHERE id = ?", (workshop_id,)
        ).fetchone():
            raise ValueError(f"کارگاه با شناسه {workshop_id} یافت نشد.")
        item_id = data.get("id")
        values = (
            workshop_id,
            str(data.get("contract_no") or "").strip() or None,
            title,
            str(data.get("description") or "").strip() or None,
            str(data.get("unit") or "").strip() or None,
            quantity,
            unit_price,
            status,
            start_date,
            end_date,
            str(data.get("notes") or "").strip() or None,
        )
        if item_id:
            cur.execute(
                """
                UPDATE contract_items SET workshop_id=?, contract_no=?, title=?,
                    description=?, unit=?, quantity=?, unit_price=?, status=?,
                    start_date=?, end_date=?, notes=?, updated_at=?
                WHERE id=?
                """,
                (*values, now_str, item_id),
            )
            if cur.rowcount == 0:
                raise ValueError(f"ردیف پیمان با شناسه {item_id} یافت نشد.")
        else:
            cur.execute(
                """
                INSERT INTO contract_items (
                    workshop_id, contract_no, title, description, unit,
                    quantity, unit_price, status, start_date, end_date,
                    notes, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (*values, now_str, now_str),
            )
            item_id = cur.lastrowid
        conn.commit()
        try:
            log_action(
                username=_actor_username(user),
                action="contract_item_save",
                object_type="contract_item",
                object_id=item_id,
                description=f"ردیف پیمان «{title}» ثبت شد.",
            )
        except Exception:
            pass
        rows = list_contract_items()
        return next((r for r in rows if r["id"] == item_id), None)
    finally:
        conn.close()


def delete_contract_item(item_id, user=None):
    _authorize(user, "payroll.workshops.manage")
    conn = get_connection()
    try:
        cur = conn.cursor()
        if not cur.execute(
            "SELECT 1 FROM contract_items WHERE id = ?", (item_id,)
        ).fetchone():
            raise ValueError(f"ردیف پیمان با شناسه {item_id} یافت نشد.")
        used = cur.execute(
            "SELECT COUNT(*) FROM employee_work_assignments WHERE contract_item_id = ?",
            (item_id,),
        ).fetchone()[0]
        if used:
            raise PermissionError(
                "این ردیف پیمان تخصیص کارکنان دارد و حذف نمی‌شود؛ "
                "وضعیت آن را باطل کنید."
            )
        cur.execute("DELETE FROM contract_items WHERE id = ?", (item_id,))
        conn.commit()
        return True
    finally:
        conn.close()


def _assignment_range(start, end):
    """بازه تخصیص؛ پایان خالی یعنی باز تا اطلاع ثانوی."""
    s = _rule_date(start, "تاریخ شروع تخصیص")
    e = _rule_date(end, "تاریخ پایان تخصیص") if end else "9999-12-31"
    if e < s:
        raise ValueError("تاریخ پایان نمی‌تواند قبل از شروع باشد.")
    return s, e


def assign_work(data, user=None):
    """تخصیص پرسنل به کارگاه و/یا ردیف پیمان برای بازه مشخص."""
    _authorize(user, "payroll.workshops.manage")
    data = dict(data or {})
    employee_id = data.get("employee_id")
    if not employee_id:
        raise ValueError("شناسه پرسنل الزامی است.")
    workshop_id = data.get("workshop_id")
    contract_item_id = data.get("contract_item_id")
    if not workshop_id and not contract_item_id:
        raise ValueError("کارگاه یا ردیف پیمان باید انتخاب شود.")
    percent = _number(
        data.get("allocation_percent"), "درصد تخصیص", 100.0, 0.0
    )
    if percent > 100:
        raise ValueError("درصد تخصیص نمی‌تواند بیشتر از ۱۰۰ باشد.")
    start, end = _assignment_range(data.get("start_date"), data.get("end_date"))

    conn = get_connection()
    try:
        cur = conn.cursor()
        _employee_exists(cur, employee_id)
        if workshop_id and not cur.execute(
            "SELECT 1 FROM workshops WHERE id = ?", (workshop_id,)
        ).fetchone():
            raise ValueError(f"کارگاه با شناسه {workshop_id} یافت نشد.")
        if contract_item_id:
            item = cur.execute(
                "SELECT * FROM contract_items WHERE id = ?", (contract_item_id,)
            ).fetchone()
            if not item:
                raise ValueError(f"ردیف پیمان با شناسه {contract_item_id} یافت نشد.")
            if workshop_id and item["workshop_id"] and item["workshop_id"] != workshop_id:
                raise ValueError("ردیف پیمان متعلق به کارگاه دیگری است.")
            workshop_id = workshop_id or item["workshop_id"]
        # جلوگیری از تداخل تخصیص باز برای همان پرسنل.
        overlap = cur.execute(
            """
            SELECT id FROM employee_work_assignments
            WHERE employee_id = ?
              AND COALESCE(end_date, '9999-12-31') >= ?
              AND start_date <= ?
            """,
            (employee_id, start, end),
        ).fetchone()
        if overlap:
            raise ValueError(
                f"تخصیص فعالی (شناسه {overlap['id'] if hasattr(overlap, 'keys') else overlap[0]}) "
                "با این بازه تداخل دارد؛ ابتدا آن را پایان‌دهید."
            )
        now_str = _now()
        cur.execute(
            """
            INSERT INTO employee_work_assignments (
                employee_id, workshop_id, contract_item_id, start_date,
                end_date, allocation_percent, notes, created_by,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                employee_id, workshop_id, contract_item_id, start,
                None if end == "9999-12-31" else end, percent,
                str(data.get("notes") or "").strip() or None,
                _actor_username(user) or None, now_str, now_str,
            ),
        )
        assignment_id = cur.lastrowid
        conn.commit()
        try:
            log_action(
                username=_actor_username(user),
                action="work_assignment_create",
                object_type="work_assignment",
                object_id=assignment_id,
                description=f"تخصیص پرسنل #{employee_id} به کارگاه/پیمان ثبت شد.",
            )
        except Exception:
            pass
        return get_work_assignment(assignment_id)
    finally:
        conn.close()


def _serialize_assignment(row):
    data = dict(row)
    ws = get_workshop(data.get("workshop_id")) if data.get("workshop_id") else None
    data["workshop_title"] = ws.get("title") if ws else None
    if data.get("contract_item_id"):
        conn = get_connection()
        try:
            item = conn.execute(
                "SELECT title FROM contract_items WHERE id = ?",
                (data["contract_item_id"],),
            ).fetchone()
        finally:
            conn.close()
        data["contract_item_title"] = item["title"] if item else None
    emp = get_employee(data.get("employee_id"))
    data["employee_name"] = (
        f"{emp.get('full_name')} ({emp.get('personnel_code')})" if emp else None
    )
    data["is_open"] = not data.get("end_date")
    return data


def get_work_assignment(assignment_id, user=None):
    _authorize(user, "payroll.view")
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM employee_work_assignments WHERE id = ?",
            (assignment_id,),
        ).fetchone()
        return _serialize_assignment(row) if row else None
    finally:
        conn.close()


def list_work_assignments(
    employee_id=None, workshop_id=None, contract_item_id=None,
    active_on=None, user=None,
):
    _authorize(user, "payroll.view")
    query = "SELECT * FROM employee_work_assignments WHERE 1=1"
    params = []
    if employee_id:
        query += " AND employee_id = ?"
        params.append(employee_id)
    if workshop_id:
        query += " AND workshop_id = ?"
        params.append(workshop_id)
    if contract_item_id:
        query += " AND contract_item_id = ?"
        params.append(contract_item_id)
    if active_on:
        day = _rule_date(active_on, "تاریخ مبنا")
        query += " AND start_date <= ? AND COALESCE(end_date, '9999-12-31') >= ?"
        params.extend([day, day])
    query += " ORDER BY start_date DESC, id DESC"
    conn = get_connection()
    try:
        return [
            _serialize_assignment(row)
            for row in conn.execute(query, params).fetchall()
        ]
    finally:
        conn.close()


def end_work_assignment(assignment_id, end_date=None, user=None):
    """پایان‌دادن به تخصیص؛ تاریخ پایان پیش‌فرض امروز است."""
    _authorize(user, "payroll.workshops.manage")
    end = _rule_date(end_date, "تاریخ پایان") if end_date else date.today().isoformat()
    conn = get_connection()
    try:
        cur = conn.cursor()
        row = cur.execute(
            "SELECT * FROM employee_work_assignments WHERE id = ?",
            (assignment_id,),
        ).fetchone()
        if not row:
            raise ValueError(f"تخصیص با شناسه {assignment_id} یافت نشد.")
        if end < str(row["start_date"])[:10]:
            raise ValueError("تاریخ پایان نمی‌تواند قبل از شروع تخصیص باشد.")
        cur.execute(
            "UPDATE employee_work_assignments SET end_date = ?, updated_at = ? WHERE id = ?",
            (end, _now(), assignment_id),
        )
        conn.commit()
        return get_work_assignment(assignment_id)
    finally:
        conn.close()


def workshop_payroll_report(
    workshop_id=None, contract_item_id=None, year=None, month=None,
    user=None,
):
    """گزارش هزینه حقوق به تفکیک کارگاه/ردیف پیمان برای یک دوره.

    فیش‌های دوره با تخصیص‌های فعال در همان بازه-match می‌شوند و سهم
    درصد تخصیص روی ناخالص/خالص اعمال می‌شود.
    """
    _authorize(user, "payroll.view")
    if year is None or month is None:
        raise ValueError("سال و ماه دوره برای گزارش لازم است.")
    start, end = _attendance_period_range(year, month)

    query = """
        SELECT a.id AS assignment_id, a.employee_id, a.workshop_id,
               a.contract_item_id, a.allocation_percent,
               e.full_name, e.personnel_code,
               s.id AS slip_id, s.gross_salary, s.net_salary,
               s.total_deductions, s.personnel_code AS slip_code
        FROM employee_work_assignments a
        JOIN payroll_slips s ON s.employee_id = a.employee_id
        JOIN payroll_runs r ON r.id = s.payroll_run_id
        LEFT JOIN employees e ON e.id = a.employee_id
        WHERE r.year = ? AND r.month = ?
          AND a.start_date <= ?
          AND COALESCE(a.end_date, '9999-12-31') >= ?
    """
    params = [int(year), int(month), end, start]
    if workshop_id:
        query += " AND a.workshop_id = ?"
        params.append(workshop_id)
    if contract_item_id:
        query += " AND a.contract_item_id = ?"
        params.append(contract_item_id)
    query += " ORDER BY a.employee_id, s.id"

    conn = get_connection()
    try:
        rows = [dict(r) for r in conn.execute(query, params).fetchall()]
    finally:
        conn.close()

    total_gross = total_net = 0.0
    per_item = {}
    for row in rows:
        pct = float(row.get("allocation_percent") or 100) / 100.0
        gross = round(float(row.get("gross_salary") or 0) * pct, 2)
        net = round(float(row.get("net_salary") or 0) * pct, 2)
        row["allocated_gross"] = gross
        row["allocated_net"] = net
        total_gross += gross
        total_net += net
        key = (row.get("workshop_id"), row.get("contract_item_id"))
        bucket = per_item.setdefault(key, {
            "workshop_id": row.get("workshop_id"),
            "contract_item_id": row.get("contract_item_id"),
            "gross": 0.0, "net": 0.0, "slips": 0,
        })
        bucket["gross"] += gross
        bucket["net"] += net
        bucket["slips"] += 1
    for bucket in per_item.values():
        bucket["gross"] = round(bucket["gross"], 2)
        bucket["net"] = round(bucket["net"], 2)

    workshops = {w["id"]: w["title"] for w in list_workshops(user=user)}
    items = {i["id"]: i["title"] for i in list_contract_items(user=user)}
    breakdown = []
    for bucket in per_item.values():
        breakdown.append({
            **bucket,
            "workshop_title": workshops.get(bucket["workshop_id"]),
            "contract_item_title": items.get(bucket["contract_item_id"]),
        })

    return {
        "year": int(year),
        "month": int(month),
        "period_start": start,
        "period_end": end,
        "workshop_id": workshop_id,
        "contract_item_id": contract_item_id,
        "rows": rows,
        "breakdown": breakdown,
        "total_gross": round(total_gross, 2),
        "total_net": round(total_net, 2),
    }


# ========================================================
# ۱۱) پرونده پرسنلی: قرارداد، احکام، افراد تحت تکفل، سوابق
# ========================================================
_CONTRACT_TYPES = {"permanent", "temporary", "part_time", "project", "other"}
_CONTRACT_STATUSES = {"active", "expired", "terminated", "cancelled"}
_DECREE_TYPES = {
    "appointment", "transfer", "promotion", "salary", "mission",
    "discipline", "termination", "other",
}
_DECREE_STATUSES = {"active", "cancelled"}
_EVENT_TYPES = {
    "hire", "transfer", "promotion", "salary_change", "contract",
    "leave", "termination", "other",
}
_DEPENDENT_RELATIONS = {
    "spouse", "child", "father", "mother", "sibling", "other",
}


def _contract_label(value):
    return {
        "permanent": "دائم", "temporary": "موقت", "part_time": "پاره‌وقت",
        "project": "پروژه‌ای", "other": "سایر",
    }.get(value, value)


def _decree_label(value):
    return {
        "appointment": "استخدام", "transfer": "انتقال", "promotion": "ترفیع",
        "salary": "تغییر حقوق", "mission": "مأموریت", "discipline": "انضباطی",
        "termination": "خاتمه", "other": "سایر",
    }.get(value, value)


def _event_label(value):
    return {
        "hire": "استخدام", "transfer": "انتقال", "promotion": "ترفیع",
        "salary_change": "تغییر حقوق", "contract": "قرارداد",
        "leave": "مرخصی", "termination": "خاتمه", "other": "سایر",
    }.get(value, value)


def _dependent_label(value):
    return {
        "spouse": "همسر", "child": "فرزند", "father": "پدر",
        "mother": "مادر", "sibling": "برادر/خواهر", "other": "سایر",
    }.get(value, value)


# ---------- قراردادهای کاری ----------

def list_employee_contracts(employee_id=None, status=None, user=None):
    _authorize(user, "payroll.view")
    query = "SELECT * FROM employee_contracts WHERE 1=1"
    params = []
    if employee_id:
        query += " AND employee_id = ?"
        params.append(employee_id)
    if status:
        status = str(status).strip()
        if status not in _CONTRACT_STATUSES:
            raise ValueError("وضعیت قرارداد نامعتبر است.")
        query += " AND status = ?"
        params.append(status)
    query += " ORDER BY id DESC"
    conn = get_connection()
    try:
        rows = [dict(r) for r in conn.execute(query, params).fetchall()]
    finally:
        conn.close()
    for row in rows:
        row["contract_type_label"] = _contract_label(row.get("contract_type"))
        emp = get_employee(row.get("employee_id"))
        row["employee_name"] = (
            f"{emp.get('full_name')} ({emp.get('personnel_code')})" if emp else None
        )
        status_labels = {
            "active": "فعال", "expired": "منقضی", "terminated": "فسخ",
            "cancelled": "باطل",
        }
        row["status_label"] = status_labels.get(row.get("status"), row.get("status"))
    return rows


def save_employee_contract(data, user=None):
    """ایجاد/ویرایش قرارداد کارمند؛ داده‌های قبلی حذف نمی‌شوند."""
    _authorize(user, "payroll.employees.manage")
    data = dict(data or {})
    employee_id = data.get("employee_id")
    if not employee_id:
        raise ValueError("شناسه پرسنل الزامی است.")
    contract_type = str(data.get("contract_type") or "permanent").strip()
    if contract_type not in _CONTRACT_TYPES:
        raise ValueError("نوع قرارداد نامعتبر است.")
    status = str(data.get("status") or "active").strip()
    if status not in _CONTRACT_STATUSES:
        raise ValueError("وضعیت قرارداد نامعتبر است.")
    start_date = (
        _rule_date(data.get("start_date"), "تاریخ شروع قرارداد")
        if data.get("start_date") else None
    )
    end_date = (
        _rule_date(data.get("end_date"), "تاریخ پایان قرارداد")
        if data.get("end_date") else None
    )
    if start_date and end_date and end_date < start_date:
        raise ValueError("تاریخ پایان نمی‌تواند قبل از شروع باشد.")
    now_str = _now()
    conn = get_connection()
    try:
        cur = conn.cursor()
        _employee_exists(cur, employee_id)
        values = (
            employee_id,
            str(data.get("contract_no") or "").strip() or None,
            contract_type,
            start_date,
            end_date,
            str(data.get("work_location") or "").strip() or None,
            str(data.get("job_title") or "").strip() or None,
            str(data.get("notes") or "").strip() or None,
            status,
        )
        contract_id = data.get("id")
        if contract_id:
            cur.execute(
                """
                UPDATE employee_contracts SET employee_id=?, contract_no=?,
                    contract_type=?, start_date=?, end_date=?, work_location=?,
                    job_title=?, notes=?, status=?, updated_at=?
                WHERE id=?
                """,
                (*values, now_str, contract_id),
            )
            if cur.rowcount == 0:
                raise ValueError(f"قرارداد با شناسه {contract_id} یافت نشد.")
        else:
            cur.execute(
                """
                INSERT INTO employee_contracts (
                    employee_id, contract_no, contract_type, start_date, end_date,
                    work_location, job_title, notes, status, created_by,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (*values, _actor_username(user) or None, now_str, now_str),
            )
            contract_id = cur.lastrowid
        conn.commit()
        try:
            log_action(
                username=_actor_username(user),
                action="employee_contract_save",
                object_type="employee_contract",
                object_id=contract_id,
                description=f"قرارداد پرسنل #{employee_id} ثبت شد.",
            )
        except Exception:
            pass
        rows = list_employee_contracts()
        return next((r for r in rows if r["id"] == contract_id), None)
    finally:
        conn.close()


# ---------- احکام کارگزینی ----------

def list_employee_decrees(employee_id=None, decree_type=None, status=None, user=None):
    _authorize(user, "payroll.view")
    query = "SELECT * FROM employee_decrees WHERE 1=1"
    params = []
    if employee_id:
        query += " AND employee_id = ?"
        params.append(employee_id)
    if decree_type:
        decree_type = str(decree_type).strip()
        if decree_type not in _DECREE_TYPES:
            raise ValueError("نوع حکم نامعتبر است.")
        query += " AND decree_type = ?"
        params.append(decree_type)
    if status:
        status = str(status).strip()
        if status not in _DECREE_STATUSES:
            raise ValueError("وضعیت حکم نامعتبر است.")
        query += " AND status = ?"
        params.append(status)
    query += " ORDER BY id DESC"
    conn = get_connection()
    try:
        rows = [dict(r) for r in conn.execute(query, params).fetchall()]
    finally:
        conn.close()
    for row in rows:
        row["decree_type_label"] = _decree_label(row.get("decree_type"))
        emp = get_employee(row.get("employee_id"))
        row["employee_name"] = (
            f"{emp.get('full_name')} ({emp.get('personnel_code')})" if emp else None
        )
        row["status_label"] = {"active": "معتبر", "cancelled": "باطل"}.get(
            row.get("status"), row.get("status")
        )
    return rows


def save_employee_decree(data, user=None):
    """ایجاد/ویرایش حکم کارگزینی؛ در صورت انتخاب، رویداد سوابق هم ثبت می‌شود."""
    _authorize(user, "payroll.employees.manage")
    data = dict(data or {})
    employee_id = data.get("employee_id")
    if not employee_id:
        raise ValueError("شناسه پرسنل الزامی است.")
    title = str(data.get("title") or "").strip()
    if not title:
        raise ValueError("عنوان حکم الزامی است.")
    decree_type = str(data.get("decree_type") or "other").strip()
    if decree_type not in _DECREE_TYPES:
        raise ValueError("نوع حکم نامعتبر است.")
    status = str(data.get("status") or "active").strip()
    if status not in _DECREE_STATUSES:
        raise ValueError("وضعیت حکم نامعتبر است.")
    issue_date = (
        _rule_date(data.get("issue_date"), "تاریخ صدور حکم")
        if data.get("issue_date") else None
    )
    effective_date = (
        _rule_date(data.get("effective_date"), "تاریخ اجرا")
        if data.get("effective_date") else None
    )
    now_str = _now()
    conn = get_connection()
    try:
        cur = conn.cursor()
        _employee_exists(cur, employee_id)
        values = (
            employee_id,
            str(data.get("decree_no") or "").strip() or None,
            decree_type,
            title,
            str(data.get("description") or "").strip() or None,
            issue_date,
            effective_date,
            status,
        )
        decree_id = data.get("id")
        if decree_id:
            cur.execute(
                """
                UPDATE employee_decrees SET employee_id=?, decree_no=?,
                    decree_type=?, title=?, description=?, issue_date=?,
                    effective_date=?, status=?, updated_at=?
                WHERE id=?
                """,
                (*values, now_str, decree_id),
            )
            if cur.rowcount == 0:
                raise ValueError(f"حکم با شناسه {decree_id} یافت نشد.")
        else:
            cur.execute(
                """
                INSERT INTO employee_decrees (
                    employee_id, decree_no, decree_type, title, description,
                    issue_date, effective_date, status, created_by,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (*values, _actor_username(user) or None, now_str, now_str),
            )
            decree_id = cur.lastrowid
        # اگر رویداد سوابق هم درخواست شده باشد ثبت کن.
        record_history = bool(data.get("record_history"))
        if record_history and not data.get("id"):
            event_type = {
                "appointment": "hire", "transfer": "transfer",
                "promotion": "promotion", "salary": "salary_change",
                "termination": "termination", "mission": "other",
                "discipline": "other", "other": "other",
            }.get(decree_type, "other")
            cur.execute(
                """
                INSERT INTO employee_history (
                    employee_id, event_type, event_date, title,
                    description, decree_id, created_by, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    employee_id, event_type, effective_date or issue_date,
                    title, str(data.get("description") or "").strip() or None,
                    decree_id, _actor_username(user) or None, now_str,
                ),
            )
        conn.commit()
        try:
            log_action(
                username=_actor_username(user),
                action="employee_decree_save",
                object_type="employee_decree",
                object_id=decree_id,
                description=f"حکم «{title}» برای پرسنل #{employee_id} ثبت شد.",
            )
        except Exception:
            pass
        rows = list_employee_decrees()
        return next((r for r in rows if r["id"] == decree_id), None)
    finally:
        conn.close()


# ---------- افراد تحت تکفل ----------

def list_employee_dependents(employee_id=None, relation=None, user=None):
    _authorize(user, "payroll.view")
    query = "SELECT * FROM employee_dependents WHERE 1=1"
    params = []
    if employee_id:
        query += " AND employee_id = ?"
        params.append(employee_id)
    if relation:
        relation = str(relation).strip()
        if relation not in _DEPENDENT_RELATIONS:
            raise ValueError("نسبت فرد تحت تکفل نامعتبر است.")
        query += " AND relation = ?"
        params.append(relation)
    query += " ORDER BY id"
    conn = get_connection()
    try:
        rows = [dict(r) for r in conn.execute(query, params).fetchall()]
    finally:
        conn.close()
    for row in rows:
        row["relation_label"] = _dependent_label(row.get("relation"))
        emp = get_employee(row.get("employee_id"))
        row["employee_name"] = (
            f"{emp.get('full_name')} ({emp.get('personnel_code')})" if emp else None
        )
        row["is_insured"] = bool(row.get("is_insured"))
    return rows


def save_employee_dependent(data, user=None):
    _authorize(user, "payroll.employees.manage")
    data = dict(data or {})
    employee_id = data.get("employee_id")
    if not employee_id:
        raise ValueError("شناسه پرسنل الزامی است.")
    full_name = str(data.get("full_name") or "").strip()
    if not full_name:
        raise ValueError("نام فرد تحت تکفل الزامی است.")
    relation = str(data.get("relation") or "other").strip()
    if relation not in _DEPENDENT_RELATIONS:
        raise ValueError("نسبت فرد تحت تکفل نامعتبر است.")
    birth_date = (
        _rule_date(data.get("birth_date"), "تاریخ تولد")
        if data.get("birth_date") else None
    )
    now_str = _now()
    conn = get_connection()
    try:
        cur = conn.cursor()
        _employee_exists(cur, employee_id)
        values = (
            employee_id, full_name, relation,
            str(data.get("national_id") or "").strip() or None,
            birth_date,
            1 if data.get("is_insured") else 0,
            str(data.get("notes") or "").strip() or None,
        )
        dep_id = data.get("id")
        if dep_id:
            cur.execute(
                """
                UPDATE employee_dependents SET employee_id=?, full_name=?,
                    relation=?, national_id=?, birth_date=?, is_insured=?,
                    notes=?, updated_at=?
                WHERE id=?
                """,
                (*values, now_str, dep_id),
            )
            if cur.rowcount == 0:
                raise ValueError(f"فرد تحت تکفل با شناسه {dep_id} یافت نشد.")
        else:
            cur.execute(
                """
                INSERT INTO employee_dependents (
                    employee_id, full_name, relation, national_id, birth_date,
                    is_insured, notes, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (*values, now_str, now_str),
            )
            dep_id = cur.lastrowid
        conn.commit()
        rows = list_employee_dependents()
        return next((r for r in rows if r["id"] == dep_id), None)
    finally:
        conn.close()


def delete_employee_dependent(dependent_id, user=None):
    """حذف فرد تحت تکفل (فقط رکوردهای ایجادشده توسط کاربر)."""
    _authorize(user, "payroll.employees.manage")
    conn = get_connection()
    try:
        cur = conn.cursor()
        if not cur.execute(
            "SELECT 1 FROM employee_dependents WHERE id = ?", (dependent_id,)
        ).fetchone():
            raise ValueError(f"فرد تحت تکفل با شناسه {dependent_id} یافت نشد.")
        cur.execute("DELETE FROM employee_dependents WHERE id = ?", (dependent_id,))
        conn.commit()
        try:
            log_action(
                username=_actor_username(user),
                action="employee_dependent_delete",
                object_type="employee_dependent",
                object_id=dependent_id,
                description=f"فرد تحت تکفل #{dependent_id} حذف شد.",
            )
        except Exception:
            pass
        return True
    finally:
        conn.close()


# ---------- سوابق استخدامی ----------

def list_employee_history(employee_id=None, event_type=None, user=None):
    _authorize(user, "payroll.view")
    query = "SELECT * FROM employee_history WHERE 1=1"
    params = []
    if employee_id:
        query += " AND employee_id = ?"
        params.append(employee_id)
    if event_type:
        event_type = str(event_type).strip()
        if event_type not in _EVENT_TYPES:
            raise ValueError("نوع رویداد نامعتبر است.")
        query += " AND event_type = ?"
        params.append(event_type)
    query += " ORDER BY event_date DESC, id DESC"
    conn = get_connection()
    try:
        rows = [dict(r) for r in conn.execute(query, params).fetchall()]
    finally:
        conn.close()
    for row in rows:
        row["event_type_label"] = _event_label(row.get("event_type"))
        emp = get_employee(row.get("employee_id"))
        row["employee_name"] = (
            f"{emp.get('full_name')} ({emp.get('personnel_code')})" if emp else None
        )
    return rows


def add_employee_history(data, user=None):
    """ثبت رویداد در سوابق استخدامی (انتقال، ترفیع، تغییر حقوق و…)."""
    _authorize(user, "payroll.employees.manage")
    data = dict(data or {})
    employee_id = data.get("employee_id")
    if not employee_id:
        raise ValueError("شناسه پرسنل الزامی است.")
    title = str(data.get("title") or "").strip()
    if not title:
        raise ValueError("عنوان رویداد الزامی است.")
    event_type = str(data.get("event_type") or "other").strip()
    if event_type not in _EVENT_TYPES:
        raise ValueError("نوع رویداد نامعتبر است.")
    event_date = (
        _rule_date(data.get("event_date"), "تاریخ رویداد")
        if data.get("event_date") else None
    )
    decree_id = data.get("decree_id")
    if decree_id:
        conn_chk = get_connection()
        try:
            if not conn_chk.execute(
                "SELECT 1 FROM employee_decrees WHERE id = ?", (decree_id,)
            ).fetchone():
                raise ValueError(f"حکم با شناسه {decree_id} یافت نشد.")
        finally:
            conn_chk.close()
    now_str = _now()
    conn = get_connection()
    try:
        cur = conn.cursor()
        _employee_exists(cur, employee_id)
        cur.execute(
            """
            INSERT INTO employee_history (
                employee_id, event_type, event_date, title, from_value,
                to_value, description, decree_id, created_by, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                employee_id, event_type, event_date, title,
                str(data.get("from_value") or "").strip() or None,
                str(data.get("to_value") or "").strip() or None,
                str(data.get("description") or "").strip() or None,
                decree_id, _actor_username(user) or None, now_str,
            ),
        )
        history_id = cur.lastrowid
        conn.commit()
        try:
            log_action(
                username=_actor_username(user),
                action="employee_history_add",
                object_type="employee_history",
                object_id=history_id,
                description=f"رویداد «{title}» برای پرسنل #{employee_id} ثبت شد.",
            )
        except Exception:
            pass
        rows = list_employee_history()
        return next((r for r in rows if r["id"] == history_id), None)
    finally:
        conn.close()


def personnel_file_summary(employee_id, user=None):
    """خلاصه کامل پرونده پرسنلی برای یک کارمند."""
    _authorize(user, "payroll.view")
    employee = get_employee(employee_id)
    if not employee:
        raise ValueError(f"پرسنل با شناسه {employee_id} یافت نشد.")
    return {
        "employee": employee,
        "contracts": list_employee_contracts(employee_id=employee_id, user=user),
        "decrees": list_employee_decrees(employee_id=employee_id, user=user),
        "dependents": list_employee_dependents(employee_id=employee_id, user=user),
        "history": list_employee_history(employee_id=employee_id, user=user),
        "work_assignments": list_work_assignments(employee_id=employee_id, user=user),
        "leave_requests": list_leave_requests(employee_id=employee_id, user=user),
        "loans": list_loans(employee_id=employee_id, user=user),
    }


# ========================================================
# ۱۲) مزایا: عیدی، سنوات و حق اولاد
# ========================================================
_BENEFIT_KINDS = {"eidi", "seniority", "child_allowance"}

_BENEFIT_LABELS = {
    "eidi": "عیدی",
    "seniority": "حق سنوات",
    "child_allowance": "حق اولاد",
}


def _benefit_label(kind):
    return _BENEFIT_LABELS.get(kind, kind)


def _months_between(start_iso, end_iso):
    """تعداد ماه‌های کامل بین دو تاریخ ISO."""
    if not start_iso or not end_iso:
        return 0
    try:
        s = date.fromisoformat(str(start_iso)[:10])
        e = date.fromisoformat(str(end_iso)[:10])
    except ValueError:
        return 0
    months = (e.year - s.year) * 12 + (e.month - s.month)
    if e.day < s.day:
        months -= 1
    return max(0, months)


def _years_of_service(employee, as_of=None):
    """سال‌های خدمت از hire_date یا قدیمی‌ترین رویداد استخدام."""
    hire = employee.get("hire_date")
    if not hire:
        history = list_employee_history(employee_id=employee["id"])
        hires = [h for h in history if h.get("event_type") == "hire" and h.get("event_date")]
        if hires:
            hire = min(h["event_date"] for h in hires)
    if not hire:
        return 0.0
    end = as_of or date.today().isoformat()
    try:
        s = date.fromisoformat(str(hire)[:10])
        e = date.fromisoformat(str(end)[:10])
    except ValueError:
        return 0.0
    days = (e - s).days
    return round(days / 365.25, 2)


def calculate_eidi(employee_id, year, months_worked=None, user=None):
    """محاسبه عیدی: base_salary × months/12 با سقف ۳ ماه و کف یک ماه برای سال کامل.

    months_worked در صورت عدم تعیین از hire_date تا پایان سال شمسی موردنظر
    (یا امروز) تخمین زده می‌شود.
    """
    _authorize(user, "payroll.view")
    emp = get_employee(employee_id)
    if not emp:
        raise ValueError(f"پرسنل با شناسه {employee_id} یافت نشد.")
    base = float(emp.get("base_salary") or 0)
    if base <= 0:
        raise ValueError("حقوق پایه پرسنل برای محاسبه عیدی معتبر نیست.")

    if months_worked is None:
        hire = emp.get("hire_date")
        if not hire:
            history = list_employee_history(employee_id=employee_id)
            hires = [h for h in history if h.get("event_type") == "hire" and h.get("event_date")]
            hire = min((h["event_date"] for h in hires), default=None)
        if hire:
            # پایان سال شمسی ≈ اسفند همان سال؛ برای سادگی تا امروز/پایان دوره.
            end = date.today().isoformat() if int(year) >= date.today().year - 1 else f"{year}-12-29"
            months_worked = _months_between(hire, end)
        else:
            months_worked = 12
    months_worked = min(12.0, max(0.0, float(months_worked)))

    amount = base * months_worked / 12.0
    # سقف قانونی رایج: معادل ۹۰ روز (≈۳ ماه) دستمزد
    amount = min(amount, base * 3)
    # برای کارکرد کامل یک سال، حداقل یک ماه عیدی
    if months_worked >= 12:
        amount = max(amount, base)
    amount = round(amount, 2)
    return {
        "employee_id": employee_id,
        "year": int(year),
        "kind": "eidi",
        "amount": amount,
        "base_amount": base,
        "factor": months_worked,
        "months_worked": months_worked,
    }


def calculate_seniority(employee_id, year=None, years=None, user=None):
    """حق سنوات: پایه/۳۰ × سال‌های خدمت (۱ روز دستمزد به ازای هر سال)."""
    _authorize(user, "payroll.view")
    emp = get_employee(employee_id)
    if not emp:
        raise ValueError(f"پرسنل با شناسه {employee_id} یافت نشد.")
    base = float(emp.get("base_salary") or 0)
    if base <= 0:
        raise ValueError("حقوق پایه پرسنل برای محاسبه سنوات معتبر نیست.")
    if years is None:
        years = _years_of_service(emp)
    years = max(0.0, float(years))
    daily = base / 30.0
    amount = round(daily * years, 2)
    return {
        "employee_id": employee_id,
        "year": int(year or date.today().year),
        "kind": "seniority",
        "amount": amount,
        "base_amount": base,
        "factor": years,
        "years_of_service": years,
    }


def calculate_child_allowance(employee_id, month=None, user=None):
    """حق اولاد = تعداد فرزندان تحت تکفل بیمه‌شده × مبلغ هر فرزند (از تنظیمات)."""
    _authorize(user, "payroll.view")
    emp = get_employee(employee_id)
    if not emp:
        raise ValueError(f"پرسنل با شناسه {employee_id} یافت نشد.")
    config = get_payroll_config(user=user) or {}
    per_child = float(config.get("child_allowance_per_child") or 0)
    if per_child <= 0:
        raise ValueError("مبلغ حق اولاد در تنظیمات حقوق تعریف نشده است.")
    dependents = list_employee_dependents(employee_id=employee_id)
    children = [
        d for d in dependents
        if d.get("relation") == "child" and d.get("is_insured")
    ]
    amount = round(per_child * len(children), 2)
    return {
        "employee_id": employee_id,
        "year": int(month[0]) if isinstance(month, (list, tuple)) else int((month or date.today().year)),
        "kind": "child_allowance",
        "amount": amount,
        "base_amount": per_child,
        "factor": len(children),
        "children_count": len(children),
    }


def list_payroll_benefits(employee_id=None, year=None, kind=None, user=None):
    _authorize(user, "payroll.view")
    query = "SELECT * FROM payroll_benefits WHERE 1=1"
    params = []
    if employee_id:
        query += " AND employee_id = ?"
        params.append(employee_id)
    if year:
        query += " AND year = ?"
        params.append(int(year))
    if kind:
        kind = str(kind).strip()
        if kind not in _BENEFIT_KINDS:
            raise ValueError("نوع مزیت نامعتبر است.")
        query += " AND kind = ?"
        params.append(kind)
    query += " ORDER BY year DESC, id DESC"
    conn = get_connection()
    try:
        rows = [dict(r) for r in conn.execute(query, params).fetchall()]
    finally:
        conn.close()
    for row in rows:
        row["kind_label"] = _benefit_label(row.get("kind"))
        emp = get_employee(row.get("employee_id"))
        row["employee_name"] = (
            f"{emp.get('full_name')} ({emp.get('personnel_code')})" if emp else None
        )
    return rows


def save_payroll_benefit(data, user=None):
    """ذخیره/به‌روزرسانی نتیجه محاسبه مزیت (upsert روی employee+year+kind)."""
    _authorize(user, "payroll.employees.manage")
    data = dict(data or {})
    employee_id = data.get("employee_id")
    if not employee_id:
        raise ValueError("شناسه پرسنل الزامی است.")
    kind = str(data.get("kind") or "").strip()
    if kind not in _BENEFIT_KINDS:
        raise ValueError("نوع مزیت نامعتبر است (eidi/seniority/child_allowance).")
    year = data.get("year")
    if not year:
        raise ValueError("سال الزامی است.")
    year = int(year)
    amount = _number(data.get("amount"), "مبلغ", 0.0, 0.0)
    base_amount = _number(data.get("base_amount"), "مبلغ پایه", 0.0, 0.0)
    factor = _number(data.get("factor"), "ضریب", 0.0, 0.0)
    now_str = _now()
    conn = get_connection()
    try:
        cur = conn.cursor()
        _employee_exists(cur, employee_id)
        cur.execute(
            """
            INSERT INTO payroll_benefits (
                employee_id, year, kind, amount, base_amount, factor,
                notes, created_by, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(employee_id, year, kind) DO UPDATE SET
                amount = excluded.amount,
                base_amount = excluded.base_amount,
                factor = excluded.factor,
                notes = excluded.notes,
                updated_at = excluded.updated_at
            """,
            (
                employee_id, year, kind, amount, base_amount, factor,
                str(data.get("notes") or "").strip() or None,
                _actor_username(user) or None, now_str, now_str,
            ),
        )
        conn.commit()
        try:
            log_action(
                username=_actor_username(user),
                action="payroll_benefit_save",
                object_type="payroll_benefit",
                object_id=f"{employee_id}-{year}-{kind}",
                description=f"مزیت {_benefit_label(kind)} برای پرسنل #{employee_id} ثبت شد.",
            )
        except Exception:
            pass
        rows = list_payroll_benefits()
        match = [
            r for r in rows
            if r["employee_id"] == employee_id and r["year"] == year and r["kind"] == kind
        ]
        return match[0] if match else None
    finally:
        conn.close()


def run_benefit_calculation(kind, employee_id, year, months_worked=None, user=None):
    """محاسبه و ذخیره یک‌جا؛ kind ∈ {eidi, seniority, child_allowance}."""
    _authorize(user, "payroll.view")
    if kind == "eidi":
        result = calculate_eidi(employee_id, year, months_worked=months_worked, user=user)
    elif kind == "seniority":
        result = calculate_seniority(employee_id, year=year, user=user)
    elif kind == "child_allowance":
        result = calculate_child_allowance(employee_id, month=year, user=user)
    else:
        raise ValueError("نوع مزیت نامعتبر است.")
    return save_payroll_benefit(result, user=user)


def benefits_summary(employee_id=None, year=None, user=None):
    """خلاصه مزایا برای گزارش/فیش: جمع مزایای هر نوع."""
    _authorize(user, "payroll.view")
    rows = list_payroll_benefits(employee_id=employee_id, year=year, user=user)
    totals = {"eidi": 0.0, "seniority": 0.0, "child_allowance": 0.0}
    for row in rows:
        totals[row["kind"]] = totals.get(row["kind"], 0.0) + float(row.get("amount") or 0)
    return {
        "rows": rows,
        "totals": {k: round(v, 2) for k, v in totals.items()},
        "grand_total": round(sum(totals.values()), 2),
    }


# ========================================================
# ۱۳) معافیت‌های مالیاتی و اسناد مالیاتی
# ========================================================
_EXEMPTION_TYPES = {
    "insurance", "family", "disability", "charity", "regional",
    "other",
}
_EXEMPTION_LABELS = {
    "insurance": "معافیت بیمه‌ای",
    "family": "معافیت خانوادگی",
    "disability": "معافیت جانبازان",
    "charity": "کمک‌های خیریه",
    "regional": "معافیت منطقه‌ای",
    "other": "سایر",
}
_DOC_KINDS = {"withholding", "annual"}
_DOC_KIND_LABELS = {"withholding": "کسر در ", "annual": "اظهارنامه سالانه"}
_DOC_STATUSES = {"draft", "issued", "cancelled"}
_DOC_STATUS_LABELS = {"draft": "پیش‌نویس", "issued": "صادرشده", "cancelled": "باطل"}


def _exemption_label(value):
    return _EXEMPTION_LABELS.get(value, value)


def _doc_kind_label(value):
    return _DOC_KIND_LABELS.get(value, value)


def _doc_status_label(value):
    return _DOC_STATUS_LABELS.get(value, value)


# ---------- معافیت‌های مالیاتی پرسنل ----------

def list_tax_exemptions(employee_id=None, status=None, user=None):
    _authorize(user, "payroll.view")
    query = "SELECT * FROM tax_exemptions WHERE 1=1"
    params = []
    if employee_id:
        query += " AND employee_id = ?"
        params.append(employee_id)
    if status:
        status = str(status).strip()
        if status not in {"active", "inactive"}:
            raise ValueError("وضعیت معافیت نامعتبر است.")
        query += " AND status = ?"
        params.append(status)
    query += " ORDER BY id DESC"
    conn = get_connection()
    try:
        rows = [dict(r) for r in conn.execute(query, params).fetchall()]
    finally:
        conn.close()
    for row in rows:
        row["exemption_type_label"] = _exemption_label(row.get("exemption_type"))
        emp = get_employee(row.get("employee_id"))
        row["employee_name"] = (
            f"{emp.get('full_name')} ({emp.get('personnel_code')})" if emp else None
        )
    return rows


def save_tax_exemption(data, user=None):
    _authorize(user, "payroll.rules.manage")
    data = dict(data or {})
    employee_id = data.get("employee_id")
    if not employee_id:
        raise ValueError("شناسه پرسنل الزامی است.")
    exemption_type = str(data.get("exemption_type") or "other").strip()
    if exemption_type not in _EXEMPTION_TYPES:
        raise ValueError("نوع معافیت نامعتبر است.")
    amount = _number(data.get("amount"), "مبلغ معافیت", 0.0, 0.0)
    status = str(data.get("status") or "active").strip()
    if status not in {"active", "inactive"}:
        raise ValueError("وضعیت معافیت نامعتبر است.")
    period_start = (
        _rule_date(data.get("period_start"), "شروع معافیت")
        if data.get("period_start") else None
    )
    period_end = (
        _rule_date(data.get("period_end"), "پایان معافیت")
        if data.get("period_end") else None
    )
    if period_start and period_end and period_end < period_start:
        raise ValueError("تاریخ پایان نمی‌تواند قبل از شروع باشد.")
    now_str = _now()
    conn = get_connection()
    try:
        cur = conn.cursor()
        _employee_exists(cur, employee_id)
        values = (
            employee_id, exemption_type,
            str(data.get("title") or "").strip() or None,
            amount, period_start, period_end, status,
            str(data.get("notes") or "").strip() or None,
        )
        ex_id = data.get("id")
        if ex_id:
            cur.execute(
                """
                UPDATE tax_exemptions SET employee_id=?, exemption_type=?, title=?,
                    amount=?, period_start=?, period_end=?, status=?, notes=?,
                    updated_at=?
                WHERE id=?
                """,
                (*values, now_str, ex_id),
            )
            if cur.rowcount == 0:
                raise ValueError(f"معافیت با شناسه {ex_id} یافت نشد.")
        else:
            cur.execute(
                """
                INSERT INTO tax_exemptions (
                    employee_id, exemption_type, title, amount, period_start,
                    period_end, status, notes, created_by, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (*values, _actor_username(user) or None, now_str, now_str),
            )
            ex_id = cur.lastrowid
        conn.commit()
        try:
            log_action(
                username=_actor_username(user),
                action="tax_exemption_save",
                object_type="tax_exemption",
                object_id=ex_id,
                description=f"معافیت مالیاتی برای پرسنل #{employee_id} ثبت شد.",
            )
        except Exception:
            pass
        rows = list_tax_exemptions()
        return next((r for r in rows if r["id"] == ex_id), None)
    finally:
        conn.close()


def employee_tax_exemption_total(employee_id, as_of=None, user=None):
    """جمع معافیت‌های فعال پرسنل در تاریخ مبنا (مبلغ ماهانه)."""
    _authorize(user, "payroll.view")
    day = _rule_date(as_of, "تاریخ مبنا") if as_of else date.today().isoformat()
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT amount FROM tax_exemptions
            WHERE employee_id = ? AND status = 'active'
              AND (period_start IS NULL OR period_start <= ?)
              AND (period_end IS NULL OR period_end >= ?)
            """,
            (employee_id, day, day),
        ).fetchall()
    finally:
        conn.close()
    return round(sum(float(r["amount"] or 0) for r in rows), 2)


# ---------- اسناد مالیاتی ----------

def list_tax_documents(employee_id=None, year=None, kind=None, user=None):
    _authorize(user, "payroll.view")
    query = "SELECT * FROM tax_documents WHERE 1=1"
    params = []
    if employee_id:
        query += " AND employee_id = ?"
        params.append(employee_id)
    if year:
        query += " AND year = ?"
        params.append(int(year))
    if kind:
        kind = str(kind).strip()
        if kind not in _DOC_KINDS:
            raise ValueError("نوع سند مالیاتی نامعتبر است.")
        query += " AND kind = ?"
        params.append(kind)
    query += " ORDER BY year DESC, id DESC"
    conn = get_connection()
    try:
        rows = [dict(r) for r in conn.execute(query, params).fetchall()]
    finally:
        conn.close()
    for row in rows:
        row["kind_label"] = _doc_kind_label(row.get("kind"))
        row["status_label"] = _doc_status_label(row.get("status"))
        emp = get_employee(row.get("employee_id"))
        row["employee_name"] = (
            f"{emp.get('full_name')} ({emp.get('personnel_code')})" if emp else None
        )
    return rows


def save_tax_document(data, user=None):
    _authorize(user, "payroll.rules.manage")
    data = dict(data or {})
    employee_id = data.get("employee_id")
    if not employee_id:
        raise ValueError("شناسه پرسنل الزامی است.")
    year = data.get("year")
    if not year:
        raise ValueError("سال الزامی است.")
    year = int(year)
    kind = str(data.get("kind") or "withholding").strip()
    if kind not in _DOC_KINDS:
        raise ValueError("نوع سند مالیاتی نامعتبر است.")
    status = str(data.get("status") or "draft").strip()
    if status not in _DOC_STATUSES:
        raise ValueError("وضعیت سند نامعتبر است.")
    issued_date = (
        _rule_date(data.get("issued_date"), "تاریخ صدور")
        if data.get("issued_date") else None
    )
    now_str = _now()
    conn = get_connection()
    try:
        cur = conn.cursor()
        _employee_exists(cur, employee_id)
        values = (
            employee_id, year, kind,
            _number(data.get("total_income"), "جمع درآمد", 0.0, 0.0),
            _number(data.get("total_tax"), "مالیات", 0.0, 0.0),
            _number(data.get("total_insurance"), "بیمه", 0.0, 0.0),
            status, issued_date,
            str(data.get("notes") or "").strip() or None,
        )
        doc_id = data.get("id")
        if not doc_id:
            existing = cur.execute(
                "SELECT id FROM tax_documents WHERE employee_id = ? AND year = ? AND kind = ?",
                (employee_id, year, kind),
            ).fetchone()
            doc_id = existing["id"] if existing else None
        if doc_id:
            cur.execute(
                """
                UPDATE tax_documents SET employee_id=?, year=?, kind=?,
                    total_income=?, total_tax=?, total_insurance=?, status=?,
                    issued_date=?, notes=?, updated_at=?
                WHERE id=?
                """,
                (*values, now_str, doc_id),
            )
            if cur.rowcount == 0:
                raise ValueError(f"سند با شناسه {doc_id} یافت نشد.")
        else:
            cur.execute(
                """
                INSERT INTO tax_documents (
                    employee_id, year, kind, total_income, total_tax,
                    total_insurance, status, issued_date, notes, created_by,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (*values, _actor_username(user) or None, now_str, now_str),
            )
            doc_id = cur.lastrowid
        conn.commit()
        try:
            log_action(
                username=_actor_username(user),
                action="tax_document_save",
                object_type="tax_document",
                object_id=doc_id,
                description=f"سند مالیاتی #{doc_id} برای پرسنل #{employee_id} ثبت شد.",
            )
        except Exception:
            pass
        rows = list_tax_documents()
        return next((r for r in rows if r["id"] == doc_id), None)
    finally:
        conn.close()


def build_tax_document_from_slips(employee_id, year, kind="withholding", user=None):
    """ساخت سند مالیاتی سالانه از روی فیش‌های تأییدشده همان سال."""
    _authorize(user, "payroll.rules.manage")
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT s.gross_salary, s.total_deductions, s.net_salary,
                   s.employee_insurance, s.employer_insurance, s.tax_amount,
                   r.status AS run_status
            FROM payroll_slips s
            JOIN payroll_runs r ON r.id = s.payroll_run_id
            WHERE s.employee_id = ? AND r.year = ?
              AND r.status IN ('approved', 'paid')
            """,
            (employee_id, int(year)),
        ).fetchall()
    finally:
        conn.close()
    if not rows:
        raise ValueError("فیش تأییدشده‌ای برای این پرسنل در آن سال یافت نشد.")
    total_income = round(sum(float(r["gross_salary"] or 0) for r in rows), 2)
    total_tax = round(sum(float(r["tax_amount"] or 0) for r in rows), 2)
    total_insurance = round(
        sum(
            float(r["employee_insurance"] or 0) + float(r["employer_insurance"] or 0)
            for r in rows
        ),
        2,
    )
    return save_tax_document(
        {
            "employee_id": employee_id,
            "year": int(year),
            "kind": kind,
            "total_income": total_income,
            "total_tax": total_tax,
            "total_insurance": total_insurance,
            "status": "draft",
            "notes": "تولیدشده خودکار از فیش‌های تأییدشده",
        },
        user=user,
    )


# ========================================================
# ۱۴) خروجی‌های بانکی/بیمه/مالیات و تسویه‌حساب کارکنان
# ========================================================
import csv
import io


def _slips_for_period(year, month, run_status=None, user=None):
    _authorize(user, "payroll.view", "payroll.export")
    query = """
        SELECT s.*, e.full_name, e.personnel_code, e.national_id,
               e.bank_account, e.phone, r.period_name AS run_title, r.status AS run_status
        FROM payroll_slips s
        JOIN payroll_runs r ON r.id = s.payroll_run_id
        LEFT JOIN employees e ON e.id = s.employee_id
        WHERE r.year = ? AND r.month = ?
    """
    params = [int(year), int(month)]
    if run_status:
        query += " AND r.status = ?"
        params.append(run_status)
    query += " ORDER BY e.personnel_code"
    conn = get_connection()
    try:
        return [dict(r) for r in conn.execute(query, params).fetchall()]
    finally:
        conn.close()


def export_bank_file(year, month, run_status="paid", user=None):
    """فایل پرداخت بانکی (CSV) برای یک دوره — فقط فیش‌های با وضعیت مشخص."""
    _authorize(user, "payroll.export")
    slips = _slips_for_period(year, month, run_status=run_status, user=user)
    if not slips:
        raise ValueError("فیشی با وضعیت موردنظر برای این دوره یافت نشد.")
    out_dir = exports_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"bank_payment_{year}_{month}.csv"
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh)
        writer.writerow([
            "personnel_code", "full_name", "national_id",
            "bank_account", "phone", "net_salary", "run_title",
        ])
        for s in slips:
            writer.writerow([
                s.get("personnel_code") or "",
                s.get("full_name") or "",
                s.get("national_id") or "",
                s.get("bank_account") or "",
                s.get("phone") or "",
                f"{float(s.get('net_salary') or 0):.2f}",
                s.get("run_title") or "",
            ])
    try:
        log_action(
            username=_actor_username(user),
            action="payroll_export_bank",
            object_type="payroll_run",
            description=f"فایل پرداخت بانکی {year}/{month} صادر شد.",
        )
    except Exception:
        pass
    return {"path": str(path), "count": len(slips)}


def insurance_report(year, month, user=None):
    """گزارش بیمه دوره: جمع پایه، سهم کارمند و کارفرما به تفکیک پرسنل."""
    _authorize(user, "payroll.view")
    slips = _slips_for_period(year, month, user=user)
    rows = []
    total_base = total_emp = total_er = 0.0
    for s in slips:
        base = round(
            float(s.get("base_salary") or 0)
            + float(s.get("housing_allowance") or 0)
            + float(s.get("food_allowance") or 0),
            2,
        )
        emp_ins = float(s.get("employee_insurance") or 0)
        er_ins = float(s.get("employer_insurance") or 0)
        rows.append({
            "employee_id": s.get("employee_id"),
            "personnel_code": s.get("personnel_code"),
            "full_name": s.get("full_name"),
            "insurance_base": base,
            "employee_insurance": emp_ins,
            "employer_insurance": er_ins,
            "total_insurance": round(emp_ins + er_ins, 2),
        })
        total_base += base
        total_emp += emp_ins
        total_er += er_ins
    return {
        "year": int(year), "month": int(month),
        "rows": rows,
        "total_base": round(total_base, 2),
        "total_employee_insurance": round(total_emp, 2),
        "total_employer_insurance": round(total_er, 2),
        "total_insurance": round(total_emp + total_er, 2),
    }


def tax_report(year, month=None, user=None):
    """گزارش مالیات: جمع مالیات و معافیت‌ها به تفکیک پرسنل برای یک دوره/سال."""
    _authorize(user, "payroll.view")
    if month:
        slips = _slips_for_period(year, month, user=user)
        rows = [
            {
                "employee_id": s.get("employee_id"),
                "personnel_code": s.get("personnel_code"),
                "full_name": s.get("full_name"),
                "gross_salary": float(s.get("gross_salary") or 0),
                "tax_amount": float(s.get("tax_amount") or 0),
                "net_salary": float(s.get("net_salary") or 0),
            }
            for s in slips
        ]
    else:
        conn = get_connection()
        try:
            raw = conn.execute(
                """
                SELECT td.*, e.personnel_code, e.full_name
                FROM tax_documents td
                LEFT JOIN employees e ON e.id = td.employee_id
                WHERE td.year = ?
                ORDER BY e.personnel_code
                """,
                (int(year),),
            ).fetchall()
        finally:
            conn.close()
        rows = [dict(r) for r in raw]
    return {
        "year": int(year), "month": int(month) if month else None,
        "rows": rows,
        "total_tax": round(sum(float(r.get("tax_amount") or r.get("total_tax") or 0) for r in rows), 2),
        "total_income": round(sum(float(r.get("gross_salary") or r.get("total_income") or 0) for r in rows), 2),
    }


def export_tax_report_csv(year, month=None, user=None):
    """خروجی CSV گزارش مالیات."""
    _authorize(user, "payroll.export")
    report = tax_report(year, month=month, user=user)
    if not report["rows"]:
        raise ValueError("داده‌ای برای گزارش مالیات یافت نشد.")
    out_dir = exports_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    suffix = f"_{month}" if month else ""
    path = out_dir / f"tax_report_{year}{suffix}.csv"
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh)
        writer.writerow(["personnel_code", "full_name", "gross_or_income", "tax", "net_or_total"])
        for r in report["rows"]:
            writer.writerow([
                r.get("personnel_code") or "",
                r.get("full_name") or "",
                f"{float(r.get('gross_salary') or r.get('total_income') or 0):.2f}",
                f"{float(r.get('tax_amount') or r.get('total_tax') or 0):.2f}",
                f"{float(r.get('net_salary') or 0):.2f}",
            ])
    return {"path": str(path), "count": len(report["rows"])}


# ---------- تسویه‌حساب کارکنان ----------

def calculate_settlement(employee_id, settlement_date=None, user=None):
    """محاسبه تسویه‌حساب: حقوق معوق، مانده مرخصی، عیدی/سنوات، وام باقی‌مانده.

    خروجی شامل اقلام و جمع کل است؛ ذخیره جداگانه با save_settlement انجام می‌شود.
    """
    _authorize(user, "payroll.view")
    emp = get_employee(employee_id)
    if not emp:
        raise ValueError(f"پرسنل با شناسه {employee_id} یافت نشد.")
    day = _rule_date(settlement_date, "تاریخ تسویه") if settlement_date else date.today().isoformat()
    year = int(day[:4]) if len(day) >= 4 else date.today().year

    breakdown = []

    # ۱) مانده مرخصی استحقاقی (روزانه = حقوق پایه / ۳۰)
    base = float(emp.get("base_salary") or 0)
    daily = round(base / 30.0, 2) if base else 0.0
    leave_total_days = 0.0
    balances = list_leave_balances(employee_id=employee_id, user=user)
    for b in balances:
        remaining = float(b.get("remaining_days") or 0)
        if remaining > 0:
            leave_total_days += remaining
    leave_amount = round(leave_total_days * daily, 2)
    breakdown.append({
        "key": "leave_balance", "label": "مانده مرخصی",
        "days": leave_total_days, "amount": leave_amount,
    })

    # ۲) عیدی و سنوات (آخرین محاسبه ثبت‌شده، بدون در نظر گرفتن سال شمسی/میلادی)
    benefits = list_payroll_benefits(employee_id=employee_id, user=user)
    latest_year = max((int(b["year"]) for b in benefits), default=None)
    benefits = [b for b in benefits if int(b["year"]) == latest_year] if latest_year else []
    eidi = next((b for b in benefits if b["kind"] == "eidi"), None)
    seniority = next((b for b in benefits if b["kind"] == "seniority"), None)
    for b, label in ((eidi, "عیدی"), (seniority, "حق سنوات")):
        if b:
            breakdown.append({
                "key": b["kind"], "label": label,
                "amount": float(b.get("amount") or 0),
            })

    # ۳) وام‌های تسویه‌نشده (ماندهPrincipal)
    loans = list_loans(employee_id=employee_id, status="active", user=user)
    loan_remaining = 0.0
    for loan in loans:
        loan_remaining += float(
            loan.get("remaining") or loan.get("remaining_amount") or 0
        )
    if loan_remaining:
        breakdown.append({
            "key": "loan_remaining", "label": "کسر مانده وام",
            "amount": -loan_remaining,
        })

    # ۴) فیش‌های پرداخت‌نشده (در صورت وجود)
    conn = get_connection()
    try:
        unpaid = conn.execute(
            """
            SELECT s.net_salary FROM payroll_slips s
            JOIN payroll_runs r ON r.id = s.payroll_run_id
            WHERE s.employee_id = ? AND r.status = 'approved'
            """,
            (employee_id,),
        ).fetchall()
    finally:
        conn.close()
    unpaid_amount = round(sum(float(r["net_salary"] or 0) for r in unpaid), 2)
    if unpaid_amount:
        breakdown.append({
            "key": "unpaid_slips", "label": "فیش‌های پرداخت‌نشده",
            "amount": unpaid_amount,
        })

    total = round(sum(float(b["amount"]) for b in breakdown), 2)
    return {
        "employee_id": employee_id,
        "employee_name": f"{emp.get('full_name')} ({emp.get('personnel_code')})",
        "settlement_date": day,
        "breakdown": breakdown,
        "total_amount": total,
    }


def save_settlement(data, user=None):
    """ذخیره تسویه‌حساب محاسبه‌شده."""
    _authorize(user, "payroll.employees.manage")
    data = dict(data or {})
    employee_id = data.get("employee_id")
    if not employee_id:
        raise ValueError("شناسه پرسنل الزامی است.")
    day = _rule_date(data.get("settlement_date"), "تاریخ تسویه") if data.get("settlement_date") else date.today().isoformat()
    total = _number(data.get("total_amount"), "مبلغ تسویه", 0.0, 0.0)
    breakdown = data.get("breakdown") or []
    if isinstance(breakdown, (list, tuple)):
        breakdown_json = json.dumps(breakdown, ensure_ascii=False)
    else:
        breakdown_json = str(breakdown)
    status = str(data.get("status") or "draft").strip()
    if status not in {"draft", "paid", "cancelled"}:
        raise ValueError("وضعیت تسویه‌حساب نامعتبر است.")
    now_str = _now()
    conn = get_connection()
    try:
        cur = conn.cursor()
        _employee_exists(cur, employee_id)
        cur.execute(
            """
            INSERT INTO employee_settlements (
                employee_id, settlement_date, total_amount, breakdown_json,
                status, notes, created_by, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                employee_id, day, total, breakdown_json, status,
                str(data.get("notes") or "").strip() or None,
                _actor_username(user) or None, now_str, now_str,
            ),
        )
        settlement_id = cur.lastrowid
        conn.commit()
        try:
            log_action(
                username=_actor_username(user),
                action="employee_settlement_save",
                object_type="employee_settlement",
                object_id=settlement_id,
                description=f"تسویه‌حساب پرسنل #{employee_id} ثبت شد.",
            )
        except Exception:
            pass
        return get_settlement(settlement_id)
    finally:
        conn.close()


def get_settlement(settlement_id, user=None):
    _authorize(user, "payroll.view")
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM employee_settlements WHERE id = ?", (settlement_id,)
        ).fetchone()
        if not row:
            return None
        data = dict(row)
        try:
            data["breakdown"] = json.loads(data.get("breakdown_json") or "[]")
        except Exception:
            data["breakdown"] = []
        emp = get_employee(data.get("employee_id"))
        data["employee_name"] = (
            f"{emp.get('full_name')} ({emp.get('personnel_code')})" if emp else None
        )
        return data
    finally:
        conn.close()


def list_settlements(employee_id=None, status=None, user=None):
    _authorize(user, "payroll.view")
    query = "SELECT * FROM employee_settlements WHERE 1=1"
    params = []
    if employee_id:
        query += " AND employee_id = ?"
        params.append(employee_id)
    if status:
        status = str(status).strip()
        if status not in {"draft", "paid", "cancelled"}:
            raise ValueError("وضعیت تسویه‌حساب نامعتبر است.")
        query += " AND status = ?"
        params.append(status)
    query += " ORDER BY settlement_date DESC, id DESC"
    conn = get_connection()
    try:
        rows = [dict(r) for r in conn.execute(query, params).fetchall()]
    finally:
        conn.close()
    for row in rows:
        try:
            row["breakdown"] = json.loads(row.get("breakdown_json") or "[]")
        except Exception:
            row["breakdown"] = []
        emp = get_employee(row.get("employee_id"))
        row["employee_name"] = (
            f"{emp.get('full_name')} ({emp.get('personnel_code')})" if emp else None
        )
        row["status_label"] = {"draft": "پیش‌نویس", "paid": "پرداخت‌شده", "cancelled": "باطل"}.get(
            row.get("status"), row.get("status")
        )
    return rows
