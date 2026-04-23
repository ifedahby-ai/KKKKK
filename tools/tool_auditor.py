import os
import re
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from collections import Counter 
import fitz  # PyMuPDF
import pytesseract
from PIL import Image, ImageEnhance
import customtkinter as ctk

# استيراد الألوان من الإعدادات أو استخدام ألوان افتراضية
try: 
    from config import *
except ImportError: 
    BG_COLOR, PANEL_COLOR, TEXT_COLOR, SUCCESS_COLOR = "#0B1120", "#151E2E", "#F8FAFC", "#10B981"

# 🚀 استيراد مكتبة الأوتوكاد (DXF) 🚀
try: 
    import ezdxf
    from ezdxf import recover
except ImportError: 
    pass 

# ================== إعداد مسار Tesseract ==================
pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'

class AuditorTool:
    def __init__(self, app):
        self.app = app
        self.folder_var = tk.StringVar()
        self.status_var = tk.StringVar(value="مستعد للفحص...")
        
        # قاموس لتخزين مسارات الملفات في الذاكرة (من أجل خاصية الفتح المباشر)
        self.file_paths_cache = {}

    def build_ui(self, parent_frame):
        top_frame = ctk.CTkFrame(parent_frame, fg_color=PANEL_COLOR, corner_radius=15)
        top_frame.pack(fill="x", padx=15, pady=15)
        
        ctk.CTkEntry(top_frame, textvariable=self.folder_var, state='readonly', font=('Segoe UI', 12), width=400).pack(side="left", fill="x", expand=True, padx=10, pady=15)
        ctk.CTkButton(top_frame, text="📁 استعراض المجلد الأم", command=self.browse_folder, fg_color="#3498db", font=('Segoe UI', 12, 'bold')).pack(side="left", padx=10)
        self.start_btn = ctk.CTkButton(top_frame, text="🔍 بدء التدقيق الصارم", command=self.start_audit, fg_color="#27ae60", font=('Segoe UI', 14, 'bold'))
        self.start_btn.pack(side="right", padx=10)

        mid_frame = ctk.CTkFrame(parent_frame, fg_color=PANEL_COLOR, corner_radius=15)
        mid_frame.pack(fill="both", expand=True, padx=15, pady=5)
        
        style = ttk.Style()
        style.theme_use('clam')
        style.configure("Treeview", background=BG_COLOR, fieldbackground=BG_COLOR, foreground=TEXT_COLOR, rowheight=35, font=('Segoe UI', 11), borderwidth=0)
        style.configure("Treeview.Heading", font=('Segoe UI', 11, 'bold'), background="#1e272e", foreground="white")
        style.map("Treeview", background=[('selected', '#3B82F6')])

        columns = ("folder", "plan", "tab", "st", "minute", "dxf", "status")
        self.tree = ttk.Treeview(mid_frame, columns=columns, show="headings")
        self.tree.heading("folder", text="المجلد (Dossier)")
        self.tree.heading("plan", text="PLAN (PDF)")
        self.tree.heading("tab", text="TAB-A")
        self.tree.heading("st", text="ST284")
        self.tree.heading("minute", text="MINUTE-PV")
        self.tree.heading("dxf", text="PLAN (DXF)")
        self.tree.heading("status", text="حالة المطابقة (مساحة + أسماء)")
        
        self.tree.column("folder", width=100, anchor=tk.CENTER)
        self.tree.column("plan", width=110, anchor=tk.CENTER)
        self.tree.column("tab", width=110, anchor=tk.CENTER)
        self.tree.column("st", width=110, anchor=tk.CENTER)
        self.tree.column("minute", width=110, anchor=tk.CENTER)
        self.tree.column("dxf", width=110, anchor=tk.CENTER)
        self.tree.column("status", width=250, anchor=tk.CENTER)
        
        self.tree.tag_configure("match", background="#059669", foreground="white")      
        self.tree.tag_configure("mismatch", background="#DC2626", foreground="white", font=('Segoe UI', 11, 'bold'))  
        self.tree.tag_configure("missing", background="#D97706", foreground="white")
        self.tree.tag_configure(
            "dossier_alert",
            background="#DC2626",
            foreground="#FEF08A",
            font=("Segoe UI", 11, "bold"),
        )

        scroll_y = ttk.Scrollbar(mid_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscroll=scroll_y.set)
        scroll_y.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True, padx=10, pady=10)

        # ربط النقر المزدوج وإنشاء قائمة الزر الأيمن للتصفح
        self.tree.bind("<Double-1>", self.open_files_for_inspection)
        self.context_menu = tk.Menu(self.tree, tearoff=0, font=('Segoe UI', 11))
        self.context_menu.add_command(label="📂 فتح المجلد (Dossier)", command=self.open_selected_folder)
        self.context_menu.add_command(label="👁️ معاينة PLAN و ST284", command=self.open_files_for_inspection)
        self.tree.bind("<Button-3>", self.show_context_menu)

        bottom_frame = ctk.CTkFrame(parent_frame, fg_color="transparent")
        bottom_frame.pack(fill="x", padx=15, pady=10)
        
        ctk.CTkLabel(bottom_frame, textvariable=self.status_var, font=('Segoe UI', 12, 'bold')).pack(anchor="w")
        self.progress = ctk.CTkProgressBar(bottom_frame, progress_color="#3B82F6")
        self.progress.pack(fill="x", pady=5)
        self.progress.set(0)

        if hasattr(self.app, 'setup_log_widget'):
            self.log_area = self.app.setup_log_widget(ctk.CTkFrame(parent_frame, fg_color=PANEL_COLOR, corner_radius=15))
            self.log_area.master.pack(fill="both", expand=True, padx=15, pady=5)
        else:
            self.log_area = ctk.CTkTextbox(parent_frame, font=("Consolas", 13), fg_color=BG_COLOR, text_color=TEXT_COLOR)
            self.log_area.pack(fill="both", expand=True, padx=15, pady=5)
        self._configure_auditor_log_tags()

    def _configure_auditor_log_tags(self):
        """Ensure critical_alert exists when log widget was not created via app.setup_log_widget."""
        try:
            # CTkTextbox: do not pass font= to tag_config (raises AttributeError).
            self.log_area.tag_config(
                "critical_alert",
                foreground="#DC2626",
                background="#FEF08A",
                justify="right",
            )
        except Exception:
            pass

    def browse_folder(self):
        if folder := filedialog.askdirectory():
            self.folder_var.set(folder)

    def live_log(self, message, log_tag="info"):
        if log_tag == "critical_alert":
            try:
                print(f"\033[91m\033[1m{message}\033[0m", flush=True)
            except Exception:
                try:
                    print(message, flush=True)
                except Exception:
                    pass
        if hasattr(self.app, "safe_log"):
            self.app.safe_log(self.log_area, message, log_tag)
        else:

            def _ins():
                try:
                    self.log_area.insert("end", message + "\n", log_tag)
                except Exception:
                    self.log_area.insert("end", message + "\n")
                self.log_area.see("end")

            self.app.after(0, _ins)

    def live_log_dossier_plan_dxf_vs_admin(self):
        """Highly visible log + console for PLAN/DXF vs PV/ST284 discrepancy."""
        self.live_log(self.DOSSIER_PLAN_DXF_VS_ADMIN_ALERT_BANNER, "critical_alert")

    # ================== 🧱 محرك التشفير وفك التشفير (الجذر) ==================
    def decode_autocad_text(self, text):
        r"""يحول الرموز \U+XXXX إلى حروف عربية (فك التشفير للرؤية)"""
        if not text: return ""
        def replace_unicode(match):
            try: return chr(int(match.group(1), 16))
            except: return match.group(0)
        return re.sub(r'\\U\+([0-9A-Fa-f]{4})', replace_unicode, str(text), flags=re.IGNORECASE)

    def encode_arabic_for_autocad(self, text):
        r"""يحول الحروف العربية إلى رموز \U+XXXX للحفظ في الأوتوكاد (إعادة التشفير)"""
        if not text: return ""
        encoded = ""
        for char in str(text):
            if '\u0600' <= char <= '\u06FF': 
                encoded += f"\\U+{ord(char):04X}"
            else:
                encoded += char
        return encoded

    def _decode_and_clean(self, text):
        if not text: return ""
        text = self.decode_autocad_text(text)
        # حذف تنسيقات MTEXT الزائدة (لا نحذف الأرقام ولا «:» — الفاصل نصي شائع في المساحة)
        text = re.sub(r'\\f[^;]+;', '', text) 
        text = re.sub(r'\\[Aa]\d+;', '', text) 
        text = re.sub(r'\\[Hh][\d\.]+x;', '', text)
        text = re.sub(r'\\S[^^]+\^[^;]*;', ' ', text)
        text = text.replace('{', '').replace('}', '').replace('\\P', ' ').replace('\\A1;', '')
        return text.strip()

    @staticmethod
    def _sanitize_ocr_for_area(raw_ocr_text):
        """
        OCR pipeline for area lines: kill MTEXT-style phantom tokens (e.g. 4alus → lone 4),
        then keep digits and spaces. Order matters: letter-bearing words go before [^\\d\\s].
        """
        if not raw_ocr_text:
            return ""
        raw_text = str(raw_ocr_text)
        # Strict symbol purge: remove visual noise instead of mapping to digits.
        raw_text = re.sub(r"[%!*\u00B0@?]+", " ", raw_text)
        # Pre-sanitization: known Tesseract/AutoCAD garbage (before digit-only pass).
        raw_text = re.sub(
            r"\b(?:4alus|4atus|4abu|4atue|Aalus|Aatus|cm|ra)\b",
            " ",
            raw_text,
            flags=re.IGNORECASE,
        )
        # Any token that contains Latin letters (01°", 4atu, alus fragments, etc.).
        raw_text = re.sub(r"\b\w*[a-zA-Z]+\w*\b", " ", raw_text)
        # Noise removal: keep digits and spaces only.
        s = re.sub(r"[^\d\s]", " ", raw_text)
        return re.sub(r"\s+", " ", s).strip()

    DOSSIER_PLAN_DXF_VS_ADMIN_ALERT_BANNER = (
        "==================================================\n"
        "❌ انتباه خطير في الدوسي ❌\n"
        "مساحة التصميم (PLAN / DXF) تختلف عن مساحة الـ PV/ST284!\n"
        "=================================================="
    )
    DOSSIER_PLAN_DXF_VS_ADMIN_MSG_SHORT = (
        "❌ خطير: PLAN/DXF تختلف عن PV/ST284 — راجع الدوسي فوراً"
    )

    def _plan_area_vs_reference_and_dxf(self, res, reference_m2, dxf_m2):
        """
        Returns 'ref' if area matches administrative reference (ST284/PV/TAB consensus),
        'dxf' if it matches DXF but not reference (dossier / topo discrepancy — still valid PLAN read),
        'none' otherwise.
        """
        if not res:
            return "none"
        res_m2 = round(res[3], 2)
        if reference_m2 is not None and abs(res_m2 - float(reference_m2)) <= 0.05:
            return "ref"
        if dxf_m2 is not None and abs(res_m2 - float(dxf_m2)) <= 0.05:
            if reference_m2 is None or abs(res_m2 - float(reference_m2)) > 0.05:
                return "dxf"
        # Possible match (warning): blocks are readable and hectare matches reference,
        # but A/Ca differ due to OCR noise/truncation.
        if reference_m2 is not None:
            try:
                ref = float(reference_m2)
                ref_ha = int(ref // 10000)
                rem = ref - (ref_ha * 10000)
                ref_a = int(rem // 100)
                ref_ca = int(round(rem - (ref_a * 100)))
                ha, a, ca = int(res[0]), int(res[1]), int(float(res[2]))
                if ha == ref_ha and 0 <= a <= 99 and 0 <= ca <= 99 and (a != ref_a or ca != ref_ca):
                    return "near"
            except Exception:
                pass
        return "none"

    def _clean_text_for_comparison(self, text):
        text_clean = self._decode_and_clean(text)
        text_clean = re.sub(r'(الملك المسمى|Propriété dite|Propriete dite|dite|:)', '', text_clean, flags=re.IGNORECASE)
        text_clean = re.sub(r'[^\u0600-\u06FFa-zA-Z0-9\s]', '', text_clean) 
        text_clean = re.sub(r'[أإآ]', 'ا', text_clean).replace('ة', 'ه')
        return " ".join(text_clean.split()).strip().lower()

    def _extract_pdf_names(self, filepath):
        names = {"ar": "", "fr": ""}
        if not filepath: return names
        try:
            doc = fitz.open(filepath)
            for p in doc:
                text = p.get_text().replace('\n', ' ')
                if "الملك المسمى" in text:
                    m = re.search(r'الملك المسمى\s*[:\s]*(.*)', text)
                    if m: names["ar"] = self._clean_text_for_comparison(m.group(1)[:50])
                if "Propriété dite" in text or "Propriete dite" in text:
                    m = re.search(r'(Propriété|Propriete)\s*dite\s*[:\s]*(.*)', text, re.I)
                    if m: names["fr"] = self._clean_text_for_comparison(m.group(2)[:50])
            doc.close()
        except: pass
        return names

    def _extract_dxf_data(self, filepath, reference_m2=None):
        res, names = None, {"ar": "", "fr": ""}
        if 'ezdxf' not in globals(): return res, names
        try:
            try: doc, _ = recover.readfile(filepath)
            except: doc = ezdxf.readfile(filepath)
            
            all_entities = []
            for entity in doc.entitydb.values():
                if entity.dxftype() in ['TEXT', 'MTEXT', 'ATTRIB', 'ATTDEF']:
                    val = entity.text if entity.dxftype() == 'MTEXT' else entity.dxf.text
                    all_entities.append(val)

            for text in all_entities:
                decoded = self._decode_and_clean(text)
                
                # فحص المساحة
                if not res and ("contenance" in text.lower() or "مساحة" in decoded or "مساحة" in str(text)):
                    res = self._clean_and_parse_area(text, source="DXF", reference_m2=reference_m2)
                
                # فحص الأسماء
                if "الملك المسمى" in decoded or "الملك" in decoded:
                    names["ar"] = self._clean_text_for_comparison(text)
                if "propriete dite" in decoded or "propriete" in decoded or "propriété dite" in str(text).lower():
                    names["fr"] = self._clean_text_for_comparison(text)
            return res, names
        except: return res, names

    # ================== 🧱 المحلل الذكي (الخوارزمية الدقيقة للمساحات) ==================
    @staticmethod
    def _m2_from_ha_a_ca(ha, a, ca):
        return round((float(ha) * 10000) + (float(a) * 100) + float(ca), 4)

    def _from_first_area_keyword(self, s):
        """From first contenance / مساحة / surface cue onward (keeps '04 98 86 : مساحة')."""
        if not s:
            return s
        low = s.lower()
        starts = []
        for kw in ("contenance", "surface", "superficie"):
            j = low.find(kw)
            if j >= 0:
                starts.append(j)
        j_ar = s.find("مساحة")
        if j_ar >= 0:
            starts.append(j_ar)
        start = min(starts) if starts else 0
        return s[start:].strip()

    def _extract_space_separated_triple(self, text, reference_m2=None):
        """
        Cadastral contenance written as three integers separated by spaces (DXF/PDF),
        e.g. 'Contenance : 04 98 86 : مساحة' -> Ha=4, A=98, Ca=86 -> 49886 m².
        No 'Ha'/'A'/'Ca' labels required. Optional reference_m2 validates / disambiguates.
        """
        if not text:
            return None
        s = re.sub(r"\s+", " ", str(text).strip())
        triple_re = re.compile(r"(?<![\d.])(\d{1,4})\s+(\d{1,4})\s+(\d{1,4})(?!\d)")

        def pack(m):
            ha = int(m.group(1))
            a = int(m.group(2))
            g3 = m.group(3).replace(",", ".")
            ca = float(g3) if "." in g3 else float(int(g3))
            m2 = self._m2_from_ha_a_ca(ha, a, ca)
            return ha, a, ca, m2

        # With PDF/ST284 reference: pick triple whose m² is closest within tolerance.
        if reference_m2 is not None:
            ref = float(reference_m2)
            best = None
            best_d = None
            for m in triple_re.finditer(s):
                ha, a, ca, m2 = pack(m)
                m2_r = round(m2, 2)
                d = abs(m2_r - ref)
                if d <= 0.05 + 1e-6 and (best_d is None or d < best_d):
                    best, best_d = (ha, a, ca, m2), d
            if best:
                return best

        # Without reference: prefer substring from first area keyword (avoids stray triples).
        tail = self._from_first_area_keyword(s)
        for segment in (tail, s):
            if not segment.strip():
                continue
            for m in triple_re.finditer(segment):
                ha, a, ca, m2 = pack(m)
                m2_r = round(m2, 2)
                if a < 100 and ca < 100 and ha <= 9999:
                    return (ha, a, ca, m2)
        return None

    def _clean_and_parse_area(self, text, source="غير محدد", reference_m2=None):
        if not text or len(str(text).strip()) < 3: return None
        
        # تنظيف مبدئي لرموز الأوتوكاد قبل الدخول في اللوجيك الأصلي
        text = self._decode_and_clean(text)
        self.live_log(f"   [المحلل] النص قيد المعالجة (من {source}): '{text}'")

        def _ref_m2_matches(res_tuple):
            if reference_m2 is None or not res_tuple:
                return True
            return abs(round(res_tuple[3], 2) - float(reference_m2)) <= 0.05

        def _ocr_trunc_recovery(src):
            if reference_m2 is None or "OCR" not in source:
                return None
            ref = float(reference_m2)
            blocks = re.findall(r"\d+", str(src))
            if len(blocks) < 3:
                return None
            triple_sets = [blocks[:3]]
            if len(blocks) > 3 and blocks[-3:] != blocks[:3]:
                triple_sets.append(blocks[-3:])

            def _try_on_triple(b0, b1, b2):
                def _emit(ha, a, ca):
                    m2 = self._m2_from_ha_a_ca(ha, a, ca)
                    if abs(round(m2, 2) - ref) > 0.05:
                        return None
                    self.live_log(
                        f"   [المحلل] ♻️ تم التعافي الذكي (حذف ضجيج الرموز): "
                        f"{ha} Ha {a} A {float(ca)} Ca"
                    )
                    return (ha, a, ca, m2)

                # 1) Two-digit rule on all three blocks
                t0, t1, t2 = b0[:2], b1[:2], b2[:2]
                if t0 and t1 and t2:
                    r = _emit(int(t0), int(t1), float(int(t2)))
                    if r:
                        return r
                # 2) Full hectare block; truncate A and Ca only (Ha may exceed 99)
                if b0 and b1 and b2:
                    t1 = b1[:2] if len(b1) >= 2 else b1
                    t2 = b2[:2] if len(b2) >= 2 else b2
                    if t1 and t2:
                        r = _emit(int(b0), int(t1), float(int(t2)))
                        if r:
                            return r
                return None

            for trip in triple_sets:
                r = _try_on_triple(trip[0], trip[1], trip[2])
                if r:
                    return r

            # Smart re-validation: split oversized numeric OCR blocks into 2-digit chunks
            # and pick the candidate closest to administrative reference.
            expanded = []
            for b in blocks:
                if len(b) >= 3:
                    expanded.extend([b[i:i + 2] for i in range(0, len(b), 2) if b[i:i + 2]])
                else:
                    expanded.append(b)
            if len(expanded) >= 3:
                best = None
                best_d = None
                for i in range(0, len(expanded) - 2):
                    t0, t1, t2 = expanded[i], expanded[i + 1], expanded[i + 2]
                    if not (t0 and t1 and t2):
                        continue
                    try:
                        ha = int(t0[:2])
                        a = int(t1[:2])
                        ca = float(int(t2[:2]))
                        m2 = self._m2_from_ha_a_ca(ha, a, ca)
                        d = abs(round(m2, 2) - ref)
                        if best_d is None or d < best_d:
                            best_d = d
                            best = (ha, a, ca, m2)
                    except Exception:
                        continue
                if best is not None and best_d is not None and best_d <= 0.5:
                    self.live_log(
                        f"   [المحلل] ♻️ إعادة تحقق OCR ذكية (تفكيك الكتل): "
                        f"{best[0]} Ha {best[1]} A {best[2]} Ca"
                    )
                    return best

            # Back-off for 3-digit noisy blocks: try truncating to first 2 digits.
            candidates = []
            for b in blocks:
                variants = [b]
                if len(b) == 3:
                    variants.append(b[:2])
                candidates.append(variants)
            if len(candidates) >= 3:
                best = None
                best_d = None
                for v0 in candidates[0]:
                    for v1 in candidates[1]:
                        for v2 in candidates[2]:
                            try:
                                ha = int(v0)
                                a = int(v1[:2])
                                ca = float(int(v2[:2]))
                                m2 = self._m2_from_ha_a_ca(ha, a, ca)
                                d = abs(round(m2, 2) - ref)
                                if best_d is None or d < best_d:
                                    best_d = d
                                    best = (ha, a, ca, m2)
                            except Exception:
                                continue
                if best is not None and best_d is not None and best_d <= 0.5:
                    self.live_log(
                        f"   [المحلل] ♻️ Back-off OCR (قص كتلة 3 أرقام): "
                        f"{best[0]} Ha {best[1]} A {best[2]} Ca"
                    )
                    return best
            return None

        # Space-separated Ha A Ca without units (common in DXF / mixed FR-AR lines).
        if triple := self._extract_space_separated_triple(text, reference_m2=reference_m2):
            ha, a, ca, m2 = triple
            if _ref_m2_matches(triple):
                self.live_log(
                    f"   [المحلل] ✅ استخراج ثلاثي مفصول بمسافات: {ha} Ha {a} A {ca} Ca "
                    f"(≈ {round(m2, 2)} m²)"
                    + (f" — مطابق المرجع {reference_m2}" if reference_m2 is not None else "")
                )
                return triple
            if rec := _ocr_trunc_recovery(text):
                return rec
            if "OCR" not in source or reference_m2 is None:
                self.live_log(
                    f"   [المحلل] ✅ استخراج ثلاثي مفصول بمسافات: {ha} Ha {a} A {ca} Ca "
                    f"(≈ {round(m2, 2)} m²)"
                )
                return triple
            # OCR + reference: wrong triple and recovery failed — continue to classic paths

        val = text.replace('^{', '').replace('}', '').replace('$', '').replace('^', '').strip()
        val = val.replace('C8', 'Ca').replace('c8', 'ca') 
        val = val.replace('Ea', 'Ha').replace('ea', 'ha') 
        val = val.replace('g', '8').replace('G', '8')     
        
        val = re.sub(r'([Hh][Aa]?\s*)(\d{1,2})4(\s*\d+)', r'\g<1>\2 A\3', val)
        val = re.sub(r'^[\s:=]+', '', val) 
        
        # لا نستخدم ':' هنا: يقطع "Contenance : 04 98 86" ويُسقط الأرقام بالكامل.
        garbage_regex = r';|\||alu|dat|ati|atu|ali|Nature|Syst|Coordonn|environ|\bPlan\b'
        val = re.split(garbage_regex, val, flags=re.IGNORECASE)[0].strip()
        val = val[:80] 

        ha_matches = re.findall(r'(\d+)\s*[Hh][Aa](?!\w)', val, re.IGNORECASE)
        a_matches = re.findall(r'(\d+)\s*(?<![CcHh])[Aa](?!\w)', val) 
        ca_matches = re.findall(r'([\d\.,]+)\s*[Cc][Aa](?!\w)', val, re.IGNORECASE)

        if "OCR" not in source and (ha_matches or a_matches or ca_matches):
            ha = int(ha_matches[-1]) if ha_matches else 0
            a_str = a_matches[-1] if a_matches else "0"
            a = int(a_str[:2])
            
            ca_val = 0.0
            if ca_matches:
                ca_str = ca_matches[-1].replace(',', '.')
                if ca_str.endswith('.'): ca_str = ca_str[:-1]
                parts = ca_str.split('.')
                ca_val = float(f"{parts[0][:2]}.{parts[1]}") if len(parts) > 1 else float(parts[0][:2])
            
            result = (ha, a, ca_val, round((ha*10000) + (a*100) + ca_val, 4))
            self.live_log(f"   [المحلل] ✅ تم الاستخراج بنجاح عبر الحروف: {ha} Ha {a} A {ca_val} Ca")
            return result

        parts = val.split()
        blocks = []
        for p in parts:
            m = re.search(r'\d+(?:[\.,]\d+)?', p)
            if m: blocks.append(m.group().replace(',', '.'))

        if not blocks:
            if rec := _ocr_trunc_recovery(text):
                return rec
            self.live_log(f"   [المحلل] ❌ لم يتم العثور على أرقام بعد التنظيف.")
            return None

        ha, a, ca = 0, 0, 0.0
        
        if len(blocks) >= 3:
            h_str = blocks[-3]
            h_str = h_str[:2] if '.' not in h_str else h_str.split('.')[0][:2]
            ha = int(float(h_str))
            
            a_str = blocks[-2]
            a_str = a_str[:2] if '.' not in a_str else a_str.split('.')[0][:2]
            a = int(float(a_str))
            
            c_str = blocks[-1]
            if '.' not in c_str and len(c_str) > 2: c_str = c_str[:2]
            ca = float(c_str)
            
            result = (ha, a, ca, round((ha*10000) + (a*100) + ca, 4))
            if "OCR" in source and reference_m2 is not None and not _ref_m2_matches(result):
                if rec := _ocr_trunc_recovery(text):
                    return rec
            self.live_log(f"   [المحلل] ✅ تم الاستخراج (بالكتل الذكية المعالجة): {ha} Ha {a} A {ca} Ca")
            return result
            
        elif len(blocks) == 2:
            a = int(float(blocks[-2][:2]))
            ca = float(blocks[-1][:2] if '.' not in blocks[-1] and len(blocks[-1])>2 else blocks[-1])
            result = (ha, a, ca, round((ha*10000) + (a*100) + ca, 4))
            if "OCR" in source and reference_m2 is not None and not _ref_m2_matches(result):
                if rec := _ocr_trunc_recovery(text):
                    return rec
            self.live_log(f"   [المحلل] ✅ تم الاستخراج (كتلتين): 00 Ha {a} A {ca} Ca")
            return result
            
        elif len(blocks) == 1:
            d = blocks[0].replace('.', '')
            if len(d) >= 5: 
                ha = int(d[:-4])
                a = int(d[-4:-2])
                ca = float(d[-2:])
            elif len(d) >= 3: 
                a = int(d[:-2])
                ca = float(d[-2:])
            else: 
                ca = float(blocks[0])
            result = (ha, a, ca, round((ha*10000) + (a*100) + ca, 4))
            if "OCR" in source and reference_m2 is not None and not _ref_m2_matches(result):
                if rec := _ocr_trunc_recovery(text):
                    return rec
            self.live_log(f"   [المحلل] ✅ تم الاستخراج من كتلة مدمجة: {ha} Ha {a} A {ca} Ca")
            return result

        if rec := _ocr_trunc_recovery(text):
            return rec
        return None

    def _extract_plan(self, page, filename, reference_m2=None, dxf_m2=None):
        self.live_log(f"\n📄 جاري فحص ملف الـ PLAN: {filename}")
        
        for kw in ["Contenance", "contenance", "مساحة"]:
            for inst in page.search_for(kw):
                rect = fitz.Rect(0, max(0, inst.y0 - 20), page.rect.width, min(page.rect.height, inst.y1 + 20))
                text = page.get_textbox(rect).replace('\n', ' ')
                self.live_log(f"   👁️ النص المباشر: {text}")
                
                m = re.search(fr'{kw}\s*[:\s]*(.*)', text, re.IGNORECASE)
                val = (m.group(1) if m else text)[:80]
                if res := self._clean_and_parse_area(val, source="النص المباشر", reference_m2=reference_m2):
                    vs = self._plan_area_vs_reference_and_dxf(res, reference_m2, dxf_m2)
                    if vs == "ref":
                        return res
                    if vs == "dxf":
                        self.live_log_dossier_plan_dxf_vs_admin()
                        return res
                    if vs == "near":
                        self.live_log("   ⚠️ Possible Match with Warning: القراءة قريبة من المرجع لكن بها اختلاف OCR.")
                        return res
                    if reference_m2 and round(res[3], 2) != reference_m2:
                        self.live_log(f"   ⚠️ النص المباشر أرجع نتيجة خاطئة! سيتم تفعيل الـ OCR الصارم.")
                    else:
                        return res

        self.live_log(f"   🛡️ تفعيل نظام الـ OCR الصارم (الهدف المرجعي: {reference_m2 if reference_m2 else 'غير محدد'})")
        rect_bottom = fitz.Rect(0, page.rect.height * 0.50, page.rect.width, page.rect.height)
        
        strategies = [
            {"dpi": 300, "contrast": 1.5, "psm": 6, "name": "الوضع القياسي"},
            {"dpi": 400, "contrast": 2.5, "psm": 6, "name": "الدقة والتباين العالي"},
            {"dpi": 300, "contrast": 1.0, "psm": 11, "name": "وضع الكتل المبعثرة"},
            {"dpi": 500, "contrast": 2.0, "psm": 6, "name": "الدقة القصوى"}
        ]
        
        best_fallback_res = None

        for attempt, strat in enumerate(strategies):
            self.live_log(f"   🔄 محاولة {attempt+1}/4 ({strat['name']})...")
            try:
                pix = page.get_pixmap(clip=rect_bottom, dpi=strat['dpi'])
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                img = ImageEnhance.Contrast(img).enhance(strat['contrast'])
                
                ocr_text = pytesseract.image_to_string(img, config=f"--psm {strat['psm']}")
                
                for line in ocr_text.split('\n'):
                    if re.search(r'(?:Contenance|مساحة)', line, re.IGNORECASE):
                        self.live_log(f"   📸 السطر المكتشف (OCR خام): {line}")
                        m = re.search(r'(?:Contenance|مساحة)\s*[:\s]*(.*)', line, re.IGNORECASE)
                        tail = (m.group(1) if m else line)[:500]
                        val = self._sanitize_ocr_for_area(tail)
                        if not val:
                            continue
                        self.live_log(f"   📸 بعد تنقية OCR (أرقام ومسافات): '{val}'")
                        res = self._clean_and_parse_area(val, source=f"OCR {strat['name']}", reference_m2=reference_m2)
                        
                        if res:
                            vs = self._plan_area_vs_reference_and_dxf(res, reference_m2, dxf_m2)
                            if vs == "ref":
                                self.live_log(f"   🎯 نجاح ساحق! المحاولة {attempt+1} وجدت النتيجة المرجعية المطلوبة.")
                                return res
                            if vs == "dxf":
                                self.live_log_dossier_plan_dxf_vs_admin()
                                self.live_log(f"   ✅ استخراج PLAN صالح (يتطابق مع DXF) — المحاولة {attempt+1}.")
                                return res
                            if vs == "near":
                                self.live_log(f"   ⚠️ Possible Match with Warning — المحاولة {attempt+1}.")
                                return res
                            if not best_fallback_res:
                                best_fallback_res = res
            except Exception as e:
                self.live_log(f"   ❌ خطأ في المحاولة {attempt+1}: {e}")

        if best_fallback_res:
            vs = self._plan_area_vs_reference_and_dxf(best_fallback_res, reference_m2, dxf_m2)
            if vs == "dxf":
                self.live_log_dossier_plan_dxf_vs_admin()
                self.live_log("   ✅ إرجاع نتيجة PLAN المطابقة للـ DXF (قراءة صحيحة للتصميم).")
            else:
                self.live_log("   ⚠️ لم نجد النتيجة المرجعية بالضبط، سيتم إرجاع أفضل نتيجة متاحة لكشف الخطأ.")
            return best_fallback_res

        self.live_log("   ❌ الـ PLAN لم يُرجع أي نتيجة بعد جميع المحاولات الصارمة!")
        return None

    def _extract_tab_a(self, page, filename):
        self.live_log(f"\n📄 جاري فحص ملف الـ TAB-A: {filename}")
        for kw in ["adoptée", "adoptee", "ADOPTEE", "Adoptée"]:
            for inst in page.search_for(kw):
                rect_v = fitz.Rect(inst.x0 - 40, inst.y1, inst.x1 + 60, page.rect.height)
                text = page.get_textbox(rect_v).replace('\n', ' ')
                self.live_log(f"   👁️ النص المكتشف (TAB-A): {text[:50]}...")
                if res := self._clean_and_parse_area(text, source="عامود TAB-A"): 
                    return res
        return None

    def _extract_standard_global(self, text_full, filename):
        self.live_log(f"\n📄 جاري فحص ملف قياسي (ST284/MINUTE) بشكل شامل: {filename}")
        for kw in ["Adoptée", "adoptée", "ADOPTEE", "adoptee", "ADOPTE", "Adopte"]:
            for match in re.finditer(kw, text_full, re.IGNORECASE):
                window = text_full[match.end():match.end() + 150]
                self.live_log(f"   🎯 أولوية قصوى (ADOPTEE) مكتشفة: {window[:50]}...")
                if res := self._clean_and_parse_area(window, source="نص ADOPTEE الأولوية"): 
                    return res

        for kw in ["Contenance", "contenance", "Surface", "surface", "Superficie", "superficie"]:
            for match in re.finditer(kw, text_full, re.IGNORECASE):
                window = text_full[match.end():match.end() + 150]
                if "graphique" in window.lower() or "corrig" in window.lower():
                    continue
                self.live_log(f"   👁️ النص حول الكلمة '{kw}': {window[:50]}...")
                if res := self._clean_and_parse_area(window, source="النص القياسي المحيط"): 
                    return res
        return None

    def get_full_surface_data(self, filepath, reference_m2=None, dxf_m2=None):
        if not filepath: return None
        try:
            filename = os.path.basename(filepath).lower()
            
            if filename.endswith('.dxf'):
                # نستخرج فقط المساحة من الدالة المزدوجة التي ترجع (res, names)
                extracted_data = self._extract_dxf_data(filepath, reference_m2=reference_m2)
                return extracted_data[0] if extracted_data else None
                
            doc = fitz.open(filepath)
            
            if "st284" in filename or "minute" in filename or "pv" in filename:
                text_full = ""
                for p in doc: 
                    text_full += p.get_text().replace('\n', ' ') + " "
                res = self._extract_standard_global(text_full, filename)
                doc.close()
                return res
                
            for p in doc:
                if "plan" in filename: res = self._extract_plan(p, filename, reference_m2, dxf_m2)
                elif "tab-a" in filename or "tab a" in filename: res = self._extract_tab_a(p, filename)
                else: res = None
                
                if res:
                    doc.close()
                    return res
            doc.close()
        except Exception as e:
            self.live_log(f"❌ خطأ فادح أثناء قراءة {filepath}: {e}")
        return None

    def format_area(self, res):
        if res is None: return "ــــ"
        ha, a, ca, m2 = res
        ca_str = f"{int(ca):02}" if ca == int(ca) else str(ca)
        return f"{ha:02} Ha {a:02} A {ca_str} Ca"

    # ================== منطق التدقيق الصارم جداً (Strict Mode) ==================
    def start_audit(self):
        folder = self.folder_var.get()
        if not folder: 
            return messagebox.showwarning("تنبيه", "المرجو اختيار المجلد الأم!")
            
        self.log_area.delete("1.0", "end")
        self.live_log("="*50)
        self.live_log(f"🚀 بدء عملية الفحص الصارم في المجلد: {folder}")
        self.live_log("="*50)
            
        self.start_btn.configure(state="disabled")
        for item in self.tree.get_children(): self.tree.delete(item)
            
        threading.Thread(target=self.run_audit, args=(folder,), daemon=True).start()

    def run_audit(self, base_folder):
        try:
            folders = [x[0] for x in os.walk(base_folder)]
            mismatch_count = 0
            
            for i, current_dir in enumerate(folders):
                self.app.after(0, lambda v=i, t=len(folders): self.progress.set((v+1)/t))
                folder_name = os.path.basename(current_dir)
                
                # البحث عن ملفات PDF و DXF معاً
                files = [f for f in os.listdir(current_dir) if f.lower().endswith(('.pdf', '.dxf'))]
                if not files: continue
                
                self.app.after(0, lambda m=folder_name: self.status_var.set(f"🔍 فحص مجلد: {m}"))
                self.live_log(f"\n{'='*40}\n📁 الدخول إلى مجلد: {folder_name}\n{'='*40}")
                
                p_file, t_file, s_file, m_file, d_file = None, None, None, None, None
                for f in files:
                    f_low = f.lower()
                    fp = os.path.join(current_dir, f)
                    if f_low.endswith('.dxf'): d_file = fp
                    elif f_low.endswith('.pdf'):
                        if "plan" in f_low: p_file = fp
                        elif "tab-a" in f_low or "tab a" in f_low: t_file = fp
                        elif "st284" in f_low: s_file = fp
                        elif "minute" in f_low or "pv" in f_low: m_file = fp

                # تخزين المسارات للمعاينة
                self.file_paths_cache[folder_name] = {
                    "folder": current_dir,
                    "plan": p_file,
                    "st": s_file
                }
                
                # استخراج وفحص الأسماء (العربية والفرنسية)
                ref_names = {"ar": "", "fr": ""}
                if s_file: ref_names = self._extract_pdf_names(s_file)
                elif m_file: ref_names = self._extract_pdf_names(m_file)
                
                # مساحات TAB-A / ST284 / MINUTE أولاً لتمرير مرجع m² إلى محلل DXF (مثل 49886.0)
                t_res = self.get_full_surface_data(t_file)
                s_res = self.get_full_surface_data(s_file)
                m_res = self.get_full_surface_data(m_file)
                reliable_pref = [round(r[3], 2) for r in [s_res, m_res, t_res] if r is not None]
                reference_m2_pref = Counter(reliable_pref).most_common(1)[0][0] if reliable_pref else None

                dxf_names = {"ar": "", "fr": ""}
                d_res = None
                if d_file:
                    d_res, dxf_names = self._extract_dxf_data(d_file, reference_m2=reference_m2_pref)
                
                name_status = ""
                # مقارنة الإسم العربي
                if ref_names["ar"]:
                    if not dxf_names["ar"]: name_status += " | ⚠️ غياب إسم ع"
                    elif ref_names["ar"] != dxf_names["ar"]: name_status += " | ❌ خطأ إسم ع"
                # مقارنة الإسم الفرنسي
                if ref_names["fr"]:
                    if not dxf_names["fr"]: name_status += " | ⚠️ غياب إسم ف"
                    elif ref_names["fr"] != dxf_names["fr"]: name_status += " | ❌ خطأ إسم ف"
                # ---------------------------------------------------------------------

                # تحديد المساحة المرجعية لكي يبحث عنها الـ PLAN بذكاء
                reliable_m2 = [round(r[3], 2) for r in [s_res, m_res, t_res, d_res] if r is not None]
                reference_m2 = Counter(reliable_m2).most_common(1)[0][0] if reliable_m2 else None

                dxf_m2_for_plan = round(d_res[3], 2) if d_res else None
                p_res = self.get_full_surface_data(p_file, reference_m2, dxf_m2_for_plan) if p_file else None

                # التقييم النهائي الصارم يشمل DXF (5 ملفات)
                res_list = [p_res, t_res, s_res, m_res, d_res]
                m2_list = [round(r[3], 2) for r in res_list if r is not None]
                
                if not m2_list: continue

                # استخراج المساحات الفريدة
                unique_areas = set(m2_list)
                
                rp = round(p_res[3], 2) if p_res else None
                rd = round(d_res[3], 2) if d_res else None
                pref = reference_m2_pref
                dossier_plan_dxf_vs_admin = (
                    rp is not None
                    and rd is not None
                    and pref is not None
                    and abs(rp - rd) <= 0.05
                    and abs(rp - pref) > 0.05
                )
                
                status, tag = "", ""
                if len(unique_areas) == 1:
                    found_count = sum(1 for r in res_list if r is not None)
                    if found_count == 5:
                        status, tag = "✅ متطابق بالكامل (5/5)", "match"
                    else:
                        status, tag = f"⚠️ متطابق وناقص ({found_count}/5)", "missing"
                elif dossier_plan_dxf_vs_admin:
                    status = (
                        "✅ PLAN≈DXF (استخراج صحيح) | "
                        + self.DOSSIER_PLAN_DXF_VS_ADMIN_MSG_SHORT
                    )
                    tag = "dossier_alert"
                else:
                    status, tag, mismatch_count = "❌ اختلاف حقيقي في المساحة!", "mismatch", mismatch_count + 1
                    
                # دمج حالة الأسماء مع حالة المساحة وتغيير الألوان
                status += name_status
                if "❌" in name_status or "⚠️" in name_status:
                    if tag == "match": tag = "missing" # تغيير اللون للبرتقالي للفت الانتباه
                    
                self.app.after(0, lambda fn=folder_name, p=self.format_area(p_res), t=self.format_area(t_res), 
                                s=self.format_area(s_res), m=self.format_area(m_res), d=self.format_area(d_res), st=status, tg=tag: 
                                self.tree.insert("", tk.END, values=(fn, p, t, s, m, d, st), tags=(tg,)))
            
            if mismatch_count > 0:
                self.app.after(0, lambda: self.status_var.set(f"⚠️ تم العثور على {mismatch_count} أخطاء فعلية وتناقض في المساحات!"))
            else:
                self.app.after(0, lambda: self.status_var.set("✅ جميع المجلدات متطابقة بنجاح تام!"))
                
        except Exception as e:
            self.live_log(f"❌ خطأ غير متوقع: {e}")
        finally:
            self.live_log("\n🏁 انتهت عملية الفحص!")
            self.app.after(0, lambda: self.start_btn.configure(state="normal"))

    # ================== دوال المعاينة وتصفح المجلد ==================
    def show_context_menu(self, event):
        item = self.tree.identify_row(event.y)
        if item:
            self.tree.selection_set(item)
            self.context_menu.post(event.x_root, event.y_root)

    def open_selected_folder(self):
        selected = self.tree.selection()
        if not selected: return
        folder_name = self.tree.item(selected[0], "values")[0]
        folder_path = self.file_paths_cache.get(folder_name, {}).get("folder")
        if folder_path and os.path.exists(folder_path):
            os.startfile(folder_path)

    def open_files_for_inspection(self, event=None):
        selected = self.tree.selection()
        if not selected: return
        item = selected[0]
        folder_name = self.tree.item(item, "values")[0]
        paths = self.file_paths_cache.get(folder_name, {})
        plan_path = paths.get("plan")
        st_path = paths.get("st")
        opened = False
        if plan_path and os.path.exists(plan_path):
            os.startfile(plan_path)
            opened = True
        if st_path and os.path.exists(st_path):
            os.startfile(st_path)
            opened = True
        if not opened:
            messagebox.showwarning("تنبيه", "ملفات PLAN أو ST284 غير موجودة لمعاينتها.")