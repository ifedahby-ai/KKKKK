import os
import math
import threading
import tkinter as tk
from tkinter import filedialog, messagebox
import customtkinter as ctk

try:
    import ezdxf
    from ezdxf import recover
except ImportError:
    print("الرجاء تثبيت مكتبة ezdxf عبر الأمر: pip install ezdxf")

# إعدادات الألوان (نفس ستيل DAHBY PRO SUITE)
BG_COLOR = "#0B1120"
PANEL_COLOR = "#151E2E"
TEXT_COLOR = "#F8FAFC"
SUCCESS_COLOR = "#10B981"

class AutoMoveBornesApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("DAHBY - محرك تحريك أسماء البورنات 🎯")
        self.geometry("800x650")
        self.configure(fg_color=BG_COLOR)
        
        self.folder_var = tk.StringVar(value="لم يتم تحديد المجلد الأم...")
        self.offset_var = tk.StringVar(value="1.5") # مسافة الدخول الافتراضية
        
        self.build_ui()

    def build_ui(self):
        # الترويسة
        header = ctk.CTkFrame(self, fg_color=PANEL_COLOR, corner_radius=15)
        header.pack(fill="x", padx=20, pady=20)
        ctk.CTkLabel(header, text="🎯 أداة الضبط الآلي لأسماء البورنات لداخل البقعة", font=("Segoe UI", 22, "bold"), text_color="#3B82F6").pack(pady=20)

        # إعدادات المعالجة
        ctrl_frame = ctk.CTkFrame(self, fg_color="transparent")
        ctrl_frame.pack(fill="x", padx=20, pady=5)

        # 1. اختيار المجلد الأم
        row1 = ctk.CTkFrame(ctrl_frame, fg_color="transparent")
        row1.pack(fill="x", pady=10)
        ctk.CTkLabel(row1, text="1. المجلد الأم للخرائط الخام:", font=("Segoe UI", 15, "bold"), text_color=TEXT_COLOR).pack(side="right")
        ctk.CTkButton(row1, text="📂 استعراض", fg_color="#F59E0B", hover_color="#D97706", font=("Segoe UI", 13, "bold"), command=self.browse_folder).pack(side="left", padx=10)
        ctk.CTkEntry(row1, textvariable=self.folder_var, state='readonly', justify="right", font=("Segoe UI", 13)).pack(side="left", fill="x", expand=True)

        # 2. مسافة الإزاحة (Offset)
        row2 = ctk.CTkFrame(ctrl_frame, fg_color="transparent")
        row2.pack(fill="x", pady=10)
        ctk.CTkLabel(row2, text="2. مسافة إدخال النص للمركز (بالمتر/الوحدة):", font=("Segoe UI", 15, "bold"), text_color=TEXT_COLOR).pack(side="right")
        ctk.CTkEntry(row2, textvariable=self.offset_var, justify="center", width=100, font=("Segoe UI", 14, "bold")).pack(side="right", padx=15)
        ctk.CTkLabel(row2, text="💡 (مثال: 1.5 كافية لتبتعد عن الخط الأحمر)", font=("Segoe UI", 12), text_color="#64748B").pack(side="right")

        # زر التشغيل
        self.btn_run = ctk.CTkButton(self, text="⚡ بدء المعالجة الشاملة للمجلدات", height=50, font=("Segoe UI", 16, "bold"), fg_color=SUCCESS_COLOR, hover_color="#059669", command=self.start_process)
        self.btn_run.pack(fill="x", padx=20, pady=20)

        # شاشة السجل (Logs)
        self.console = ctk.CTkTextbox(self, font=("Consolas", 13), fg_color=PANEL_COLOR, text_color=TEXT_COLOR, corner_radius=10)
        self.console.pack(fill="both", expand=True, padx=20, pady=(0, 20))

    def browse_folder(self):
        folder = filedialog.askdirectory(title="اختر المجلد الأم الذي يحتوي على الخرائط الخام")
        if folder:
            self.folder_var.set(folder)

    def log(self, message):
        self.after(0, lambda: self.console.insert("end", message + "\n"))
        self.after(0, lambda: self.console.see("end"))

    def get_parcel_centroid(self, msp):
        """دالة لحساب المركز الهندسي التقريبي للبقعة بناءً على المضلعات"""
        min_x, min_y = float('inf'), float('inf')
        max_x, max_y = float('-inf'), float('-inf')
        found = False
        
        for poly in msp.query('LWPOLYLINE'):
            for pt in poly.get_points('xy'):
                min_x = min(min_x, pt[0])
                min_y = min(min_y, pt[1])
                max_x = max(max_x, pt[0])
                max_y = max(max_y, pt[1])
                found = True
                
        if found:
            return ((min_x + max_x) / 2, (min_y + max_y) / 2)
        return None

    def start_process(self):
        input_folder = self.folder_var.get()
        if "لم يتم" in input_folder or not os.path.exists(input_folder):
            messagebox.showwarning("تنبيه", "المرجو تحديد المجلد الأم أولاً!")
            return
            
        try:
            offset_dist = float(self.offset_var.get())
        except ValueError:
            messagebox.showerror("خطأ", "مسافة الإزاحة يجب أن تكون رقماً (مثال: 1.5)")
            return

        self.console.delete("1.0", "end")
        self.btn_run.configure(state="disabled")
        
        # إنشاء مجلد للمخرجات بجانب المجلد الأصلي
        output_folder = input_folder + "_MOVED_BORNES"
        os.makedirs(output_folder, exist_ok=True)
        
        threading.Thread(target=self.process_folders, args=(input_folder, output_folder, offset_dist), daemon=True).start()

    def process_folders(self, in_folder, out_folder, offset_dist):
        self.log(f"🚀 بدء المعالجة الشاملة...")
        self.log(f"📁 مجلد المخرجات: {out_folder}")
        self.log("-" * 50)
        
        total_files = 0
        modified_files = 0

        try:
            for root, dirs, files in os.walk(in_folder):
                for file in files:
                    if file.lower().endswith('.dxf'):
                        total_files += 1
                        in_path = os.path.join(root, file)
                        
                        # الحفاظ على هيكلة المجلدات الفرعية (P128, P60...)
                        rel_path = os.path.relpath(in_path, in_folder)
                        out_path = os.path.join(out_folder, rel_path)
                        os.makedirs(os.path.dirname(out_path), exist_ok=True)
                        
                        self.log(f"⏳ معالجة الخريطة: {rel_path}...")
                        
                        try:
                            # قراءة الملف بطريقة آمنة
                            try:
                                doc, _ = recover.readfile(in_path)
                            except:
                                doc = ezdxf.readfile(in_path)
                                
                            msp = doc.modelspace()
                            centroid = self.get_parcel_centroid(msp)
                            
                            if not centroid:
                                self.log(f"   ⚠️ لم يتم العثور على مضلع (LWPOLYLINE) في الملف.")
                                doc.saveas(out_path) # حفظه كما هو
                                continue
                                
                            cx, cy = centroid
                            moved_texts = 0
                            
                            # البحث عن النصوص في كالك 0 وتعديلها
                            for text in msp.query('TEXT'):
                                if text.dxf.layer == '0':
                                    txt_val = text.dxf.text.strip().upper()
                                    # إذا كان يبدأ بـ B أو رقم (مثال B2369 أو 2370)
                                    if txt_val.startswith('B') or txt_val.isdigit():
                                        pt = text.dxf.insert
                                        
                                        # حساب المسافة والزاوية نحو المركز
                                        dx = cx - pt.x
                                        dy = cy - pt.y
                                        dist_to_center = math.hypot(dx, dy)
                                        
                                        if dist_to_center > 0:
                                            # إزاحة النص نحو المركز بمسافة offset_dist
                                            move_x = (dx / dist_to_center) * offset_dist
                                            move_y = (dy / dist_to_center) * offset_dist
                                            
                                            text.dxf.insert = (pt.x + move_x, pt.y + move_y, pt.z)
                                            moved_texts += 1
                                            
                            if moved_texts > 0:
                                self.log(f"   ✅ تم سحب {moved_texts} اسم بورنة للداخل.")
                                modified_files += 1
                            else:
                                self.log(f"   ℹ️ لم يتم العثور على أسماء بورنات تحتاج للتحريك.")
                                
                            doc.saveas(out_path)
                            
                        except Exception as e:
                            self.log(f"   ❌ خطأ في قراءة/حفظ الملف: {e}")

            self.log("-" * 50)
            self.log(f"🏆 اكتملت العملية بنجاح!")
            self.log(f"📊 إحصائيات: تم فحص {total_files} خريطة، وتعديل {modified_files} خريطة.")
            
            self.after(500, lambda: messagebox.showinfo("نجاح", f"تمت العملية بنجاح!\nالملفات الجاهزة تجدها في:\n{out_folder}"))
            try:
                os.startfile(out_folder)
            except:
                pass
                
        except Exception as e:
            self.log(f"❌ حدث خطأ غير متوقع: {str(e)}")
        finally:
            self.after(0, lambda: self.btn_run.configure(state="normal"))

if __name__ == "__main__":
    app = AutoMoveBornesApp()
    app.mainloop()