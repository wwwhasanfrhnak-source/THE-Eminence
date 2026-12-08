"""محاسبه‌گرهای ۱۰ گانه مهندسی برق + ماشین‌حساب مهندسی پیشرفته CASIO."""

import math
from kivy.uix.scrollview import ScrollView
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDFlatButton, MDRaisedButton
from kivymd.uix.card import MDCard
from kivymd.uix.gridlayout import MDGridLayout
from kivymd.uix.label import MDLabel
from kivymd.uix.screen import MDScreen
from kivymd.uix.tab import MDTabsBase, MDTabs
from kivymd.uix.textfield import MDTextField

from core.casio_calc import CasioEngine
from core.ohm import calc_voltage, calc_current, calc_resistance
from core.power import calc_power
from core.voltage_drop import calc_voltage_drop
from core.ampacity import get_ampacity, max_power
from core.fuse import select_fuse
from core.motor import calc_motor_current
from core.motor_advanced import calculate_sync_speed, calc_starting_current
from core.rlc import calc_series_rlc, calc_parallel_rlc
from core.star_delta import star_to_delta, delta_to_star
from core.units import kw_to_hp, hp_to_kw, mm2_to_awg
from core.capacitor import calc_capacitor_bank
from core.engineering_calculators import calc_wire_resistance, calc_resistor_color_code, calc_transformer_sizing
from rtl import rtl


class TabItem(MDBoxLayout, MDTabsBase):
    pass


class CalculatorsPanel(MDBoxLayout):
    def __init__(self, **kwargs):
        super().__init__(orientation="vertical", **kwargs)
        from kivy.app import App
        app = App.get_running_app()
        self.colors = getattr(app, "colors", {})
        self.casio = CasioEngine()

        self.tabs = MDTabs(
            background_color=self.colors.get("card", (1, 1, 1, 1)),
            text_color_active=self.colors.get("accent", (0.22, 0.40, 0.91, 1)),
            indicator_color=self.colors.get("accent", (0.22, 0.40, 0.91, 1)),
            tab_hint_x=True,
        )
        self.add_widget(self.tabs)

        self._build_ohm_tab()
        self._build_power_tab()
        self._build_vdrop_tab()
        self._build_ampacity_tab()
        self._build_fuse_tab()
        self._build_motor_tab()
        self._build_motor_adv_tab()
        self._build_capacitor_tab()
        self._build_engineering_adv_tab()
        self._build_rlc_tab()
        self._build_star_delta_tab()
        self._build_units_tab()
        self._build_casio_tab()

    # ------------------------------------------------------------------
    # 1) قانون اهم
    # ------------------------------------------------------------------
    def _build_ohm_tab(self):
        tab = TabItem(title=rtl("اهم"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="12dp", padding="14dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        box.add_widget(MDLabel(text=rtl("قانون اهم (V = I × R)"), font_name="Vazirmatn", font_style="Subtitle1", halign="right", size_hint_y=None, height="30dp"))

        self.v_field = MDTextField(hint_text=rtl("ولتاژ V (ولت)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        self.i_field = MDTextField(hint_text=rtl("جریان I (آمپر)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        self.r_field = MDTextField(hint_text=rtl("مقاومت R (اهم)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")

        box.add_widget(self.v_field)
        box.add_widget(self.i_field)
        box.add_widget(self.r_field)

        btn = MDRaisedButton(text=rtl("محاسبه"), font_name="Vazirmatn", size_hint=(1, None), height="48dp", on_release=self._calc_ohm)
        box.add_widget(btn)

        self.ohm_res_label = MDLabel(text="", font_name="Vazirmatn", font_style="Subtitle2", halign="center", theme_text_color="Custom", text_color=self.colors.get("accent"), size_hint_y=None, height="60dp")
        box.add_widget(self.ohm_res_label)

        scroll.add_widget(box)
        tab.add_widget(scroll)
        self.tabs.add_widget(tab)

    def _calc_ohm(self, *_args):
        try:
            v_val = float(self.v_field.text) if self.v_field.text.strip() else None
            i_val = float(self.i_field.text) if self.i_field.text.strip() else None
            r_val = float(self.r_field.text) if self.r_field.text.strip() else None

            if v_val is None and i_val is not None and r_val is not None:
                res = calc_voltage(i_val, r_val)
                self.v_field.text = f"{res:.2f}"
                self.ohm_res_label.text = rtl(f"ولتاژ محاسبه شد: {res:.2f} V — توان: {res*i_val:.2f} W")
            elif i_val is None and v_val is not None and r_val is not None:
                res = calc_current(v_val, r_val)
                self.i_field.text = f"{res:.2f}"
                self.ohm_res_label.text = rtl(f"جریان محاسبه شد: {res:.2f} A — توان: {v_val*res:.2f} W")
            elif r_val is None and v_val is not None and i_val is not None:
                res = calc_resistance(v_val, i_val)
                self.r_field.text = f"{res:.2f}"
                self.ohm_res_label.text = rtl(f"مقاومت محاسبه شد: {res:.2f} Ω — توان: {v_val*i_val:.2f} W")
            else:
                self.ohm_res_label.text = rtl("لطفاً دقیقا ۲ مقدار از ۳ مقدار را وارد کنید.")
        except Exception as exc:
            self.ohm_res_label.text = rtl(f"خطا: {exc}")

    # ------------------------------------------------------------------
    # 2) توان
    # ------------------------------------------------------------------
    def _build_power_tab(self):
        tab = TabItem(title=rtl("توان"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="12dp", padding="14dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        box.add_widget(MDLabel(text=rtl("محاسبه توان تک‌فاز و سه‌فاز"), font_name="Vazirmatn", font_style="Subtitle1", halign="right", size_hint_y=None, height="30dp"))
        self.p_v = MDTextField(text="220", hint_text=rtl("ولتاژ (V)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        self.p_i = MDTextField(text="10", hint_text=rtl("جریان (A)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        self.p_cos = MDTextField(text="0.85", hint_text=rtl("ضریب توان (cos φ)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")

        box.add_widget(self.p_v)
        box.add_widget(self.p_i)
        box.add_widget(self.p_cos)

        btn = MDRaisedButton(text=rtl("محاسبه توان"), font_name="Vazirmatn", size_hint=(1, None), height="48dp", on_release=self._calc_power)
        box.add_widget(btn)

        self.power_res = MDLabel(text="", font_name="Vazirmatn", font_style="Subtitle2", halign="center", size_hint_y=None, height="80dp")
        box.add_widget(self.power_res)

        scroll.add_widget(box)
        tab.add_widget(scroll)
        self.tabs.add_widget(tab)

    def _calc_power(self, *_args):
        try:
            v = float(self.p_v.text)
            i = float(self.p_i.text)
            cos = float(self.p_cos.text)
            res1 = calc_power(v, i, cos, False)
            res3 = calc_power(v, i, cos, True)
            self.power_res.text = rtl(
                f"تک‌فاز: P={res1.p/1000:.2f} kW | S={res1.s/1000:.2f} kVA | Q={res1.q/1000:.2f} kVAR\n"
                f"سه‌فاز: P={res3.p/1000:.2f} kW | S={res3.s/1000:.2f} kVA | Q={res3.q/1000:.2f} kVAR"
            )
        except Exception as exc:
            self.power_res.text = rtl(f"خطا: {exc}")

    # ------------------------------------------------------------------
    # 3) افت ولتاژ
    # ------------------------------------------------------------------
    def _build_vdrop_tab(self):
        tab = TabItem(title=rtl("افت ولتاژ"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="12dp", padding="14dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        box.add_widget(MDLabel(text=rtl("افت ولتاژ کابل"), font_name="Vazirmatn", font_style="Subtitle1", halign="right", size_hint_y=None, height="30dp"))
        self.vd_v = MDTextField(text="220", hint_text=rtl("ولتاژ V"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        self.vd_i = MDTextField(text="15", hint_text=rtl("جریان I (آمپر)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        self.vd_l = MDTextField(text="50", hint_text=rtl("طول کابل (متر)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        self.vd_a = MDTextField(text="4", hint_text=rtl("سطح مقطع (mm²)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")

        box.add_widget(self.vd_v)
        box.add_widget(self.vd_i)
        box.add_widget(self.vd_l)
        box.add_widget(self.vd_a)

        btn = MDRaisedButton(text=rtl("محاسبه افت"), font_name="Vazirmatn", size_hint=(1, None), height="48dp", on_release=self._calc_vdrop)
        box.add_widget(btn)

        self.vd_res = MDLabel(text="", font_name="Vazirmatn", font_style="Subtitle2", halign="center", size_hint_y=None, height="60dp")
        box.add_widget(self.vd_res)

        scroll.add_widget(box)
        tab.add_widget(scroll)
        self.tabs.add_widget(tab)

    def _calc_vdrop(self, *_args):
        try:
            res = calc_voltage_drop(
                float(self.vd_v.text), float(self.vd_i.text), float(self.vd_l.text), float(self.vd_a.text)
            )
            self.vd_res.text = rtl(f"افت ولتاژ: {res.drop_v:.2f} V ({res.drop_percent:.2f}%) — ولتاژ انتها: {res.end_voltage:.2f} V")
        except Exception as exc:
            self.vd_res.text = rtl(f"خطا: {exc}")

    # ------------------------------------------------------------------
    # 4) جریان مجاز کابل
    # ------------------------------------------------------------------
    def _build_ampacity_tab(self):
        tab = TabItem(title=rtl("کابل"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="12dp", padding="14dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        box.add_widget(MDLabel(text=rtl("جریان مجاز کابل (IEC 60364)"), font_name="Vazirmatn", font_style="Subtitle1", halign="right", size_hint_y=None, height="30dp"))
        self.amp_a = MDTextField(text="6", hint_text=rtl("سطح مقطع (mm²)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        box.add_widget(self.amp_a)

        btn = MDRaisedButton(text=rtl("استعلام جریان مجاز"), font_name="Vazirmatn", size_hint=(1, None), height="48dp", on_release=self._calc_ampacity)
        box.add_widget(btn)

        self.amp_res = MDLabel(text="", font_name="Vazirmatn", font_style="Subtitle2", halign="center", size_hint_y=None, height="60dp")
        box.add_widget(self.amp_res)

        scroll.add_widget(box)
        tab.add_widget(scroll)
        self.tabs.add_widget(tab)

    def _calc_ampacity(self, *_args):
        try:
            a = float(self.amp_a.text)
            amp = get_ampacity(a)
            p_max = max_power(a, 380, 0.85, True)
            self.amp_res.text = rtl(f"جریان مجاز مس: {amp:.1f} A — حداکثر توان سه‌فاز: {p_max/1000:.2f} kW")
        except Exception as exc:
            self.amp_res.text = rtl(f"خطا: {exc}")

    # ------------------------------------------------------------------
    # 5) انتخاب فیوز
    # ------------------------------------------------------------------
    def _build_fuse_tab(self):
        tab = TabItem(title=rtl("فیوز"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="12dp", padding="14dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        box.add_widget(MDLabel(text=rtl("انتخاب فیوز استاندارد"), font_name="Vazirmatn", font_style="Subtitle1", halign="right", size_hint_y=None, height="30dp"))
        self.fuse_i = MDTextField(text="22", hint_text=rtl("جریان نامی مدار (A)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        box.add_widget(self.fuse_i)

        btn = MDRaisedButton(text=rtl("انتخاب فیوز"), font_name="Vazirmatn", size_hint=(1, None), height="48dp", on_release=self._calc_fuse)
        box.add_widget(btn)

        self.fuse_res = MDLabel(text="", font_name="Vazirmatn", font_style="Subtitle2", halign="center", size_hint_y=None, height="50dp")
        box.add_widget(self.fuse_res)

        scroll.add_widget(box)
        tab.add_widget(scroll)
        self.tabs.add_widget(tab)

    def _calc_fuse(self, *_args):
        try:
            fuse = select_fuse(float(self.fuse_i.text))
            self.fuse_res.text = rtl(f"فیوز پیشنهاد شده: {fuse} A")
        except Exception as exc:
            self.fuse_res.text = rtl(f"خطا: {exc}")

    # ------------------------------------------------------------------
    # 6) جریان موتور
    # ------------------------------------------------------------------
    def _build_motor_tab(self):
        tab = TabItem(title=rtl("موتور"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="12dp", padding="14dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        box.add_widget(MDLabel(text=rtl("محاسبه جریان موتور الکتریکی"), font_name="Vazirmatn", font_style="Subtitle1", halign="right", size_hint_y=None, height="30dp"))
        self.mot_kw = MDTextField(text="7.5", hint_text=rtl("توان موتور (kW)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        self.mot_v = MDTextField(text="380", hint_text=rtl("ولتاژ (V)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        box.add_widget(self.mot_kw)
        box.add_widget(self.mot_v)

        btn = MDRaisedButton(text=rtl("محاسبه جریان موتور"), font_name="Vazirmatn", size_hint=(1, None), height="48dp", on_release=self._calc_motor)
        box.add_widget(btn)

        self.mot_res = MDLabel(text="", font_name="Vazirmatn", font_style="Subtitle2", halign="center", size_hint_y=None, height="60dp")
        box.add_widget(self.mot_res)

        scroll.add_widget(box)
        tab.add_widget(scroll)
        self.tabs.add_widget(tab)

    def _calc_motor(self, *_args):
        try:
            res = calc_motor_current(float(self.mot_kw.text), float(self.mot_v.text))
            self.mot_res.text = rtl(f"جریان نامی: {res.nominal_current:.2f} A — جریان راه‌انداز: {res.starting_current:.2f} A")
        except Exception as exc:
            self.mot_res.text = rtl(f"خطا: {exc}")

    # ------------------------------------------------------------------
    # 7) موتور پیشرفته (سرعت و راه‌انداز)
    # ------------------------------------------------------------------
    def _build_motor_adv_tab(self):
        tab = TabItem(title=rtl("سرعت و قطب"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="12dp", padding="14dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        box.add_widget(MDLabel(text=rtl("سرعت سنکرون و راه‌اندازی پیشرفته"), font_name="Vazirmatn", font_style="Subtitle1", halign="right", size_hint_y=None, height="30dp"))
        self.madv_freq = MDTextField(text="50", hint_text=rtl("فرکانس (Hz)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        self.madv_poles = MDTextField(text="4", hint_text=rtl("تعداد قطب (P)"), mode="rectangle", font_name="Vazirmatn", input_filter="int", size_hint_y=None, height="54dp")
        self.madv_rpm = MDTextField(text="1450", hint_text=rtl("دور واقعی RPM (اختیاری)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")

        box.add_widget(self.madv_freq)
        box.add_widget(self.madv_poles)
        box.add_widget(self.madv_rpm)

        btn = MDRaisedButton(text=rtl("محاسبه سرعت سنکرون"), font_name="Vazirmatn", size_hint=(1, None), height="48dp", on_release=self._calc_motor_adv)
        box.add_widget(btn)

        self.madv_res = MDLabel(text="", font_name="Vazirmatn", font_style="Subtitle2", halign="center", size_hint_y=None, height="60dp")
        box.add_widget(self.madv_res)

        scroll.add_widget(box)
        tab.add_widget(scroll)
        self.tabs.add_widget(tab)

    def _calc_motor_adv(self, *_args):
        try:
            rpm = float(self.madv_rpm.text) if self.madv_rpm.text.strip() else None
            res = calculate_sync_speed(float(self.madv_freq.text), int(self.madv_poles.text), rpm)
            self.madv_res.text = rtl(f"سرعت سنکرون: {res.sync_rpm:.0f} RPM — دور واقعی: {res.actual_rpm:.0f} RPM (لغزش: {res.slip_percent:.1f}%)")
        except Exception as exc:
            self.madv_res.text = rtl(f"خطا: {exc}")

    # ------------------------------------------------------------------
    # 8) RLC
    # ------------------------------------------------------------------
    def _build_rlc_tab(self):
        tab = TabItem(title=rtl("RLC"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="12dp", padding="14dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        box.add_widget(MDLabel(text=rtl("محاسبه امپدانس RLC سری"), font_name="Vazirmatn", font_style="Subtitle1", halign="right", size_hint_y=None, height="30dp"))
        self.rlc_v = MDTextField(text="220", hint_text=rtl("ولتاژ (V)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        self.rlc_r = MDTextField(text="10", hint_text=rtl("مقاومت R (اهم)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        self.rlc_l = MDTextField(text="0.05", hint_text=rtl("اندوکتانس L (هنری)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        self.rlc_c = MDTextField(text="0.0001", hint_text=rtl("ظرفیت C (فاراد)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        self.rlc_f = MDTextField(text="50", hint_text=rtl("فرکانس (Hz)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")

        box.add_widget(self.rlc_v)
        box.add_widget(self.rlc_r)
        box.add_widget(self.rlc_l)
        box.add_widget(self.rlc_c)
        box.add_widget(self.rlc_f)

        btn = MDRaisedButton(text=rtl("محاسبه RLC"), font_name="Vazirmatn", size_hint=(1, None), height="48dp", on_release=self._calc_rlc)
        box.add_widget(btn)

        self.rlc_res = MDLabel(text="", font_name="Vazirmatn", font_style="Subtitle2", halign="center", size_hint_y=None, height="70dp")
        box.add_widget(self.rlc_res)

        scroll.add_widget(box)
        tab.add_widget(scroll)
        self.tabs.add_widget(tab)

    def _calc_rlc(self, *_args):
        try:
            res = calc_series_rlc(
                float(self.rlc_v.text), float(self.rlc_r.text), float(self.rlc_l.text), float(self.rlc_c.text), float(self.rlc_f.text)
            )
            self.rlc_res.text = rtl(f"امپدانس Z: {res.z:.2f} Ω | جریان: {res.total_current:.2f} A\nضریب توان: {res.power_factor:.2f} ({res.phase_deg:.1f}°) {res.note}")
        except Exception as exc:
            self.rlc_res.text = rtl(f"خطا: {exc}")

    # ------------------------------------------------------------------
    # 9) ستاره-مثلث
    # ------------------------------------------------------------------
    def _build_star_delta_tab(self):
        tab = TabItem(title=rtl("ستاره-مثلث"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="12dp", padding="14dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        box.add_widget(MDLabel(text=rtl("تبدیل ستاره ↔ مثلث"), font_name="Vazirmatn", font_style="Subtitle1", halign="right", size_hint_y=None, height="30dp"))
        self.sd_r1 = MDTextField(text="10", hint_text=rtl("R1 / R_AB"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        self.sd_r2 = MDTextField(text="10", hint_text=rtl("R2 / R_BC"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        self.sd_r3 = MDTextField(text="10", hint_text=rtl("R3 / R_CA"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")

        box.add_widget(self.sd_r1)
        box.add_widget(self.sd_r2)
        box.add_widget(self.sd_r3)

        row_btn = MDBoxLayout(spacing="10dp", size_hint_y=None, height="48dp")
        row_btn.add_widget(MDRaisedButton(text=rtl("ستاره به مثلث"), font_name="Vazirmatn", size_hint=(0.5, 1), on_release=self._star_to_delta))
        row_btn.add_widget(MDRaisedButton(text=rtl("مثلث به ستاره"), font_name="Vazirmatn", size_hint=(0.5, 1), on_release=self._delta_to_star))
        box.add_widget(row_btn)

        self.sd_res = MDLabel(text="", font_name="Vazirmatn", font_style="Subtitle2", halign="center", size_hint_y=None, height="60dp")
        box.add_widget(self.sd_res)

        scroll.add_widget(box)
        tab.add_widget(scroll)
        self.tabs.add_widget(tab)

    def _star_to_delta(self, *_args):
        try:
            res = star_to_delta(float(self.sd_r1.text), float(self.sd_r2.text), float(self.sd_r3.text))
            self.sd_res.text = rtl(f"مثلث: R_AB={res.r_ab:.2f} Ω, R_BC={res.r_bc:.2f} Ω, R_CA={res.r_ca:.2f} Ω")
        except Exception as exc:
            self.sd_res.text = rtl(f"خطا: {exc}")

    def _delta_to_star(self, *_args):
        try:
            res = delta_to_star(float(self.sd_r1.text), float(self.sd_r2.text), float(self.sd_r3.text))
            self.sd_res.text = rtl(f"ستاره: Ra={res.r_a:.2f} Ω, Rb={res.r_b:.2f} Ω, Rc={res.r_c:.2f} Ω")
        except Exception as exc:
            self.sd_res.text = rtl(f"خطا: {exc}")

    # ------------------------------------------------------------------
    # 10) تبدیل واحدها
    # ------------------------------------------------------------------
    def _build_units_tab(self):
        tab = TabItem(title=rtl("واحدها"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="12dp", padding="14dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        box.add_widget(MDLabel(text=rtl("تبدیل واحد توان و کابل"), font_name="Vazirmatn", font_style="Subtitle1", halign="right", size_hint_y=None, height="30dp"))
        self.u_kw = MDTextField(text="10", hint_text=rtl("توان (kW)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        self.u_mm2 = MDTextField(text="2.5", hint_text=rtl("سطح مقطع (mm²)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")

        box.add_widget(self.u_kw)
        box.add_widget(self.u_mm2)

        btn = MDRaisedButton(text=rtl("تبدیل واحد"), font_name="Vazirmatn", size_hint=(1, None), height="48dp", on_release=self._calc_units)
        box.add_widget(btn)

        self.u_res = MDLabel(text="", font_name="Vazirmatn", font_style="Subtitle2", halign="center", size_hint_y=None, height="60dp")
        box.add_widget(self.u_res)

        scroll.add_widget(box)
        tab.add_widget(scroll)
        self.tabs.add_widget(tab)

    def _calc_units(self, *_args):
        try:
            kw = float(self.u_kw.text)
            mm2 = float(self.u_mm2.text)
            hp = kw_to_hp(kw)
            awg = mm2_to_awg(mm2)
            self.u_res.text = rtl(f"{kw:.2f} kW = {hp:.2f} HP\n{mm2:.1f} mm² ≈ AWG {awg}")
        except Exception as exc:
            self.u_res.text = rtl(f"خطا: {exc}")

    # ------------------------------------------------------------------
    # 11) ماشین‌حساب مهندسی CASIO
    # ------------------------------------------------------------------
    def _build_casio_tab(self):
        tab = TabItem(title=rtl("CASIO"))
        box = MDBoxLayout(orientation="vertical", spacing="6dp", padding="10dp")

        # Top Display: status & mode flags
        self.casio_status = MDLabel(
            text="[DEG] M=0.0 | Ans=0.0",
            font_style="Caption",
            halign="right",
            size_hint_y=None,
            height="24dp",
        )
        box.add_widget(self.casio_status)

        # Expression input / display field
        self.casio_expr = MDTextField(
            hint_text=rtl("عبارت ریاضی (مثال: sin(30) + sqrt(16))"),
            mode="rectangle",
            font_name="Vazirmatn",
            size_hint_y=None,
            height="54dp",
        )
        box.add_widget(self.casio_expr)

        # Result label
        self.casio_result = MDLabel(
            text="0",
            font_style="H5",
            halign="right",
            theme_text_color="Custom",
            text_color=self.colors.get("accent", (0.22, 0.40, 0.91, 1)),
            size_hint_y=None,
            height="40dp",
        )
        box.add_widget(self.casio_result)

        # Mode row
        mode_row = MDBoxLayout(spacing="6dp", size_hint_y=None, height="36dp")
        mode_row.add_widget(MDFlatButton(text="DEG", on_release=lambda *_: self._set_casio_mode("DEG")))
        mode_row.add_widget(MDFlatButton(text="RAD", on_release=lambda *_: self._set_casio_mode("RAD")))
        mode_row.add_widget(MDFlatButton(text="GRAD", on_release=lambda *_: self._set_casio_mode("GRAD")))
        mode_row.add_widget(MDFlatButton(text="M+", on_release=self._casio_m_add))
        mode_row.add_widget(MDFlatButton(text="MR", on_release=self._casio_mr))
        mode_row.add_widget(MDFlatButton(text="MC", on_release=self._casio_mc))
        box.add_widget(mode_row)

        # Keypad Grid
        grid = MDGridLayout(cols=5, spacing="4dp", size_hint_y=1)
        keys = [
            ("sin", "sin("), ("cos", "cos("), ("tan", "tan("), ("log", "log("), ("ln", "ln("),
            ("asin", "asin("), ("acos", "acos("), ("atan", "atan("), ("√", "sqrt("), ("x²", "**2"),
            ("^", "**"), ("(", "("), (")", ")"), ("π", "π"), ("e", "e"),
            ("7", "7"), ("8", "8"), ("9", "9"), ("÷", "/"), ("AC", "AC"),
            ("4", "4"), ("5", "5"), ("6", "6"), ("×", "*"), ("DEL", "DEL"),
            ("1", "1"), ("2", "2"), ("3", "3"), ("-", "-"), ("Ans", "Ans"),
            ("0", "0"), (".", "."), ("+", "+"), ("=", "="), ("M", "M"),
        ]

        for label, cmd in keys:
            if label == "=":
                btn = MDRaisedButton(
                    text=label,
                    md_bg_color=self.colors.get("accent", (0.22, 0.40, 0.91, 1)),
                    text_color=(1, 1, 1, 1),
                    on_release=self._eval_casio,
                )
            elif label in ("AC", "DEL"):
                btn = MDRaisedButton(
                    text=label,
                    md_bg_color=self.colors.get("danger", (0.86, 0.20, 0.25, 1)),
                    text_color=(1, 1, 1, 1),
                    on_release=lambda _b, c=cmd: self._key_casio(c),
                )
            else:
                btn = MDFlatButton(
                    text=label,
                    on_release=lambda _b, c=cmd: self._key_casio(c),
                )
            grid.add_widget(btn)

        box.add_widget(grid)
        tab.add_widget(box)
        self.tabs.add_widget(tab)

    def _set_casio_mode(self, mode):
        self.casio.set_mode(mode)
        self._update_casio_status()

    def _update_casio_status(self):
        self.casio_status.text = f"[{self.casio.state.mode}] M={self.casio.state.memory} | Ans={self.casio.state.ans}"

    def _casio_m_add(self, *_args):
        try:
            val = float(self.casio_result.text)
            self.casio.memory_add(val)
            self._update_casio_status()
        except Exception:
            pass

    def _casio_mr(self, *_args):
        self.casio_expr.text += str(self.casio.memory_recall())

    def _casio_mc(self, *_args):
        self.casio.memory_clear()
        self._update_casio_status()

    def _key_casio(self, cmd):
        if cmd == "AC":
            self.casio_expr.text = ""
            self.casio_result.text = "0"
        elif cmd == "DEL":
            self.casio_expr.text = self.casio_expr.text[:-1]
        else:
            self.casio_expr.text += cmd

    def _eval_casio(self, *_args):
        try:
            res = self.casio.evaluate(self.casio_expr.text)
            self.casio_result.text = f"{res:g}"
            self._update_casio_status()
        except Exception as exc:
            self.casio_result.text = rtl(f"خطا: {exc}")

    # ------------------------------------------------------------------
    # 12) بانک خازنی و اصلاح ضریب توان
    # ------------------------------------------------------------------
    def _build_capacitor_tab(self):
        tab = TabItem(title=rtl("بانک خازنی"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="12dp", padding="14dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        box.add_widget(MDLabel(text=rtl("اصلاح ضریب توان و محاسبه بانک خازنی"), font_name="Vazirmatn", font_style="Subtitle1", halign="right", size_hint_y=None, height="30dp"))
        self.cap_p = MDTextField(text="50", hint_text=rtl("توان اکتیو P (kW)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        self.cap_cos1 = MDTextField(text="0.70", hint_text=rtl("ضریب توان فعلی (cos φ1)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        self.cap_cos2 = MDTextField(text="0.95", hint_text=rtl("ضریب توان هدف (cos φ2)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        self.cap_v = MDTextField(text="380", hint_text=rtl("ولتاژ شبکه (V)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")

        box.add_widget(self.cap_p)
        box.add_widget(self.cap_cos1)
        box.add_widget(self.cap_cos2)
        box.add_widget(self.cap_v)

        btn = MDRaisedButton(text=rtl("محاسبه بانک خازنی"), font_name="Vazirmatn", size_hint=(1, None), height="48dp", on_release=self._calc_capacitor)
        box.add_widget(btn)

        self.cap_res = MDLabel(text="", font_name="Vazirmatn", font_style="Subtitle2", halign="center", size_hint_y=None, height="90dp")
        box.add_widget(self.cap_res)

        scroll.add_widget(box)
        tab.add_widget(scroll)
        self.tabs.add_widget(tab)

    def _calc_capacitor(self, *_args):
        try:
            res = calc_capacitor_bank(
                float(self.cap_p.text),
                float(self.cap_cos1.text),
                float(self.cap_cos2.text),
                float(self.cap_v.text),
            )
            self.cap_res.text = rtl(
                f"توان راکتیو خازنی مورد نیاز: {res.qc_kvar:.2f} kVAR\n"
                f"ظرفیت خازن هر فاز (مثلث): {res.capacitance_uf:.1f} μF\n"
                f"کاهش جریان: از {res.current_before_a:.1f}A به {res.current_after_a:.1f}A ({res.savings_percent:.1f}% صرفه‌جویی)"
            )
        except Exception as exc:
            self.cap_res.text = rtl(f"خطا: {exc}")

    # ------------------------------------------------------------------
    # 13) ابزارهای مهندسی پیشرفته
    # ------------------------------------------------------------------
    def _build_engineering_adv_tab(self):
        tab = TabItem(title=rtl("مقاومت سیم/ترانس"))
        scroll = ScrollView(bar_width="0dp")
        box = MDBoxLayout(orientation="vertical", spacing="12dp", padding="14dp", size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        box.add_widget(MDLabel(text=rtl("محاسبه مقاومت سیم با دما و ترانسفورماتور"), font_name="Vazirmatn", font_style="Subtitle1", halign="right", size_hint_y=None, height="30dp"))
        self.eng_len = MDTextField(text="100", hint_text=rtl("طول سیم (متر)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        self.eng_area = MDTextField(text="2.5", hint_text=rtl("سطح مقطع (mm²)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")
        self.eng_temp = MDTextField(text="50", hint_text=rtl("دمای کاری (°C)"), mode="rectangle", font_name="Vazirmatn", input_filter="float", size_hint_y=None, height="54dp")

        box.add_widget(self.eng_len)
        box.add_widget(self.eng_area)
        box.add_widget(self.eng_temp)

        btn = MDRaisedButton(text=rtl("محاسبه مقاومت با دما"), font_name="Vazirmatn", size_hint=(1, None), height="48dp", on_release=self._calc_eng_adv)
        box.add_widget(btn)

        self.eng_res = MDLabel(text="", font_name="Vazirmatn", font_style="Subtitle2", halign="center", size_hint_y=None, height="70dp")
        box.add_widget(self.eng_res)

        scroll.add_widget(box)
        tab.add_widget(scroll)
        self.tabs.add_widget(tab)

    def _calc_eng_adv(self, *_args):
        try:
            res = calc_wire_resistance(
                float(self.eng_len.text),
                float(self.eng_area.text),
                float(self.eng_temp.text),
            )
            self.eng_res.text = rtl(
                f"مقاومت در ۲۰ درجه: {res.resistance_20c:.4f} Ω\n"
                f"مقاومت در {res.temperature_c}°C: {res.resistance_t:.4f} Ω ({res.material})"
            )
        except Exception as exc:
            self.eng_res.text = rtl(f"خطا: {exc}")

