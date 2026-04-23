import os
import time
import shutil
import customtkinter as ctk
from tkinter import messagebox
from config import *
from history_manager import ActionHistoryManager
from PIL import Image
import traceback

# تفعيل الدقة العالية للشاشات الحديثة
try:
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception: pass

ctk.set_appearance_mode("Dark")

# ==========================================
# 🛡️ استيراد الأدوات الأساسية والفعالة فقط
# ==========================================
try: from tools.tool_main import MainTool
except ImportError: MainTool = None

try: from tools.tool_stamper import StamperTool
except ImportError: StamperTool = None

try: from tools.tool_pv import PvTool
except ImportError: PvTool = None

try: from tools.tool_dxf import DxfTool
except ImportError: DxfTool = None

try: from tools.tool_auditor import AuditorTool
except ImportError: AuditorTool = None

try: from tools.tool_replacer import ReplacerTool
except ImportError: ReplacerTool = None

# محرك الرصد TORINEX
try: from tools.tool_rinex import RinexTool
except ImportError: RinexTool = None

# ==========================================
# 🚀 محرك معالجة الختم (الشفافية)
# ==========================================
def make_stamp_transparent(stamp_path):
    try:
        img = Image.open(stamp_path).convert("RGBA")
        datas = img.getdata()
        new_data = []
        for item in datas:
            # تحويل الخلفية البيضاء إلى شفافة
            if item[0] > 200 and item[1] > 200 and item[2] > 200:
                new_data.append((255, 255, 255, 0))
            else:
                new_data.append((item[0], item[1], item[2], 230))
        img.putdata(new_data)
        pro_stamp_path = os.path.join(os.path.dirname(stamp_path), "stamp_pro_transparent.png")
        img.save(pro_stamp_path, "PNG")
        return pro_stamp_path
    except Exception: return stamp_path


class AppANCFCC_UI(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("DAHBY PRO SUITE - Crafted by DAHBY")
        self.geometry("1400x900")
        self.configure(fg_color=BG_COLOR)
        
        # محرك الذاكرة والتراجع الشامل
        self.hist_mgr = ActionHistoryManager()

        # ربط الأدوات برمجياً بناءً على ما تم استيراده
        self.tools_instances = {}
        if MainTool: self.tools_instances["main"] = MainTool(self)
        if StamperTool: self.tools_instances["stamper"] = StamperTool(self)
        if PvTool: self.tools_instances["pv"] = PvTool(self)
        if DxfTool: self.tools_instances["dxf"] = DxfTool(self)
        if AuditorTool: self.tools_instances["auditor"] = AuditorTool(self)
        if ReplacerTool: self.tools_instances["replacer"] = ReplacerTool(self)
        
        if RinexTool: self.tools_instances["rinex"] = RinexTool(self)
        
        self.grid_columnconfigure(0, weight=1)  
        self.grid_columnconfigure(1, weight=0)  
        self.grid_rowconfigure(0, weight=1)

        self.setup_sidebar()
        
        self.main_area = ctk.CTkFrame(self, fg_color=BG_COLOR, corner_radius=0)
        self.main_area.grid(row=0, column=0, sticky="nsew", padx=25, pady=25)
        
        self.header_lbl = ctk.CTkLabel(self.main_area, text="", font=("Segoe UI", 28, "bold"))
        self.header_lbl.pack(pady=(0, 20), anchor="e")

        self.frames = {}
        self.build_all_frames()
        
        # تفعيل اختصارات الكيبورد (آلة الزمن للتراجع والإعادة)
        self.bind("<Control-z>", lambda event: self.do_undo())
        self.bind("<Control-y>", lambda event: self.do_redo())
        
        first_tool = list(self.tools_instances.keys())[0] if self.tools_instances else "main"
        self.show_frame(first_tool)

    def setup_sidebar(self):
        self.sidebar_frame = ctk.CTkFrame(self, width=320, fg_color=PANEL_COLOR, corner_radius=0)
        self.sidebar_frame.grid(row=0, column=1, sticky="nsew")
        self.sidebar_frame.grid_rowconfigure(15, weight=1)
        
        # تحميل الشعار
        base_dir = os.path.dirname(os.path.realpath(__file__))
        self.logo_path = os.path.join(base_dir, "logo.png")
        if os.path.exists(self.logo_path):
            try:
                pil_logo = Image.open(self.logo_path).convert("RGBA")
                w, h = pil_logo.size
                new_h = int(h * (220 / w)) 
                self.tk_logo = ctk.CTkImage(light_image=pil_logo, dark_image=pil_logo, size=(220, new_h))
                self.logo_lbl = ctk.CTkLabel(self.sidebar_frame, image=self.tk_logo, text="")
            except:
                self.logo_lbl = ctk.CTkLabel(self.sidebar_frame, text="DAHBY\nPRO SUITE", font=("Segoe UI", 34, "bold"), text_color="#FCD34D")
        else:
            self.logo_lbl = ctk.CTkLabel(self.sidebar_frame, text="DAHBY\nPRO SUITE", font=("Segoe UI", 34, "bold"), text_color="#FCD34D")
            
        self.logo_lbl.grid(row=0, column=0, padx=20, pady=(20, 10))

        # أزرار التراجع والإعادة والنسخ الاحتياطي
        top_sidebar = ctk.CTkFrame(self.sidebar_frame, fg_color="transparent")
        top_sidebar.grid(row=1, column=0, pady=(0, 15), padx=20, sticky="ew")
        
        btn_backup = ctk.CTkButton(top_sidebar, text="⏪ فتح المجلد الاحتياطي", font=("Segoe UI", 12, "bold"), fg_color="#F59E0B", hover_color="#D97706", command=self.open_backup_folder)
        btn_backup.pack(fill="x", pady=(0, 10))

        hist_frame = ctk.CTkFrame(top_sidebar, fg_color="transparent")
        hist_frame.pack(fill="x")
        hist_frame.columnconfigure((0,1), weight=1)
        
        self.btn_undo = ctk.CTkButton(hist_frame, text="↩️ تراجع", font=("Segoe UI", 12, "bold"), fg_color="#64748B", hover_color="#475569", command=self.do_undo, state="disabled")
        self.btn_undo.grid(row=0, column=0, padx=(0, 5), sticky="ew")
        
        self.btn_redo = ctk.CTkButton(hist_frame, text="إعادة ↪️", font=("Segoe UI", 12, "bold"), fg_color="#64748B", hover_color="#475569", command=self.do_redo, state="disabled")
        self.btn_redo.grid(row=0, column=1, padx=(5, 0), sticky="ew")

        # رسم أزرار التنقل ديناميكياً من THEMES (الموجودة في config.py)
        self.nav_buttons = {}
        for idx, (key, theme) in enumerate(THEMES.items(), start=2):
            btn = ctk.CTkButton(
                self.sidebar_frame, text=f"{theme['icon']} {theme['name']}", font=("Segoe UI", 14, "bold"), 
                fg_color="transparent", text_color=theme["color"], border_width=2, border_color=theme["color"], 
                hover_color="#1E293B", height=45, corner_radius=12, command=lambda k=key: self.show_frame(k)
            )
            btn.grid(row=idx, column=0, sticky="ew", padx=20, pady=5)
            self.nav_buttons[key] = btn

        self.developer_badge = ctk.CTkLabel(self.sidebar_frame, text="⚙️ Developed & Engineered by\nDAHBY", font=("Segoe UI", 12, "bold"), text_color="#64748B")
        self.developer_badge.grid(row=15, column=0, padx=20, pady=20, sticky="s")

    def update_history_buttons(self):
        if self.hist_mgr.undo_stack: self.btn_undo.configure(state="normal", fg_color="#3B82F6")
        else: self.btn_undo.configure(state="disabled", fg_color="#64748B")
            
        if self.hist_mgr.redo_stack: self.btn_redo.configure(state="normal", fg_color="#10B981")
        else: self.btn_redo.configure(state="disabled", fg_color="#64748B")

    def do_undo(self):
        success, msg = self.hist_mgr.undo()
        self.update_history_buttons()
        if success: messagebox.showinfo("تراجع (Undo)", f"تم التراجع عن خطأ:\n[{msg}]\nوعادت الملفات لحالتها الأصلية بنجاح.")

    def do_redo(self):
        success, msg = self.hist_mgr.redo()
        self.update_history_buttons()
        if success: messagebox.showinfo("إعادة (Redo)", f"تمت إعادة تنفيذ:\n[{msg}]\nبنجاح.")

    def open_backup_folder(self):
        try: os.startfile(BACKUP_DIR)
        except Exception as e: messagebox.showerror("خطأ", f"تعذر فتح المجلد:\n{e}")

    def build_all_frames(self):
        for key, tool_instance in self.tools_instances.items():
            frame = ctk.CTkFrame(self.main_area, fg_color="transparent")
            tool_instance.build_ui(frame)
            self.frames[key] = frame
            
        for key in THEMES.keys():
            if key not in self.frames:
                frame = ctk.CTkFrame(self.main_area, fg_color="transparent")
                ctk.CTkLabel(frame, text="🚧 هذه الأداة قيد التطوير ولم يتم إضافتها للمجلد بعد.", font=("Segoe UI", 20), text_color=WARNING_COLOR).pack(expand=True)
                self.frames[key] = frame

    def show_frame(self, key):
        for f in self.frames.values(): f.pack_forget()
        for k, btn in self.nav_buttons.items():
            if k == key: btn.configure(fg_color=THEMES[k]["color"], text_color="#FFFFFF")
            else: btn.configure(fg_color="transparent", text_color=THEMES[k]["color"])
        
        if key in THEMES: self.header_lbl.configure(text=THEMES[key]["name"], text_color=THEMES[key]["color"])
        if key in self.frames: self.frames[key].pack(fill="both", expand=True)

    def setup_log_widget(self, parent):
        log_area = ctk.CTkTextbox(parent, font=("Consolas", 13), fg_color=BG_COLOR, text_color=TEXT_COLOR, wrap="word", corner_radius=10)
        log_area.pack(pady=10, padx=10, fill="both", expand=True)
        log_area.tag_config("rtl", justify="right")
        log_area.tag_config("success", foreground=SUCCESS_COLOR, justify="right")
        log_area.tag_config("error", foreground=ERROR_COLOR, justify="right")
        log_area.tag_config("warning", foreground=WARNING_COLOR, justify="right")
        log_area.tag_config("info", foreground="#3B82F6", justify="right")
        # CTkTextbox.tag_config forbids `font` (CustomTkinter wraps Tk Text with restrictions).
        log_area.tag_config(
            "critical_alert",
            foreground="#DC2626",
            background="#FEF08A",
            justify="right",
        )
        return log_area

    def safe_log(self, widget, message, tag="rtl"):
        self.after(0, lambda: widget.insert("end", message + "\n", tag))
        self.after(0, lambda: widget.see("end"))

    def backup_file(self, original_path):
        if os.path.exists(original_path):
            try:
                backup_name = f"{os.path.basename(original_path)}.bak_{int(time.time())}"
                shutil.copy2(original_path, os.path.join(BACKUP_DIR, backup_name))
            except: pass

    # ==========================================
    # دالة الختم
    # ==========================================
    def get_stamp_image(self):
        base_dir = os.path.dirname(os.path.realpath(__file__))
        stamp_img_path = os.path.join(base_dir, "stamp.png")
        if not os.path.exists(stamp_img_path): stamp_img_path = os.path.join(base_dir, "stamp.jpg")
        
        if os.path.exists(stamp_img_path): return make_stamp_transparent(stamp_img_path)
        return ""

# ==========================================
# 👑 محرك الاستدعاء الذاتي للصلاحيات (Auto-Admin Elevation)
# ==========================================
def is_admin():
    try:
        import ctypes
        return ctypes.windll.shell32.IsUserAnAdmin()
    except:
        return False

def show_crash_window(error_text):
    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
    messagebox.showerror("حدث خطأ فادح", f"تعطل البرنامج بسبب الخطأ التالي:\n\n{error_text}")


def safe_console_print(message):
    """Prints unicode safely on Windows terminals with legacy encodings."""
    try:
        import sys
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    try:
        print(message)
    except UnicodeEncodeError:
        # Final fallback for terminals still locked to cp1252-like encodings.
        print(str(message).encode("ascii", "replace").decode("ascii"))

if __name__ == "__main__": 
    import sys
    # In development (python main.py), avoid auto-elevation to prevent "opens then disappears".
    # Keep elevation flow for packaged EXE or when explicitly requested.
    should_try_elevation = getattr(sys, "frozen", False) or os.environ.get("DAHBY_FORCE_ADMIN") == "1"
    if should_try_elevation and not is_admin():
        import ctypes
        safe_console_print("🚀 جاري كسر جدار حماية الويندوز وأخذ صلاحيات المسؤول أوتوماتيكياً...")
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, " ".join(sys.argv), None, 1)
        # ShellExecuteW returns values <= 32 on failure/cancel.
        if rc > 32:
            sys.exit()  # Close non-admin instance only when elevated instance started.
        safe_console_print("⚠️ لم يتم منح صلاحيات المسؤول. سيتم تشغيل التطبيق بالوضع العادي.")
        
    # 2. بمجرد أن يصبح مسؤولاً، يبدأ العمل:
    try:
        app = AppANCFCC_UI()
        app.mainloop()
    except Exception as e:
        import traceback
        try: show_crash_window(traceback.format_exc())
        except: print(traceback.format_exc())