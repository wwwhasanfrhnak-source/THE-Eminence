import os

def restore_assets():
    assets_dir = os.path.join(os.getcwd(), "assets")
    
    # نگاشت اسم‌های اشتباه فعلی به اسم‌های اصلی
    restore_map = {
        "add.gif": "14177599_20261116110100.gif",
        "edit.gif": "98vQaFJfQ3_20261116110339.gif",
        "delete.gif": "9sqk3E2mqw_20261116110114.gif",
        "refresh.gif": "9sqk3E2mqw_20261116110704.gif",
        "approve_icon.png": "abBqqNu7Rd_20261116110220.gif",
        "reject_icon.png": "accept.png",
        "view.png": "approve.png",
        "excel.png": "arrow_20261113205622.gif",
        "pdf.png": "back-in-store.png",
        "upload.png": "cancel.png",
        "download.png": "Check_okey_done_20261116110046.gif",
        "in.gif": "company_logo.png",
        "out.gif": "database.png",
        "permissions.png": "digital-key.png",
        "key.png": "dpcGpMNkXz_20261116110156.gif",
        "clear.png": "ekkX5ZpuzG_20261116110021.gif",
        "sync_main.gif": "Electric_20261116105948.gif",
        "sync_alt.gif": "enter_anim.png",
        "bolt.gif": "error.gif",
        "cloud.gif": "Error_20261116105936.gif",
    }
    
    print("🔄 شروع برگردوندن اسم‌ها...\n")
    
    for current_name, old_name in restore_map.items():
        current_path = os.path.join(assets_dir, current_name)
        old_path = os.path.join(assets_dir, old_name)
        
        if not os.path.exists(current_path):
            print(f"⚠️ {current_name} پیدا نشد.")
            continue
        
        if os.path.exists(old_path):
            os.remove(old_path)
        
        try:
            os.rename(current_path, old_path)
            print(f"✅ {current_name} -> {old_name}")
        except Exception as e:
            print(f"❌ خطا در {current_name}: {e}")
    
    print("\n🎉 تمام شد! اسم‌ها به حالت قبل برگشتن.")

if __name__ == "__main__":
    restore_assets()