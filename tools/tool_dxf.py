import os
import json
import subprocess
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox
from pathlib import Path
import customtkinter as ctk

try:
    import fitz  # PyMuPDF
    HAS_FITZ = True
except ImportError:
    HAS_FITZ = False

CONFIG_FILE = "ancfcc_config.json"

class DxfTool:
    def __init__(self, app):
        self.app = app
        self.config = self.load_config()
        self.dxf_folder_var = tk.StringVar(value="لم يتم تحديد المجلد الأم بعد...")
        
        default_path_x86 = r"C:\Program Files (x86)\Acme CAD Converter\AcmeCADConverter.exe"
        default_path_x64 = r"C:\Program Files\Acme CAD Converter\AcmeCADConverter.exe"
        
        saved_path = self.config.get("acme_path", "")
        if saved_path and os.path.exists(saved_path): self.acme_cad_path = saved_path
        elif os.path.exists(default_path_x86): self.acme_cad_path = default_path_x86
        elif os.path.exists(default_path_x64): self.acme_cad_path = default_path_x64
        else: self.acme_cad_path = ""

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, 'r', encoding='utf-8') as f: return json.load(f)
            except: pass
        return {}
        
    def save_config(self):
        try:
            with open(CONFIG_FILE, 'w', encoding='utf-8') as f: json.dump(self.config, f, ensure_ascii=False, indent=4)
        except: pass

    def build_ui(self, parent_frame):
        dxf_opts = ctk.CTkFrame(parent_frame, fg_color="#1E293B", corner_radius=15)
        dxf_opts.pack(fill="x", padx=15, pady=(10, 5))
        ctk.CTkLabel(dxf_opts, text="🛡️ نظام المعالجة الصامتة + التقطيع الليزري", font=("Segoe UI", 14, "bold"), text_color="#3B82F6").pack(side="right", padx=20, pady=15)
        ctk.CTkButton(dxf_opts, text="⚙️ مسار المحرك", font=("Segoe UI", 12), fg_color="transparent", border_width=1, command=self.dxf_pick_acme).pack(side="left", padx=20)
        
        control_frame = ctk.CTkFrame(parent_frame, fg_color="transparent")
        control_frame.pack(fill="x", padx=15, pady=5)
        
        ctk.CTkEntry(control_frame, textvariable=self.dxf_folder_var, state='readonly', font=('Segoe UI', 12)).pack(side="right", fill="x", expand=True, padx=(10, 0))
        # استدعاء مباشر وسلس لاختيار المجلد
        ctk.CTkButton(control_frame, text="📂 تحديد المجلد", fg_color="#8B5CF6", width=140, command=self.pick_dxf_folder).pack(side="right", padx=5)
        
        self.btn_silent_start = ctk.CTkButton(control_frame, text="⚡ بدء التحويل والتقطيع", height=45, font=("Segoe UI", 14, "bold"), fg_color="#F59E0B", command=self.start_silent_process)
        self.btn_silent_start.pack(side="left", padx=5)

        work_frame = ctk.CTkFrame(parent_frame, fg_color="#1E293B", corner_radius=15)
        work_frame.pack(fill="both", expand=True, padx=15, pady=(5, 10))
        
        ctk.CTkLabel(work_frame, text="شاشة المراقبة المباشرة للعمليات", font=("Segoe UI", 16, "bold"), text_color="#10B981").pack(pady=(15, 5))
        
        self.monitor_area = ctk.CTkTextbox(work_frame, font=("Consolas", 12), fg_color="#0F172A", text_color="#10B981", wrap="none")
        self.monitor_area.pack(fill="both", expand=True, padx=20, pady=10)

    def log_monitor(self, message, msg_type="info"):
        timestamp = time.strftime("%H:%M:%S")
        prefix = ">> " if msg_type == "info" else "❌ " if msg_type == "error" else "✅ "
        self.app.after(0, lambda: self.monitor_area.insert("end", f"[{timestamp}] {prefix}{message}\n"))
        self.app.after(0, lambda: self.monitor_area.see("end"))

    def dxf_pick_acme(self):
        file = filedialog.askopenfilename(filetypes=[("Executable", "*.exe")], title="تحديد مسار برنامج Acme CAD")
        if file:
            self.acme_cad_path = file
            self.config["acme_path"] = file
            self.save_config()
            self.log_monitor("تم تحديث مسار المحرك بنجاح.", "success")

    def pick_dxf_folder(self):
        # فتح مباشر بدون تأخير لمنع التشنج
        folder = filedialog.askdirectory(title="اختر المجلد الأم للخرائط")
        if folder:
            self.dxf_folder_var.set(folder)
            self.log_monitor(f"تم اعتماد المجلد: {folder}")

    def start_silent_process(self):
        folder = self.dxf_folder_var.get()
        if "لم يتم تحديد" in folder: return messagebox.showwarning("تنبيه", "المرجو تحديد المجلد الأم أولاً.")
        self.monitor_area.delete("1.0", "end")
        self.btn_silent_start.configure(state="disabled")
        threading.Thread(target=self._execute_silent_process, args=(folder,), daemon=True).start()

    def _execute_silent_process(self, folder):
        try:
            self.log_monitor("جاري البحث الشامل عن ملفات الهندسة...")
            files = list(Path(folder).rglob("*.dxf")) + list(Path(folder).rglob("*.dwg"))
            
            if not files:
                self.log_monitor("❌ لم يتم العثور على أي ملفات.", "error")
                return

            self.log_monitor(f"🎯 تم العثور على ({len(files)}) ملفات. بدء التحويل الصامت...")
            succ = 0
            
            for idx, file_path in enumerate(files, 1):
                try:
                    relative_path = file_path.relative_to(folder)
                    self.log_monitor(f"مرحلة {idx}/{len(files)}: معالجة [{relative_path}]")
                    
                    cmd = f'"{self.acme_cad_path}" /r /e /f 104 "{str(file_path)}"'
                    start_time = time.time()
                    process = subprocess.Popen(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=0x08000000)
                    
                    while process.poll() is None:
                        time.sleep(0.5)
                        if (time.time() - start_time) > 120:
                            process.terminate()
                            subprocess.run("taskkill /F /IM AcmeCADConverter.exe", shell=True, capture_output=True)
                            break
                    
                    out_pdf = file_path.with_suffix('.pdf')
                    if out_pdf.exists():
                        if HAS_FITZ:
                            try:
                                doc = fitz.open(str(out_pdf))
                                page = doc[0]
                                rects = []
                                for d in page.get_drawings(): rects.append(d["rect"])
                                for t in page.get_text("blocks"): rects.append(fitz.Rect(t[:4]))
                                if rects:
                                    u_rect = rects[0]
                                    for r in rects[1:]: u_rect |= r
                                    u_rect += fitz.Rect(-1, -1, 1, 1)
                                    page.set_cropbox(u_rect)
                                    tmp_pdf = str(out_pdf) + ".tmp"
                                    doc.save(tmp_pdf)
                                    doc.close()
                                    os.replace(tmp_pdf, str(out_pdf))
                                else:
                                    doc.close()
                            except: pass
                        succ += 1
                        self.log_monitor("   ✅ تمت المعالجة بنجاح.", "success")
                    else:
                        self.log_monitor("   ❌ فشل في المحرك.", "error")
                        
                except Exception as loop_e:
                    pass

            self.log_monitor("="*40)
            self.log_monitor(f"🏁 اكتملت العملية بنجاح.", "success")
            
        except Exception as e:
            self.log_monitor(f"خطأ غير متوقع: {str(e)}", "error")
        finally:
            self.app.after(0, lambda: self.btn_silent_start.configure(state="normal"))
            subprocess.run("taskkill /F /IM AcmeCADConverter.exe", shell=True, capture_output=True)