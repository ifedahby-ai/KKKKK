import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox
import customtkinter as ctk
import fitz
from PIL import Image, ImageTk
from config import *

class InteractiveStampPicker(ctk.CTkToplevel):
    def __init__(self, master, pdf_path, stamp_path, initial_w, initial_h, on_confirm_callback):
        super().__init__(master)
        self.title("المعايرة التفاعلية لإحداثيات الختم")
        self.geometry("900x950")
        self.grab_set() 
        self.on_confirm_callback = on_confirm_callback
        self.current_w, self.current_h, self.stamp_path = initial_w, initial_h, stamp_path
        
        self.pdf_path = pdf_path
        self.doc = fitz.open(pdf_path)
        self.current_page = 0
        self.total_pages = len(self.doc)

        # ==========================================
        # شريط التحكم والأدوات
        # ==========================================
        self.ctrl_frame = ctk.CTkFrame(self, fg_color=PANEL_COLOR, corner_radius=10)
        self.ctrl_frame.pack(pady=10, fill="x", padx=20)
        
        # 🚀 أزرار التقليب (الرجوع للخلف والتقدم للأمام)
        nav_frame = ctk.CTkFrame(self.ctrl_frame, fg_color="transparent")
        nav_frame.pack(side="left", padx=10, pady=10)
        
        self.btn_prev = ctk.CTkButton(nav_frame, text="◀️ رجوع (خلف)", width=100, font=("Segoe UI", 14, "bold"), fg_color="#475569", command=self.prev_page)
        self.btn_prev.pack(side="left", padx=5)
        
        self.lbl_page = ctk.CTkLabel(nav_frame, text=f"صفحة {self.current_page+1} من {self.total_pages}", font=("Segoe UI", 14, "bold"), text_color="#FCD34D")
        self.lbl_page.pack(side="left", padx=15)
        
        self.btn_next = ctk.CTkButton(nav_frame, text="تقدم (أمام) ▶️", width=100, font=("Segoe UI", 14, "bold"), fg_color="#475569", command=self.next_page)
        self.btn_next.pack(side="left", padx=5)
        
        self.update_nav_buttons()

        # أدوات تغيير حجم الختم
        size_frame = ctk.CTkFrame(self.ctrl_frame, fg_color="transparent")
        size_frame.pack(side="right", padx=10)
        
        ctk.CTkButton(size_frame, text="🔄 تطبيق الأبعاد", font=("Segoe UI", 12, "bold"), fg_color=THEMES["stamper"]["color"], width=100, command=self.update_stamp_size).pack(side="left", padx=10, pady=10)
        self.ent_w = ctk.CTkEntry(size_frame, width=60, justify="center", font=("Segoe UI", 14)); self.ent_w.insert(0, str(self.current_w)); self.ent_w.pack(side="right", padx=5, pady=10)
        ctk.CTkLabel(size_frame, text="العرض:", font=("Segoe UI", 12, "bold")).pack(side="right", padx=2)
        self.ent_h = ctk.CTkEntry(size_frame, width=60, justify="center", font=("Segoe UI", 14)); self.ent_h.insert(0, str(self.current_h)); self.ent_h.pack(side="right", padx=5, pady=10)
        ctk.CTkLabel(size_frame, text="الطول:", font=("Segoe UI", 12, "bold")).pack(side="right", padx=2)

        # ==========================================
        # منطقة عرض الـ PDF
        # ==========================================
        self.canvas_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.canvas_frame.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(self.canvas_frame, highlightthickness=0, bg=BG_COLOR)
        self.canvas.pack(pady=5)

        try: 
            self.stamp_pil = Image.open(self.stamp_path)
        except Exception as e: 
            messagebox.showerror("خطأ", f"تعذر تحميل الختم: {e}"); self.destroy(); return

        self.stamp_item = None
        self.tk_bg_img = None
        self.tk_stamp_img = None
        self.scale = 1.0

        self.render_page()

        ctk.CTkButton(self, text="تأكيد الإحداثيات وتنفيذ الختم المباشر 🚀", font=("Segoe UI", 18, "bold"), fg_color=SUCCESS_COLOR, height=50, command=self.confirm).pack(pady=10, fill="x", padx=40)

    # ==========================================
    # دوال التحكم في الصفحات والختم
    # ==========================================
    def update_nav_buttons(self):
        self.btn_prev.configure(state="normal" if self.current_page > 0 else "disabled")
        self.btn_next.configure(state="normal" if self.current_page < self.total_pages - 1 else "disabled")
        self.lbl_page.configure(text=f"صفحة {self.current_page+1} من {self.total_pages}")

    def prev_page(self):
        if self.current_page > 0:
            self.current_page -= 1
            self.render_page()

    def next_page(self):
        if self.current_page < self.total_pages - 1:
            self.current_page += 1
            self.render_page()

    def render_page(self):
        self.update_nav_buttons()
        pix = self.doc[self.current_page].get_pixmap()
        bg_img_full = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        
        screen_h = self.winfo_screenheight() - 250
        self.scale = screen_h / pix.height if pix.height > screen_h else 1.0
        new_w, new_h = int(pix.width * self.scale), int(pix.height * self.scale)
        
        self.tk_bg_img = ImageTk.PhotoImage(bg_img_full.resize((new_w, new_h), Image.Resampling.LANCZOS))
        self.canvas.configure(width=new_w, height=new_h)
        
        # حفظ مكان الختم الحالي لكي لا يضيع عند تقليب الصفحة
        current_coords = (20, 20)
        if self.stamp_item is not None:
            current_coords = self.canvas.coords(self.stamp_item)
        
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self.tk_bg_img)
        self._draw_stamp_on_canvas(current_coords[0], current_coords[1])

    def _draw_stamp_on_canvas(self, x=20, y=20):
        stamp_resized = self.stamp_pil.resize((int(self.current_w * self.scale), int(self.current_h * self.scale)), Image.Resampling.LANCZOS)
        self.tk_stamp_img = ImageTk.PhotoImage(stamp_resized)
        
        self.stamp_item = self.canvas.create_image(x, y, anchor="nw", image=self.tk_stamp_img)
        self.canvas.tag_bind(self.stamp_item, "<Button-1>", self.on_start)
        self.canvas.tag_bind(self.stamp_item, "<B1-Motion>", self.on_drag)

    def update_stamp_size(self):
        try: 
            self.current_w, self.current_h = int(self.ent_w.get()), int(self.ent_h.get())
            coords = self.canvas.coords(self.stamp_item)
            self.canvas.delete(self.stamp_item)
            self._draw_stamp_on_canvas(coords[0], coords[1])
        except ValueError: 
            messagebox.showerror("خطأ في الإدخال", "يرجى إدخال قيم عددية صحيحة.")
            
    def on_start(self, event): 
        self.start_x, self.start_y = event.x, event.y
        
    def on_drag(self, event):
        self.canvas.move(self.stamp_item, event.x - self.start_x, event.y - self.start_y)
        self.start_x, self.start_y = event.x, event.y
        
    def confirm(self):
        cur_coords = self.canvas.coords(self.stamp_item)
        self.doc.close()
        self.destroy()
        self.on_confirm_callback(cur_coords[0] / self.scale, cur_coords[1] / self.scale, self.current_w, self.current_h)


class StamperTool:
    def __init__(self, app):
        self.app = app
        self.stamp_src = ""
        self.filter_var = tk.IntVar(value=1)
        self.stamp_target_pdfs = []
        self.stamp_img = ""

    def build_ui(self, parent_frame):
        c_stamp = ctk.CTkFrame(parent_frame, fg_color=PANEL_COLOR, corner_radius=15)
        c_stamp.pack(fill="x", pady=10)
        self.lbl_src_stamp = ctk.CTkLabel(c_stamp, text="مسار العمل غير محدد", font=("Segoe UI", 14))
        self.lbl_src_stamp.pack(side="right", padx=20, pady=20)
        ctk.CTkButton(c_stamp, text="📂 تحديد مجلد الوثائق", font=("Segoe UI", 14, "bold"), fg_color=THEMES["stamper"]["color"], command=self.st_pick_source).pack(side="left", padx=20, pady=20)
        
        opts = ctk.CTkFrame(parent_frame, fg_color=PANEL_COLOR, corner_radius=15)
        opts.pack(fill="x", pady=10)
        ctk.CTkRadioButton(opts, text="معالجة كافة مستندات PDF", variable=self.filter_var, value=1, font=("Segoe UI", 14)).pack(side="right", padx=30, pady=20)
        ctk.CTkRadioButton(opts, text="استهداف وثائق 'ZN' فقط", variable=self.filter_var, value=2, font=("Segoe UI", 14)).pack(side="right", padx=30, pady=20)

        self.btn_start_stamp = ctk.CTkButton(parent_frame, text="الضبط التفاعلي للختم وتنفيذ المصادقة ⚡", font=("Segoe UI", 18, "bold"), fg_color=SUCCESS_COLOR, height=55, command=self.st_start_process)
        self.btn_start_stamp.pack(pady=10, fill="x")
        
        self.progress_bar_stamp = ctk.CTkProgressBar(parent_frame, progress_color=THEMES["stamper"]["color"])
        self.progress_bar_stamp.pack(pady=10, fill="x")
        self.progress_bar_stamp.set(0)
        
        # التحديث: قراءة حالة الختم من المشغل الرئيسي (بعد تفعيل الشفافية)
        self.stamp_img = getattr(self.app, 'get_stamp_image', lambda: "")()
        status_text = "✅ المورد البصري (الختم) محمل وجاهز (مُعالج بالشفافية)" if self.stamp_img else "❌ خطأ: لم يتم العثور على صورة الختم (stamp.png) بجوار البرنامج"
        self.lbl_status_stamp = ctk.CTkLabel(parent_frame, text=status_text, text_color=SUCCESS_COLOR if self.stamp_img else ERROR_COLOR, font=("Segoe UI", 14))
        self.lbl_status_stamp.pack(pady=5)

    def st_pick_source(self):
        if folder := filedialog.askdirectory(): 
            self.stamp_src = folder
            self.lbl_src_stamp.configure(text=folder)

    def st_start_process(self):
        if not self.stamp_src: return messagebox.showwarning("تنبيه", "حدد مسار المجلد أولاً.")
        if not self.stamp_img: return messagebox.showerror("خطأ", "لا توجد صورة للختم. ضع ملف stamp.png بجوار ملف main.py")
        
        self.stamp_target_pdfs, preview_pdf, filter_choice = [], None, self.filter_var.get()
        for dirpath, _, filenames in os.walk(self.stamp_src):
            for f in filenames:
                if f.lower().endswith(".pdf") and (filter_choice == 1 or "zn" in f.lower()):
                    full = os.path.join(dirpath, f)
                    self.stamp_target_pdfs.append((full, dirpath, f))
                    if not preview_pdf: preview_pdf = full
                    
        if not preview_pdf: return messagebox.showwarning("تنبيه", "لا توجد وثائق متوافقة مع معايير الفرز.")
        
        # تشغيل نافذة المعاينة التفاعلية
        InteractiveStampPicker(self.app, preview_pdf, self.stamp_img, 150, 80, lambda x, y, w, h: threading.Thread(target=self.st_execute_stamping, args=(x, y, w, h), daemon=True).start())

    def st_execute_stamping(self, final_x, final_y, final_w, final_h):
        self.app.hist_mgr.start_batch("ختم وثائق ZN")
        total, succ = len(self.stamp_target_pdfs), 0
        
        for idx, (src_path, _, _) in enumerate(self.stamp_target_pdfs):
            self.app.backup_file(src_path)
            self.app.hist_mgr.record_before(src_path)
            temp = src_path + ".tmp"
            try:
                doc = fitz.open(src_path)
                for page in doc: 
                    # الختم يطبق على كل الصفحات بنفس الإحداثيات
                    page.insert_image(fitz.Rect(final_x, final_y, final_x + final_w, final_y + final_h), filename=self.stamp_img)
                doc.save(temp, deflate=False)
                doc.close()
                os.replace(temp, src_path)
                self.app.hist_mgr.record_after(src_path)
                succ += 1
            except: pass
            self.app.after(0, lambda i=idx: self.progress_bar_stamp.set((i + 1) / total))
            
        self.app.hist_mgr.commit_batch(lambda: self.app.after(0, self.app.update_history_buttons))
        self.app.after(0, lambda: self.lbl_status_stamp.configure(text=f"✅ تمت المصادقة بنجاح ({succ}/{total})", text_color=SUCCESS_COLOR))