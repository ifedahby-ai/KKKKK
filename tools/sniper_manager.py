import json
import os
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk


class SniperRulesManager:
    def __init__(self, app):
        self.app = app
        self.rule_file = os.path.join("tools", "sniper_rules.json")
        self.rules = self.load_rules()

    def load_rules(self):
        clean_default = {
            "مثال_توضيحي_فقط": {
                "ar_old": "اقليم الناظور",
                "ar_new": "عمالة الناظور",
                "fr_old": "Province de Nador",
                "fr_new": "Prefecture de Nador",
            }
        }
        os.makedirs(os.path.dirname(self.rule_file), exist_ok=True)
        # Overwrite to clean up any old Regex garbage automatically
        with open(self.rule_file, "w", encoding="utf-8") as f:
            json.dump(clean_default, f, ensure_ascii=False, indent=4)
        return clean_default

    def save_rules(self):
        os.makedirs(os.path.dirname(self.rule_file), exist_ok=True)
        with open(self.rule_file, "w", encoding="utf-8") as f:
            json.dump(self.rules, f, ensure_ascii=False, indent=4)

    def open_ui(self):
        win = ctk.CTkToplevel(self.app)
        win.title("إعدادات القناص الشامل")
        win.geometry("800x600")
        win.grab_set()
        win.attributes("-topmost", True)

        main_frame = ctk.CTkFrame(win)
        main_frame.pack(fill="both", expand=True, padx=10, pady=10)

        left_panel = ctk.CTkFrame(main_frame, width=200)
        left_panel.pack(side="left", fill="y", padx=(0, 10))

        right_panel = ctk.CTkFrame(main_frame)
        right_panel.pack(side="right", fill="both", expand=True)

        ctk.CTkLabel(left_panel, text="القواعد الحالية", font=("Segoe UI", 14, "bold")).pack(pady=10)
        listbox = ctk.CTkListbox(left_panel, font=("Segoe UI", 12)) if hasattr(ctk, "CTkListbox") else None
        _ = listbox  # keep explicit parity with requested structure

        # Fallback list UI with buttons
        list_frame = ctk.CTkScrollableFrame(left_panel)
        list_frame.pack(fill="both", expand=True, padx=5, pady=5)

        # Editor Variables
        current_rule_name = tk.StringVar()
        ar_old_var = tk.StringVar()
        ar_new_var = tk.StringVar()
        fr_old_var = tk.StringVar()
        fr_new_var = tk.StringVar()

        def load_rule_to_editor(r_name):
            current_rule_name.set(r_name)
            ar_old_var.set(self.rules[r_name].get("ar_old", ""))
            ar_new_var.set(self.rules[r_name].get("ar_new", ""))
            fr_old_var.set(self.rules[r_name].get("fr_old", ""))
            fr_new_var.set(self.rules[r_name].get("fr_new", ""))

        def refresh_list():
            for widget in list_frame.winfo_children():
                widget.destroy()
            for r_name in self.rules.keys():
                btn = ctk.CTkButton(
                    list_frame,
                    text=r_name,
                    fg_color="transparent",
                    text_color=("black", "white"),
                    hover_color="#3B82F6",
                    anchor="w",
                    command=lambda n=r_name: load_rule_to_editor(n),
                )
                btn.pack(fill="x", pady=2)
            if self.rules:
                load_rule_to_editor(list(self.rules.keys())[0])

        refresh_list()

        # Editor UI
        ctk.CTkLabel(right_panel, text="تحرير قاعدة", font=("Segoe UI", 16, "bold"), anchor="w").pack(fill="x", pady=(10, 5), padx=10)

        ctk.CTkLabel(right_panel, text="اسم القاعدة", anchor="w").pack(fill="x", padx=10)
        ctk.CTkEntry(right_panel, textvariable=current_rule_name).pack(fill="x", padx=10, pady=(0, 10))

        ctk.CTkLabel(right_panel, text="النص القديم (عربي)", anchor="w").pack(fill="x", padx=10)
        ctk.CTkEntry(right_panel, textvariable=ar_old_var, justify="right", font=("Arial", 14)).pack(fill="x", padx=10, pady=(0, 10))

        ctk.CTkLabel(right_panel, text="النص الجديد (عربي)", anchor="w").pack(fill="x", padx=10)
        ctk.CTkEntry(right_panel, textvariable=ar_new_var, justify="right", font=("Arial", 14)).pack(fill="x", padx=10, pady=(0, 10))

        ctk.CTkLabel(right_panel, text="النص القديم (فرنسي)", anchor="w").pack(fill="x", padx=10)
        ctk.CTkEntry(right_panel, textvariable=fr_old_var).pack(fill="x", padx=10, pady=(0, 10))

        ctk.CTkLabel(right_panel, text="النص الجديد (فرنسي)", anchor="w").pack(fill="x", padx=10)
        ctk.CTkEntry(right_panel, textvariable=fr_new_var).pack(fill="x", padx=10, pady=(0, 10))

        def save_current():
            name = current_rule_name.get().strip()
            if not name:
                return messagebox.showwarning("تنبيه", "أدخل اسم القاعدة")
            self.rules[name] = {
                "ar_old": ar_old_var.get(),
                "ar_new": ar_new_var.get(),
                "fr_old": fr_old_var.get(),
                "fr_new": fr_new_var.get(),
            }
            self.save_rules()
            refresh_list()
            messagebox.showinfo("نجاح", "تم حفظ القاعدة بنجاح!")

        def delete_current():
            name = current_rule_name.get().strip()
            if name in self.rules:
                del self.rules[name]
                self.save_rules()
                current_rule_name.set("")
                ar_old_var.set("")
                ar_new_var.set("")
                fr_old_var.set("")
                fr_new_var.set("")
                refresh_list()

        btn_frame = ctk.CTkFrame(right_panel, fg_color="transparent")
        btn_frame.pack(fill="x", padx=10, pady=20)

        ctk.CTkButton(btn_frame, text="حفظ 💾", fg_color="#10B981", hover_color="#059669", command=save_current).pack(side="left", expand=True, padx=5)
        ctk.CTkButton(btn_frame, text="حذف 🗑️", fg_color="#EF4444", hover_color="#DC2626", command=delete_current).pack(side="left", expand=True, padx=5)
