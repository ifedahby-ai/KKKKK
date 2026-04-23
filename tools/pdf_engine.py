import os
import re

try:
    import fitz
except ImportError:
    fitz = None

from .arabic_filter import ARABIC_SUPPORT, ArabicSmartFilter, contains_arabic


class PDFEngine:
    def __init__(self, tool, arabic_filter):
        self.tool = tool
        self.arabic_filter = arabic_filter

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
        except Exception:
            pass
        return default_size, default_color

    @staticmethod
    def _normalize_for_match(text):
        value = ArabicSmartFilter.sanitize_mtext(text or "")
        value = re.sub(r"\s+", " ", value).strip().lower()
        return value

    @staticmethod
    def _build_formatting_aware_pattern(target):
        target = str(target or "").strip()
        if not target:
            return None
        gap = r"(?:\s+|\\P|\\[A-Za-z][^;]*;|\{|\})*"
        parts = []
        for ch in target:
            if ch.isspace():
                parts.append(gap)
            else:
                parts.append(re.escape(ch) + gap)
        try:
            return re.compile("".join(parts), re.IGNORECASE)
        except re.error:
            return None

    def _text_matches_target(self, raw_text, target, pattern):
        if not raw_text:
            return False
        if target in raw_text:
            return True
        if pattern and pattern.search(raw_text):
            return True
        return self._normalize_for_match(target) in self._normalize_for_match(raw_text)

    def _find_fuzzy_instances(self, page, target):
        pattern = self._build_formatting_aware_pattern(target)
        instances = []
        try:
            text_dict = page.get_text("dict")
            for block in text_dict.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        span_text = span.get("text", "")
                        if self._text_matches_target(span_text, target, pattern):
                            bbox = span.get("bbox")
                            if bbox and len(bbox) == 4:
                                instances.append(fitz.Rect(*bbox))
        except Exception:
            pass
        return instances

    def process_pdf(self, fn, fp, words):
        if fitz is None:
            return 0
        mod, local_count = False, 0
        try:
            doc = fitz.open(fp)
            for p in doc:
                for w_old in words:
                    w_old_clean = w_old.strip()
                    if not w_old_clean:
                        continue
                    insts = p.search_for(w_old_clean)
                    if not insts:
                        insts = self._find_fuzzy_instances(p, w_old_clean)
                    if not insts:
                        continue

                    if w_old_clean not in self.tool.learned_rules:
                        self.tool.user_decision = None
                        self.tool.wait_event.clear()
                        ctx = p.get_textbox(fitz.Rect(0, max(0, insts[0].y0 - 5), p.rect.width, insts[0].y1 + 5)).replace("\n", " ")
                        self.tool.app.after(0, lambda f=fn, wd=w_old_clean, c=ctx: self.tool.ask_user_dialog(f, wd, c))
                        self.tool.wait_event.wait()
                        self.tool.learned_rules[w_old_clean] = self.tool.user_decision
                        self.tool.save_learned_rules()
                        self.tool.app.after(0, lambda w=w_old_clean: self.tool.update_listbox_item(w))

                    decision = self.tool.learned_rules[w_old_clean]
                    if decision["action"] == "skip":
                        continue
                    w_new = decision["text"]

                    for inst in insts:
                        orig_size, orig_color = self._get_text_dna(p, inst, w_old_clean)
                        mod, local_count = True, local_count + 1
                        r = fitz.Rect(inst.x0 - 2, inst.y0 - 2, inst.x1 + 2, inst.y1 + 2)
                        pt = fitz.Point(inst.x0, inst.y1 - 2)
                        p.add_redact_annot(r, fill=(1, 1, 1))
                        p.apply_redactions()

                        if w_new:
                            font_kws = {"fontsize": orig_size, "color": orig_color}
                            if ARABIC_SUPPORT and contains_arabic(w_new):
                                if self.arabic_filter.font_exists():
                                    p.insert_font(fontname="ar_font", fontfile=self.arabic_filter.arabic_font_path)
                                    font_kws["fontname"] = "ar_font"
                                w_new_fix = self.arabic_filter.fix_arabic_text(w_new)
                            else:
                                w_new_fix = w_new
                            p.insert_text(pt, w_new_fix, **font_kws)

            if mod:
                tmp = str(fp) + ".tmp"
                doc.save(tmp)
                doc.close()
                if hasattr(self.tool.app, "hist_mgr"):
                    self.tool.app.hist_mgr.record_before(fp)
                try:
                    os.replace(tmp, fp)
                    if hasattr(self.tool.app, "hist_mgr"):
                        self.tool.app.hist_mgr.record_after(fp)
                except PermissionError:
                    base, ext = os.path.splitext(str(fp))
                    fallback_fp = f"{base}_معدل_قسريا{ext}"
                    os.replace(tmp, fallback_fp)
                    if hasattr(self.tool, "log"):
                        self.tool.log(f"⚠️ الملف مفتوح (PDF): تم إنشاء نسخة بديلة {os.path.basename(fallback_fp)}")
                self.tool.log(f"✅ تم تعديل PDF: {fn}")
            else:
                doc.close()
        except Exception as e:
            self.tool.log(f"❌ خطأ في PDF {fn}: {e}")
        return local_count
