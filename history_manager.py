import os
import shutil
import time
from config import USER_DOCS

class ActionHistoryManager:
    def __init__(self):
        self.history_dir = os.path.join(USER_DOCS, "ANCFCC_Action_History")
        os.makedirs(self.history_dir, exist_ok=True)
        self.undo_stack = []
        self.redo_stack = []
        self.current_batch = None
        
    def start_batch(self, name):
        if self.current_batch: self.commit_batch()
        self.current_batch = {"name": name, "id": str(int(time.time()*1000)), "changes": {}}
        
    def _copy_item(self, src, dst):
        if os.path.isdir(src):
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)

    def record_before(self, path):
        if not self.current_batch: return
        if path not in self.current_batch["changes"]:
            self.current_batch["changes"][path] = {"before": None, "after": None}
            
        if os.path.exists(path):
            is_dir = os.path.isdir(path)
            suffix = "_before_dir" if is_dir else "_before.bak"
            safe_path = os.path.join(self.history_dir, f"{os.path.basename(path)}_{self.current_batch['id']}{suffix}")
            self._copy_item(path, safe_path)
            self.current_batch["changes"][path]["before"] = safe_path

    def record_after(self, path):
        if not self.current_batch: return
        if path not in self.current_batch["changes"]:
            self.current_batch["changes"][path] = {"before": None, "after": None}
            
        if os.path.exists(path):
            is_dir = os.path.isdir(path)
            suffix = "_after_dir" if is_dir else "_after.bak"
            safe_path = os.path.join(self.history_dir, f"{os.path.basename(path)}_{self.current_batch['id']}{suffix}")
            self._copy_item(path, safe_path)
            self.current_batch["changes"][path]["after"] = safe_path

    def commit_batch(self, callback=None):
        if self.current_batch and self.current_batch["changes"]:
            self.undo_stack.append(self.current_batch)
            self.redo_stack.clear() 
            self.current_batch = None
        else: 
            self.current_batch = None
            
        # 🚀 التحديث الأهم: استدعاء التحديث لتنشيط الأزرار في كل الحالات
        if callback: callback()

    def _restore_item(self, safe_path, target_path):
        if os.path.exists(target_path):
            if os.path.isdir(target_path): shutil.rmtree(target_path)
            else: os.remove(target_path)
            
        if safe_path and os.path.exists(safe_path):
            os.makedirs(os.path.dirname(target_path), exist_ok=True)
            if os.path.isdir(safe_path): shutil.copytree(safe_path, target_path)
            else: shutil.copy2(safe_path, target_path)

    def undo(self):
        if not self.undo_stack: return False, "لا توجد عمليات"
        batch = self.undo_stack.pop()
        for path, states in batch["changes"].items():
            self._restore_item(states.get("before"), path)
        self.redo_stack.append(batch)
        return True, batch["name"]

    def redo(self):
        if not self.redo_stack: return False, "لا توجد عمليات"
        batch = self.redo_stack.pop()
        for path, states in batch["changes"].items():
            self._restore_item(states.get("after"), path)
        self.undo_stack.append(batch)
        return True, batch["name"]

    def get_history(self):
        history = {}
        for batch in self.undo_stack:
            batch_id = str(batch.get("id", ""))
            if not batch_id:
                continue
            changes = batch.get("changes", {})
            valid_changes = {}
            for path, states in changes.items():
                before_path = (states or {}).get("before")
                if before_path and os.path.exists(before_path):
                    valid_changes[path] = states
            if valid_changes:
                ts = None
                try:
                    ts = int(batch_id) / 1000.0
                except Exception:
                    ts = None
                date_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts)) if ts else "Unknown"
                history[batch_id] = {
                    "id": batch_id,
                    "name": batch.get("name", "Batch"),
                    "date": date_str,
                    "files": list(valid_changes.keys()),
                    "changes": valid_changes,
                }
        return history

    def rollback_batch(self, batch_id):
        batch_id = str(batch_id)
        target_batch = None
        for batch in self.undo_stack:
            if str(batch.get("id")) == batch_id:
                target_batch = batch
                break

        if target_batch is None:
            return False, "لم يتم العثور على الدفعة المطلوبة"

        changes = target_batch.get("changes", {})
        restored = 0
        for path, states in changes.items():
            before_path = (states or {}).get("before")
            if before_path and os.path.exists(before_path):
                self._restore_item(before_path, path)
                restored += 1

        if restored <= 0:
            return False, "لا توجد نسخ احتياطية صالحة للاسترجاع"

        return True, target_batch.get("name", "Batch")