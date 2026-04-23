import re
import os

try:
    import docx
except ImportError:
    docx = None

try:
    import openpyxl
except ImportError:
    openpyxl = None


class WordExcelEngine:
    def __init__(self, tool):
        self.tool = tool

    def process_word(self, fn, fp, words):
        if docx is None:
            return 0
        local_count = 0
        try:
            doc = docx.Document(fp)
            mod = False

            def replace_in_paragraph(p, old_w, new_w):
                replaced_any = False
                while old_w in p.text:
                    start_index = p.text.find(old_w)
                    if start_index == -1:
                        break
                    end_index = start_index + len(old_w)
                    run_offsets = []
                    current_offset = 0
                    for r in p.runs:
                        run_offsets.append((current_offset, current_offset + len(r.text), r))
                        current_offset += len(r.text)
                    runs_to_modify = []
                    for start, end, r in run_offsets:
                        if start < end_index and end > start_index:
                            runs_to_modify.append((start, end, r))
                    if not runs_to_modify:
                        break
                    first_run_start, _, first_run = runs_to_modify[0]
                    prefix = first_run.text[:max(0, start_index - first_run_start)]
                    last_run_start, _, last_run = runs_to_modify[-1]
                    suffix = last_run.text[max(0, end_index - last_run_start):]
                    first_run.text = prefix + new_w + suffix
                    for _, _, r in runs_to_modify[1:]:
                        r.text = ""
                    replaced_any = True
                return replaced_any

            def process_blocks(container, w_old, w_new):
                found = False
                for p in getattr(container, "paragraphs", []):
                    if replace_in_paragraph(p, w_old, w_new):
                        found = True
                for table in getattr(container, "tables", []):
                    for row in table.rows:
                        for cell in row.cells:
                            for p in cell.paragraphs:
                                if replace_in_paragraph(p, w_old, w_new):
                                    found = True
                return found

            for w_old in words:
                w_old_clean = w_old.strip()
                if not w_old_clean:
                    continue
                word_found = False

                for p in doc.paragraphs:
                    if w_old_clean in p.text:
                        word_found = True
                for table in doc.tables:
                    for row in table.rows:
                        for cell in row.cells:
                            for p in cell.paragraphs:
                                if w_old_clean in p.text:
                                    word_found = True

                if not word_found:
                    for section in doc.sections:
                        for header in [section.header, section.first_page_header, section.even_page_header]:
                            if header:
                                for p in header.paragraphs:
                                    if w_old_clean in p.text:
                                        word_found = True
                                for table in header.tables:
                                    for row in table.rows:
                                        for cell in row.cells:
                                            for p in cell.paragraphs:
                                                if w_old_clean in p.text:
                                                    word_found = True
                        for footer in [section.footer, section.first_page_footer, section.even_page_footer]:
                            if footer:
                                for p in footer.paragraphs:
                                    if w_old_clean in p.text:
                                        word_found = True
                                for table in footer.tables:
                                    for row in table.rows:
                                        for cell in row.cells:
                                            for p in cell.paragraphs:
                                                if w_old_clean in p.text:
                                                    word_found = True

                if word_found:
                    if w_old_clean not in self.tool.learned_rules:
                        self.tool.user_decision = None
                        self.tool.wait_event.clear()
                        self.tool.app.after(0, lambda f=fn, wd=w_old_clean: self.tool.ask_user_dialog(f, wd, "تم العثور على الكلمة في ملف الوورد (Word)"))
                        self.tool.wait_event.wait()
                        self.tool.learned_rules[w_old_clean] = self.tool.user_decision
                        self.tool.save_learned_rules()
                        self.tool.app.after(0, lambda w=w_old_clean: self.tool.update_listbox_item(w))

                    decision = self.tool.learned_rules[w_old_clean]
                    if decision["action"] == "skip":
                        continue
                    w_new = decision["text"]

                    if process_blocks(doc, w_old_clean, w_new):
                        mod = True
                    for section in doc.sections:
                        for header in [section.header, section.first_page_header, section.even_page_header]:
                            if header and process_blocks(header, w_old_clean, w_new):
                                mod = True
                        for footer in [section.footer, section.first_page_footer, section.even_page_footer]:
                            if footer and process_blocks(footer, w_old_clean, w_new):
                                mod = True

                    local_count += 1

            if mod:
                if hasattr(self.tool.app, "hist_mgr"):
                    self.tool.app.hist_mgr.record_before(fp)
                try:
                    doc.save(fp)
                    if hasattr(self.tool.app, "hist_mgr"):
                        self.tool.app.hist_mgr.record_after(fp)
                except PermissionError:
                    base, ext = os.path.splitext(str(fp))
                    fallback_fp = f"{base}_معدل_قسريا{ext}"
                    doc.save(fallback_fp)
                    if hasattr(self.tool, "log"):
                        self.tool.log(f"⚠️ الملف مفتوح (Word): تم إنشاء نسخة بديلة {os.path.basename(fallback_fp)}")
                self.tool.log(f"📝 تم التعديل في Word: {fn}")
        except Exception as e:
            self.tool.log(f"❌ خطأ غير متوقع في Word {fn}: {e}")
        return local_count

    def process_excel(self, fn, fp, words):
        if openpyxl is None:
            return 0
        local_count = 0
        try:
            wb = openpyxl.load_workbook(fp)
            mod = False
            for w_old in words:
                w_old_clean = w_old.strip()
                if not w_old_clean:
                    continue

                word_found = False
                for sheet in wb.worksheets:
                    for row in sheet.iter_rows():
                        for cell in row:
                            if cell.value and isinstance(cell.value, str) and w_old_clean in cell.value:
                                word_found = True
                                break

                if word_found:
                    if w_old_clean not in self.tool.learned_rules:
                        self.tool.user_decision = None
                        self.tool.wait_event.clear()
                        self.tool.app.after(0, lambda f=fn, wd=w_old_clean: self.tool.ask_user_dialog(f, wd, "الكلمة موجودة في الإكسيل (Excel)"))
                        self.tool.wait_event.wait()
                        self.tool.learned_rules[w_old_clean] = self.tool.user_decision
                        self.tool.save_learned_rules()
                        self.tool.app.after(0, lambda w=w_old_clean: self.tool.update_listbox_item(w))

                    decision = self.tool.learned_rules[w_old_clean]
                    if decision["action"] == "skip":
                        continue
                    w_new = decision["text"]

                    for sheet in wb.worksheets:
                        for row in sheet.iter_rows():
                            for cell in row:
                                if cell.value and isinstance(cell.value, str) and w_old_clean in cell.value:
                                    cell.value = cell.value.replace(w_old_clean, w_new)
                                    mod, local_count = True, local_count + 1
            if mod:
                if hasattr(self.tool.app, "hist_mgr"):
                    self.tool.app.hist_mgr.record_before(fp)
                try:
                    wb.save(fp)
                    if hasattr(self.tool.app, "hist_mgr"):
                        self.tool.app.hist_mgr.record_after(fp)
                except PermissionError:
                    base, ext = os.path.splitext(str(fp))
                    fallback_fp = f"{base}_معدل_قسريا{ext}"
                    wb.save(fallback_fp)
                    if hasattr(self.tool, "log"):
                        self.tool.log(f"⚠️ الملف مفتوح (Excel): تم إنشاء نسخة بديلة {os.path.basename(fallback_fp)}")
                self.tool.log(f"📊 تم التعديل في Excel: {fn}")
        except Exception as e:
            self.tool.log(f"❌ خطأ في Excel {fn}: {e}")
        return local_count

    def extract_word_lines(self, filepath):
        unique_lines = []
        if docx is None:
            return unique_lines
        doc = docx.Document(filepath)

        def extract_from_blocks(container):
            for p in getattr(container, "paragraphs", []):
                phrases = [t.strip() for t in re.split(r"[\n\t]+| {3,}", p.text) if len(t.strip()) > 1]
                for phrase in phrases:
                    if phrase not in unique_lines:
                        unique_lines.append(phrase)
            for table in getattr(container, "tables", []):
                for row in table.rows:
                    for cell in row.cells:
                        for p in cell.paragraphs:
                            phrases = [t.strip() for t in re.split(r"[\n\t]+| {3,}", p.text) if len(t.strip()) > 1]
                            for phrase in phrases:
                                if phrase not in unique_lines:
                                    unique_lines.append(phrase)

        extract_from_blocks(doc)
        for section in doc.sections:
            for header in [section.header, section.first_page_header, section.even_page_header]:
                if header:
                    extract_from_blocks(header)
            for footer in [section.footer, section.first_page_footer, section.even_page_footer]:
                if footer:
                    extract_from_blocks(footer)
        return unique_lines

    def extract_excel_lines(self, filepath):
        unique_lines = []
        if openpyxl is None:
            return unique_lines
        wb = openpyxl.load_workbook(filepath, data_only=True)
        for sheet in wb.worksheets:
            for row in sheet.iter_rows(values_only=True):
                for cell in row:
                    if cell and isinstance(cell, str) and cell.strip():
                        val = cell.strip()
                        if val not in unique_lines:
                            unique_lines.append(val)
        return unique_lines
