"""Reply texts and button labels in English, Turkish and Arabic.

WhatsApp limits button titles to 20 characters and list rows to 24,
so labels here are kept short.
"""

T = {
    # ---------- main menu ----------
    "menu": {
        "en": "Hi! This is {biz}. What would you like to do?",
        "tr": "Merhaba! {biz}. Ne yapmak istersiniz?",
        "ar": "أهلاً! هنا {biz}. شو بتحب تعمل؟",
    },
    "btn_book": {"en": "Book", "tr": "Randevu al", "ar": "حجز موعد"},
    "btn_mine": {"en": "My bookings", "tr": "Randevularım", "ar": "حجوزاتي"},
    "btn_human": {"en": "Talk to the shop", "tr": "İşletmeye yaz", "ar": "كلم المحل"},
    "btn_menu": {"en": "Main menu", "tr": "Ana menü", "ar": "القائمة"},
    "btn_back": {"en": "Back", "tr": "Geri", "ar": "رجوع"},
    "btn_choose": {"en": "Choose", "tr": "Seç", "ar": "اختر"},

    # ---------- booking ----------
    "pick_service": {
        "en": "Which service?",
        "tr": "Hangi hizmet?",
        "ar": "أي خدمة؟",
    },
    "service_row": {"en": "{minutes} min · {price} TL", "tr": "{minutes} dk · {price} TL", "ar": "{minutes} د · {price} ليرة"},
    "pick_day": {
        "en": "{service}. Which day?",
        "tr": "{service}. Hangi gün?",
        "ar": "{service}. أي يوم؟",
    },
    "no_days": {
        "en": "Sorry, there are no free times in the next {n} days. Please write \"Talk to the shop\".",
        "tr": "Üzgünüz, önümüzdeki {n} gün boş saat yok. Lütfen işletmeye yazın.",
        "ar": "عذراً، لا توجد أوقات متاحة في الأيام الـ{n} القادمة. تواصل مع المحل من فضلك.",
    },
    "pick_time": {
        "en": "{service} on {day}. Pick a time:",
        "tr": "{day}, {service}. Bir saat seçin:",
        "ar": "{service} يوم {day}. اختر الوقت:",
    },
    "day_full": {
        "en": "Sorry, {day} is full. Please pick another day.",
        "tr": "Üzgünüz, {day} dolu. Lütfen başka bir gün seçin.",
        "ar": "عذراً، يوم {day} محجوز بالكامل. اختر يوماً آخر.",
    },
    "btn_later": {"en": "Later times →", "tr": "Daha geç →", "ar": "أوقات لاحقة ←"},
    "btn_other_day": {"en": "Other day", "tr": "Başka gün", "ar": "يوم آخر"},
    "confirm": {
        "en": "Please confirm:\n{service}\n{day} at {time}\n{price} TL",
        "tr": "Lütfen onaylayın:\n{service}\n{day}, saat {time}\n{price} TL",
        "ar": "أكّد الحجز من فضلك:\n{service}\n{day} الساعة {time}\n{price} ليرة",
    },
    "btn_confirm": {"en": "Confirm", "tr": "Onayla", "ar": "تأكيد"},
    "btn_other_time": {"en": "Other time", "tr": "Başka saat", "ar": "وقت آخر"},
    "booked": {
        "en": "✅ Booked! {service}, {day} at {time}. See you then!",
        "tr": "✅ Randevunuz alındı! {service}, {day} saat {time}. Görüşmek üzere!",
        "ar": "✅ تم الحجز! {service}، {day} الساعة {time}. نراك قريباً!",
    },
    "rescheduled": {
        "en": "✅ Changed! New time: {service}, {day} at {time}.",
        "tr": "✅ Değiştirildi! Yeni saat: {service}, {day} saat {time}.",
        "ar": "✅ تم التغيير! الموعد الجديد: {service}، {day} الساعة {time}.",
    },
    "slot_gone": {
        "en": "Sorry, that time was just taken. Please pick another one:",
        "tr": "Üzgünüz, o saat az önce doldu. Lütfen başka bir saat seçin:",
        "ar": "عذراً، هذا الوقت انحجز للتو. اختر وقتاً آخر:",
    },
    "expired": {
        "en": "That option is no longer available. Let's start again.",
        "tr": "Bu seçenek artık geçerli değil. Baştan başlayalım.",
        "ar": "هذا الخيار لم يعد متاحاً. لنبدأ من جديد.",
    },

    # ---------- my bookings ----------
    "my_list": {
        "en": "Your bookings. Tap one to cancel or change it:",
        "tr": "Randevularınız. İptal veya değişiklik için birine dokunun:",
        "ar": "حجوزاتك. اضغط على حجز لإلغائه أو تغييره:",
    },
    "no_bookings": {
        "en": "You have no upcoming bookings.",
        "tr": "Yaklaşan randevunuz yok.",
        "ar": "ليس لديك حجوزات قادمة.",
    },
    "booking_actions": {
        "en": "{service}\n{day} at {time}\nWhat would you like to do?",
        "tr": "{service}\n{day}, saat {time}\nNe yapmak istersiniz?",
        "ar": "{service}\n{day} الساعة {time}\nشو بتحب تعمل؟",
    },
    "btn_cancel": {"en": "Cancel it", "tr": "İptal et", "ar": "إلغاء الحجز"},
    "btn_change": {"en": "Change time", "tr": "Saati değiştir", "ar": "تغيير الوقت"},
    "cancelled": {
        "en": "❌ Cancelled: {service}, {day} at {time}.",
        "tr": "❌ İptal edildi: {service}, {day} saat {time}.",
        "ar": "❌ تم الإلغاء: {service}، {day} الساعة {time}.",
    },

    # ---------- other ----------
    "human": {
        "en": "OK, the shop will reply to you here soon. Tap below to go back to the menu.",
        "tr": "Tamam, işletme size buradan yakında dönecek. Menüye dönmek için aşağıya dokunun.",
        "ar": "تمام، المحل سيرد عليك هنا قريباً. اضغط تحت للرجوع إلى القائمة.",
    },
    "reminder": {
        "en": "⏰ Reminder: {service} at {biz}, {day} at {time}. Reply \"my bookings\" to cancel or change.",
        "tr": "⏰ Hatırlatma: {biz}, {service}, {day} saat {time}. İptal veya değişiklik için \"randevularım\" yazın.",
        "ar": "⏰ تذكير: {service} في {biz}، {day} الساعة {time}. للإلغاء أو التغيير اكتب \"حجوزاتي\".",
    },
}

DAYS = {
    "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    "tr": ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"],
    "ar": ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"],
}
TODAY = {"en": "Today", "tr": "Bugün", "ar": "اليوم"}
TOMORROW = {"en": "Tomorrow", "tr": "Yarın", "ar": "بكرة"}


def t(key: str, lang: str, **kw) -> str:
    return T[key].get(lang, T[key]["en"]).format(**kw)


def day_label(d, lang: str) -> str:
    """'Tuesday 08.12'"""
    return f"{DAYS.get(lang, DAYS['en'])[d.weekday()]} {d.day:02d}.{d.month:02d}"


def day_button(d, today, lang: str) -> str:
    """Short label for a day button: 'Today', 'Tomorrow' or 'Thu 10.12'."""
    delta = (d - today).days
    if delta == 0:
        return TODAY.get(lang, TODAY["en"])
    if delta == 1:
        return TOMORROW.get(lang, TOMORROW["en"])
    name = DAYS.get(lang, DAYS["en"])[d.weekday()]
    return f"{name if lang == 'ar' else name[:3]} {d.day:02d}.{d.month:02d}"
