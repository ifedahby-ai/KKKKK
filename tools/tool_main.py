import os
import shutil
import time
import threading
import re
import fitz
import pytesseract
from PIL import Image
import tkinter as tk
from tkinter import filedialog, messagebox
import customtkinter as ctk
from config import *

pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'

class MainTool:
    def __init__(self, app):
        self.app = app
        self.chemin_parent = ""
        self.suffixes_requis = ["MINUTE-PV.pdf", "PHOTO-A4.pdf", "PLAN.dxf", "PLAN.PDF", "ST284.pdf", "TAB-A.pdf", "ZN2.pdf"]
        self.global_missing_dict = {} 
        self.numbers_str = ""
        self.parent_frame = None

    def build_ui(self, parent_frame):
        self.parent_frame = parent_frame
        self.show_main_view()

    def show_main_view(self):
        for w in self.parent_frame.winfo_children(): w.destroy()
        
        card1 = ctk.CTkFrame(self.parent_frame, fg_color=PANEL_COLOR, corner_radius=15)
        card1.pack(fill="x", pady=5)
        self.btn_select = ctk.CTkButton(card1, text="📂 تحديد مسار مشروع التحديد (المجلد الرئيسي)", height=50, font=("Segoe UI", 16, "bold"), fg_color=THEMES["main"]["color"], command=self.select_folder)
        self.btn_select.pack(pady=15, padx=20, fill="x")

        mid_f = ctk.CTkFrame(self.parent_frame, fg_color="transparent")
        mid_f.pack(fill="x", pady=5)
        
        self.tasks_card = ctk.CTkFrame(mid_f, fg_color=PANEL_COLOR, corner_radius=15)
        self.tasks_card.pack(side="right", fill="both", expand=True, padx=(10, 0))
        self.btn_task_clean = ctk.CTkButton(self.tasks_card, text="🧹 عزل وتطهير الملفات والمجلدات الدخيلة", height=40, font=("Segoe UI", 14, "bold"), fg_color="#334155", command=lambda: threading.Thread(target=self.task_clean_extras, daemon=True).start())
        self.btn_task_clean.grid(row=0, column=1, padx=10, pady=15, sticky="ew")
        self.btn_task_missing = ctk.CTkButton(self.tasks_card, text="🔎 فحص سلامة وتطابق الملفات", height=40, font=("Segoe UI", 14, "bold"), fg_color="#334155", command=lambda: threading.Thread(target=self.task_check_missing, daemon=True).start())
        self.btn_task_missing.grid(row=0, column=0, padx=10, pady=15, sticky="ew")
        self.btn_task_all = ctk.CTkButton(self.tasks_card, text="⚡ تنفيذ التدقيق والتطابق الشامل", height=50, font=("Segoe UI", 16, "bold"), fg_color=SUCCESS_COLOR, command=lambda: threading.Thread(target=self.process_all_tasks, daemon=True).start())
        self.btn_task_all.grid(row=1, column=0, columnspan=2, padx=10, pady=(0,15), sticky="ew")
        self.tasks_card.columnconfigure((0,1), weight=1)

        self.zip_card = ctk.CTkFrame(mid_f, fg_color=PANEL_COLOR, corner_radius=15)
        self.zip_card.pack(side="left", fill="y")
        self.btn_zip_tool = ctk.CTkButton(self.zip_card, text="التصدير كحزم ZIP 📦", height=45, font=("Segoe UI", 14, "bold"), fg_color="#475569", command=self.run_zip_tool)
        self.btn_zip_tool.pack(padx=20, pady=25)

        self.log_area_main = self.app.setup_log_widget(ctk.CTkFrame(self.parent_frame, fg_color=PANEL_COLOR, corner_radius=15))
        self.log_area_main.master.pack(fill="both", expand=True, pady=5)

    def select_folder(self):
        if folder := filedialog.askdirectory(): 
            self.chemin_parent = folder
            self.log_area_main.delete("1.0", "end")
            self.app.safe_log(self.log_area_main, f"📂 المسار: {self.chemin_parent}", "info")

    def run_zip_tool(self):
        parent_folder = filedialog.askdirectory()
        if not parent_folder: return
        self.btn_zip_tool.configure(text="⏳ جاري ضغط الحزم...")
        threading.Thread(target=self.execute_zip_tool, args=(parent_folder,), daemon=True).start()

    def execute_zip_tool(self, parent_folder):
        subfolders = [d for d in os.listdir(parent_folder) if os.path.isdir(os.path.join(parent_folder, d))]
        for folder in subfolders:
            folder_path = os.path.join(parent_folder, folder)
            try: 
                shutil.make_archive(base_name=folder_path, format='zip', root_dir=parent_folder, base_dir=folder)
                self.app.safe_log(self.log_area_main, f"تم إنشاء حزمة: {folder}.zip", "success")
            except: self.app.safe_log(self.log_area_main, f"فشل تصدير حزمة: {folder}", "error")
        self.app.after(0, lambda: self.btn_zip_tool.configure(text="التصدير كحزم ZIP 📦"))

    def get_all_subfolders(self):
        if not self.chemin_parent: return []
        subfolders = [os.path.join(self.chemin_parent, d) for d in os.listdir(self.chemin_parent) if os.path.isdir(os.path.join(self.chemin_parent, d))]
        return subfolders if subfolders else [self.chemin_parent]

    def is_file_allowed(self, filename, has_final_pv):
        name_lower = filename.lower()
        for req in self.suffixes_requis:
            if req.lower() == "zn2.pdf" and "zn" in name_lower and name_lower.endswith(".pdf"): return True
            elif name_lower.endswith(req.lower()): return True
        if not has_final_pv and ("minute-pv" in name_lower or name_lower.endswith((".doc", ".docx"))): return True
        return False

    def verifier_cachet_zn2(self, chemin_pdf):
        try:
            doc = fitz.open(chemin_pdf)
            found = False
            for page in doc:
                text = page.get_text().lower()
                if "soritopo" in text or "sarl" in text or "topographiques" in text:
                    found = True; break
                
                rect_bottom = fitz.Rect(0, page.rect.height * 0.50, page.rect.width, page.rect.height)
                pix = page.get_pixmap(clip=rect_bottom, dpi=200)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                
                ocr_text = pytesseract.image_to_string(img).lower()
                if "soritopo" in ocr_text or "sarl" in ocr_text or "topographiques" in ocr_text:
                    found = True; break
            doc.close()
            return found
        except Exception:
            return False

    def task_clean_extras(self):
        if not self.chemin_parent: return
        self.app.safe_log(self.log_area_main, "\n🧹 تهيئة عملية التطهير الصارم...", "info")
        self.app.hist_mgr.start_batch("تطهير المجلدات والملفات الدخيلة")
        for dossier in self.get_all_subfolders():
            if dossier == TRASH_DIR or dossier == BACKUP_DIR: continue
            fichiers = os.listdir(dossier)
            has_final_pv = any(f.lower().endswith("minute-pv.pdf") for f in fichiers if os.path.isfile(os.path.join(dossier, f)))
            for item in fichiers:
                item_path = os.path.join(dossier, item)
                if os.path.isdir(item_path) or not self.is_file_allowed(item, has_final_pv):
                    try: 
                        # 🚀 أخذنا النسخة الاحتياطية سواء كان ملف أو مجلد
                        self.app.hist_mgr.record_before(item_path)
                        shutil.move(item_path, os.path.join(TRASH_DIR, f"{item}_{int(time.time())}"))
                        self.app.hist_mgr.record_after(item_path)
                        
                        tipo = "مجلد" if os.path.isdir(item_path) else "ملف"
                        self.app.safe_log(self.log_area_main, f"🗑️ تم ترحيل {tipo} دخيل: {item}", "warning")
                    except Exception as e: 
                        self.app.safe_log(self.log_area_main, f"❌ خطأ أثناء ترحيل {item}: {e}", "error")
                        
        self.app.hist_mgr.commit_batch(lambda: self.app.after(0, self.app.update_history_buttons))
        self.app.safe_log(self.log_area_main, "✅ اكتملت عملية التطهير بنجاح.", "success")

    def task_check_missing(self):
        if not self.chemin_parent: return
        self.app.safe_log(self.log_area_main, "\n🔎 بدء الفحص الآلي الذكي (مع المطابقة الرقمية للملفات)...", "info")
        self.global_missing_dict.clear()
        
        for dossier in self.get_all_subfolders():
            if dossier == TRASH_DIR or dossier == BACKUP_DIR: continue
            fichiers = os.listdir(dossier)
            errs = []
            
            dossier_name = os.path.basename(dossier)
            d_nums = re.findall(r'\d+', dossier_name)
            d_num = d_nums[0] if d_nums else None

            for req in self.suffixes_requis:
                matching = [f for f in fichiers if (req.lower()=="zn2.pdf" and "zn" in f.lower() and f.lower().endswith(".pdf")) or (req.lower()!="zn2.pdf" and f.lower().endswith(req.lower()))]
                
                if not matching: 
                    if req.lower() == "zn2.pdf": errs.append("zn2.pdf (مفقود كلياً)")
                    else: errs.append(req.lower())
                else:
                    valid_match = False
                    for f in matching:
                        if d_num:
                            f_nums = re.findall(r'\d+', f)
                            if not f_nums or d_num in f_nums:
                                valid_match = True; break
                        else:
                            valid_match = True; break

                    if not valid_match:
                        errs.append(f"{req.lower()} (موجود لكن يحمل رقم مطلب آخر!)")
                        continue

                    if req.lower() == "zn2.pdf":
                        if not any(self.verifier_cachet_zn2(os.path.join(dossier, f)) for f in matching if not d_num or not re.findall(r'\d+', f) or d_num in re.findall(r'\d+', f)): 
                            errs.append("zn2.pdf (موجود لكن يحتاج ختم)")
                        
            if errs: self.global_missing_dict[dossier] = errs
            
        if self.global_missing_dict: 
            problem_folders = list(self.global_missing_dict.keys())
            numbers_only = [re.sub(r'[^\d]', '', os.path.basename(folder)) for folder in problem_folders if re.sub(r'[^\d]', '', os.path.basename(folder))]
            self.numbers_str = ", ".join(filter(None, numbers_only))
            self.app.safe_log(self.log_area_main, f"⚠️ تم العثور على نواقص أو ملفات دخيلة في الملفات ذات الأرقام:\n[ {self.numbers_str} ]", "error")
            self.app.after(0, self.build_view_global)
        else: 
            self.app.safe_log(self.log_area_main, "✅ مطابقة رقمية 100%: جميع متطلبات المحافظة مكتملة، مختومة، وتخص مجلداتها الصحيحة.", "success")

    def process_all_tasks(self):
        if not self.chemin_parent: return messagebox.showwarning("تنبيه", "المرجو تحديد المجلد أولاً.")
        self.app.hist_mgr.start_batch("العملية الشاملة")
        self.task_clean_extras()
        self.task_check_missing()

    def build_view_global(self):
        for w in self.parent_frame.winfo_children(): w.destroy()
        
        header = ctk.CTkLabel(self.parent_frame, text="⚠️ تقرير النظام: اكتشاف نواقص في ملفات المشروع", font=("Segoe UI", 24, "bold"), text_color=ERROR_COLOR)
        header.pack(pady=(0, 20), anchor="e")
        
        btn_frame = ctk.CTkFrame(self.parent_frame, fg_color="transparent")
        btn_frame.pack(pady=5, fill="x")
        ctk.CTkButton(btn_frame, text="⚡ استرداد ذكي من المخزن", fg_color=SUCCESS_COLOR, font=("Segoe UI", 14, "bold"), command=self.auto_distribute_global).pack(side="right", padx=5)
        ctk.CTkButton(btn_frame, text="🔏 ختم جماعي للنواقص", fg_color=THEMES["stamper"]["color"], font=("Segoe UI", 14, "bold"), command=self.batch_stamp_missing_zn2).pack(side="right", padx=5)
        ctk.CTkButton(btn_frame, text="📋 نسخ أرقام الملفات الناقصة", fg_color="#3B82F6", font=("Segoe UI", 14, "bold"), command=self.copy_missing_numbers).pack(side="left", padx=5)

        list_f = ctk.CTkScrollableFrame(self.parent_frame, fg_color="transparent")
        list_f.pack(pady=10, fill="both", expand=True)
        for d, m in list(self.global_missing_dict.items()):
            r = ctk.CTkFrame(list_f, fg_color=PANEL_COLOR, corner_radius=10); r.pack(fill="x", pady=5)
            btn_group = ctk.CTkFrame(r, fg_color="transparent"); btn_group.pack(side="left", padx=15, pady=15)
            ctk.CTkButton(btn_group, text="⚙️ فحص وتعديل", width=120, fg_color=THEMES["main"]["color"], command=lambda d=d: self.build_view_single(d)).pack(side="left", padx=5)
            ctk.CTkButton(btn_group, text="📂 فتح المجلد", width=100, fg_color="#475569", command=lambda path=d: self.open_folder_in_explorer(path)).pack(side="left", padx=5)
            ctk.CTkLabel(r, text=f"{os.path.basename(d)}\n{', '.join(m).upper()}", font=("Segoe UI", 14, "bold"), text_color=ERROR_COLOR, justify="right").pack(side="right", padx=15, pady=10)
            
        ctk.CTkButton(self.parent_frame, text="🔙 الرجوع لوحدة التدقيق الأساسية", fg_color="transparent", border_width=1, command=self.show_main_view).pack(pady=10)

    def auto_distribute_global(self):
        src = filedialog.askdirectory(title="توجيه النظام لمسار المخزن")
        if not src: return
        f_source = os.listdir(src); any_f = False
        copied_details = []
        
        self.app.hist_mgr.start_batch("استرداد ذكي للمتطلبات")
        for dossier in list(self.global_missing_dict.keys()):
            dossier_name = os.path.basename(dossier)
            d_nums = re.findall(r'\d+', dossier_name)
            d_num = d_nums[0] if d_nums else None

            for m in self.global_missing_dict[dossier][:]:
                base_m = m.split(" ")[0].lower() 
                best_match = None

                for f in f_source:
                    f_lower = f.lower()
                    is_type_match = (base_m == "zn2.pdf" and "zn" in f_lower and f_lower.endswith(".pdf")) or (base_m != "zn2.pdf" and f_lower.endswith(base_m))
                    
                    if is_type_match:
                        if d_num:
                            f_nums = re.findall(r'\d+', f)
                            if d_num in f_nums: 
                                best_match = f; break
                        else:
                            best_match = f; break

                if best_match:
                    dest = os.path.join(dossier, best_match)
                    self.app.hist_mgr.record_before(dest)
                    shutil.copy2(os.path.join(src, best_match), dest)
                    self.app.hist_mgr.record_after(dest)
                    self.global_missing_dict[dossier].remove(m)
                    any_f = True
                    copied_details.append(f"[{dossier_name}] ⬅️ {best_match}")

            if not self.global_missing_dict[dossier]: del self.global_missing_dict[dossier]
            
        self.app.hist_mgr.commit_batch(lambda: self.app.after(0, self.app.update_history_buttons))
        if any_f: 
            details_str = "\n".join(copied_details[:10])
            if len(copied_details) > 10: details_str += "\n... (والمزيد)"
            messagebox.showinfo("تقرير العملية", f"تم استرداد وتوزيع الوثائق بذكاء وتطابق تام للأرقام!\n\nالملفات التي تم جلبها:\n{details_str}")
            if self.global_missing_dict: self.build_view_global()
            else: self.show_main_view()
        else: messagebox.showwarning("تنبيه", "المخزن لا يحتوي على ملفات تطابق أرقام المجلدات الناقصة (لم يتم سحب ملفات عشوائية).")

    def batch_stamp_missing_zn2(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
        stamp_img = getattr(self.app, 'get_stamp_image', lambda: "")()
        if not stamp_img: return messagebox.showerror("خطأ", "صورة الختم غير موجودة بجوار ملف البرنامج.")

        targets, missing_completely = [], []
        for dossier, manquants in list(self.global_missing_dict.items()):
            if any("يحتاج ختم" in m for m in manquants):
                for f in os.listdir(dossier):
                    if "zn" in f.lower() and f.lower().endswith(".pdf"):
                        d_nums = re.findall(r'\d+', os.path.basename(dossier))
                        d_num = d_nums[0] if d_nums else None
                        f_nums = re.findall(r'\d+', f)
                        if not d_num or not f_nums or d_num in f_nums:
                            targets.append((os.path.join(dossier, f), dossier, f))
                            break
            elif any("مفقود كلياً" in m or "رقم مطلب آخر" in m for m in manquants):
                missing_completely.append(os.path.basename(dossier))
                
        if not targets:
            if missing_completely: messagebox.showwarning("تنبيه", f"هذه الملفات مفقودة كلياً ولا يمكن ختمها إلا بعد استردادها من المخزن:\n{', '.join(missing_completely)}")
            else: messagebox.showinfo("معلومة", "لا توجد ملفات تحتاج للختم.")
            return

        try: from tools.tool_stamper import InteractiveStampPicker
        except ImportError: return messagebox.showerror("خطأ", "أداة الختم مفقودة.")
            
        self.stamp_target_pdfs = targets
        self.stamp_img = stamp_img
        InteractiveStampPicker(self.app, targets[0][0], self.stamp_img, 150, 80, lambda x, y, w, h: threading.Thread(target=self.execute_batch_stamping, args=(x, y, w, h), daemon=True).start())

    def execute_batch_stamping(self, final_x, final_y, final_w, final_h):
        self.app.hist_mgr.start_batch("الختم الجماعي")
        succ = 0
        for src_path, dpath, _ in self.stamp_target_pdfs:
            self.app.hist_mgr.record_before(src_path)
            temp_path = src_path + ".tmp"
            try:
                doc = fitz.open(src_path)
                for page in doc: page.insert_image(fitz.Rect(final_x, final_y, final_x + final_w, final_y + final_h), filename=self.stamp_img)
                doc.save(temp_path, deflate=False); doc.close(); os.replace(temp_path, src_path)
                self.app.hist_mgr.record_after(src_path)
                succ += 1
                
                to_remove = [m for m in self.global_missing_dict.get(dpath, []) if "يحتاج ختم" in m]
                for m in to_remove: self.global_missing_dict[dpath].remove(m)
                if not self.global_missing_dict.get(dpath): del self.global_missing_dict[dpath]
            except: pass
            
        self.app.hist_mgr.commit_batch(lambda: self.app.after(0, self.app.update_history_buttons))
        self.app.safe_log(self.log_area_main, f"✅ تم ختم {succ} ملفات ZN بنجاح.", "success")
        self.app.after(0, lambda: self.build_view_global() if self.global_missing_dict else self.show_main_view())

    def build_view_single(self, dossier):
        for w in self.parent_frame.winfo_children(): w.destroy()
        
        header = ctk.CTkLabel(self.parent_frame, text=f"📂 نافذة الإصلاح اليدوي: {os.path.basename(dossier)}", font=("Segoe UI", 24, "bold"), text_color=WARNING_COLOR)
        header.pack(pady=(0, 20), anchor="e")
        
        ctk.CTkButton(self.parent_frame, text="📁 فتح مسار الملف في الويندوز", fg_color="#475569", command=lambda path=dossier: self.open_folder_in_explorer(path)).pack(pady=(0, 10))
        
        list_f = ctk.CTkScrollableFrame(self.parent_frame, fg_color="transparent")
        list_f.pack(pady=10, fill="both", expand=True)
        for m in self.global_missing_dict.get(dossier, []):
            r = ctk.CTkFrame(list_f, fg_color=PANEL_COLOR, corner_radius=10); r.pack(fill="x", pady=5)
            ctk.CTkButton(r, text="🔍 إدراج المستند المرجعي", fg_color=THEMES["main"]["color"], command=lambda d_path=dossier, m_file=m: self.remplace_manuel(d_path, m_file)).pack(side="left", padx=15, pady=15)
            ctk.CTkLabel(r, text=f"{m} 📄", font=("Segoe UI", 15, "bold"), text_color=ERROR_COLOR).pack(side="right", padx=15)
            
        ctk.CTkButton(self.parent_frame, text="🔙 الرجوع للتقرير الشامل", fg_color="transparent", border_width=1, command=self.build_view_global).pack(pady=10)

    def open_folder_in_explorer(self, folder_path):
        try: os.startfile(folder_path)
        except Exception as e: messagebox.showerror("خطأ", str(e))

    def copy_missing_numbers(self):
        if self.numbers_str:
            self.app.clipboard_clear(); self.app.clipboard_append(self.numbers_str); self.app.update()
            messagebox.showinfo("تأكيد", f"تم نسخ الأرقام بنجاح:\n\n{self.numbers_str}")
        else: messagebox.showwarning("تنبيه", "لا توجد أرقام لنسخها.")

    def remplace_manuel(self, d, m):
        path = filedialog.askopenfilename()
        if path:
            self.app.hist_mgr.start_batch("إدراج يدوي للملف")
            dest = os.path.join(d, os.path.basename(path))
            self.app.hist_mgr.record_before(dest)
            shutil.copy2(path, dest)
            self.app.hist_mgr.record_after(dest)
            
            self.global_missing_dict[d].remove(m)
            if not self.global_missing_dict[d]: del self.global_missing_dict[d]
            
            self.app.hist_mgr.commit_batch(lambda: self.app.after(0, self.app.update_history_buttons))
            
            if self.global_missing_dict.get(d): self.build_view_single(d)
            elif self.global_missing_dict: self.build_view_global()
            else: self.show_main_view()