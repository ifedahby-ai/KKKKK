import os
import shutil
import re
import threading
import tkinter as tk
from tkinter import filedialog, messagebox
import customtkinter as ctk
import openpyxl
from config import *

class DistributorTool:
    def __init__(self, app):
        self.app = app
        self.excel_path_var = ctk.StringVar()
        self.source_dir_var = ctk.StringVar()
        self.dest_dir_var = ctk.StringVar()
        self.status_var = ctk.StringVar(value="جاهز لبدء التوزيع...")

    def build_ui(self, parent_frame):
        paths_frame = ctk.CTkFrame(parent_frame, fg_color=PANEL_COLOR, corner_radius=15)
        paths_frame.pack(fill="x", padx=15, pady=15)
        
        row1 = ctk.CTkFrame(paths_frame, fg_color="transparent"); row1.pack(fill="x", pady=5, padx=10)
        ctk.CTkButton(row1, text="1. اختر ملف Excel", font=("Segoe UI", 12, "bold"), fg_color="#10B981", width=150, command=self.pick_excel).pack(side="left", padx=5)
        ctk.CTkEntry(row1, textvariable=self.excel_path_var, state="readonly", font=("Segoe UI", 12)).pack(side="left", fill="x", expand=True, padx=5)

        row2 = ctk.CTkFrame(paths_frame, fg_color="transparent"); row2.pack(fill="x", pady=5, padx=10)
        ctk.CTkButton(row2, text="2. اختر مجلد (SZ)", font=("Segoe UI", 12, "bold"), fg_color="#3B82F6", width=150, command=self.pick_source).pack(side="left", padx=5)
        ctk.CTkEntry(row2, textvariable=self.source_dir_var, state="readonly", font=("Segoe UI", 12)).pack(side="left", fill="x", expand=True, padx=5)

        row3 = ctk.CTkFrame(paths_frame, fg_color="transparent"); row3.pack(fill="x", pady=5, padx=10)
        ctk.CTkButton(row3, text="3. مجلد الدواوير", font=("Segoe UI", 12, "bold"), fg_color="#8B5CF6", width=150, command=self.pick_dest).pack(side="left", padx=5)
        ctk.CTkEntry(row3, textvariable=self.dest_dir_var, state="readonly", font=("Segoe UI", 12)).pack(side="left", fill="x", expand=True, padx=5)

        self.start_btn = ctk.CTkButton(paths_frame, text="🚀 بدء التوزيع الآلي", font=("Segoe UI", 14, "bold"), fg_color="#E74C3C", height=45, command=self.start_distribution)
        self.start_btn.pack(fill="x", padx=15, pady=15)

        bottom_frame = ctk.CTkFrame(parent_frame, fg_color="transparent")
        bottom_frame.pack(fill="x", padx=15, pady=5)
        ctk.CTkLabel(bottom_frame, textvariable=self.status_var, font=('Segoe UI', 12, 'bold')).pack(anchor="w")
        self.progress = ctk.CTkProgressBar(bottom_frame, progress_color="#F59E0B"); self.progress.pack(fill="x", pady=5); self.progress.set(0)

        self.log_area = self.app.setup_log_widget(ctk.CTkFrame(parent_frame, fg_color=PANEL_COLOR, corner_radius=15))
        self.log_area.master.pack(fill="both", expand=True, padx=15, pady=5)

    def pick_excel(self):
        if path := filedialog.askopenfilename(filetypes=[("Excel files", "*.xlsx")]): self.excel_path_var.set(path)

    def pick_source(self):
        if path := filedialog.askdirectory(): self.source_dir_var.set(path)

    def pick_dest(self):
        if path := filedialog.askdirectory(): self.dest_dir_var.set(path)

    def log(self, message, tag="info"): self.app.safe_log(self.log_area, message, tag)

    def start_distribution(self):
        if not all([self.excel_path_var.get(), self.source_dir_var.get(), self.dest_dir_var.get()]): return messagebox.showwarning("تنبيه", "حدد جميع المسارات!")
        self.start_btn.configure(state="disabled"); self.log_area.delete("1.0", tk.END)
        threading.Thread(target=self.execute_distribution, args=(self.excel_path_var.get(), self.source_dir_var.get(), self.dest_dir_var.get()), daemon=True).start()

    def execute_distribution(self, excel_path, source_dir, destination_root):
        try:
            wb = openpyxl.load_workbook(excel_path, data_only=True)
            sheet = wb.active; headers = [cell.value for cell in sheet[1]]
            found_count, missing_count, total_cols = 0, 0, len(headers)

            for col_idx, douar_name in enumerate(headers, start=1):
                self.app.after(0, lambda v=col_idx, t=total_cols: self.progress.set(v / t))
                if not douar_name or 'SZ1' in str(douar_name) or 'Unnamed' in str(douar_name): continue
                douar_name_clean = str(douar_name).strip()
                target_douar_path = os.path.join(destination_root, douar_name_clean)
                self.app.after(0, lambda d=douar_name_clean: self.status_var.set(f"جاري معالجة دوار: {d}"))

                for row_idx in range(2, sheet.max_row + 1):
                    if plle_value := sheet.cell(row=row_idx, column=col_idx).value:
                        if match := re.search(r'\d+', str(plle_value).strip()):
                            folder_name_on_disk = f"P{match.group()}"
                            source_plle_path = os.path.join(source_dir, folder_name_on_disk)
                            if os.path.exists(source_plle_path):
                                os.makedirs(target_douar_path, exist_ok=True)
                                try:
                                    shutil.move(source_plle_path, os.path.join(target_douar_path, folder_name_on_disk))
                                    self.log(f"✅ تم نقل: {folder_name_on_disk} ---> إلى {douar_name_clean}", "success"); found_count += 1
                                except Exception as e: self.log(f"⚠️ خطأ نقل {folder_name_on_disk}: {e}", "error")
                            else: self.log(f"❌ لم يتم العثور على: '{folder_name_on_disk}'", "error"); missing_count += 1
                                
            self.log(f"\n🎉 النتيجة: ✅ {found_count} منقول | ❌ {missing_count} مفقود", "info")
            self.app.after(0, lambda: self.status_var.set("✅ تمت العملية بنجاح!"))
        except Exception as e: self.log(f"❌ خطأ: {str(e)}", "error")
        finally: self.app.after(0, lambda: self.start_btn.configure(state="normal"))