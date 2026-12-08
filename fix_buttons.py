import os
import re

def fix_icon_button():
    p = 'electrocalc/ui/design_system.py'
    with open(p, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # پیدا کردن تابع icon_button و جایگزینی با نسخه جدید
    new_func = '''def icon_button(parent, icon, command=None, factory=ttk.Button, text="", size=_ICON_SIZE, **kwargs):
    """دکمه با آیکون که موقع کلیک، انیمیشن GIF رو روی خودش اجرا می‌کنه."""
    from PIL import Image, ImageTk, ImageSequence
    
    filename = ACTION_ICONS.get(icon, icon)
    base_dir = os.getcwd()
    filepath = os.path.join(base_dir, "assets", filename)
    
    if not os.path.exists(filepath):
        return tk.Button(parent, text=text or icon, command=command, **kwargs)
    
    frames = []
    try:
        img = Image.open(filepath)
        if filepath.lower().endswith('.gif'):
            for frame in ImageSequence.Iterator(img):
                frame_img = frame.convert("RGBA").resize(size, Image.LANCZOS)
                if frame_img.getbbox() is not None:
                    frames.append(ImageTk.PhotoImage(frame_img))
        else:
            frame_img = img.convert("RGBA").resize(size, Image.LANCZOS)
            frames = [ImageTk.PhotoImage(frame_img)]
    except Exception:
        return tk.Button(parent, text=text or icon, command=command, **kwargs)
    
    if not frames:
        return tk.Button(parent, text=text or icon, command=command, **kwargs)
    
    btn = tk.Button(parent, image=frames[0], text=text, compound="left", command=command, **kwargs)
    btn.image = frames[0]
    btn._frames = frames
    btn._animating = False
    btn._job = None
    btn._current = 0
    
    def animate():
        if not btn._animating:
            return
        if not btn.winfo_exists():
            return
        try:
            btn.configure(image=btn._frames[btn._current])
            btn._current = (btn._current + 1) % len(btn._frames)
            btn._job = btn.after(80, animate)
        except tk.TclError:
            pass
    
    def on_click(event=None):
        if command:
            command()
        
        if btn._animating:
            btn._animating = False
            if btn._job:
                try:
                    btn.after_cancel(btn._job)
                except:
                    pass
        
        btn._current = 0
        btn._animating = True
        animate()
        
        def stop():
            btn._animating = False
            if btn._job:
                try:
                    btn.after_cancel(btn._job)
                except:
                    pass
            try:
                btn.configure(image=btn._frames[0])
            except:
                pass
        
        btn.after(2000, stop)
    
    btn.configure(command=on_click)
    return btn
'''
    
    # پیدا کردن تابع قدیمی و جایگزینی
    pattern = r'def icon_button\(.*?\):.*?(?=\ndef |\nclass |\Z)'
    if re.search(pattern, content, re.DOTALL):
        content = re.sub(pattern, new_func + '\n\n', content, flags=re.DOTALL)
        print("✅ تابع icon_button جایگزین شد.")
    else:
        # اگر پیدا نشد، به انتهای فایل اضافه کن
        content += '\n\n' + new_func
        print("✅ تابع icon_button اضافه شد.")
    
    with open(p, 'w', encoding='utf-8') as f:
        f.write(content)
    
    print("🎉 تمام شد! حالا دکمه‌ها انیمیشن روی خودشون دارن.")

if __name__ == "__main__":
    fix_icon_button()