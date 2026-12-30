"""Interface language: English (the source text) and Arabic. No Qt dependency.

Write user-visible text as ``tr("English text with {placeholder}", placeholder=...)`` and
add the Arabic to ``ARABIC``; a test fails when a translation is missing or unused.
"""

from __future__ import annotations

ENGLISH, ARABIC_CODE = "en", "ar"
#: Shown in the menu in their own language, so anyone can find theirs.
LANGUAGES = {ENGLISH: "English", ARABIC_CODE: "العربية"}

_language = ENGLISH


def language() -> str:
    return _language


def set_language(code: str) -> None:
    global _language
    _language = code if code in LANGUAGES else ENGLISH


def is_rtl() -> bool:
    return _language == ARABIC_CODE


def isolate(text: str) -> str:
    """Keep inserted text (a file name, an error) from reordering the Arabic around it."""
    return f"\u2068{text}\u2069" if is_rtl() else text


def ltr(text: str) -> str:
    """Keep a phone number or path in its own order inside a right-to-left interface."""
    return f"\u2066{text}\u2069" if is_rtl() and not text.isdigit() else text


def tr(text: str, **values: object) -> str:
    """Translate *text* and fill in its placeholders."""
    if is_rtl():
        text = ARABIC.get(text, text)
        values = {k: isolate(v) if isinstance(v, str) else v for k, v in values.items()}
    return text.format(**values) if values else text


#: noun -> one, two, 3-10, 11-99, round hundreds (and 101, 102...)
_ARABIC_COUNTS = {
    "contact": (
        "جهة اتصال واحدة",
        "جهتي اتصال",
        "{n:,} جهات اتصال",
        "{n:,} جهة اتصال",
        "{n:,} جهة اتصال",
    ),
    "source": ("مصدر واحد", "مصدرين", "{n:,} مصادر", "{n:,} مصدرًا", "{n:,} مصدر"),
    "file": ("ملف واحد", "ملفين", "{n:,} ملفات", "{n:,} ملفًا", "{n:,} ملف"),
    "note": ("ملاحظة واحدة", "ملاحظتان", "{n:,} ملاحظات", "{n:,} ملاحظة", "{n:,} ملاحظة"),
}


def plural(n: int, noun: str) -> str:
    """``"1 contact"``, ``"2,000 contacts"``, or the correct Arabic form."""
    if not is_rtl():
        return f"{n:,} {noun}{'' if n == 1 else 's'}"
    one, two, few, many, hundreds = _ARABIC_COUNTS[noun]
    if n == 1:
        form = one
    elif n == 2:
        form = two
    elif 3 <= n % 100 <= 10:
        form = few
    elif n % 100 >= 11:
        form = many
    else:
        form = hundreds
    return form.format(n=n)


ARABIC = {
    "Phone Directory": "دليل الهاتف",
    # main window
    "Search by name, number or e-mail...": "ابحث بالاسم أو الرقم أو البريد...",
    "Search contacts": "البحث في جهات الاتصال",
    "Contacts": "جهات الاتصال",
    "Clear search": "مسح البحث",
    "No results for \u201c{term}\u201d": "لا نتائج لـ «{term}»",
    "Check the spelling, or try part of a name, an extension or an e-mail.": (
        "تحقق من الإملاء، أو جرّب جزءًا من الاسم أو رقم التحويلة أو البريد."
    ),
    "No contacts yet": "لا توجد جهات اتصال بعد",
    "Click + (or drop a file on this window) to import contacts from an "
    "Excel, CSV, vCard or JSON file.": (
        "اضغط + أو أفلت ملفًا على هذه النافذة لاستيراد جهات الاتصال من ملف "
        "Excel أو CSV أو vCard أو JSON."
    ),
    "Showing {shown:,} of {total:,} \u2014 type to narrow": (
        "تظهر {shown:,} من {total:,} \u2014 اكتب لتضييق النتائج"
    ),
    "No exact match \u2014 showing similar names": "لا تطابق تام \u2014 هذه أسماء مشابهة",
    "{count} failed (see \u22ef menu)": "تعذرت قراءة {count} (انظر قائمة \u22ef)",
    "Reloaded {contacts}": "أُعيد تحميل {contacts}",
    "Reload failed: {reason}": "تعذرت إعادة التحميل: {reason}",
    "The contacts could not be read": "تعذرت قراءة جهات الاتصال",
    "Import contacts (or drop files on the window)": (
        "استيراد جهات اتصال (أو أفلت الملفات على النافذة)"
    ),
    "More actions": "خيارات أخرى",
    "Minimize": "تصغير",
    "Minimize to bar": "تصغير إلى شريط",
    "Restore": "استعادة",
    "Close": "إغلاق",
    # menu
    "Import contacts...": "استيراد جهات اتصال...",
    "Undo last import": "التراجع عن آخر استيراد",
    "Undo last import (none in this session)": "التراجع عن آخر استيراد (لا يوجد في هذه الجلسة)",
    "Export all contacts...": "تصدير كل جهات الاتصال...",
    "Remove the sample contacts": "حذف جهات الاتصال التجريبية",
    "The sample contacts were removed.": "حُذفت جهات الاتصال التجريبية.",
    "The sample contacts could not be removed.": "تعذر حذف جهات الاتصال التجريبية.",
    "Country code for WhatsApp...": "رمز الدولة لواتساب...",
    "Country code": "رمز الدولة",
    "WhatsApp needs the country code. Which one belongs to numbers written without it, "
    "such as 05...? For example: 966": (
        "يحتاج واتساب إلى رمز الدولة. ما رمز الأرقام المكتوبة بدونه، مثل 05...؟ مثال: 966"
    ),
    "Contact sources...": "مصادر جهات الاتصال...",
    "Open the contacts folder": "فتح مجلد جهات الاتصال",
    "The contacts are in {folder}": "جهات الاتصال في {folder}",
    "Open the error log folder": "فتح مجلد سجل الأخطاء",
    "The error log is in {folder}": "سجل الأخطاء في {folder}",
    "Keyboard shortcuts": "اختصارات لوحة المفاتيح",
    "About {app}": "حول {app}",
    "Language: {name}": "اللغة: {name}",
    "The language was changed, but could not be saved for next time.": (
        "تغيّرت اللغة، لكن تعذر حفظها للمرة القادمة."
    ),
    # dialogs
    "Search": "البحث",
    "Move from the search box to the list": "الانتقال من البحث إلى القائمة",
    "Open the selected contact, or the first result": "فتح جهة الاتصال المحددة أو أول نتيجة",
    "Clear the search, or close a card": "مسح البحث أو إغلاق البطاقة",
    "Import contacts": "استيراد جهات اتصال",
    "Export all contacts": "تصدير كل جهات الاتصال",
    "Reload": "إعادة التحميل",
    "Show this list": "عرض هذه القائمة",
    "Import {contacts} from {source}": "استيراد {contacts} من {source}",
    "Import {contacts}": "استيراد {contacts}",
    "{new:,} new · {known:,} already in the directory": (
        "الجديدة: {new:,} · الموجودة في الدليل: {known:,}"
    ),
    "{count:,} repeated": "المكررة: {count:,}",
    "The original file is not changed, and you can undo the import afterwards.": (
        "لن يتغير الملف الأصلي، ويمكنك التراجع عن الاستيراد بعده."
    ),
    "{file}: not imported. {reason}": "{file}: لن يُستورد. {reason}",
    "{notes} to check:": "للمراجعة، {notes}:",
    "Things to check": "ملاحظات للمراجعة",
    "... and {count:,} more": "... و{count:,} أخرى",
    "Cancel": "إلغاء",
    "Contact sources": "مصادر جهات الاتصال",
    "Version": "الإصدار",
    "Error log": "سجل الأخطاء",
    "License": "الرخصة",
    "Free software without any warranty. The packaged program contains PyQt6 and is under "
    "the GNU GPL version 3; the licences are in the program folder. Source code: {url}": (
        "برنامج حر بلا أي ضمان. يحتوي البرنامج المجمّع على PyQt6 ويخضع لرخصة GNU GPL الإصدار 3، "
        "ونصوص الرخص في مجلد البرنامج. الكود المصدري: {url}"
    ),
    # import and export
    "Contact files": "ملفات جهات الاتصال",
    "Excel workbook": "مصنف Excel",
    "CSV file": "ملف CSV",
    "Something unexpected went wrong. Details are in the error log.": (
        "حدث خطأ غير متوقع. التفاصيل في سجل الأخطاء."
    ),
    "Please wait until the current import or export is done.": (
        "انتظر حتى ينتهي الاستيراد أو التصدير الحالي."
    ),
    "Import is not available: this directory is set up to read fixed files only.": (
        "الاستيراد غير متاح: هذا الدليل معدّ لقراءة ملفات محددة فقط."
    ),
    "Checking the files...": "جارٍ فحص الملفات...",
    "Import failed: {reason}": "فشل الاستيراد: {reason}",
    "Import cancelled; nothing was changed.": "أُلغي الاستيراد ولم يتغير شيء.",
    "Imported {contacts}": "تم استيراد {contacts}",
    "Not undone: an imported file was edited since. Remove it from the data "
    "folder yourself if you no longer need it.": (
        "لم يتم التراجع: عُدّل ملف مستورد بعد استيراده. احذفه من مجلد البيانات بنفسك "
        "إن لم تعد تحتاجه."
    ),
    "Could not move an imported file to the recycle bin; delete it from the data folder.": (
        "تعذر نقل ملف مستورد إلى سلة المحذوفات؛ احذفه من مجلد البيانات."
    ),
    "Import undone; the files are in the recycle bin.": (
        "تم التراجع عن الاستيراد؛ الملفات في سلة المحذوفات."
    ),
    "There are no contacts to export yet.": "لا توجد جهات اتصال لتصديرها بعد.",
    "Choose another folder: files in the data folder are read as contacts.": (
        "اختر مجلدًا آخر: ملفات مجلد البيانات تُقرأ كجهات اتصال."
    ),
    "Exporting...": "جارٍ التصدير...",
    "Exported {contacts} to {file}": "تم تصدير {contacts} إلى {file}",
    "Export failed: {reason}": "فشل التصدير: {reason}",
    "Choose a file ending in {suffixes}.": "اختر ملفًا ينتهي بأحد الامتدادات: {suffixes}.",
    "Could not write {file}. Close it if it is open in another program, "
    "or choose another folder.": (
        "تعذرت الكتابة في {file}. أغلقه إن كان مفتوحًا في برنامج آخر، أو اختر مجلدًا آخر."
    ),
    "Could not write {file}: {reason}": "تعذرت الكتابة في {file}: {reason}",
    "{name}: \u201c{email}\u201d is not a valid e-mail address": (
        "{name}: «{email}» ليس عنوان بريد صحيحًا"
    ),
    "{name}: no extension, e-mail or phone": "{name}: بلا تحويلة أو بريد أو هاتف",
    "Line {line}: skipped, it has more columns than the header": (
        "السطر {line}: تُخطّي لأن أعمدته أكثر من أعمدة العنوان"
    ),
    "Columns that are not used: {columns}": "أعمدة غير مستخدمة: {columns}",
    "Unsupported file type: {type}": "نوع ملف غير مدعوم: {type}",
    "{file} contains no contacts.": "لا توجد جهات اتصال في {file}.",
    "Could not open {file}: {reason}": "تعذر فتح {file}: {reason}",
    "Nothing was imported: {reason}.": "لم يُستورد شيء: {reason}.",
    "the disk is full": "القرص ممتلئ",
    "access was denied": "لا توجد صلاحية للوصول",
    "the file could not be read or written": "تعذرت قراءة الملف أو كتابته",
    # reading files
    "{file} is not valid JSON.": "{file} ليس ملف JSON صحيحًا.",
    "{file} must contain a list of contacts.": "يجب أن يحتوي {file} على قائمة جهات اتصال.",
    "{file} has more than {limit:,} contacts.": "يحتوي {file} على أكثر من {limit:,} جهة اتصال.",
    "{file} is too large ({size:.1f} MB; the limit is {limit:.0f} MB).": (
        "{file} كبير جدًا ({size:.1f} ميغابايت، والحد {limit:.0f} ميغابايت)."
    ),
    "File not found: {file}": "الملف غير موجود: {file}",
    "Could not read {file}. The file may be damaged, or it is not really a "
    "{type} file. Open it in its own program and save it again.": (
        "تعذرت قراءة {file}. قد يكون الملف تالفًا أو ليس من نوع {type} فعلًا. "
        "افتحه في برنامجه الأصلي واحفظه من جديد."
    ),
    "Reading Excel files safely requires the 'defusedxml' package (pip install defusedxml).": (
        "قراءة ملفات Excel بأمان تتطلب حزمة defusedxml (pip install defusedxml)."
    ),
    "{file} is not a valid Excel workbook.": "{file} ليس مصنف Excel صحيحًا.",
    "{file} expands to an unreasonable size and was rejected.": (
        "رُفض {file} لأن حجمه بعد فك الضغط غير معقول."
    ),
    "{file} is not a valid CSV file.": "{file} ليس ملف CSV صحيحًا.",
    "Missing required column(s): {columns}": "أعمدة إلزامية ناقصة: {columns}",
    # business card
    "Business card: {name}": "بطاقة أعمال: {name}",
    "Ext. {number}": "تحويلة {number}",
    "N/A": "غير متوفر",
    "Close (Esc)": "إغلاق (Esc)",
    "Send an email": "إرسال بريد إلكتروني",
    "Open a WhatsApp chat": "فتح محادثة واتساب",
    "Print": "طباعة",
    "Share": "مشاركة",
    "Export": "تصدير",
    "Copy": "نسخ",
    "Card": "بطاقة",
    "Image": "صورة",
    "Number": "الرقم",
    "Email": "البريد",
    "Print on 9x5 cm card stock": "طباعة على بطاقة بمقاس 9×5 سم",
    "Print on A4 paper": "طباعة على ورقة A4",
    "Share (open as image)": "مشاركة (فتح كصورة)",
    "Export as a 9x5 cm PDF": "تصدير PDF بمقاس 9×5 سم",
    "Export as an A4 PDF": "تصدير PDF بمقاس A4",
    "Export as a PNG image": "تصدير كصورة PNG",
    "Copy the card as an image": "نسخ البطاقة كصورة",
    "Copy the mobile number": "نسخ رقم الجوال",
    "Copy the email address": "نسخ عنوان البريد",
    "Print business card": "طباعة بطاقة الأعمال",
    "Could not print the card. Check that the printer is on and connected, then try again.": (
        "تعذرت طباعة البطاقة. تأكد أن الطابعة مشغّلة ومتصلة ثم أعد المحاولة."
    ),
    "Could not create the image to share.": "تعذر إنشاء الصورة للمشاركة.",
    "Save image": "حفظ الصورة",
    "Save PDF": "حفظ PDF",
    "Could not save the image. Choose another folder.": "تعذر حفظ الصورة. اختر مجلدًا آخر.",
    "Could not save the PDF. Close it if it is open in another program, or choose "
    "another folder.": ("تعذر حفظ ملف PDF. أغلقه إن كان مفتوحًا في برنامج آخر، أو اختر مجلدًا آخر."),
    # start-up
    "An unexpected error occurred. The application will keep running.": (
        "حدث خطأ غير متوقع. سيستمر البرنامج في العمل."
    ),
    "Details were saved to:": "حُفظت التفاصيل في:",
    "{app} is already running.": "{app} يعمل بالفعل.",
}
