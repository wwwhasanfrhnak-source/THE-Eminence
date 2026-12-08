import os

def rename_files():
    assets_dir = os.path.join(os.getcwd(), "assets")
    
    # نگاشت دقیق: اسم فعلی -> اسم جدید (بر اساس عکس پوشه assets)
    mapping = {
        "9sqk3E2mqw_20261116110114.gif": "add.gif",
        "98vQaFJfQ3_20261116110339.gif": "edit.gif",
        "9sqk3E2mqw_20261116110704.gif": "delete.gif",
        "GovKxfHbKp_20261116110232.gif": "refresh.gif",
        "abBqqNu7Rd_20261116110220.gif": "approve_icon.gif",
        "accept.png": "reject_icon.png",
        "approve.png": "view.png",
        "arrow_20261113205622.gif": "arrow_menu.gif",
        "back-in-store.png": "in.gif",
        "cancel.png": "upload.png",
        "Check_okey_done_20261116110046.gif": "download.png",
        "digital-key.png": "permissions.png",
        "dpcGpMNkXz_20261116110156.gif": "key.png",
        "ekkX5ZpuzG_20261116110021.gif": "clear.png",
        "Electric_20261116105948.gif": "bolt.gif",
        "Error_20261116105936.gif": "cloud.gif",
        "file.png": "pdf.png",
        "file (1).png": "pdf_alt.png",
        "Loading_2026111611023.gif": "sync_main.gif",
        "nXAPHPIsPKB_20261116110208.gif": "sync_alt.gif",
        "o0wjw8y2AQ.gif": "out.gif",
        "out-of-stock.png": "out.png",
        "out-of-the-box.png": "in_alt.png",
        "sheet.png": "excel.png",
        "14177599_20261116110100.gif": "add_alt.gif",
    }
    
    print("🔄 شروع تغییر نام فایل‌ها...\n")
    
    for old_name, new_name in mapping.items():
        old_path = os.path.join(assets_dir, old_name)
        new_path = os.path.join(assets_dir, new_name)
        
        if not os.path.exists(old_path):
            print(f"⚠️ {old_name} پیدا نشد (شاید قبلاً تغییر کرده).")
            continue
        
        if os.path.exists(new_path):
            os.remove(new_path)
        
        try:
            os.rename(old_path, new_path)
            print(f"✅ {old_name} -> {new_name}")
        except Exception as e:
            print(f"❌ خطا در {old_name}: {e}")
    
    print("\n🎉 تمام شد! اسم‌ها با موفقیت تغییر کردن.")

if __name__ == "__main__":
    rename_files()