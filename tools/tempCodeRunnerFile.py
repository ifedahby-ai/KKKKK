import os
import re
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from pathlib import Path
import json
import customtkinter as ctk
from config import *

# ================== استيراد المكتبات الأساسية ==================
try: import fitz
except ImportError: pass

try: import docx
except ImportError: pass 

try: import openpyxl
except ImportError: pass 

# 🚀 إضافة مكتبة الأوتوكاد (DXF) 🚀
try: 
    import ezdxf
    from ezdxf import recover
except ImportError: pass 

# ================== دعم اللغة العربية ==================
try:
    import arabic_reshaper
    from bidi.algorithm import get_display
    ARABIC_SUPPORT = True
except ImportError:
    ARABIC_SUPPORT = False
# =======================================================

class ReplacerTool:
    def __init__(self, app):
        self.app = app
        self.selection_mode = None 
        self.folder_var = tk.StringVar(value="لم يتم تحديد مصدر بعد...")
        self.search_file_var = tk.StringVar()
        self.status_var = tk.StringVar(value="مستعد للبدء...")
        
        self.new_target_word_var = tk.StringVar()
        self.search_subfolders_var = tk.BooleanVar(value=True)
        
        self.filter_vars = {
            "MINUTE-PV": tk.BooleanVar(value=False), "PHOTO-A4": tk.BooleanVar(value=False),
            "PLAN": tk.BooleanVar(value=False), "ST284": tk.BooleanVar(value=False),
            "TAB-A": tk.BooleanVar(value=False), "ZN2": tk.BooleanVar(value=False),
            "DXF": tk.BooleanVar(value=False) 
        }
        
        self.all_file_paths = {} 
        self.learned_rules = self.load_learned_rules() 
        
        self.is_running = False
        self.wait_event = threading.Event()
        self.user_decision = None
        self.arabic_font_path = "C:/Windows/Fonts/arial.ttf"

    def build_ui(self, parent_frame):
        top_frame = ctk.CTkFrame(parent_frame, fg_color=PANEL_COLOR, corner_radius=15)
        top_frame.pack(fill="x", padx=15, pady=10)
        
        ctk.CTkEntry(top_frame, textvariable=self.folder_var, state='readonly', font=('Segoe UI', 12)).pack(fill="x", padx=10, pady=10)
        btn_frame = ctk.CTkFrame(top_frame, fg_color="transparent")
        btn_frame.pack(fill="x", padx=5, pady=5)
        ctk.CTkButton(btn_frame, text="📁 اختيار مجلد كامل", fg_color="#3498db", font=('Segoe UI', 12, 'bold'), command=self.browse_folder).pack(side="left", padx=5)
        ctk.CTkButton(btn_frame, text="📄 اختيار ملفات محددة", fg_color="#9b59b6", font=('Segoe UI', 12, 'bold'), command=self.browse_files).pack(side="left", padx=5)
        ctk.CTkCheckBox(btn_frame, text="بحث في المجلدات الفرعية", variable=self.search_subfolders_var, command=self.reload_files).pack(side="right", padx=10)

        filter_frame = ctk.CTkFrame(parent_frame, fg_color=PANEL_COLOR, corner_radius=15)
        filter_frame.pack(fill="x", padx=15, pady=5)
        col, row = 0, 0
        for name, var in self.filter_vars.items():
            ctk.CTkCheckBox(filter_frame, text=name, variable=var, command=self.apply_filters_to_listbox).grid(row=row, column=col, padx=20, pady=10, sticky="w")
            col += 1
            if col > 3: col, row = 0, row + 1

        mid_frame = ctk.CTkFrame(parent_frame, fg_color="transparent")
        mid_frame.pack(fill="both", expand=True, padx=15, pady=5)
        
        files_frame = ctk.CTkFrame(mid_frame, fg_color=PANEL_COLOR, corner_radius=15)
        files_frame.pack(side="right", fill="both", expand=True, padx=(5, 0))
        
        top_bar = ctk.CTkFrame(files_frame, fg_color="transparent")
        top_bar.pack(fill="x", padx=5, pady=5)
        ctk.CTkButton(top_bar, text="👁️ معاينة وقراءة النصوص (الماسح)", command=self.scan_sample_file, fg_color="#ff9f43", text_color="#1e272e", font=('Segoe UI', 12, 'bold')).pack(side="left", padx=5)
        ctk.CTkEntry(top_bar, textvariable=self.search_file_var, font=('Segoe UI', 12), placeholder_text="بحث سريع...").pack(side="right", padx=5)
        self.search_file_var.trace("w", lambda *args: self.apply_filters_to_listbox())

        self.file_listbox = tk.Listbox(files_frame, selectmode=tk.EXTENDED, bg=BG_COLOR, fg=TEXT_COLOR, font=('Consolas', 11), borderwidth=0, exportselection=False)
        self.file_listbox.pack(fill="both", expand=True, padx=10, pady=5)

        target_frame = ctk.CTkFrame(mid_frame, fg_color=PANEL_COLOR, corner_radius=15)
        target_frame.pack(side="left", fill="both", expand=True, padx=(0, 5))
        ctk.CTkLabel(target_frame, text="بنك الأهداف (قديم ➔ جديد)", font=("Segoe UI", 12, "bold")).pack(pady=5)
        
        entry_box = ctk.CTkFrame(target_frame, fg_color="transparent")
        entry_box.pack(fill="x", padx=10)
        
        ctk.CTkEntry(entry_box, textvariable=self.new_target_word_var, placeholder_text="مثال: القديم=الجديد").pack(side="right", fill="x", expand=True, padx=5)
        ctk.CTkButton(entry_box, text="إضافة", fg_color="#0be881", text_color="black", width=60, command=self.add_target_word).pack(side="right", padx=2)
        ctk.CTkButton(entry_box, text="مسح", fg_color="#ff3f34", text_color="white", width=60, command=self.remove_target_word).pack(side="right")
        
        self.words_listbox = tk.Listbox(target_frame, selectmode=tk.MULTIPLE, bg=BG_COLOR, fg=SUCCESS_COLOR, font=('Segoe UI', 13, 'bold'), borderwidth=0, exportselection=False)
        self.words_listbox.pack(fill="both", expand=True, padx=10, pady=5)

        bot_frame = ctk.CTkFrame(parent_frame, fg_color=PANEL_COLOR, corner_radius=15)
        bot_frame.pack(fill="x", padx=15, pady=5)
        
        btn_row = ctk.CTkFrame(bot_frame, fg_color="transparent")
        btn_row.pack(fill="x", padx=10, pady=10)
        
        self.btn_clear_mem = ctk.CTkButton(btn_row, text="🧠 مسح ذاكرة الاستبدال", font=('Segoe UI', 13, 'bold'), fg_color="#F59E0B", hover_color="#D97706", width=180, command=self.clear_learned_rules)
        self.btn_clear_mem.pack(side="left", padx=(0, 10))
        
        self.start_btn = ctk.CTkButton(btn_row, text="🚀 بدء عملية التبديل الشاملة الآلية", font=('Segoe UI', 15, 'bold'), fg_color="#ff3f34", hover_color="#d63031", command=self.start_thread)
        self.start_btn.pack(side="right", fill="x", expand=True)

        self.progress_bar = ctk.CTkProgressBar(bot_frame, progress_color=SUCCESS_COLOR)
        self.progress_bar.pack(fill="x", padx=10, pady=5)
        self.progress_bar.set(0)
        
        if hasattr(self.app, 'setup_log_widget'):
            self.log_text = self.app.setup_log_widget(bot_frame)
        else:
            self.log_text = ctk.CTkTextbox(bot_frame, height=100)
            self.log_text.pack(fill="x", padx=10, pady=10)

        self.load_saved_words()

    def load_learned_rules(self):
        if os.path.exists('learned_rules.json'):
            try:
                with open('learned_rules.json', 'r', encoding='utf-8') as f: return json.load(f)
            except: pass
        return {}

    def save_learned_rules(self):
        try:
            with open('learned_rules.json', 'w', encoding='utf-8') as f: json.dump(self.learned_rules, f, ensure_ascii=False, indent=4)
        except: pass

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
                if i in selected: self.words_listbox.select_set(i)
            self.save_words_list()
            self.log("🧹 تم مسح ذاكرة الاستبدال وإعادة بنك الأهداف لحالته الأصلية.")

    def update_listbox_item(self, word):
        items = self.words_listbox.get(0, tk.END)
        for i, item in enumerate(items):
            base_word = item.split(" ➔ ")[0].strip()
            if base_word == word:
                rule = self.learned_rules.get(word)
                if rule and rule['action'] == 'word': new_text = f"{word} ➔ {rule['text']}"
                elif rule and rule['action'] == 'skip': new_text = f"{word} ➔ [تخطي]"
                else: new_text = word
                
                was_selected = i in self.words_listbox.curselection()
                self.words_listbox.delete(i)
                self.words_listbox.insert(i, new_text)
                if was_selected: self.words_listbox.select_set(i)
                break
        self.save_words_list()

    def fix_arabic_text(self, text):
        if ARABIC_SUPPORT and any("\u0600" <= c <= "\u06FF" for c in text):
            try: return get_display(arabic_reshaper.reshape(text))
            except: return text
        return text

    def _get_text_dna(self, page, rect, word):
        default_size = 11.0
        default_color = (0.0, 0.0, 0.0)
        try:
            clip_rect = fitz.Rect(0, max(0, rect.y0 - 10), page.rect.width, rect.y1 + 10)
            text_dict = page.get_text("dict", clip=clip_rect)
            for block in text_dict.get("blocks", []):
                if block.get("type") == 0: 
                    for line in block.get("lines", []):
                        for span in line.get("spans", []):
                            span_text = span.get("text", "")
                            if word.lower() in span_text.lower() or span_text.lower() in word.lower():
                                size = span.get("size", default_size)
                                c = span.get("color", 0)
                                return size, ((c >> 16 & 255) / 255.0, (c >> 8 & 255) / 255.0, (c & 255) / 255.0)
        except Exception: pass
        return default_size, default_color

    def log(self, m): 
        if hasattr(self.app, 'safe_log'): self.app.safe_log(self.log_text, m, "info")
        else:
            self.log_text.insert("end", f">> {m}\n")
            self.log_text.see("end")

    def browse_folder(self):
        if folder := filedialog.askdirectory(title="اختر المجلد الأم", mustexist=True):
            self.selection_mode = 'folder'; self.folder_var.set(folder); self.load_files_from_disk()

    def browse_files(self):
        if files := filedialog.askopenfilenames(title="اختر الملفات التي تريد معالجتها", filetypes=[("Supported Files", "*.pdf *.docx *.xlsx *.dxf"), ("All files", "*.*")]):
            self.selection_mode = 'files'; self.folder_var.set(">> تم تحديد ملفات يدوياً <<")
            self.all_file_paths.clear()
            for f in files: self.all_file_paths[Path(f).name] = Path(f)
            self.apply_filters_to_listbox()

    def reload_files(self): 
        self.load_files_from_disk() if self.selection_mode == 'folder' else self.apply_filters_to_listbox()

    def load_files_from_disk(self):
        self.all_file_paths.clear()
        folder = self.folder_var.get()
        if not folder or not os.path.isdir(folder): return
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
                if n == "DXF": filters.append(".dxf")
                else: filters.append(n.lower())
                
        count = 0
        for name in self.all_file_paths:
            match_filter = False
            if not filters: match_filter = True
            else:
                for f in filters:
                    if f == ".dxf" and name.lower().endswith(".dxf"): match_filter = True; break
                    elif f != ".dxf" and f in name.lower(): match_filter = True; break
            
            if term in name.lower() and match_filter: 
                self.file_listbox.insert(tk.END, name); count += 1
        self.status_var.set(f"الملفات المعروضة حالياً: {count}")

    def add_target_word(self):
        w = self.new_target_word_var.get().strip()
        if w: 
            if "=" in w and not " ➔ " in w:
                parts = w.split("=", 1)
                base = parts[0].strip()
                target = parts[1].strip()
                w = f"{base} ➔ {target}"
                self.learned_rules[base] = {'action': 'word', 'text': target}
                self.save_learned_rules()
            else:
                base = w.split(" ➔ ")[0].strip()
                if base in self.learned_rules and " ➔ " not in w:
                    rule = self.learned_rules[base]
                    if rule['action'] == 'word': w = f"{base} ➔ {rule['text']}"
                    elif rule['action'] == 'skip': w = f"{base} ➔ [تخطي]"

            self.words_listbox.insert(tk.END, w)
            self.new_target_word_var.set("")
            self.save_words_list()

    def remove_target_word(self):
        for i in reversed(self.words_listbox.curselection()): self.words_listbox.delete(i)
        self.save_words_list()

    def save_words_list(self):
        try:
            with open('saved_words.json', 'w', encoding='utf-8') as f: json.dump(list(self.words_listbox.get(0, tk.END)), f, ensure_ascii=False)
        except: pass

    def load_saved_words(self):
        if os.path.exists('saved_words.json'):
            try:
                with open('saved_words.json', 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for w in data:
                        w_clean = w.split(" ➔ ")[0].strip()
                        if w_clean in self.learned_rules:
                            rule = self.learned_rules[w_clean]
                            if rule['action'] == 'word': w = f"{w_clean} ➔ {rule['text']}"
                            elif rule['action'] == 'skip': w = f"{w_clean} ➔ [تخطي]"
                        else: w = w_clean
                        self.app.after(100, lambda val=w: self.words_listbox.insert(tk.END, val))
            except: pass

    def ask_user_dialog(self, filename, target_word, context_text):
        dialog = tk.Toplevel(self.app)
        dialog.title("قرار التعديل 🧠")
        dialog.geometry("700x320")
        dialog.grab_set(); dialog.attributes('-topmost', 'true')
        dialog.protocol("WM_DELETE_WINDOW", lambda: self.resolve_dialog(dialog, 'skip', ''))
        
        tk.Label(dialog, text=f"📄 تم العثور على الكلمة في: {filename}", font=('Segoe UI', 11, 'bold')).pack(pady=5)
        tk.Label(dialog, text=f"🎯 الكلمة المراد تبديلها: {target_word}", fg="#ff3f34", font=('Segoe UI', 14, 'bold')).pack()
        tk.Label(dialog, text=self.fix_arabic_text(context_text), bg="#fff200", font=('Segoe UI', 13, 'bold'), wraplength=650, justify="center").pack(pady=10)
        
        frm = tk.Frame(dialog); frm.pack(fill=tk.BOTH, expand=True, padx=10)
        var = tk.StringVar()
        tk.Entry(frm, textvariable=var, font=('Segoe UI', 16, 'bold'), width=35, justify='center').pack(pady=10)
        
        btns = tk.Frame(frm); btns.pack(pady=10)
        tk.Button(btns, text="✅ تطبيق التعديل وحفظه في الذاكرة للأبد", command=lambda: self.resolve_dialog(dialog, 'word', var.get()), bg="#0be881", fg="#1e272e", width=40, font=('Segoe UI', 12, 'bold')).pack(pady=5)
        tk.Button(dialog, text="⏭️ تخطي (لا تغيير)", command=lambda: self.resolve_dialog(dialog, 'skip', ''), font=('Segoe UI', 10)).pack(pady=5)

    def resolve_dialog(self, dialog, action, text):
        self.user_decision = {'action': action, 'text': text}
        dialog.destroy(); self.wait_event.set()

    def start_thread(self):
        selected_file_indices = self.file_listbox.curselection()
        selected_word_indices = self.words_listbox.curselection()
        
        if not selected_file_indices: return messagebox.showwarning("تنبيه", "حدد الملفات من القائمة أولاً!")
        if not selected_word_indices: return messagebox.showwarning("تنبيه", "حدد الكلمات المراد استبدالها من بنك الأهداف!")
            
        selected_files = [self.file_listbox.get(i) for i in selected_file_indices]
        words_to_search = [self.words_listbox.get(i).split(" ➔ ")[0].strip() for i in selected_word_indices]

        if hasattr(self.app, 'hist_mgr'):
            self.app.hist_mgr.start_batch("استبدال النصوص (الجراح)")
        
        self.start_btn.configure(state="disabled")
        self.log_text.delete(1.0, tk.END)
        threading.Thread(target=self.process_files, args=(selected_files, words_to_search), daemon=True).start()

    def process_files(self, files, words):
        try:
            count = 0
            for i, fn in enumerate(files):
                fp = self.all_file_paths[fn]
                self.app.after(0, lambda v=i, m=fn: [self.progress_bar.set((v+1)/len(files)), self.status_var.set(f"⏳ معالجة: {m}")])
                
                ext_type = Path(fp).suffix.lower()
                if ext_type == '.pdf': count += self.process_pdf(fn, fp, words)
                elif ext_type == '.docx': count += self.process_word(fn, fp, words)
                elif ext_type == '.xlsx': count += self.process_excel(fn, fp, words)
                elif ext_type == '.dxf': count += self.process_dxf(fn, fp, words)

            self.log(f"\n🎉 انتهت العملية بنجاح. تم تعديل {count} موقع مستهدف بشكل آلي.")
        except Exception as e: self.log(f"❌ خطأ أوقف العملية: {e}")
        finally: self.app.after(0, self.finish_process)

    def finish_process(self):
        if hasattr(self.app, 'hist_mgr'):
            self.app.hist_mgr.commit_batch(lambda: self.app.after(0, self.app.update_history_buttons))
        self.is_running = False
        self.start_btn.configure(state="normal")
        self.status_var.set("✅ انتهت العملية بنجاح!")
        messagebox.showinfo("نجاح", "انتهت العملية بسلام ويمكنك التراجع عنها إن أردت!")

    def process_pdf(self, fn, fp, words):
        mod, local_count = False, 0
        try:
            doc = fitz.open(fp)
            for p in doc:
                for w_old in words:
                    w_old_clean = w_old.strip()
                    if not w_old_clean: continue
                    if insts := p.search_for(w_old_clean):
                        if w_old_clean not in self.learned_rules:
                            self.user_decision = None; self.wait_event.clear()
                            ctx = p.get_textbox(fitz.Rect(0, max(0, insts[0].y0 - 5), p.rect.width, insts[0].y1 + 5)).replace('\n', ' ')
                            self.app.after(0, lambda f=fn, wd=w_old_clean, c=ctx: self.ask_user_dialog(f, wd, c))
                            self.wait_event.wait()
                            self.learned_rules[w_old_clean] = self.user_decision
                            self.save_learned_rules()
                            self.app.after(0, lambda w=w_old_clean: self.update_listbox_item(w))
                        
                        decision = self.learned_rules[w_old_clean]
                        if decision['action'] == 'skip': continue
                        w_new = decision['text']

                        for inst in insts:
                            orig_size, orig_color = self._get_text_dna(p, inst, w_old_clean)
                            mod, local_count = True, local_count + 1
                            r = fitz.Rect(inst.x0 - 2, inst.y0 - 2, inst.x1 + 2, inst.y1 + 2)
                            pt = fitz.Point(inst.x0, inst.y1 - 2)
                            p.add_redact_annot(r, fill=(1, 1, 1)); p.apply_redactions()
                            
                            if w_new:
                                font_kws = {"fontsize": orig_size, "color": orig_color}
                                if ARABIC_SUPPORT and any("\u0600" <= c <= "\u06FF" for c in w_new):
                                    if os.path.exists(self.arabic_font_path):
                                        p.insert_font(fontname="ar_font", fontfile=self.arabic_font_path)
                                        font_kws["fontname"] = "ar_font"
                                    w_new_fix = self.fix_arabic_text(w_new)
                                else:
                                    w_new_fix = w_new
                                p.insert_text(pt, w_new_fix, **font_kws)
                                
            if mod:
                tmp = str(fp) + ".tmp"
                doc.save(tmp); doc.close()
                if hasattr(self.app, 'hist_mgr'): self.app.hist_mgr.record_before(fp)
                os.replace(tmp, fp)
                if hasattr(self.app, 'hist_mgr'): self.app.hist_mgr.record_after(fp)
                self.log(f"✅ تم تعديل PDF: {fn}")
            else: doc.close()
        except Exception as e: self.log(f"❌ خطأ في PDF {fn}: {e}")
        return local_count

    def process_word(self, fn, fp, words):
        if 'docx' not in globals(): return 0
        local_count = 0
        try:
            doc = docx.Document(fp); mod = False
            def replace_in_paragraph(p, old_w, new_w):
                replaced_any = False
                while old_w in p.text:
                    start_index = p.text.find(old_w)
                    if start_index == -1: break
                    end_index = start_index + len(old_w)
                    run_offsets = []; current_offset = 0
                    for r in p.runs:
                        run_offsets.append((current_offset, current_offset + len(r.text), r))
                        current_offset += len(r.text)
                    runs_to_modify = []
                    for start, end, r in run_offsets:
                        if start < end_index and end > start_index: runs_to_modify.append((start, end, r))
                    if not runs_to_modify: break 
                    first_run_start, _, first_run = runs_to_modify[0]
                    prefix = first_run.text[:max(0, start_index - first_run_start)]
                    last_run_start, _, last_run = runs_to_modify[-1]
                    suffix = last_run.text[max(0, end_index - last_run_start):]
                    first_run.text = prefix + new_w + suffix
                    for _, _, r in runs_to_modify[1:]: r.text = ""
                    replaced_any = True
                return replaced_any

            def process_blocks(container, w_old, w_new):
                found = False
                for p in getattr(container, 'paragraphs', []):
                    if replace_in_paragraph(p, w_old, w_new): found = True
                for table in getattr(container, 'tables', []):
                    for row in table.rows:
                        for cell in row.cells:
                            for p in cell.paragraphs:
                                if replace_in_paragraph(p, w_old, w_new): found = True
                return found

            for w_old in words:
                w_old_clean = w_old.strip()
                if not w_old_clean: continue
                word_found = False
                
                for p in doc.paragraphs:
                    if w_old_clean in p.text: word_found = True
                for table in doc.tables:
                    for row in table.rows:
                        for cell in row.cells:
                            for p in cell.paragraphs:
                                if w_old_clean in p.text: word_found = True
                                
                if not word_found:
                    for section in doc.sections:
                        for header in [section.header, section.first_page_header, section.even_page_header]:
                            if header:
                                for p in header.paragraphs:
                                    if w_old_clean in p.text: word_found = True
                                for table in header.tables:
                                    for row in table.rows:
                                        for cell in row.cells:
                                            for p in cell.paragraphs:
                                                if w_old_clean in p.text: word_found = True
                        for footer in [section.footer, section.first_page_footer, section.even_page_footer]:
                            if footer:
                                for p in footer.paragraphs:
                                    if w_old_clean in p.text: word_found = True
                                for table in footer.tables:
                                    for row in table.rows:
                                        for cell in row.cells:
                                            for p in cell.paragraphs:
                                                if w_old_clean in p.text: word_found = True

                if word_found:
                    if w_old_clean not in self.learned_rules:
                        self.user_decision = None; self.wait_event.clear()
                        self.app.after(0, lambda f=fn, wd=w_old_clean: self.ask_user_dialog(f, wd, "تم العثور على الكلمة في ملف الوورد (Word)"))
                        self.wait_event.wait()
                        self.learned_rules[w_old_clean] = self.user_decision
                        self.save_learned_rules()
                        self.app.after(0, lambda w=w_old_clean: self.update_listbox_item(w))
                    
                    decision = self.learned_rules[w_old_clean]
                    if decision['action'] == 'skip': continue
                    w_new = decision['text']

                    if process_blocks(doc, w_old_clean, w_new): mod = True
                    for section in doc.sections:
                        for header in [section.header, section.first_page_header, section.even_page_header]:
                            if header and process_blocks(header, w_old_clean, w_new): mod = True
                        for footer in [section.footer, section.first_page_footer, section.even_page_footer]:
                            if footer and process_blocks(footer, w_old_clean, w_new): mod = True
                    
                    local_count += 1

            if mod:
                if hasattr(self.app, 'hist_mgr'): self.app.hist_mgr.record_before(fp)
                doc.save(fp)
                if hasattr(self.app, 'hist_mgr'): self.app.hist_mgr.record_after(fp)
                self.log(f"📝 تم التعديل في Word: {fn}")
        except Exception as e: self.log(f"❌ خطأ غير متوقع في Word {fn}: {e}")
        return local_count

    def process_excel(self, fn, fp, words):
        if 'openpyxl' not in globals(): return 0
        local_count = 0
        try:
            wb = openpyxl.load_workbook(fp); mod = False
            for w_old in words:
                w_old_clean = w_old.strip()
                if not w_old_clean: continue

                word_found = False
                for sheet in wb.worksheets:
                    for row in sheet.iter_rows():
                        for cell in row:
                            if cell.value and isinstance(cell.value, str) and w_old_clean in cell.value:
                                word_found = True; break

                if word_found:
                    if w_old_clean not in self.learned_rules:
                        self.user_decision = None; self.wait_event.clear()
                        self.app.after(0, lambda f=fn, wd=w_old_clean: self.ask_user_dialog(f, wd, "الكلمة موجودة في الإكسيل (Excel)"))
                        self.wait_event.wait()
                        self.learned_rules[w_old_clean] = self.user_decision
                        self.save_learned_rules()
                        self.app.after(0, lambda w=w_old_clean: self.update_listbox_item(w))
                    
                    decision = self.learned_rules[w_old_clean]
                    if decision['action'] == 'skip': continue
                    w_new = decision['text']

                    for sheet in wb.worksheets:
                        for row in sheet.iter_rows():
                            for cell in row:
                                if cell.value and isinstance(cell.value, str) and w_old_clean in cell.value:
                                    cell.value = cell.value.replace(w_old_clean, w_new)
                                    mod, local_count = True, local_count + 1
            if mod:
                if hasattr(self.app, 'hist_mgr'): self.app.hist_mgr.record_before(fp)
                wb.save(fp)
                if hasattr(self.app, 'hist_mgr'): self.app.hist_mgr.record_after(fp)
                self.log(f"📊 تم التعديل في Excel: {fn}")
        except Exception as e: self.log(f"❌ خطأ في Excel {fn}: {e}")
        return local_count

    def process_dxf(self, fn, fp, words):
        if 'ezdxf' not in globals(): return 0
        local_count = 0
        mod = False
        try:
            try: doc, _ = recover.readfile(fp)
            except: doc = ezdxf.readfile(fp)
            
            for w_old in words:
                w_old_clean = w_old.strip()
                if not w_old_clean: continue

                word_found = False
                for entity in doc.entitydb.values():
                    try:
                        if entity.dxftype() in ['TEXT', 'ATTRIB', 'ATTDEF']:
                            if w_old_clean in str(entity.dxf.text): word_found = True; break
                        elif entity.dxftype() == 'MTEXT':
                            if w_old_clean in str(entity.text): word_found = True; break
                    except: pass

                if word_found:
                    if w_old_clean not in self.learned_rules:
                        self.user_decision = None; self.wait_event.clear()
                        self.app.after(0, lambda f=fn, wd=w_old_clean: self.ask_user_dialog(f, wd, "الكلمة موجودة في خريطة الأوتوكاد (DXF)"))
                        self.wait_event.wait()
                        self.learned_rules[w_old_clean] = self.user_decision
                        self.save_learned_rules()
                        self.app.after(0, lambda w=w_old_clean: self.update_listbox_item(w))

                    decision = self.learned_rules[w_old_clean]
                    if decision['action'] == 'skip': continue
                    w_new = decision['text']

                    for entity in doc.entitydb.values():
                        try:
                            if entity.dxftype() in ['TEXT', 'ATTRIB', 'ATTDEF']:
                                if w_old_clean in str(entity.dxf.text):
                                    entity.dxf.text = str(entity.dxf.text).replace(w_old_clean, w_new)
                                    mod, local_count = True, local_count + 1
                            elif entity.dxftype() == 'MTEXT':
                                if w_old_clean in str(entity.text):
                                    entity.text = str(entity.text).replace(w_old_clean, w_new)
                                    mod, local_count = True, local_count + 1
                        except: pass

            if mod:
                if hasattr(self.app, 'hist_mgr'): self.app.hist_mgr.record_before(fp)
                doc.saveas(fp)
                if hasattr(self.app, 'hist_mgr'): self.app.hist_mgr.record_after(fp)
                self.log(f"📐 تم التعديل الجذري في خريطة DXF: {fn}")
        except Exception as e: self.log(f"❌ خطأ في DXF {fn}: {e}")
        return local_count

    # =================================================================================
    # 🔥 الماسح الضوئي المطور - الزر ثابت دائماً + دعم التظليل اليدوي + زر Enter 🔥
    # =================================================================================
    def scan_sample_file(self):
        if not (sel := self.file_listbox.curselection()): 
            return messagebox.showwarning("تنبيه", "المرجو تحديد ملف واحد من القائمة للقراءة أولاً!")
        try:
            filename = self.file_listbox.get(sel[0])
            filepath = self.all_file_paths[filename]
            ext = Path(filepath).suffix.lower()
            unique_lines = []

            if ext == '.pdf':
                with fitz.open(filepath) as doc:
                    for p in doc:
                        text = p.get_text("text")
                        phrases = [t.strip() for t in re.split(r'[\n\t]+| {3,}', text) if len(t.strip()) > 1]
                        for phrase in phrases:
                            if phrase not in unique_lines: unique_lines.append(phrase)
                                
            elif ext == '.docx':
                if 'docx' in globals():
                    doc = docx.Document(filepath)
                    def extract_from_blocks(container):
                        for p in getattr(container, 'paragraphs', []):
                            phrases = [t.strip() for t in re.split(r'[\n\t]+| {3,}', p.text) if len(t.strip()) > 1]
                            for phrase in phrases:
                                if phrase not in unique_lines: unique_lines.append(phrase)
                        for table in getattr(container, 'tables', []):
                            for row in table.rows:
                                for cell in row.cells:
                                    for p in cell.paragraphs:
                                        phrases = [t.strip() for t in re.split(r'[\n\t]+| {3,}', p.text) if len(t.strip()) > 1]
                                        for phrase in phrases:
                                            if phrase not in unique_lines: unique_lines.append(phrase)
                    extract_from_blocks(doc)
                    for section in doc.sections:
                        for header in [section.header, section.first_page_header, section.even_page_header]:
                            if header: extract_from_blocks(header)
                        for footer in [section.footer, section.first_page_footer, section.even_page_footer]:
                            if footer: extract_from_blocks(footer)
                                
            elif ext == '.xlsx':
                if 'openpyxl' in globals():
                    wb = openpyxl.load_workbook(filepath, data_only=True)
                    for sheet in wb.worksheets:
                        for row in sheet.iter_rows(values_only=True):
                            for cell in row:
                                if cell and isinstance(cell, str) and cell.strip():
                                    if cell.strip() not in unique_lines: unique_lines.append(cell.strip())

            elif ext == '.dxf':
                if 'ezdxf' in globals():
                    try: doc, _ = recover.readfile(filepath)
                    except: doc = ezdxf.readfile(filepath)
                    for entity in doc.entitydb.values():
                        try:
                            text_val = ""
                            if entity.dxftype() in ['TEXT', 'ATTRIB', 'ATTDEF']:
                                text_val = str(entity.dxf.text).strip()
                            elif entity.dxftype() == 'MTEXT':
                                text_val = str(entity.text).strip()
                                
                            if text_val and text_val not in unique_lines:
                                unique_lines.append(text_val)
                        except: pass

            if not unique_lines:
                return messagebox.showinfo("معلومة", "الملف فارغ أو لا يحتوي على نصوص قابلة للقراءة.\n(إذا كانت النصوص عبارة عن خطوط مرسومة، فلن يتمكن البرنامج من قراءتها).")

            # نافذة الماسح الجديدة
            win = tk.Toplevel(self.app)
            win.geometry("750x650")
            win.title("👁️ الماسح الضوئي (مفصل الجمل الذكي - التحديد اليدوي)")
            win.grab_set()
            
            tk.Label(win, text="👇 قم بتظليل (Select) الجزء الذي تريده بالماوس، ثم اضغط تأكيد أو زر (Enter ↵)", font=('Segoe UI', 13, 'bold'), bg="#1e272e", fg="#0be881").pack(side=tk.TOP, fill=tk.X, ipady=10)
            
            # 🚀 وضع زر التأكيد في الأسفل (يأخذ مكانه أولاً ليكون ظاهراً دائماً) 🚀
            btn_frame = tk.Frame(win, bg=BG_COLOR)
            btn_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=10)
            
            # دالة التأكيد لأخذ النص المظلل فقط
            def confirm_selection(event=None):
                try:
                    selected_text = text_box.get(tk.SEL_FIRST, tk.SEL_LAST).strip()
                    if selected_text:
                        self.new_target_word_var.set(selected_text)
                        win.destroy()
                    else:
                        messagebox.showwarning("تنبيه", "الرجاء تظليل النص بالماوس أولاً!")
                except tk.TclError:
                    messagebox.showwarning("تنبيه", "الرجاء تظليل (تحديد) الكلمة التي تريدها بالماوس أولاً!")

            btn_confirm = ctk.CTkButton(btn_frame, text="✅ تأكيد وإرسال النص المظلل (Enter ↵)", font=('Segoe UI', 16, 'bold'), fg_color="#10B981", hover_color="#059669", height=50, command=lambda: confirm_selection())
            btn_confirm.pack(fill=tk.X, padx=20)

            # 🚀 حاوية النص في الوسط (تأخذ المساحة المتبقية فقط) 🚀
            text_frame = tk.Frame(win, bg=BG_COLOR)
            text_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=10, pady=10)
            
            scroll_scan = tk.Scrollbar(text_frame)
            scroll_scan.pack(side=tk.RIGHT, fill=tk.Y)
            
            # استخدام Text widget الذي يسمح بالتظليل الدقيق
            text_box = tk.Text(text_frame, font=('Segoe UI', 14), yscrollcommand=scroll_scan.set, bg=BG_COLOR, fg=TEXT_COLOR, selectbackground="#3498db", selectforeground="white", wrap=tk.WORD)
            text_box.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
            scroll_scan.config(command=text_box.yview)
            
            # إدراج النصوص المستخرجة
            for line in unique_lines:
                text_box.insert(tk.END, self.fix_arabic_text(line) + "\n\n")
                
            # 🚀 برمجة زر Enter لمنع سطر جديد وتفعيل زر التأكيد 🚀
            def on_key_press(e):
                if e.keysym == 'Return':
                    confirm_selection()
                    return "break"
                # السماح بنسخ النص وتحديده (Ctrl+C, Ctrl+A) ومنع أي كتابة أخرى
                if e.state & 4 and e.keysym.lower() in ['c', 'a']:
                    return None
                return "break"
                
            text_box.bind("<Key>", on_key_press)

        except Exception as e: 
            messagebox.showerror("خطأ", f"حدث خطأ أثناء القراءة: {str(e)}")