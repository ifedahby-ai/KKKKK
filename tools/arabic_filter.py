import os
import re

try:
    import arabic_reshaper
    from bidi.algorithm import get_display
    ARABIC_SUPPORT = True
except ImportError:
    ARABIC_SUPPORT = False


def contains_arabic(text):
    return any("\u0600" <= c <= "\u06FF" for c in str(text))


class ArabicSmartFilter:
    def __init__(self, arabic_font_path="C:/Windows/Fonts/arial.ttf"):
        self.arabic_font_path = arabic_font_path

    def font_exists(self):
        return os.path.exists(self.arabic_font_path)

    def fix_arabic_text(self, text):
        if ARABIC_SUPPORT and contains_arabic(text):
            try:
                return get_display(arabic_reshaper.reshape(text))
            except Exception:
                return text
        return text

    @staticmethod
    def sanitize_mtext(text):
        text = str(text or "")

        # AutoCAD paragraph break => space
        text = text.replace("\\P", " ")
        text = text.replace("\\p", " ")

        # Decode Unicode escapes like \U+0627
        text = re.sub(
            r"\\U\+([0-9A-Fa-f]{4})",
            lambda m: chr(int(m.group(1), 16)),
            text,
        )

        # Remove font definitions like: \fTimes New Roman|b1|i0|c178|p18;
        text = re.sub(r"\\f[^;]*;", "", text, flags=re.IGNORECASE)

        # Remove alignment codes like: \A1;
        text = re.sub(r"\\A\d+;", "", text, flags=re.IGNORECASE)

        # Remove height/scale formatting like: \H0.7x; \H0.8x;
        text = re.sub(r"\\H[0-9]*\.?[0-9]+x?;", "", text, flags=re.IGNORECASE)

        # Remove stacked formatting marker only, keep the actual payload text
        # Example: \SHa^ ; -> Ha
        text = re.sub(r"\\S([^;]*?)(?:\^|/)\s*;", r"\1", text, flags=re.IGNORECASE)

        # Remove leftover simple mtext formatting commands
        text = re.sub(r"\\[CcFfKkLlOoPpQqTtWw][^;]*;", "", text)
        text = re.sub(r"\\[A-Za-z][^;]*;", "", text)

        # Remove braces wrappers
        text = text.replace("{", "").replace("}", "")

        # ANCFCC-specific artifact fixes
        text = re.sub(r"(?<=[\u0600-\u06FF])b7(?=[\u0600-\u06FF])", "ا", text, flags=re.IGNORECASE)
        text = re.sub(r"\\x0*64A", "ي", text, flags=re.IGNORECASE)
        text = re.sub(r"(?<=[\u0600-\u06FF])\u00064A(?=[\u0600-\u06FF])", "ي", text)
        text = re.sub(r"(?<=[\u0600-\u06FF])4A(?=[\u0600-\u06FF])", "ي", text, flags=re.IGNORECASE)

        # Normalize spaces
        text = re.sub(r"\s+", " ", text).strip()
        return text
