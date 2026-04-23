import os
import subprocess
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox
import customtkinter as ctk

TORINEX_EXE = r"C:\KolidaKGO\KGO\bin\ToRinex4\ToRinex4-64.exe"

class ToRinexAutomator:
    def __init__(self, exe_path, logger):
        self.path = exe_path
        self.app = None
        self.main_dlg = None
        self.process = None
        self.log = logger
        self.force_skip = False

    def force_close(self):
        # طريقة إغلاق محصنة ضد التجمد (Deadlock)
        try:
            subprocess.run(["taskkill", "/f", "/t", "/im", "ToRinex4-64.exe"], capture_output=True, creationflags=0x08000000)
            subprocess.run(["taskkill", "/f", "/t", "/im", "ToRinex4.exe"], capture_output=True, creationflags=0x08000000)
        except: pass
        try:
            if self.process: self.process.kill()
        except: pass

    def run(self, src_folder):
        from pywinauto import Application 
        self.log("🚀 تنظيف البيئة وبدء تشغيل المحرك...")
        self.force_close()
        time.sleep(1)

        out_folder = os.path.join(src_folder, "RINEX_CONVERTED")
        os.makedirs(out_folder, exist_ok=True)
        os.chdir(src_folder)

        connected = False
        for attempt in range(1, 4):
            try:
                self.process = subprocess.Popen([self.path])
            except Exception as e:
                raise Exception(f"تعذر فتح البرنامج، تأكد من المسار: {e}")
            time.sleep(4) 
            try:
                self.app = Application(backend="win32").connect(title_re=".*ToRinex.*", timeout=2)
                self.main_dlg = self.app.window(title_re=".*ToRinex.*")
                if self.main_dlg.exists():
                    connected = True
                    break
            except: pass
                
        if not connected: raise Exception("❌ فشل الاتصال بواجهة ToRinex.")
        
        try: self.main_dlg.set_focus()
        except: pass

        all_edits = self.main_dlg.children(class_name="Edit")
        if len(all_edits) >= 2:
            all_edits[1].set_edit_text(out_folder)
            time.sleep(1)

        try:
            all_combos = self.main_dlg.children(class_name="ComboBox")
            for combo in all_combos:
                combo.select("3.02") 
                break
        except: pass
        time.sleep(1)

        try: self.main_dlg.child_window(title="Select All", class_name="Button").click()
        except: pass
        time.sleep(1) 

        self.log("▶️ بدء عملية التحويل (Convert)...")
        self.log("⚠️ البرنامج خدام دابا كييحول الملفات! خليه حتى يكمل 100%.")
        self.log("⚠️ غير يسالي التحويل فـ ToRinex، كليكي على الزر الأحمر باش السكربت يختم الخدمة.")
        
        try: self.main_dlg.child_window(title="Convert", class_name="Button").click()
        except: pass
        
        while not self.force_skip:
            time.sleep(1)

        self.log("🚀 تم استقبال إشارة الانتهاء! جاري إغلاق المحرك واستكمال المعالجة...", "success")
        self.force_close()
        time.sleep(2) # إعطاء فرصة للويندوز لتحرير الملفات وتجنب البلوكاج

class RinexTool:
    def __init__(self, app):
        self.app = app
        self.raw_folder_var = tk.StringVar(value="لم يتم تحديد مجلد البيانات الخام...")
        self.current_bot = None
        
    def build_ui(self, parent_frame):
        header_frame = ctk.CTkFrame(parent_frame, fg_color="#1E293B", corner_radius=15)
        header_frame.pack(fill="x", padx=15, pady=(10, 5))
        ctk.CTkLabel(header_frame, text="🛰️ محرك TORINEX (المُعالج الشامل الدقيق)", font=("Segoe UI", 16, "bold"), text_color="#3B82F6").pack(pady=10)
        
        control_frame = ctk.CTkFrame(parent_frame, fg_color="transparent")
        control_frame.pack(fill="x", padx=15, pady=5)
        
        ctk.CTkEntry(control_frame, textvariable=self.raw_folder_var, state='readonly', font=('Segoe UI', 12)).pack(side="right", fill="x", expand=True, padx=(10, 0))
        ctk.CTkButton(control_frame, text="📂 تحديد المجلد", fg_color="#8B5CF6", width=120, command=self.pick_raw_folder).pack(side="right", padx=5)
        
        self.btn_convert = ctk.CTkButton(control_frame, text="⚡ تشغيل TORINEX", height=45, font=("Segoe UI", 14, "bold"), fg_color="#10B981", command=self.start_conversion)
        self.btn_convert.pack(side="left", padx=5)
        
        self.btn_skip = ctk.CTkButton(control_frame, text="🛑 أنهيت التحويل (حقن الآن)", height=45, font=("Segoe UI", 14, "bold"), fg_color="#DC2626", hover_color="#991B1B", state="disabled", command=self.skip_waiting)
        self.btn_skip.pack(side="left", padx=5)
        
        work_frame = ctk.CTkFrame(parent_frame, fg_color="#1E293B", corner_radius=15)
        work_frame.pack(fill="both", expand=True, padx=15, pady=(5, 10))
        
        self.monitor_area = ctk.CTkTextbox(work_frame, font=("Consolas", 12), fg_color="#0F172A", text_color="#FCD34D", wrap="none")
        self.monitor_area.pack(fill="both", expand=True, padx=20, pady=10)

    def log_monitor(self, message, msg_type="info"):
        timestamp = time.strftime("%H:%M:%S")
        prefix = ">> " if msg_type == "info" else "❌ " if msg_type == "error" else "✅ " if msg_type == "success" else "⚠️ "
        self.app.after(0, lambda: self.monitor_area.insert("end", f"[{timestamp}] {prefix}{message}\n"))
        self.app.after(0, lambda: self.monitor_area.see("end"))

    def pick_raw_folder(self):
        folder = filedialog.askdirectory(title="اختر المجلد")
        if folder:
            self.raw_folder_var.set(folder)

    def skip_waiting(self):
        if self.current_bot:
            self.current_bot.force_skip = True
            self.btn_skip.configure(state="disabled")

    def simplify_names(self, out_folder):
        count = 0
        for root, _, files in os.walk(out_folder):
            for f in files:
                if '_' in f:
                    old_path = os.path.join(root, f)
                    name_parts = f.split('_')
                    new_name = name_parts[0] + os.path.splitext(f)[1]
                    new_path = os.path.join(root, new_name)
                    counter = 1
                    while os.path.exists(new_path) and new_path != old_path:
                        new_name = f"{name_parts[0]}_{counter}{os.path.splitext(f)[1]}"
                        new_path = os.path.join(root, new_name)
                        counter += 1
                    if old_path != new_path:
                        try:
                            os.rename(old_path, new_path)
                            count += 1
                        except: pass
        return count

    # 👑 الحقن الدقيق بمعايير TBC الصارمة (مع إصلاح الفيروس الصيني)
    def inject_tbc_metadata(self, out_folder):
        count = 0
        files_found = 0
        for root, _, files in os.walk(out_folder):
            for f in files:
                files_found += 1
                file_path = os.path.join(root, f)
                is_rinex = False
                try:
                    with open(file_path, 'r', encoding='utf-8', errors='ignore') as check_file:
                        if "RINEX VERSION" in check_file.readline(): is_rinex = True
                except: continue

                if is_rinex:
                    try:
                        with open(file_path, 'r', encoding='utf-8', errors='ignore') as file: 
                            lines = file.readlines()
                        
                        leap_second_found = False
                        with open(file_path, 'w', encoding='utf-8') as file:
                            for i, line in enumerate(lines):
                                # 🦠 إصلاح الفيروس الصيني في السطر الأول
                                if i == 0 and "OBSERVATION DATA" in line:
                                    file.write(f"{'     3.02':<20}{'OBSERVATION DATA':<20}{'M':<20}RINEX VERSION / TYPE\n")
                                # 💉 حقن الأنطينة في العمود 61
                                elif "ANT # / TYPE" in line: 
                                    file.write(f"{'':<20}{'G7Q-A':<40}ANT # / TYPE        \n")
                                # 💉 حقن الثواني الكبيسة في العمود 61
                                elif "LEAP SECONDS" in line:
                                    file.write(f"{'    18':<60}LEAP SECONDS        \n")
                                    leap_second_found = True
                                # 💉 التأكد من وجود الثواني الكبيسة قبل إغلاق الترويسة
                                elif "END OF HEADER" in line:
                                    if not leap_second_found:
                                        file.write(f"{'    18':<60}LEAP SECONDS        \n")
                                    file.write(line)
                                else: 
                                    file.write(line)
                        count += 1
                    except Exception as e: 
                        self.log_monitor(f"تعذر حقن الملف {f} (قد يكون قيد الاستخدام)", "error")
        return count, files_found

    def start_conversion(self):
        folder = self.raw_folder_var.get()
        if "لم يتم" in folder: return
        self.monitor_area.delete("1.0", "end")
        self.btn_convert.configure(state="disabled")
        self.btn_skip.configure(state="normal") 
        threading.Thread(target=self._run_process, args=(folder,), daemon=True).start()

    def _run_process(self, src_folder):
        try:
            import pythoncom
            pythoncom.CoInitialize()
            self.current_bot = ToRinexAutomator(TORINEX_EXE, self.log_monitor)
            self.current_bot.run(src_folder)
            
            out_folder = os.path.join(src_folder, "RINEX_CONVERTED")
            if os.path.exists(out_folder):
                self.simplify_names(out_folder)
                inj_count, total_files = self.inject_tbc_metadata(out_folder)
                
                if total_files == 0:
                    self.log_monitor("❌ لم يتم العثور على أي ملفات محولة! يبدو أنك أنهيت التحويل قبل أن يكتمل في ToRinex.", "error")
                    self.app.after(500, lambda: messagebox.showerror("خطأ في التحويل ⚠️", "المجلد فارغ! لم يتم تحويل أي ملف.\n\nتأكد من ترك برنامج ToRinex يعمل حتى يكتمل 100% قبل الضغط على الزر الأحمر."))
                else:
                    self.log_monitor(f"تم حقن هوائي (G7Q-A) والثواني بدقة مليمترية في {inj_count} ملف.", "success")
                    self.log_monitor("الملفات الآن مطابقة 100% لمعايير TBC الصارمة.", "success")
                    self.app.after(500, lambda: messagebox.showinfo("تمت العملية بنجاح 🏆", f"تم تحويل وحقن {inj_count} ملف بنجاح!\nالملفات جاهزة للاستيراد في TBC دون أخطاء."))
            else:
                self.log_monitor("❌ لم يتم العثور على مجلد RINEX_CONVERTED.", "error")
        except Exception as e:
            self.log_monitor(f"خطأ: {str(e)}", "error")
        finally:
            try:
                import pythoncom
                pythoncom.CoUninitialize()
            except: pass
            self.app.after(0, lambda: self.btn_convert.configure(state="normal"))
            self.app.after(0, lambda: self.btn_skip.configure(state="disabled"))