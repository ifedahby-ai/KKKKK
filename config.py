import os

# الألوان والثيمات الموحدة للبرنامج (Dark Mode UI)
BG_COLOR = "#0B1120"         
PANEL_COLOR = "#151E2E"      
TEXT_COLOR = "#F8FAFC"       
SUCCESS_COLOR = "#10B981"  
WARNING_COLOR = "#F59E0B"  
ERROR_COLOR = "#EF4444"    

# قاموس الأدوات لتوليد القائمة الجانبية الديناميكية
THEMES = {
    "main": {"color": "#3B82F6", "name": "نظام التدقيق الذكي وتطهير الملفات", "icon": "🛡️"},
    "stamper": {"color": "#8B5CF6", "name": "وحدة المصادقة والختم الآلي (ZN)", "icon": "🔏"},
    "pv": {"color": "#10B981", "name": "المعالج المتقدم لمحاضر التحديد (PV)", "icon": "📄"},
    "dxf": {"color": "#F59E0B", "name": "المحرك الهندسي لخرائط التحديد (Acme CAD)", "icon": "📐"},
    "auditor": {"color": "#E74C3C", "name": "المدقق الماسي للمساحات (4D)", "icon": "💎"},
    "replacer": {"color": "#9B59B6", "name": "المستبدل الذكي للنصوص (الجراح)", "icon": "✍️"},
    "rinex": {"name": "محرك TORINEX", "icon": "🛰️", "color": "#06B6D4"}
}

# المسارات الثابتة الأساسية لعمل البرنامج
USER_DOCS = os.path.join(os.path.expanduser("~"), "Documents")

# مجلد سلة المهملات ومجلد النسخ الاحتياطي (الذي يعتمد عليه نظام التراجع)
TRASH_DIR = os.path.join(USER_DOCS, "ANCFCC_Trash")
BACKUP_DIR = os.path.join(USER_DOCS, "ANCFCC_Backups")

# إنشاء المجلدات أوتوماتيكياً إذا لم تكن موجودة
os.makedirs(TRASH_DIR, exist_ok=True)
os.makedirs(BACKUP_DIR, exist_ok=True)