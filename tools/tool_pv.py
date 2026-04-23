import os
import re
import shutil
import time
import threading
import tkinter as tk
from tkinter import filedialog, messagebox
import customtkinter as ctk
import fitz  # PyMuPDF
import win32com.client 
import pythoncom 
from config import *

class PvTool:
    def __init__(self, app):
        self.app = app
        self.pv_chemin_parent = ""
        self.var_convert = ctk.BooleanVar(value=True)
        self.var_merge = ctk.BooleanVar(value=True)
        self.var_sort = ctk.BooleanVar(value=True)
        self.var_clean = ctk.BooleanVar(value=True) # 🚀 الخيار الرابع: التطهير

    def build_ui(self, parent_frame):
        c_pv = ctk.CTkFrame(parent_frame, fg_color=PANEL_COLOR, corner_radius=15)
        c_pv.pack(fill="x", pady=5)
        self.btn_pv_select = ctk.CTkButton(c_pv, text="📂 تحديد مستودع محاضر التحديد (PV)", height=50, font=("Segoe UI", 16, "bold"), fg_color=THEMES["pv"]["color"], command=self.pv_pick_source)
        self.btn_pv_select.pack(pady=15, padx=20, fill="x")

        opts_pv = ctk.CTkFrame(parent_frame, fg_color=PANEL_COLOR, corner_radius=15)
        opts_pv.pack(fill="x", pady=5)
        
        # 🚀 ترتيب الخيارات الأربعة بشكل متناسق
        row1 = ctk.CTkFrame(opts_pv, fg_color="transparent")
        row1.pack(fill="x", pady=5)
        ctk.CTkCheckBox(row1, text="1. تحويل رقمي للمستندات (Word -> PDF)", variable=self.var_convert, font=("Segoe UI", 14, "bold")).pack(side="right", expand=True, pady=10)
        ctk.CTkCheckBox(row1, text="2. دمج وتوحيد الملحقات الجغرافية (A3/A4)", variable=self.var_merge, font=("Segoe UI", 14, "bold")).pack(side="right", expand=True, pady=10)
        
        row2 = ctk.CTkFrame(opts_pv, fg_color="transparent")
        row2.pack(fill="x", pady=5)
        ctk.CTkCheckBox(row2, text="3. المعالجة الذكية والترتيب الآلي (Regex)", variable=self.var_sort, font=("Segoe UI", 14, "bold")).pack(side="right", expand=True, pady=10)
        ctk.CTkCheckBox(row2, text="4. عزل وتطهير الملفات والمجلدات الدخيلة 🧹", variable=self.var_clean, font=("Segoe UI", 14, "bold")).pack(side="right", expand=True, pady=10)

        self.btn_pv_start = ctk.CTkButton(parent_frame, text="🚀 تنفيذ المعالجة الشاملة للمحاضر", height=55, font=("Segoe UI", 18, "bold"), fg_color=SUCCESS_COLOR, command=lambda: threading.Thread(target=self.pv_start_process, daemon=True).start())
        self.btn_pv_start.pack(pady=10, fill="x")
        
        self.log_area_pv = self.app.setup_log_widget(ctk.CTkFrame(parent_frame, fg_color=PANEL_COLOR, corner_radius=15))
        self.log_area_pv.master.pack(fill="both", expand=True, pady=5)

    def pv_pick_source(self):
        if folder := filedialog.askdirectory(title="اختر مجلد المحاضر (PV)"): 
            self.pv_chemin_parent = folder
            self.app.safe_log(self.log_area_pv, f"📂 المسار المعتمد: {folder}", "info")

    def pv_start_process(self):
        if not self.pv_chemin_parent:
            self.app.after(0, lambda: messagebox.showwarning("تنبيه", "حدد مسار المجلد أولاً."))
            return
            
        do_convert = self.var_convert.get()
        do_merge = self.var_merge.get()
        do_sort = self.var_sort.get()
        do_clean = self.var_clean.get()
        
        if not any([do_convert, do_merge, do_sort, do_clean]):
            self.app.after(0, lambda: messagebox.showwarning("توجيه النظام", "يرجى تفعيل خيار واحد على الأقل للمتابعة."))
            return

        self.app.after(0, lambda: self.btn_pv_start.configure(state="disabled"))
        self.app.after(0, lambda: self.log_area_pv.delete("1.0", "end"))
        pythoncom.CoInitialize()
        error_count = 0
        
        # 🚀 تنشيط محرك التراجع لحماية كل هذه الخطوات
        self.app.hist_mgr.start_batch("معالجة محاضر التحديد PV والتطهير")

        if do_convert:
            self.app.safe_log(self.log_area_pv, "\n=== بدء التحويل الرقمي (Word -> PDF) ===", "info")
            word = None
            try:
                word = win32com.client.DispatchEx("Word.Application")
                try: word.Visible = False
                except: pass
                for root_dir, dirs, files in os.walk(self.pv_chemin_parent):
                    for filename in [f for f in files if f.lower().endswith((".doc", ".docx"))]:
                        file_path = os.path.abspath(os.path.join(root_dir, filename))
                        pdf_path = os.path.abspath(os.path.join(root_dir, os.path.splitext(filename)[0] + ".pdf"))
                        if not os.path.exists(pdf_path):
                            try:
                                self.app.hist_mgr.record_before(pdf_path)
                                doc = word.Documents.Open(file_path)
                                for section in doc.Sections:
                                    if "-A3" in filename.upper(): section.PageSetup.PaperSize = 8 
                                    elif "-A4" in filename.upper(): section.PageSetup.PaperSize = 7 
                                doc.ExportAsFixedFormat(pdf_path, 17, OptimizeFor=0)
                                doc.Close(False)
                                self.app.hist_mgr.record_after(pdf_path)
                                self.app.safe_log(self.log_area_pv, f"  ✅ تمت رقمنة المستند: {os.path.basename(pdf_path)}", "success")
                            except Exception as e: 
                                error_count += 1
                                self.app.safe_log(self.log_area_pv, f"  ❌ فشل تحويل: {filename}", "error")
            except Exception as e: 
                error_count += 1
            finally:
                if word: 
                    try: word.Quit()
                    except: pass

        if do_merge:
            self.app.safe_log(self.log_area_pv, "\n=== بدء عملية الدمج (A3/A4) ===", "info")
            for root_dir, dirs, files in os.walk(self.pv_chemin_parent):
                pdf_files = [f for f in files if f.lower().endswith('.pdf')]
                parrels_groups = {}
                for file in pdf_files:
                    base_name = re.sub(r'(?i)-A3\.pdf|-A4\.pdf|\.pdf', '', file)
                    if file.lower() == f"{base_name.lower()}.pdf": continue 
                    if "-A3" in file.upper() or "-A4" in file.upper():
                        if base_name not in parrels_groups: parrels_groups[base_name] = []
                        parrels_groups[base_name].append(file)

                for base_name, group_files in parrels_groups.items():
                    if len(group_files) > 1:
                        group_files.sort(reverse=True) 
                        final_pdf_path = os.path.join(root_dir, f"{base_name}.pdf")
                        try:
                            self.app.hist_mgr.record_before(final_pdf_path)
                            merged_doc = fitz.open()
                            for file in group_files:
                                with fitz.open(os.path.join(root_dir, file)) as sub_doc: 
                                    merged_doc.insert_pdf(sub_doc)
                            merged_doc.save(final_pdf_path, deflate=False)
                            merged_doc.close()
                            self.app.hist_mgr.record_after(final_pdf_path)
                            self.app.safe_log(self.log_area_pv, f"  ✅ تم استخراج الملف الموحد -> {base_name}.pdf", "success")
                        except Exception as e: 
                            error_count += 1
                            self.app.safe_log(self.log_area_pv, f"  ❌ فشل دمج: {base_name}", "error")

        if do_sort:
            self.app.safe_log(self.log_area_pv, "\n=== الفرز الذكي والترتيب الآلي (PV) ===", "info")
            for root_dir, dirs, files in os.walk(self.pv_chemin_parent):
                for filename in files:
                    file_path = os.path.join(root_dir, filename)
                    if filename.lower().endswith('.pdf') and 'MINUTE-PV' in filename.upper() and '-A3' not in filename.upper() and '-A4' not in filename.upper():
                        try:
                            doc = fitz.open(file_path)
                            valid_pages = []
                            for i, page in enumerate(doc):
                                text = page.get_text().upper()
                                if text and len(text.strip()) > 5:
                                    weight = 100 
                                    if re.search(r"PROC[EÉÈ]S.*BORNAGE", text): 
                                        weight = 10
                                        self.app.safe_log(self.log_area_pv, f"    📄 اللوحة {i+1} -> [الغلاف الرئيسي]", "success")
                                    elif re.search(r"REP[EÉÈ]RAGE|RIVERAINS", text):
                                        match = re.search(r"PAGE[^\d]*(\d+)", text)
                                        if match: 
                                            weight = 20 + int(match.group(1))
                                            self.app.safe_log(self.log_area_pv, f"    📄 اللوحة {i+1} -> [جدول التحديد - ص {int(match.group(1))}]", "success")
                                        else: 
                                            weight = 29
                                            self.app.safe_log(self.log_area_pv, f"    📄 اللوحة {i+1} -> [جدول التحديد الإضافي]", "success")
                                    elif re.search(r"CONTENANCE|DROITS R[EÉÈ]ELS", text): 
                                        weight = 80
                                        self.app.safe_log(self.log_area_pv, f"    📄 اللوحة {i+1} -> [بيانات الحقوق والمساحة]", "success")
                                    elif re.search(r"OPPOSITION|REVENDICATION|D[EÉÈ]L[EÉÈ]GU[EÉÈ]", text): 
                                        weight = 90
                                        self.app.safe_log(self.log_area_pv, f"    📄 اللوحة {i+1} -> [ملحق التوقيعات]", "success")
                                    valid_pages.append((weight, i))
                                else:
                                    self.app.safe_log(self.log_area_pv, f"    🗑️ استبعاد اللوحة {i+1} (غياب المعطيات / تنظيف).", "warning")

                            if valid_pages:
                                valid_pages.sort(key=lambda x: (x[0], x[1]))
                                new_order = [p[1] for p in valid_pages]
                                doc.select(new_order)
                                new_filename = filename.upper().replace("-AQUISSEMENT", "").replace("AQUISSEMENT", "").replace(".PDF", ".pdf")
                                new_file_path = os.path.join(root_dir, new_filename)
                                
                                self.app.backup_file(file_path)
                                self.app.hist_mgr.record_before(file_path)
                                if file_path != new_file_path:
                                    self.app.hist_mgr.record_before(new_file_path)
                                
                                temp_path = file_path + ".tmp"
                                doc.save(temp_path, deflate=False)
                                doc.close()
                                os.replace(temp_path, new_file_path)
                                
                                if file_path != new_file_path and os.path.exists(file_path): 
                                    os.remove(file_path)
                                
                                self.app.hist_mgr.record_after(new_file_path)
                                self.app.safe_log(self.log_area_pv, f"  ✅ تمت إعادة الهيكلة -> {new_filename}", "success")
                            else: 
                                doc.close()
                        except Exception as e: 
                            error_count += 1
                            self.app.safe_log(self.log_area_pv, f"  ❌ خطأ في فرز: {filename}", "error")

        # 🚀 الخطوة الرابعة: التطهير الشامل (حذف الملفات والمجلدات الدخيلة)
        if do_clean:
            self.app.safe_log(self.log_area_pv, "\n=== 🧹 بدء التطهير وعزل الملفات الدخيلة ===", "info")
            suffixes_requis = ["MINUTE-PV.pdf", "PHOTO-A4.pdf", "PLAN.dxf", "PLAN.PDF", "ST284.pdf", "TAB-A.pdf", "ZN2.pdf"]
            
            def is_file_allowed(filename, has_final_pv):
                name_lower = filename.lower()
                for req in suffixes_requis:
                    if req.lower() == "zn2.pdf" and "zn" in name_lower and name_lower.endswith(".pdf"): return True
                    elif name_lower.endswith(req.lower()): return True
                
                # يُسمح بملفات الوورد فقط إذا لم يكن محضر الـ PV النهائي جاهزاً بعد
                if not has_final_pv and ("minute-pv" in name_lower or name_lower.endswith((".doc", ".docx"))): return True
                return False

            subfolders = [os.path.join(self.pv_chemin_parent, d) for d in os.listdir(self.pv_chemin_parent) if os.path.isdir(os.path.join(self.pv_chemin_parent, d))]
            if not subfolders: subfolders = [self.pv_chemin_parent]

            for dossier in subfolders:
                if dossier == TRASH_DIR or dossier == BACKUP_DIR: continue
                try:
                    fichiers = os.listdir(dossier)
                    has_final_pv = any(f.lower().endswith("minute-pv.pdf") for f in fichiers if os.path.isfile(os.path.join(dossier, f)))
                    
                    for item in fichiers:
                        item_path = os.path.join(dossier, item)
                        if os.path.isdir(item_path) or not is_file_allowed(item, has_final_pv):
                            try: 
                                is_dir = os.path.isdir(item_path)
                                if not is_dir: self.app.hist_mgr.record_before(item_path)
                                shutil.move(item_path, os.path.join(TRASH_DIR, f"{item}_{int(time.time())}"))
                                if not is_dir: self.app.hist_mgr.record_after(item_path)
                                
                                tipo = "مجلد" if is_dir else "ملف"
                                self.app.safe_log(self.log_area_pv, f"    🗑️ تم ترحيل {tipo} دخيل: {item}", "warning")
                            except Exception as e: 
                                self.app.safe_log(self.log_area_pv, f"    ❌ خطأ أثناء ترحيل {item}: {e}", "error")
                except Exception as e:
                    self.app.safe_log(self.log_area_pv, f"  ❌ خطأ في فحص المجلد {dossier}: {e}", "error")
                    
            self.app.safe_log(self.log_area_pv, "  ✅ اكتملت عملية التطهير بنجاح.", "success")

        pythoncom.CoUninitialize()
        
        # 🚀 تنشيط أزرار التراجع (Ctrl+Z) في الواجهة الرئيسية بعد الانتهاء
        self.app.hist_mgr.commit_batch(lambda: self.app.after(0, self.app.update_history_buttons))
        
        self.app.safe_log(self.log_area_pv, "\n🎉 اكتملت العملية الشاملة (يمكنك التراجع إن أردت).", "success")
        self.app.after(0, lambda: self.btn_pv_start.configure(state="normal"))