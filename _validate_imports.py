import sys
sys.path.insert(0, '.')

print("1. background_processor...")
from electrocalc.core.background_processor import BackgroundProcessor
print("   ✅ BackgroundProcessor")

print("2. cache_manager...")
from electrocalc.core.cache_manager import (
    TTLCache, cached_calculation, calculation_cache,
    db_query_cache, image_cache, invalidate_calculation_cache
)
print("   ✅ cache_manager")

print("3. database + db_optimizer...")
from electrocalc.data.database import get_connection, close_all_connections, init_db
from electrocalc.data.db_optimizer import optimize_database
print("   ✅ database + db_optimizer")

print("4. virtual_treeview...")
from electrocalc.ui.virtual_treeview import VirtualTreeview
print("   ✅ VirtualTreeview")

print("5. calculator_tab (Lazy Loading)...")
from electrocalc.ui.tabs.calculator_tab import CalculatorTab, CALCULATIONS, _make_page_factory
print("   ✅ calculator_tab")

print("6. performance_tab (bg_processor)...")
from electrocalc.ui.tabs.performance_tab import PerformanceTab
print("   ✅ performance_tab")

print("6b. finance_tab (bg_processor)...")
from electrocalc.ui.tabs.finance_tab import FinanceTab
print("   ✅ finance_tab")

print("6c. reports_tab (bg_processor)...")
from electrocalc.ui.tabs.reports_tab import ReportsTab
print("   ✅ reports_tab")

print("7. main_window (bg_processor integration)...")
from electrocalc.ui.main_window import MainWindow
print("   ✅ main_window")

print("7. core modules with cache...")
from electrocalc.core import ohm, power, voltage_drop, ampacity, fuse, units, motor, motor_advanced, star_delta, rlc
print("   ✅ تمام core modules لود شدند")

print()
print("✅ تمام imports با موفقیت Validate شدند.")

