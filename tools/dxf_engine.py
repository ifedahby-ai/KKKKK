import re
import tempfile

try:
    import ezdxf
    from ezdxf import recover
except ImportError:
    ezdxf = None
    recover = None


def decode_dxf_text(text):
    return str(text)


def encode_dxf_text(text):
    return str(text)


class DXFEngine:
    def __init__(self, tool):
        self.tool = tool

    def _read_doc_with_fallback(self, filepath):
        if ezdxf is None:
            return None

        # Community-proven default for Moroccan cadastre files.
        try:
            return ezdxf.readfile(filepath, encoding="cp1256")
        except Exception:
            pass

        # Force Arabic codepage first to avoid mojibake in memory.
        try:
            return ezdxf.readfile(filepath, encoding="windows-1256")
        except Exception:
            pass

        # 1) FORCE Arabic encoding attempts FIRST to prevent Mojibake
        for enc in ("windows-1256", "cp1256", "utf-8"):
            try:
                # Try standard readfile with explicit encoding
                return ezdxf.readfile(filepath, encoding=enc)
            except Exception:
                pass

            try:
                # Try recover readfile with explicit encoding if standard fails
                doc, _ = recover.readfile(filepath, encoding=enc)
                return doc
            except Exception:
                pass

        # 2) Raw text fallback with tolerant decode
        for enc in ("windows-1256", "cp1256", "utf-8"):
            try:
                with open(filepath, "r", encoding=enc, errors="ignore") as f:
                    content = f.read()
                return ezdxf.readstring(content)
            except Exception:
                pass

        return None

    def _iter_text_entities(self, doc):
        """Yield text-bearing entities from modelspace, INSERT attribs, and block defs."""
        if doc is None:
            return

        # Modelspace scan
        try:
            for entity in doc.modelspace():
                yield entity
                if entity.dxftype() == "INSERT":
                    try:
                        for attrib in entity.attribs:
                            yield attrib
                    except Exception:
                        pass
        except Exception:
            pass

        # Block definitions/layouts scan
        try:
            for block in doc.blocks:
                try:
                    for entity in block:
                        yield entity
                        if entity.dxftype() == "INSERT":
                            try:
                                for attrib in entity.attribs:
                                    yield attrib
                            except Exception:
                                pass
                except Exception:
                    # Keep scanning remaining blocks
                    pass
        except Exception:
            pass

    @staticmethod
    def _normalize_for_match(text):
        from .arabic_filter import ArabicSmartFilter

        value = ArabicSmartFilter.sanitize_mtext(text or "")
        value = re.sub(r"\s+", " ", value).strip().lower()
        return value

    @staticmethod
    def _build_formatting_aware_pattern(target):
        target = str(target or "").strip()
        if not target:
            return None

        # Allow optional AutoCAD formatting tokens/spaces between visible characters.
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

    def _entity_text_matches(self, raw_text, target, pattern):
        raw_text = decode_dxf_text(raw_text or "")
        if target in raw_text:
            return True
        if pattern and pattern.search(raw_text):
            return True
        return self._normalize_for_match(target) in self._normalize_for_match(raw_text)

    def _replace_in_raw_text(self, raw_text, target, replacement, pattern):
        raw_text = decode_dxf_text(raw_text or "")

        # Decode AutoCAD Unicode escapes first so replacement can happen on readable Arabic.
        raw_text_decoded = re.sub(
            r"\\U\+([0-9A-Fa-f]{4})",
            lambda m: chr(int(m.group(1), 16)),
            raw_text,
            flags=re.IGNORECASE,
        )

        normalized_target = self._normalize_for_match(target)
        normalized_raw = self._normalize_for_match(raw_text_decoded)

        # 1. Try exact match on decoded text (preserves MTEXT tags/shell when present).
        if target in raw_text_decoded:
            return raw_text_decoded.replace(target, replacement), True

        # 2. Try regex replace on decoded text.
        if pattern and pattern.search(raw_text_decoded):
            return pattern.sub(replacement, raw_text_decoded, count=1), True

        # 3. Full logical match fallback.
        if normalized_raw == normalized_target:
            return replacement, True

        # 4. Partial match fallback.
        if normalized_target and normalized_target in normalized_raw:
            return replacement if normalized_raw == normalized_target else raw_text, normalized_raw == normalized_target

        return raw_text, False

    def extract_unique_lines(self, filepath):
        unique_lines = []
        if ezdxf is None:
            return unique_lines
        try:
            doc = self._read_doc_with_fallback(filepath)
            if doc is None:
                return unique_lines

            seen = set()
            for entity in self._iter_text_entities(doc):
                try:
                    text_val = ""
                    if entity.dxftype() in ["TEXT", "ATTRIB", "ATTDEF"]:
                        text_val = decode_dxf_text(entity.dxf.text).strip()
                    elif entity.dxftype() == "MTEXT":
                        text_val = decode_dxf_text(entity.text).strip()

                    if text_val and text_val not in seen:
                        seen.add(text_val)
                        unique_lines.append(text_val)
                except Exception:
                    # Corrupted entities should never stop extraction.
                    pass
        except Exception:
            pass
        return unique_lines

    def process_dxf(self, fn, fp, words):
        if ezdxf is None:
            return 0
        local_count = 0
        try:
            doc = self._read_doc_with_fallback(fp)
            if doc is None:
                return 0

            for w_old in words:
                w_old_clean = w_old.strip()
                if not w_old_clean:
                    continue

                word_found = False
                for entity in self._iter_text_entities(doc):
                    try:
                        if entity.dxftype() in ["TEXT", "ATTRIB", "ATTDEF"]:
                            if self._normalize_for_match(entity.dxf.text) == self._normalize_for_match(w_old_clean):
                                word_found = True
                                break
                        elif entity.dxftype() == "MTEXT":
                            if self._normalize_for_match(entity.text) == self._normalize_for_match(w_old_clean):
                                word_found = True
                                break
                    except Exception:
                        pass

                if word_found:
                    if w_old_clean not in self.tool.learned_rules:
                        self.tool.user_decision = None
                        self.tool.wait_event.clear()
                        self.tool.app.after(0, lambda f=fn, wd=w_old_clean: self.tool.ask_user_dialog(f, wd, "الكلمة موجودة في خريطة الأوتوكاد (DXF)"))
                        self.tool.wait_event.wait()
                        self.tool.learned_rules[w_old_clean] = self.tool.user_decision
                        self.tool.save_learned_rules()
                        self.tool.app.after(0, lambda w=w_old_clean: self.tool.update_listbox_item(w))

                    decision = self.tool.learned_rules[w_old_clean]
                    if decision["action"] == "skip":
                        continue
                    w_new = decision["text"]
                    local_count += self.replace_in_dxf(doc, fp, w_old_clean, w_new)

            if local_count > 0:
                self.tool.log(f"📐 تم التعديل الجذري في خريطة DXF: {fn}")
        except Exception as e:
            self.tool.log(f"❌ خطأ في DXF {fn}: {e}")
        return local_count

    def replace_in_dxf(self, doc, fp, target_word, new_word):
        """
        General purpose DXF replacer driven entirely by the UI inputs with VERBOSE logging.
        No hardcoded strings allowed.
        """
        if doc is None:
            return 0
        modified_count = 0
        pattern = self._build_formatting_aware_pattern(target_word)

        file_name = getattr(fp, "name", str(fp))
        if hasattr(self.tool, "log"):
            self.tool.log("=====================================")
            self.tool.log(f"🚀 بدء المعالجة الجراحية للملف: {file_name}")
            self.tool.log(f"🎯 الكلمة المستهدفة: {repr(target_word)}")
            self.tool.log(f"✏️ الكلمة البديلة: {repr(new_word)}")

        for entity in self._iter_text_entities(doc):
            try:
                if entity.dxftype() in ["TEXT", "MTEXT"]:
                    original_text = decode_dxf_text(entity.dxf.text if entity.dxftype() == "TEXT" else entity.text)

                    # Dynamically replace based on user UI input
                    updated_text, changed = self._replace_in_raw_text(original_text, target_word, new_word, pattern)

                    if changed and updated_text != original_text:
                        if hasattr(self.tool, "log"):
                            self.tool.log("\n--- 🔍 كيان متطابق (Match Found) ---")
                            self.tool.log(f"📌 نوع الكيان (Type): {entity.dxftype()}")
                            self.tool.log(f"📥 النص الأصلي (Raw): {repr(original_text)}")
                            self.tool.log(f"📤 النص الجديد (New): {repr(updated_text)}")

                        if entity.dxftype() == "TEXT":
                            entity.dxf.text = updated_text
                        else:
                            entity.text = updated_text
                        modified_count += 1
                        if hasattr(self.tool, "log"):
                            self.tool.log("✅ [تم الاستبدال بنجاح]")
            except Exception:
                pass

        if modified_count <= 0:
            if hasattr(self.tool, "log"):
                self.tool.log("🏁 النتيجة: لم يتم العثور على الكلمة المستهدفة.")
            return 0

        # --- Safe Save Logic ---
        if hasattr(self.tool.app, "hist_mgr"):
            self.tool.app.hist_mgr.record_before(fp)

        try:
            doc.header["$DWGCODEPAGE"] = "ANSI_1256"
        except Exception:
            if "$DWGCODEPAGE" in doc.header:
                doc.header["$DWGCODEPAGE"] = "ANSI_1256"
        if "$SYSCODEPAGE" in doc.header:
            doc.header["$SYSCODEPAGE"] = "ANSI_1256"

        try:
            try:
                doc.save(fp, encoding="cp1256")
            except TypeError:
                doc.save(fp)
        except Exception:
            try:
                import os
                import tempfile
                tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".dxf")
                tmp_path = tmp.name
                tmp.close()
                if "$DWGCODEPAGE" in doc.header:
                    doc.header["$DWGCODEPAGE"] = "ANSI_1256"
                try:
                    doc.saveas(tmp_path, encoding="cp1256")
                except TypeError:
                    doc.saveas(tmp_path)
                os.replace(tmp_path, fp)
            except Exception as e:
                if hasattr(self.tool, "log"):
                    self.tool.log(f"❌ فشل الحفظ: {e}")
                return 0

        if hasattr(self.tool.app, "hist_mgr"):
            self.tool.app.hist_mgr.record_after(fp)
        return modified_count

    def universal_quick_fix(self, fp, custom_rules):
        """
        Executes the hardcoded Oujda master regex first, then dynamically converts
        and executes any plain-text custom rules passed from the UI manager.
        """
        if ezdxf is None:
            return False

        # Helper: Converts plain text like "اقليم الناظور" into AutoCAD-proof regex.
        def build_smart_regex(plain_text):
            if not plain_text:
                return None
            words = [re.escape(w) for w in plain_text.strip().split()]
            return r"\s*(?:\\P)?\s*".join(words)

        # THE MASTER OUJDA RULES (UNTOUCHABLE CORE LOGIC)
        oujda_ar_regex = r"اقليم\s+وجدة\s*-\s*أنكاد\s*(?:\\P)?\s*دائرة\s+أحواز\s+وجدة\s+الجنوبية"
        oujda_ar_new = "عمالة وجدة أنكاد "
        oujda_fr_regex = r"(?:Pce|Pr[eé]fecture|Province)\s+d'Oujda-Angad\s*,\s*(?:\\P)?\s*Cle\s+(?:de\s+Distri[ce]t\s+sud\s+d'oujda\s+d'ahwaz|d'Oujda\s+banlieue\s+sud)\s*,\s*(?:\\P)?\s*Cne\.\s*MESTFERKI"
        oujda_fr_new = "Prefecture d'Oujda-Angad, Cne. MESTFERKI"

        try:
            try:
                doc = ezdxf.readfile(fp, encoding="cp1256")
            except Exception:
                try:
                    doc, _ = recover.readfile(fp, encoding="cp1256")
                except Exception:
                    doc = self._read_doc_with_fallback(fp)
            if doc is None:
                return False

            modified = 0
            if hasattr(self.tool, "log"):
                file_name = getattr(fp, "name", str(fp))
                self.tool.log("=====================================")
                self.tool.log(f"🚀 بدء القنص الشامل للملف: {file_name}")

            for entity in self._iter_text_entities(doc):
                try:
                    if entity.dxftype() in ["TEXT", "MTEXT"]:
                        original_text = decode_dxf_text(entity.dxf.text if entity.dxftype() == "TEXT" else entity.text)

                        # Decode AutoCAD Unicode FIRST
                        raw_text_decoded = re.sub(
                            r"\\U\+([0-9A-Fa-f]{4})",
                            lambda m: chr(int(m.group(1), 16)),
                            original_text,
                            flags=re.IGNORECASE,
                        )

                        updated_text = raw_text_decoded
                        entity_modified = False

                        # --- 1. RUN MASTER OUJDA RULES ---
                        ar_pat_master = re.compile(oujda_ar_regex, re.IGNORECASE)
                        if ar_pat_master.search(updated_text):
                            updated_text = ar_pat_master.sub(oujda_ar_new, updated_text)
                            entity_modified = True

                        fr_pat_master = re.compile(oujda_fr_regex, re.IGNORECASE)
                        if fr_pat_master.search(updated_text):
                            updated_text = fr_pat_master.sub(oujda_fr_new, updated_text)
                            entity_modified = True

                        # --- 2. RUN CUSTOM UI RULES (Dynamically converted from plain text) ---
                        if custom_rules:
                            for _, rule_data in custom_rules.items():
                                if rule_data.get("ar_old"):
                                    smart_ar = build_smart_regex(rule_data["ar_old"])
                                    ar_pat = re.compile(smart_ar, re.IGNORECASE)
                                    if ar_pat.search(updated_text):
                                        updated_text = ar_pat.sub(rule_data["ar_new"], updated_text)
                                        entity_modified = True

                                if rule_data.get("fr_old"):
                                    smart_fr = build_smart_regex(rule_data["fr_old"])
                                    fr_pat = re.compile(smart_fr, re.IGNORECASE)
                                    if fr_pat.search(updated_text):
                                        updated_text = fr_pat.sub(rule_data["fr_new"], updated_text)
                                        entity_modified = True

                        if entity_modified:
                            if entity.dxftype() == "TEXT":
                                entity.dxf.text = updated_text
                            else:
                                entity.text = updated_text
                            modified += 1
                except Exception:
                    pass

            if modified <= 0:
                if hasattr(self.tool, "log"):
                    self.tool.log("🏁 النتيجة: لم يتم العثور على أي جملة مستهدفة في هذا الملف.")
                return False

            # --- Safe Save Logic ---
            if hasattr(self.tool.app, "hist_mgr"):
                self.tool.app.hist_mgr.record_before(fp)
            if "$DWGCODEPAGE" in doc.header:
                doc.header["$DWGCODEPAGE"] = "ANSI_1256"
            try:
                try:
                    doc.save(fp, encoding="cp1256")
                except TypeError:
                    doc.save(fp)
            except Exception:
                import os
                import tempfile
                tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".dxf")
                tmp_path = tmp.name
                tmp.close()
                if "$DWGCODEPAGE" in doc.header:
                    doc.header["$DWGCODEPAGE"] = "ANSI_1256"
                try:
                    doc.saveas(tmp_path, encoding="cp1256")
                except TypeError:
                    doc.saveas(tmp_path)
                os.replace(tmp_path, fp)
            if hasattr(self.tool.app, "hist_mgr"):
                self.tool.app.hist_mgr.record_after(fp)

            return True
        except Exception as e:
            if hasattr(self.tool, "log"):
                self.tool.log(f"❌ خطأ فادح: {e}")
            return False
