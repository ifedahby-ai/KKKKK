import json
import os
import re
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk
from config import *

try:
    import fitz
except ImportError:
    fitz = None

from .arabic_filter import ArabicSmartFilter
from .dxf_engine import DXFEngine, ezdxf
from .pdf_engine import PDFEngine
from .sniper_manager import SniperRulesManager
from .word_excel_engine import WordExcelEngine, docx, openpyxl


class ReplacerTool:
    def __init__(self, app):
        self.app = app
        self.selection_mode = None
        self.folder_var = tk.StringVar(value="لم يتم تحديد مصدر بعد...")
        self.search_file_var = tk.StringVar()
        self.status_var = tk.StringVar(value="مستعد للبدء...")
        self.target_word_var = tk.StringVar()
        self.new_target_word_var = tk.StringVar()
        self.search_subfolders_var = tk.BooleanVar(value=True)
        self.word_pairs = {}

        self.filter_vars = {
            "MINUTE-PV": tk.BooleanVar(value=False),
            "PHOTO-A4": tk.BooleanVar(value=False),
            "PLAN": tk.BooleanVar(value=False),
            "ST284": tk.BooleanVar(value=False),
            "TAB-A": tk.BooleanVar(value=False),
            "ZN2": tk.BooleanVar(value=False),
            "DXF": tk.BooleanVar(value=False),
        }

        self.all_file_paths = {}
        self.learned_rules = self.load_learned_rules()
        self.is_running = False
        self.cancel_requested = False
        self.wait_event = threading.Event()
        self.user_decision = None

        self.arabic_filter = ArabicSmartFilter("C:/Windows/Fonts/arial.ttf")
        self.pdf_engine = PDFEngine(self, self.arabic_filter)
        self.word_excel_engine = WordExcelEngine(self)
        self.dxf_engine = DXFEngine(self)
        self.sniper_manager = SniperRulesManager(self.app)
        self.sniper_rules = self.sniper_manager.rules

    def build_ui(self, parent_frame):
        top_frame = ctk.CTkFrame(parent_frame, fg_color=PANEL_COLOR, corner_radius=15)
        top_frame.pack(fill="x", padx=15, pady=10)

        ctk.CTkEntry(top_frame, textvariable=self.folder_var, state="readonly", font=("Segoe UI", 12)).pack(fill="x", padx=10, pady=10)
        btn_frame = ctk.CTkFrame(top_frame, fg_color="transparent")
        btn_frame.pack(fill="x", padx=5, pady=5)
        ctk.CTkButton(btn_frame, text="📁 اختيار مجلد كامل", fg_color="#3498db", font=("Segoe UI", 12, "bold"), command=self.browse_folder).pack(side="left", padx=5)
        ctk.CTkButton(btn_frame, text="📄 اختيار ملفات محددة", fg_color="#9b59b6", font=("Segoe UI", 12, "bold"), command=self.browse_files).pack(side="left", padx=5)
        ctk.CTkCheckBox(btn_frame, text="بحث في المجلدات الفرعية", variable=self.search_subfolders_var, command=self.reload_files).pack(side="right", padx=10)

        filter_frame = ctk.CTkFrame(parent_frame, fg_color=PANEL_COLOR, corner_radius=15)
        filter_frame.pack(fill="x", padx=15, pady=5)
        col, row = 0, 0
        for name, var in self.filter_vars.items():
            ctk.CTkCheckBox(filter_frame, text=name, variable=var, command=self.apply_filters_to_listbox).grid(row=row, column=col, padx=20, pady=10, sticky="w")
            col += 1
            if col > 3:
                col, row = 0, row + 1

        mid_frame = ctk.CTkFrame(parent_frame, fg_color="transparent")
        mid_frame.pack(fill="both", expand=True, padx=15, pady=5)

        files_frame = ctk.CTkFrame(mid_frame, fg_color=PANEL_COLOR, corner_radius=15)
        files_frame.pack(side="right", fill="both", expand=True, padx=(5, 0))

        top_bar = ctk.CTkFrame(files_frame, fg_color="transparent")
        top_bar.pack(fill="x", padx=5, pady=5)
        ctk.CTkButton(top_bar, text="👁️ معاينة وقراءة النصوص (الماسح)", command=self.scan_sample_file, fg_color="#ff9f43", text_color="#1e272e", font=("Segoe UI", 12, "bold")).pack(side="left", padx=5)
        ctk.CTkEntry(top_bar, textvariable=self.search_file_var, font=("Segoe UI", 12), placeholder_text="بحث سريع...").pack(side="right", padx=5)
        self.search_file_var.trace("w", lambda *args: self.apply_filters_to_listbox())

        self.file_listbox = tk.Listbox(files_frame, selectmode=tk.EXTENDED, bg=BG_COLOR, fg=TEXT_COLOR, font=("Consolas", 11), borderwidth=0, exportselection=False)
        self.file_listbox.pack(fill="both", expand=True, padx=10, pady=5)

        target_frame = ctk.CTkFrame(mid_frame, fg_color=PANEL_COLOR, corner_radius=15)
        target_frame.pack(side="left", fill="both", expand=True, padx=(0, 5))
        ctk.CTkLabel(target_frame, text="بنك الأهداف (قديم ➔ جديد)", font=("Segoe UI", 12, "bold")).pack(pady=5)

        entry_box = ctk.CTkFrame(target_frame, fg_color="transparent")
        entry_box.pack(fill="x", padx=10)

        ctk.CTkEntry(entry_box, textvariable=self.target_word_var, placeholder_text="النص القديم").pack(side="right", fill="x", expand=True, padx=5)
        ctk.CTkEntry(entry_box, textvariable=self.new_target_word_var, placeholder_text="النص الجديد").pack(side="right", fill="x", expand=True, padx=5)
        ctk.CTkButton(entry_box, text="إضافة", fg_color="#0be881", text_color="black", width=60, command=self.add_to_bank).pack(side="right", padx=2)
        ctk.CTkButton(entry_box, text="مسح", fg_color="#ff3f34", text_color="white", width=60, command=self.remove_target_word).pack(side="right")

        self.words_listbox = tk.Listbox(target_frame, selectmode=tk.MULTIPLE, bg=BG_COLOR, fg=SUCCESS_COLOR, font=("Segoe UI", 13, "bold"), borderwidth=0, exportselection=False)
        self.words_listbox.pack(fill="both", expand=True, padx=10, pady=5)
        self.words_bank_listbox = self.words_listbox

        bot_frame = ctk.CTkFrame(parent_frame, fg_color=PANEL_COLOR, corner_radius=15)
        bot_frame.pack(fill="x", padx=15, pady=5)

        btn_row = ctk.CTkFrame(bot_frame, fg_color="transparent")
        btn_row.pack(fill="x", padx=10, pady=10)

        self.btn_clear_mem = ctk.CTkButton(btn_row, text="🧠 مسح ذاكرة الاستبدال", font=("Segoe UI", 13, "bold"), fg_color="#F59E0B", hover_color="#D97706", width=180, command=self.clear_learned_rules)
        self.btn_clear_mem.pack(side="left", padx=(0, 10))
        self.btn_undo_mgr = ctk.CTkButton(btn_row, text="↩️ مدير التراجعات (Undo)", font=("Segoe UI", 13, "bold"), fg_color="#6366f1", hover_color="#4f46e5", width=180, command=self.show_undo_manager)
        self.btn_undo_mgr.pack(side="left", padx=(0, 10))

        self.start_btn = ctk.CTkButton(btn_row, text="🚀 بدء عملية التبديل الشاملة الآلية", font=("Segoe UI", 15, "bold"), fg_color="#ff3f34", hover_color="#d63031", command=self.start_thread)
        self.start_btn.pack(side="right", fill="x", expand=True)
        self.btn_stop = ctk.CTkButton(btn_row, text="إيقاف الطوارئ 🛑", font=("Segoe UI", 14, "bold"), fg_color="#ef4444", hover_color="#dc2626", command=self.request_cancel, state="disabled")
        self.btn_stop.pack(side="left", padx=5)

        quick_fix_frame = ctk.CTkFrame(bot_frame, fg_color="transparent")
        quick_fix_frame.pack(fill="x", padx=10, pady=(0, 8))
        ctk.CTkLabel(quick_fix_frame, text="أدوات التصحيح السريع", font=("Segoe UI", 12, "bold")).pack(side="right", padx=5)
        ctk.CTkButton(
            quick_fix_frame,
            text="🎯 القنص السريع الشامل",
            font=("Segoe UI", 12, "bold"),
            fg_color="#2563eb",
            hover_color="#1d4ed8",
            command=self.start_oujda_quick_fix,
        ).pack(side="left", padx=5)
        ctk.CTkButton(quick_fix_frame, text="⚙️ إعدادات القناص", font=("Segoe UI", 12, "bold"), fg_color="#8e44ad", hover_color="#732d91", width=120, command=self.open_sniper_settings).pack(side="left", padx=5)

        self.progress_bar = ctk.CTkProgressBar(bot_frame, progress_color=SUCCESS_COLOR)
        self.progress_bar.pack(fill="x", padx=10, pady=5)
        self.progress_bar.set(0)

        if hasattr(self.app, "setup_log_widget"):
            self.log_text = self.app.setup_log_widget(bot_frame)
        else:
            self.log_text = ctk.CTkTextbox(bot_frame, height=100)
            self.log_text.pack(fill="x", padx=10, pady=10)

        self.load_saved_words()

    def load_learned_rules(self):
        if os.path.exists("learned_rules.json"):
            try:
                with open("learned_rules.json", "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def save_learned_rules(self):
        try:
            with open("learned_rules.json", "w", encoding="utf-8") as f:
                json.dump(self.learned_rules, f, ensure_ascii=False, indent=4)
        except Exception:
            pass

    def clear_learned_rules(self):
        if messagebox.askyesno("تأكيد", "هل تريد مسح الذاكرة الدائمة للبرنامج؟\n(البرنامج سينسى كل الكلمات التي بدّلتها مسبقاً وسيسألك عنها من جديد)"):
            self.learned_rules.clear()
            self.save_learned_rules()
            items = list(self.words_listbox.get(0, tk.END))
            selected = self.words_listbox.curselection()
            self.words_listbox.delete(0, tk.END)
            for i, item in enumerate(items):
                base = item.split(" ➔ ")[0].strip()
                self.words_listbox.insert(tk.END, base)
                if i in selected:
                    self.words_listbox.select_set(i)
            self.save_words_list()
            self.log("🧹 تم مسح ذاكرة الاستبدال وإعادة بنك الأهداف لحالته الأصلية.")

    def update_listbox_item(self, word):
        items = self.words_listbox.get(0, tk.END)
        for i, item in enumerate(items):
            base_word = item.split(" ➔ ")[0].strip()
            if base_word == word:
                rule = self.learned_rules.get(word)
                if rule and rule["action"] == "word":
                    new_text = f"{word} ➔ {rule['text']}"
                elif rule and rule["action"] == "skip":
                    new_text = f"{word} ➔ [تخطي]"
                else:
                    new_text = word

                was_selected = i in self.words_listbox.curselection()
                self.words_listbox.delete(i)
                self.words_listbox.insert(i, new_text)
                if was_selected:
                    self.words_listbox.select_set(i)
                break
        self.save_words_list()

    def fix_arabic_text(self, text):
        return self.arabic_filter.fix_arabic_text(text)

    def log(self, m):
        if hasattr(self.app, "safe_log"):
            self.app.safe_log(self.log_text, m, "info")
        else:
            self.log_text.insert("end", f">> {m}\n")
            self.log_text.see("end")

    def browse_folder(self):
        folder = filedialog.askdirectory(title="اختر المجلد الأم", mustexist=True)
        if folder:
            self.selection_mode = "folder"
            self.folder_var.set(folder)
            self.load_files_from_disk()

    def browse_files(self):
        files = filedialog.askopenfilenames(title="اختر الملفات التي تريد معالجتها", filetypes=[("Supported Files", "*.pdf *.docx *.xlsx *.dxf"), ("All files", "*.*")])
        if files:
            self.selection_mode = "files"
            self.folder_var.set(">> تم تحديد ملفات يدوياً <<")
            self.all_file_paths.clear()
            for f in files:
                self.all_file_paths[Path(f).name] = Path(f)
            self.apply_filters_to_listbox()

    def reload_files(self):
        self.load_files_from_disk() if self.selection_mode == "folder" else self.apply_filters_to_listbox()

    def load_files_from_disk(self):
        self.all_file_paths.clear()
        folder = self.folder_var.get()
        if not folder or not os.path.isdir(folder):
            return
        paths = Path(folder).rglob("*.*") if self.search_subfolders_var.get() else Path(folder).glob("*.*")
        for p in paths:
            if p.suffix.lower() in {".pdf", ".docx", ".xlsx", ".dxf"} and not p.name.startswith("~"):
                self.all_file_paths[p.name] = p
        self.apply_filters_to_listbox()

    def apply_filters_to_listbox(self):
        self.file_listbox.delete(0, tk.END)
        term = self.search_file_var.get().lower()
        filters = []
        for n, v in self.filter_vars.items():
            if v.get():
                if n == "DXF":
                    filters.append(".dxf")
                else:
                    filters.append(n.lower())

        count = 0
        for name in self.all_file_paths:
            match_filter = False
            if not filters:
                match_filter = True
            else:
                for f in filters:
                    if f == ".dxf" and name.lower().endswith(".dxf"):
                        match_filter = True
                        break
                    elif f != ".dxf" and f in name.lower():
                        match_filter = True
                        break

            if term in name.lower() and match_filter:
                self.file_listbox.insert(tk.END, name)
                count += 1
        self.status_var.set(f"الملفات المعروضة حالياً: {count}")

    def add_to_bank(self):
        old_text = self.target_word_var.get().strip()
        new_text = self.new_target_word_var.get().strip()
        if not old_text or not new_text:
            return messagebox.showwarning("تنبيه", "المرجو تحديد النص المراد استبداله والنص الجديد أولاً.")

        self.word_pairs[old_text] = new_text
        self.learned_rules[old_text] = {"action": "word", "text": new_text}
        self.save_learned_rules()
        self.target_word_var.set("")
        self.new_target_word_var.set("")

        self.words_bank_listbox.delete(0, tk.END)
        for old, new in self.word_pairs.items():
            self.words_bank_listbox.insert(tk.END, f"{old} -> {new}")
        self.save_words_list()

    def add_target_word(self):
        # Backward-compatible alias
        return self.add_to_bank()

    def remove_target_word(self):
        for i in reversed(self.words_bank_listbox.curselection()):
            item = self.words_bank_listbox.get(i)
            old = item.split(" -> ")[0].strip()
            if old in self.word_pairs:
                self.word_pairs.pop(old, None)
            self.words_bank_listbox.delete(i)
        self.save_words_list()

    def save_words_list(self):
        try:
            with open("saved_words.json", "w", encoding="utf-8") as f:
                json.dump(self.word_pairs, f, ensure_ascii=False)
        except Exception:
            pass

    def load_saved_words(self):
        if os.path.exists("saved_words.json"):
            try:
                with open("saved_words.json", "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        self.word_pairs = {str(k): str(v) for k, v in data.items()}
                    else:
                        # Migration from old list format
                        for w in data:
                            if "->" in w:
                                old, new = w.split("->", 1)
                                self.word_pairs[old.strip()] = new.strip()
                            elif "=" in w:
                                old, new = w.split("=", 1)
                                self.word_pairs[old.strip()] = new.strip()
                    for old, new in self.word_pairs.items():
                        self.words_bank_listbox.insert(tk.END, f"{old} -> {new}")
            except Exception:
                pass

    def ask_user_dialog(self, filename, target_word, context_text):
        dialog = tk.Toplevel(self.app)
        dialog.title("قرار التعديل 🧠")
        dialog.geometry("700x320")
        dialog.grab_set()
        dialog.attributes("-topmost", "true")
        dialog.protocol("WM_DELETE_WINDOW", lambda: self.resolve_dialog(dialog, "skip", ""))

        tk.Label(dialog, text=f"📄 تم العثور على الكلمة في: {filename}", font=("Segoe UI", 11, "bold")).pack(pady=5)
        tk.Label(dialog, text=f"🎯 الكلمة المراد تبديلها: {target_word}", fg="#ff3f34", font=("Segoe UI", 14, "bold")).pack()
        tk.Label(dialog, text=self.fix_arabic_text(context_text), bg="#fff200", font=("Segoe UI", 13, "bold"), wraplength=650, justify="center").pack(pady=10)

        frm = tk.Frame(dialog)
        frm.pack(fill=tk.BOTH, expand=True, padx=10)
        var = tk.StringVar()
        tk.Entry(frm, textvariable=var, font=("Segoe UI", 16, "bold"), width=35, justify="center").pack(pady=10)

        btns = tk.Frame(frm)
        btns.pack(pady=10)
        tk.Button(btns, text="✅ تطبيق التعديل وحفظه في الذاكرة للأبد", command=lambda: self.resolve_dialog(dialog, "word", var.get()), bg="#0be881", fg="#1e272e", width=40, font=("Segoe UI", 12, "bold")).pack(pady=5)
        tk.Button(dialog, text="⏭️ تخطي (لا تغيير)", command=lambda: self.resolve_dialog(dialog, "skip", ""), font=("Segoe UI", 10)).pack(pady=5)

    def resolve_dialog(self, dialog, action, text):
        self.user_decision = {"action": action, "text": text}
        dialog.destroy()
        self.wait_event.set()

    def request_cancel(self):
        if self.is_running:
            self.cancel_requested = True
            self.status_var.set("⚠️ جاري إيقاف العملية بأمان... المرجو الانتظار")
            self.btn_stop.configure(state="disabled")

    def start_thread(self):
        selected_file_indices = self.file_listbox.curselection()

        if not selected_file_indices:
            return messagebox.showwarning("تنبيه", "حدد الملفات من القائمة أولاً!")
        if not self.word_pairs:
            return messagebox.showwarning("تنبيه", "المرجو إضافة أهداف للبنك أولاً")

        selected_files = [self.file_listbox.get(i) for i in selected_file_indices]
        words_to_search = list(self.word_pairs.keys())
        for old, new in self.word_pairs.items():
            self.learned_rules[old] = {"action": "word", "text": new}
        self.save_learned_rules()

        if hasattr(self.app, "hist_mgr"):
            self.app.hist_mgr.start_batch("استبدال النصوص (الجراح)")

        self.is_running = True
        self.start_btn.configure(state="disabled")
        self.log_text.delete(1.0, tk.END)
        threading.Thread(target=self.process_files, args=(selected_files, words_to_search), daemon=True).start()

    def process_files(self, files, words):
        success_files = []
        perfect_files = []
        error_files = []
        total_modifications = 0

        self.cancel_requested = False
        self.app.after(0, lambda: self.btn_stop.configure(state="normal"))
        self.app.after(0, lambda: self.start_btn.configure(state="disabled"))
        try:
            for i, fn in enumerate(files):
                if self.cancel_requested:
                    self.log("🛑 تم إيقاف العملية بطلب من المستخدم!")
                    break
                fp = self.all_file_paths[fn]
                self.app.after(0, lambda v=i, m=fn: [self.progress_bar.set((v + 1) / len(files)), self.status_var.set(f"⏳ معالجة: {m}")])

                try:
                    ext_type = Path(fp).suffix.lower()
                    mod_count = 0
                    if ext_type == ".pdf":
                        mod_count = self.pdf_engine.process_pdf(fn, fp, words)
                    elif ext_type == ".docx":
                        mod_count = self.word_excel_engine.process_word(fn, fp, words)
                    elif ext_type == ".xlsx":
                        mod_count = self.word_excel_engine.process_excel(fn, fp, words)
                    elif ext_type == ".dxf":
                        mod_count = self.dxf_engine.process_dxf(fn, fp, words)

                    total_modifications += mod_count
                    if mod_count > 0:
                        success_files.append(fn)
                    else:
                        perfect_files.append(fn)

                except Exception as file_error:
                    error_files.append(fn)
                    self.log(f"❌ خطأ في معالجة الملف {fn}: {file_error}")

            self.log(f"\n🎉 انتهت العملية بنجاح. تم إجراء {total_modifications} تعديل في الملفات.")
        except Exception as e:
            self.log(f"❌ خطأ عام أوقف العملية: {e}")
        finally:
            self.app.after(0, lambda: self.btn_stop.configure(state="disabled"))
            self.app.after(0, lambda: self.finish_process_with_report(success_files, perfect_files, error_files, total_modifications))

    def start_oujda_quick_fix(self):
        selected_indices = self.file_listbox.curselection()
        if not selected_indices:
            return messagebox.showwarning("تنبيه", "حدد ملفات DXF من القائمة أولاً!")

        selected_names = [self.file_listbox.get(i) for i in selected_indices]
        dxf_files = [name for name in selected_names if str(self.all_file_paths.get(name, "")).lower().endswith(".dxf")]
        if not dxf_files:
            return messagebox.showwarning("تنبيه", "الرجاء تحديد ملفات DXF فقط لعملية التصحيح السريع.")

        self.is_running = True
        self.start_btn.configure(state="disabled")
        self.log_text.delete(1.0, tk.END)
        threading.Thread(target=self.run_oujda_quick_fix, args=(dxf_files,), daemon=True).start()

    def run_oujda_quick_fix(self, dxf_files):
        success_files = []
        perfect_files = []
        error_files = []
        total = len(dxf_files)

        self.cancel_requested = False
        self.app.after(0, lambda: self.btn_stop.configure(state="normal"))
        self.app.after(0, lambda: self.start_btn.configure(state="disabled"))
        try:
            for i, filename in enumerate(dxf_files):
                if self.cancel_requested:
                    self.log("🛑 تم إيقاف عملية القنص السريع!")
                    break
                fp = self.all_file_paths[filename]
                self.app.after(0, lambda v=i, m=filename: [self.progress_bar.set((v + 1) / total), self.status_var.set(f"⏳ تصحيح سريع: {m}")])

                try:
                    self.sniper_rules = self.sniper_manager.rules
                    ok = self.dxf_engine.universal_quick_fix(fp, self.sniper_rules)
                    if ok:
                        success_files.append(filename)
                        self.log(f"✅ تم تصحيح الملف: {filename}")
                    else:
                        perfect_files.append(filename)
                        self.log(f"✨ الملف مثالي ولا يحتاج لتعديل: {filename}")
                except Exception as e:
                    error_files.append(filename)
                    self.log(f"❌ خطأ في الملف {filename}: {e}")
        except Exception as e:
            self.log(f"❌ خطأ عام في التشغيل: {e}")
        finally:
            self.app.after(0, lambda: self.btn_stop.configure(state="disabled"))
            self.app.after(0, lambda: self.show_quick_fix_report(success_files, perfect_files, error_files))

    def show_quick_fix_report(self, success_files, perfect_files, error_files):
        self.start_btn.configure(state="normal")
        self.btn_stop.configure(state="disabled")
        self.is_running = False
        self.progress_bar.set(1)
        self.status_var.set("✅ انتهى التصحيح السريع")

        total = len(success_files) + len(perfect_files) + len(error_files)
        report = ctk.CTkToplevel(self.app)
        report.title("📊 تقرير التصحيح السريع - عمالة وجدة")
        report.geometry("900x620")
        report.grab_set()
        report.attributes("-topmost", True)

        header = ctk.CTkFrame(report, fg_color="transparent")
        header.pack(fill="x", padx=14, pady=(14, 8))
        ctk.CTkLabel(
            header,
            text="نتائج Quick Fix Oujda",
            font=("Segoe UI", 20, "bold"),
        ).pack(anchor="w")
        ctk.CTkLabel(
            header,
            text=f"إجمالي الملفات: {total} | ✅ محدّث: {len(success_files)} | ✨ مثالي: {len(perfect_files)} | ❌ أخطاء: {len(error_files)}",
            font=("Segoe UI", 13),
        ).pack(anchor="w", pady=(4, 0))

        tabs = ctk.CTkTabview(report)
        tabs.pack(fill="both", expand=True, padx=14, pady=10)
        tabs.add(f"✅ Updated ({len(success_files)})")
        tabs.add(f"✨ Perfect ({len(perfect_files)})")
        tabs.add(f"❌ Error ({len(error_files)})")

        def fill_tab(tab_name, files, empty_msg):
            tab = tabs.tab(tab_name)
            box = ctk.CTkTextbox(tab, wrap="none", font=("Consolas", 12))
            box.pack(fill="both", expand=True, padx=8, pady=8)
            if files:
                box.insert("end", "\n".join(f"• {name}" for name in files))
            else:
                box.insert("end", empty_msg)
            box.configure(state="disabled")

        fill_tab(f"✅ Updated ({len(success_files)})", success_files, "لا توجد ملفات تم تعديلها.")
        fill_tab(f"✨ Perfect ({len(perfect_files)})", perfect_files, "لا توجد ملفات مصنفة كمثالية.")
        fill_tab(f"❌ Error ({len(error_files)})", error_files, "لا توجد أخطاء. ممتاز!")

        footer = ctk.CTkFrame(report, fg_color="transparent")
        footer.pack(fill="x", padx=14, pady=(0, 14))
        ctk.CTkButton(
            footer,
            text="إغلاق",
            command=report.destroy,
            fg_color="#2563eb",
            hover_color="#1d4ed8",
            font=("Segoe UI", 12, "bold"),
            width=130,
        ).pack(side="right")

    def open_sniper_settings(self):
        self.sniper_manager.open_ui()
        self.sniper_rules = self.sniper_manager.rules

    def show_undo_manager(self):
        if not hasattr(self.app, "hist_mgr"):
            return
        undo_win = ctk.CTkToplevel(self.app)
        undo_win.title("↩️ مدير التراجعات (Undo Manager)")
        undo_win.geometry("700x500")
        undo_win.grab_set()
        undo_win.attributes("-topmost", True)

        ctk.CTkLabel(undo_win, text="سجل العمليات السابقة", font=("Segoe UI", 16, "bold")).pack(pady=10)
        scroll = ctk.CTkScrollableFrame(undo_win, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=10, pady=10)

        history_data = self.app.hist_mgr.get_history() if hasattr(self.app.hist_mgr, "get_history") else {}
        if not history_data:
            ctk.CTkLabel(scroll, text="لا توجد عمليات سابقة.", font=("Segoe UI", 14)).pack(pady=50)
            return

        for batch_id, batch_info in reversed(list(history_data.items())):
            frame = ctk.CTkFrame(scroll, fg_color="#2d3436", corner_radius=10)
            frame.pack(fill="x", pady=5, padx=5)
            info_text = f"📅 {batch_info.get('date', 'Unknown')} | 📄 ملفات: {len(batch_info.get('files', []))}"
            ctk.CTkLabel(frame, text=info_text, font=("Segoe UI", 14, "bold"), text_color="#dfe6e9").pack(side="right", padx=15, pady=10)

            def rollback_action(b_id=batch_id):
                if messagebox.askyesno("تأكيد", "هل أنت متأكد من التراجع واستعادة الملفات الأصلية؟"):
                    ok, msg = self.app.hist_mgr.rollback_batch(b_id)
                    if ok:
                        messagebox.showinfo("نجاح", "تمت الاستعادة بنجاح!")
                        undo_win.destroy()
                    else:
                        messagebox.showerror("فشل", msg)

            ctk.CTkButton(frame, text="↩️ استعادة", fg_color="#e84118", hover_color="#c23616", command=rollback_action).pack(side="left", padx=15, pady=10)

    def finish_process(self):
        if hasattr(self.app, "hist_mgr"):
            self.app.hist_mgr.commit_batch(lambda: self.app.after(0, self.app.update_history_buttons))
        self.is_running = False
        self.start_btn.configure(state="normal")
        self.btn_stop.configure(state="disabled")
        self.status_var.set("✅ انتهت العملية بنجاح!")

    def finish_process_with_report(self, success_files, perfect_files, error_files, total_modifications):
        if hasattr(self.app, "hist_mgr"):
            self.app.hist_mgr.commit_batch(lambda: self.app.after(0, self.app.update_history_buttons))
        self.is_running = False
        self.start_btn.configure(state="normal")
        self.btn_stop.configure(state="disabled")
        self.progress_bar.set(1)
        self.status_var.set("✅ انتهت العملية بنجاح!")

        total = len(success_files) + len(perfect_files) + len(error_files)
        report = ctk.CTkToplevel(self.app)
        report.title("📊 تقرير المعالجة الشاملة")
        report.geometry("980x660")
        report.grab_set()
        report.attributes("-topmost", True)

        header = ctk.CTkFrame(report, fg_color="transparent")
        header.pack(fill="x", padx=14, pady=(14, 8))
        ctk.CTkLabel(
            header,
            text="نتائج العملية الرئيسية (PDF / DOCX / XLSX / DXF)",
            font=("Segoe UI", 20, "bold"),
        ).pack(anchor="w")
        ctk.CTkLabel(
            header,
            text=f"إجمالي الملفات: {total} | ✅ Updated: {len(success_files)} | ✨ Perfect: {len(perfect_files)} | ❌ Error: {len(error_files)} | 🔧 إجمالي التعديلات: {total_modifications}",
            font=("Segoe UI", 13),
        ).pack(anchor="w", pady=(4, 0))

        tabs = ctk.CTkTabview(report)
        tabs.pack(fill="both", expand=True, padx=14, pady=10)
        tabs.add(f"✅ Updated ({len(success_files)})")
        tabs.add(f"✨ Perfect ({len(perfect_files)})")
        tabs.add(f"❌ Error ({len(error_files)})")

        def fill_tab(tab_name, files, empty_msg):
            tab = tabs.tab(tab_name)
            box = ctk.CTkTextbox(tab, wrap="none", font=("Consolas", 12))
            box.pack(fill="both", expand=True, padx=8, pady=8)
            if files:
                box.insert("end", "\n".join(f"• {name}" for name in files))
            else:
                box.insert("end", empty_msg)
            box.configure(state="disabled")

        fill_tab(f"✅ Updated ({len(success_files)})", success_files, "لا توجد ملفات تم تعديلها.")
        fill_tab(f"✨ Perfect ({len(perfect_files)})", perfect_files, "لا توجد ملفات كانت مطابقة مسبقًا.")
        fill_tab(f"❌ Error ({len(error_files)})", error_files, "لا توجد أخطاء. ممتاز!")

        footer = ctk.CTkFrame(report, fg_color="transparent")
        footer.pack(fill="x", padx=14, pady=(0, 14))
        ctk.CTkButton(
            footer,
            text="إغلاق",
            command=report.destroy,
            fg_color="#2563eb",
            hover_color="#1d4ed8",
            font=("Segoe UI", 12, "bold"),
            width=130,
        ).pack(side="right")

    def scan_sample_file(self):
        sel = self.file_listbox.curselection()
        if not sel:
            return messagebox.showwarning("تنبيه", "المرجو تحديد ملف واحد من القائمة للقراءة أولاً!")
        try:
            filename = self.file_listbox.get(sel[0])
            filepath = self.all_file_paths[filename]
            ext = Path(filepath).suffix.lower()
            unique_lines = []

            if ext == ".pdf" and fitz is not None:
                with fitz.open(filepath) as doc:
                    for p in doc:
                        text = p.get_text("text")
                        phrases = [t.strip() for t in re.split(r"[\n\t]+| {3,}", text) if len(t.strip()) > 1]
                        for phrase in phrases:
                            if phrase not in unique_lines:
                                unique_lines.append(phrase)

            elif ext == ".docx" and docx is not None:
                for phrase in self.word_excel_engine.extract_word_lines(filepath):
                    if phrase not in unique_lines:
                        unique_lines.append(phrase)

            elif ext == ".xlsx" and openpyxl is not None:
                for phrase in self.word_excel_engine.extract_excel_lines(filepath):
                    if phrase not in unique_lines:
                        unique_lines.append(phrase)

            elif ext == ".dxf" and ezdxf is not None:
                for phrase in self.dxf_engine.extract_unique_lines(filepath):
                    if phrase not in unique_lines:
                        unique_lines.append(phrase)

            if not unique_lines:
                return messagebox.showinfo("معلومة", "الملف فارغ أو لا يحتوي على نصوص قابلة للقراءة.\n(إذا كانت النصوص عبارة عن خطوط مرسومة، فلن يتمكن البرنامج من قراءتها).")

            win = tk.Toplevel(self.app)
            win.geometry("750x650")
            win.title("👁️ الماسح الضوئي (مفصل الجمل الذكي - التحديد اليدوي)")
            win.grab_set()

            tk.Label(win, text="👇 قم بتظليل (Select) الجزء الذي تريده بالماوس، ثم اضغط تأكيد أو زر (Enter ↵)", font=("Segoe UI", 13, "bold"), bg="#1e272e", fg="#0be881").pack(side=tk.TOP, fill=tk.X, ipady=10)

            btn_frame = tk.Frame(win, bg=BG_COLOR)
            btn_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=10)

            def confirm_selection(event=None):
                try:
                    selected_text = text_box.get(tk.SEL_FIRST, tk.SEL_LAST).strip()
                    if selected_text:
                        picked = self.arabic_memory.get(selected_text, selected_text)
                        self.target_word_var.set(picked)
                        win.destroy()
                    else:
                        messagebox.showwarning("تنبيه", "الرجاء تظليل النص بالماوس أولاً!")
                except tk.TclError:
                    messagebox.showwarning("تنبيه", "الرجاء تظليل (تحديد) الكلمة التي تريدها بالماوس أولاً!")

            btn_confirm = ctk.CTkButton(btn_frame, text="✅ تأكيد وإرسال النص المظلل (Enter ↵)", font=("Segoe UI", 16, "bold"), fg_color="#10B981", hover_color="#059669", height=50, command=confirm_selection)
            btn_confirm.pack(fill=tk.X, padx=20)

            text_frame = tk.Frame(win, bg=BG_COLOR)
            text_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=10, pady=10)

            scroll_scan = tk.Scrollbar(text_frame)
            scroll_scan.pack(side=tk.RIGHT, fill=tk.Y)

            text_box = tk.Text(text_frame, font=("Segoe UI", 14), yscrollcommand=scroll_scan.set, bg=BG_COLOR, fg=TEXT_COLOR, selectbackground="#3498db", selectforeground="white", wrap=tk.WORD)
            text_box.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
            scroll_scan.config(command=text_box.yview)
            text_box.bind("<B1-Motion>", lambda e: "break")

            text_box.tag_configure("rtl", justify="right")
            self.arabic_memory = {}
            for line in unique_lines:
                clean_raw = ArabicSmartFilter.sanitize_mtext(line)
                if not clean_raw:
                    continue
                display_text = self.fix_arabic_text(clean_raw)
                self.arabic_memory[display_text] = clean_raw
                text_box.insert(tk.END, display_text + "\n\n", "rtl")

            def pick_line_with_double_click(event):
                idx = text_box.index(f"@{event.x},{event.y}")
                line_start = f"{idx} linestart"
                line_end = f"{idx} lineend"
                line_text = text_box.get(line_start, line_end).strip()
                if line_text:
                    self.target_word_var.set(self.arabic_memory.get(line_text, line_text))
                    win.destroy()

            def pick_line_on_click_release(event):
                idx = text_box.index(f"@{event.x},{event.y}")
                line_start = f"{idx} linestart"
                line_end = f"{idx} lineend"
                line_text = text_box.get(line_start, line_end).strip()
                if not line_text:
                    return
                pure_text_from_memory = self.arabic_memory.get(line_text)
                if pure_text_from_memory:
                    self.target_word_var.set(pure_text_from_memory)
                    win.destroy()

            def on_key_press(e):
                if e.keysym == "Return":
                    confirm_selection()
                    return "break"
                if e.state & 4 and e.keysym.lower() in ["c", "a"]:
                    return None
                return "break"

            text_box.bind("<Key>", on_key_press)
            text_box.bind("<Double-1>", pick_line_with_double_click)
            text_box.bind("<ButtonRelease-1>", pick_line_on_click_release)
        except Exception as e:
            messagebox.showerror("خطأ", f"حدث خطأ أثناء القراءة: {str(e)}")
