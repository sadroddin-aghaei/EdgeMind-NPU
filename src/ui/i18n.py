"""
EdgeMind NPU - Translations (English / Persian)

Usage:  tr("key")  or  tr("key", name="x")  for "{name}" placeholders.
The language is chosen in Settings; the UI is rebuilt when it changes.
"""

from typing import Dict

_LANG = "fa"

STRINGS: Dict[str, Dict[str, str]] = {
    # ── common ──
    "common.ok": {"en": "OK", "fa": "تأیید"},
    "common.cancel": {"en": "Cancel", "fa": "انصراف"},
    "common.yes": {"en": "Yes", "fa": "بله"},
    "common.close": {"en": "Close", "fa": "بستن"},
    "common.save": {"en": "Save", "fa": "ذخیره"},
    "common.delete": {"en": "Delete", "fa": "حذف"},
    "common.rename": {"en": "Rename", "fa": "تغییر نام"},
    "common.error": {"en": "Error", "fa": "خطا"},
    "common.browse": {"en": "Browse…", "fa": "انتخاب…"},
    "common.later": {"en": "Later", "fa": "بعداً"},

    # ── sidebar ──
    "sidebar.new_chat": {"en": "New chat", "fa": "گفتگوی جدید"},
    "sidebar.search": {"en": "Search chats…", "fa": "جستجو در گفتگوها…"},
    "sidebar.today": {"en": "Today", "fa": "امروز"},
    "sidebar.yesterday": {"en": "Yesterday", "fa": "دیروز"},
    "sidebar.week": {"en": "Previous 7 days", "fa": "۷ روز گذشته"},
    "sidebar.older": {"en": "Older", "fa": "قدیمی‌تر"},
    "sidebar.empty": {"en": "No chats yet", "fa": "هنوز گفتگویی ندارید"},
    "sidebar.no_results": {"en": "No matching chats", "fa": "گفتگویی پیدا نشد"},
    "sidebar.messages": {"en": "{n} messages", "fa": "{n} پیام"},
    "sidebar.models": {"en": "Models", "fa": "مدل‌ها"},
    "sidebar.settings": {"en": "Settings", "fa": "تنظیمات"},
    "sidebar.delete_title": {"en": "Delete chat", "fa": "حذف گفتگو"},
    "sidebar.delete_text": {"en": "Delete “{title}”? This cannot be undone.",
                            "fa": "گفتگوی «{title}» حذف شود؟ این کار قابل بازگشت نیست."},
    "sidebar.rename_title": {"en": "Rename chat", "fa": "تغییر نام گفتگو"},
    "sidebar.rename_label": {"en": "New name:", "fa": "نام جدید:"},
    "sidebar.new_title": {"en": "New chat", "fa": "گفتگوی جدید"},

    # ── top bar / theme ──
    "top.toggle_sidebar": {"en": "Show / hide sidebar", "fa": "نمایش / پنهان‌سازی نوار کناری"},
    "top.more": {"en": "More", "fa": "بیشتر"},
    "top.no_model": {"en": "Choose a model", "fa": "انتخاب مدل"},
    "top.loading_model": {"en": "Loading model…", "fa": "در حال بارگذاری مدل…"},
    "theme.system": {"en": "System", "fa": "سیستم"},
    "theme.light": {"en": "Light", "fa": "روشن"},
    "theme.dark": {"en": "Dark", "fa": "تیره"},
    "theme.oled": {"en": "OLED black", "fa": "مشکی OLED"},
    "theme.toggle": {"en": "Theme: {name}", "fa": "پوسته: {name}"},

    # ── menu ──
    "menu.import": {"en": "Import chat…", "fa": "وارد کردن گفتگو…"},
    "menu.export": {"en": "Export chat…", "fa": "خروجی گرفتن از گفتگو…"},
    "menu.models": {"en": "Model manager", "fa": "مدیریت مدل‌ها"},
    "menu.settings": {"en": "Settings", "fa": "تنظیمات"},
    "menu.updates": {"en": "Check for updates", "fa": "بررسی به‌روزرسانی"},
    "menu.about": {"en": "About", "fa": "درباره برنامه"},
    "menu.quit": {"en": "Quit", "fa": "خروج"},

    # ── welcome ──
    "welcome.title": {"en": "How can I help you today?", "fa": "امروز چطور می‌توانم کمکتان کنم؟"},
    "welcome.sub": {"en": "Private AI that runs entirely on your device.",
                    "fa": "هوش مصنوعی خصوصی که کاملاً روی دستگاه شما اجرا می‌شود."},
    "welcome.choose_model": {"en": "Choose a model to start", "fa": "برای شروع یک مدل انتخاب کنید"},
    "welcome.s1": {"en": "Explain how neural networks learn, in simple words",
                   "fa": "طرز یادگیری شبکه‌های عصبی را ساده توضیح بده"},
    "welcome.s2": {"en": "Write a Python function that removes duplicates from a list",
                   "fa": "یک تابع پایتون بنویس که موارد تکراری لیست را حذف کند"},
    "welcome.s3": {"en": "Help me write a polite email asking for a deadline extension",
                   "fa": "کمکم کن ایمیل مؤدبانه‌ای برای تمدید مهلت بنویسم"},
    "welcome.s4": {"en": "Summarize the key ideas of a document I will attach",
                   "fa": "ایده‌های اصلی سندی را که پیوست می‌کنم خلاصه کن"},
    "welcome.card_model": {"en": "Model", "fa": "مدل"},
    "welcome.card_device": {"en": "Device", "fa": "دستگاه"},
    "welcome.card_memory": {"en": "Memory", "fa": "حافظه"},
    "welcome.none": {"en": "None loaded", "fa": "بارگذاری نشده"},

    # ── chat ──
    "chat.copy": {"en": "Copy", "fa": "کپی"},
    "chat.copied": {"en": "Copied", "fa": "کپی شد"},
    "chat.thinking": {"en": "Thinking", "fa": "در حال فکر کردن"},
    "chat.stopped": {"en": "Generation stopped", "fa": "تولید پاسخ متوقف شد"},
    "chat.stats": {"en": "{tps:.1f} tok/s · {secs:.1f} s", "fa": "{tps:.1f} توکن/ثانیه · {secs:.1f} ثانیه"},
    "chat.busy": {"en": "Wait for the reply to finish, or stop it first.",
                  "fa": "صبر کنید پاسخ کامل شود یا ابتدا آن را متوقف کنید."},

    # ── composer ──
    "input.placeholder": {"en": "Message EdgeMind…  (Enter to send, Shift+Enter for a new line)",
                          "fa": "پیامتان را بنویسید…  (Enter برای ارسال، Shift+Enter برای خط جدید)"},
    "input.placeholder_nomodel": {"en": "Load a model to start chatting",
                                  "fa": "برای شروع گفتگو ابتدا یک مدل بارگذاری کنید"},
    "input.placeholder_loading": {"en": "Loading model, please wait…",
                                  "fa": "در حال بارگذاری مدل، لطفاً صبر کنید…"},
    "input.attach": {"en": "Attach files", "fa": "پیوست فایل"},
    "input.send": {"en": "Send", "fa": "ارسال"},
    "input.stop": {"en": "Stop", "fa": "توقف"},
    "input.stopping": {"en": "Stopping…", "fa": "در حال توقف…"},
    "input.files_filter": {"en": "Supported files", "fa": "فایل‌های پشتیبانی‌شده"},
    "input.all_files": {"en": "All files", "fa": "همه فایل‌ها"},
    "input.unsupported": {"en": "Unsupported file: {name}", "fa": "فایل پشتیبانی نمی‌شود: {name}"},
    "input.too_big": {"en": "{name} is larger than 20 MB", "fa": "{name} بزرگ‌تر از ۲۰ مگابایت است"},
    "input.remove": {"en": "Remove", "fa": "حذف"},

    # ── status bar ──
    "status.ready": {"en": "Ready", "fa": "آماده"},
    "status.loading": {"en": "Loading model…", "fa": "در حال بارگذاری مدل…"},
    "status.generating": {"en": "Generating…", "fa": "در حال تولید پاسخ…"},
    "status.error": {"en": "Error", "fa": "خطا"},
    "status.no_model": {"en": "No model loaded", "fa": "مدلی بارگذاری نشده"},
    "status.detecting": {"en": "Detecting hardware…", "fa": "در حال تشخیص سخت‌افزار…"},
    "status.ram": {"en": "RAM {pct:.0f}%", "fa": "رم {pct:.0f}٪"},
    "status.cpu": {"en": "CPU {pct:.0f}%", "fa": "پردازنده {pct:.0f}٪"},

    # ── model loading ──
    "model.load_failed": {"en": "Could not load the model", "fa": "بارگذاری مدل ناموفق بود"},
    "model.loaded": {"en": "Model ready: {name}", "fa": "مدل آماده شد: {name}"},
    "model.not_downloaded": {"en": "This model is not downloaded yet.", "fa": "این مدل هنوز دانلود نشده است."},
    "model.need_model": {"en": "Load a model first (Models → Download).",
                         "fa": "ابتدا یک مدل بارگذاری کنید (مدل‌ها ← دانلود)."},

    # ── model manager ──
    "mm.title": {"en": "Model manager", "fa": "مدیریت مدل‌ها"},
    "mm.subtitle": {"en": "Download a model once, then use it offline.",
                    "fa": "یک بار مدل را دانلود کنید و بعد آفلاین از آن استفاده کنید."},
    "mm.download": {"en": "Download", "fa": "دانلود"},
    "mm.load": {"en": "Use this model", "fa": "استفاده از این مدل"},
    "mm.active": {"en": "In use", "fa": "در حال استفاده"},
    "mm.delete": {"en": "Delete", "fa": "حذف"},
    "mm.cancel": {"en": "Cancel download", "fa": "لغو دانلود"},
    "mm.downloaded": {"en": "Downloaded", "fa": "دانلود شده"},
    "mm.partial": {"en": "Resume download", "fa": "ادامه دانلود"},
    "mm.size": {"en": "Size", "fa": "حجم"},
    "mm.ram": {"en": "RAM needed", "fa": "رم موردنیاز"},
    "mm.context": {"en": "Context", "fa": "طول متن"},
    "mm.connecting": {"en": "Connecting…", "fa": "در حال اتصال…"},
    "mm.verifying": {"en": "Verifying…", "fa": "در حال بررسی…"},
    "mm.low_ram": {"en": "Needs about {need:.0f} GB of RAM; this PC has {have:.0f} GB.",
                   "fa": "حدود {need:.0f} گیگابایت رم لازم است؛ این رایانه {have:.0f} گیگابایت دارد."},
    "mm.delete_title": {"en": "Delete model", "fa": "حذف مدل"},
    "mm.delete_text": {"en": "Delete “{name}” from this device?", "fa": "مدل «{name}» از این دستگاه حذف شود؟"},
    "mm.download_done": {"en": "Downloaded: {name}", "fa": "دانلود شد: {name}"},
    "mm.download_failed": {"en": "Download failed: {msg}", "fa": "دانلود ناموفق بود: {msg}"},
    "mm.tag_npu": {"en": "NPU ready", "fa": "آماده NPU"},
    "mm.tag_gguf": {"en": "GGUF", "fa": "GGUF"},
    "mm.in_use_hint": {"en": "Unload it by loading another model.", "fa": "با بارگذاری مدل دیگر جایگزین می‌شود."},

    # ── settings ──
    "st.title": {"en": "Settings", "fa": "تنظیمات"},
    "st.general": {"en": "General", "fa": "عمومی"},
    "st.appearance": {"en": "Appearance", "fa": "ظاهر"},
    "st.model": {"en": "Model & generation", "fa": "مدل و تولید پاسخ"},
    "st.prompt": {"en": "System prompt", "fa": "پرامپت سیستمی"},
    "st.storage": {"en": "Storage", "fa": "ذخیره‌سازی"},
    "st.about": {"en": "About", "fa": "درباره"},
    "st.language": {"en": "Language", "fa": "زبان"},
    "st.language_hint": {"en": "The window reloads when the language changes.",
                         "fa": "با تغییر زبان، پنجره دوباره بارگذاری می‌شود."},
    "st.theme": {"en": "Theme", "fa": "پوسته"},
    "st.theme_hint": {"en": "OLED uses pure black — ideal for OLED screens and night use.",
                      "fa": "پوسته OLED از مشکی خالص استفاده می‌کند؛ مناسب نمایشگرهای OLED و شب."},
    "st.font_size": {"en": "Font size", "fa": "اندازه فونت"},
    "st.timestamps": {"en": "Show message times", "fa": "نمایش زمان پیام‌ها"},
    "st.check_updates": {"en": "Check for updates on startup", "fa": "بررسی به‌روزرسانی هنگام اجرا"},
    "st.auto_load": {"en": "Load the last used model on startup", "fa": "بارگذاری خودکار آخرین مدل هنگام اجرا"},
    "st.device": {"en": "Preferred device", "fa": "دستگاه پردازش ترجیحی"},
    "st.device_hint": {"en": "NPU/GPU/CPU choice applies to OpenVINO models; GGUF models run on CPU "
                             "(or GPU if llama.cpp was built with GPU support).",
                       "fa": "انتخاب NPU/GPU/CPU برای مدل‌های OpenVINO اعمال می‌شود؛ مدل‌های GGUF روی CPU "
                             "(یا GPU در صورت پشتیبانی نسخه llama.cpp) اجرا می‌شوند."},
    "st.device_auto": {"en": "Automatic (NPU → GPU → CPU)", "fa": "خودکار (NPU ← GPU ← CPU)"},
    "st.temperature": {"en": "Temperature", "fa": "دمای تولید (Temperature)"},
    "st.top_p": {"en": "Top-P", "fa": "Top-P"},
    "st.top_k": {"en": "Top-K", "fa": "Top-K"},
    "st.max_tokens": {"en": "Max reply length (tokens)", "fa": "حداکثر طول پاسخ (توکن)"},
    "st.repeat_penalty": {"en": "Repeat penalty", "fa": "جریمه تکرار"},
    "st.context": {"en": "Context length (tokens)", "fa": "طول context (توکن)"},
    "st.threads": {"en": "CPU threads", "fa": "تعداد thread پردازنده"},
    "st.batch": {"en": "Batch size", "fa": "اندازه batch"},
    "st.gpu_layers": {"en": "GPU layers (llama.cpp)", "fa": "لایه‌های GPU (llama.cpp)"},
    "st.reload_note": {"en": "Context, threads, batch and device apply the next time a model is loaded.",
                       "fa": "طول context، thread، batch و دستگاه از دفعه بعد که مدل بارگذاری شود اعمال می‌شوند."},
    "st.preset": {"en": "Preset", "fa": "قالب آماده"},
    "st.preset_custom": {"en": "Custom", "fa": "سفارشی"},
    "st.preset_default": {"en": "Default assistant", "fa": "دستیار عمومی"},
    "st.preset_coder": {"en": "Programmer", "fa": "برنامه‌نویس"},
    "st.preset_writer": {"en": "Writer", "fa": "نویسنده"},
    "st.preset_analyst": {"en": "Analyst", "fa": "تحلیلگر"},
    "st.prompt_hint": {"en": "Leave empty to use the default prompt.", "fa": "خالی بگذارید تا پرامپت پیش‌فرض استفاده شود."},
    "st.models_dir": {"en": "Models folder", "fa": "پوشه مدل‌ها"},
    "st.models_dir_hint": {"en": "Leave empty for the default folder. Already downloaded models are not moved.",
                           "fa": "برای پوشه پیش‌فرض خالی بگذارید. مدل‌های دانلودشده جابه‌جا نمی‌شوند."},
    "st.open_data": {"en": "Open data folder", "fa": "باز کردن پوشه داده‌ها"},
    "st.reset": {"en": "Reset to defaults", "fa": "بازگشت به پیش‌فرض"},
    "st.reset_title": {"en": "Reset settings", "fa": "بازنشانی تنظیمات"},
    "st.reset_text": {"en": "Reset all settings to their defaults?", "fa": "همه تنظیمات به حالت پیش‌فرض برگردد؟"},
    "st.version": {"en": "Version {v}", "fa": "نسخه {v}"},
    "st.check_now": {"en": "Check for updates", "fa": "بررسی به‌روزرسانی"},
    "st.github": {"en": "GitHub", "fa": "گیت‌هاب"},
    "st.privacy": {"en": "Your chats and models stay on this device. The only network use is downloading models "
                         "and (optionally) checking GitHub for new versions.",
                   "fa": "گفتگوها و مدل‌ها روی همین دستگاه می‌مانند. تنها استفاده از شبکه، دانلود مدل‌ها و "
                         "(اختیاری) بررسی نسخه جدید در گیت‌هاب است."},

    # ── updates ──
    "upd.available": {"en": "Version {v} is available.", "fa": "نسخه {v} منتشر شده است."},
    "upd.download": {"en": "Download", "fa": "دریافت"},
    "upd.up_to_date": {"en": "You are using the latest version.", "fa": "شما از آخرین نسخه استفاده می‌کنید."},
    "upd.failed": {"en": "Could not check for updates.", "fa": "بررسی به‌روزرسانی انجام نشد."},
    "upd.checking": {"en": "Checking…", "fa": "در حال بررسی…"},

    # ── import / export ──
    "io.export_title": {"en": "Export chat", "fa": "خروجی گرفتن از گفتگو"},
    "io.import_title": {"en": "Import chat", "fa": "وارد کردن گفتگو"},
    "io.json_filter": {"en": "JSON files (*.json)", "fa": "فایل‌های JSON (*.json)"},
    "io.exported": {"en": "Chat exported", "fa": "گفتگو ذخیره شد"},
    "io.imported": {"en": "{n} chat(s) imported", "fa": "{n} گفتگو وارد شد"},
    "io.import_failed": {"en": "That file is not a valid EdgeMind chat export.",
                         "fa": "این فایل یک خروجی معتبر گفتگوی EdgeMind نیست."},
    "io.nothing_to_export": {"en": "Open a chat with messages first.", "fa": "ابتدا گفتگویی که پیام دارد را باز کنید."},

    # ── about ──
    "about.title": {"en": "About EdgeMind NPU", "fa": "درباره EdgeMind NPU"},
    "about.body": {"en": "A private AI assistant that runs on your own hardware.\n"
                         "Intel NPU → GPU → CPU acceleration.\n\nCreated by {author}.",
                   "fa": "دستیار هوش مصنوعی خصوصی که روی سخت‌افزار خودتان اجرا می‌شود.\n"
                         "شتاب‌دهی Intel NPU ← GPU ← CPU.\n\nسازنده: {author}"},

    # ── close ──
    "close.generating_title": {"en": "Reply in progress", "fa": "پاسخ در حال تولید است"},
    "close.generating_text": {"en": "A reply is still being generated. Quit anyway?",
                              "fa": "هنوز پاسخی در حال تولید است. با این حال خارج شوید؟"},
}


def set_language(lang: str):
    global _LANG
    _LANG = lang if lang in ("fa", "en") else "fa"


def language() -> str:
    return _LANG


def tr(key: str, **kwargs) -> str:
    entry = STRINGS.get(key)
    if entry is None:
        return key
    text = entry.get(_LANG) or entry.get("en") or key
    if kwargs:
        try:
            return text.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            return text
    return text
