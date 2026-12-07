"""Reply texts in English, Turkish and Arabic."""

T = {
    "welcome": {
        "en": "Hi! I'm the booking assistant of {biz}. I can book, change or cancel an appointment for you.\nOur services:\n{services}\nReply with a number, or just tell me what you need (e.g. \"haircut tomorrow at 5\").",
        "tr": "Merhaba! {biz} randevu asistanıyım. Randevu alabilir, değiştirebilir veya iptal edebilirim.\nHizmetlerimiz:\n{services}\nNumara yazın veya ne istediğinizi söyleyin (ör. \"yarın 5'te saç kesimi\").",
        "ar": "أهلاً! أنا مساعد الحجز في {biz}. أقدر أحجز لك موعد، أغيّره أو ألغيه.\nخدماتنا:\n{services}\nاكتب رقم الخدمة أو قل لي شو بدك (مثلاً: \"قص شعر بكرة الساعة ٥\").",
    },
    "ask_service": {
        "en": "Which service would you like?\n{services}",
        "tr": "Hangi hizmeti istersiniz?\n{services}",
        "ar": "أي خدمة بدك؟\n{services}",
    },
    "service_hint": {
        "en": "Sorry, I didn't get that. Please reply with the number of a service:\n{services}",
        "tr": "Anlayamadım. Lütfen bir hizmetin numarasını yazın:\n{services}",
        "ar": "عذراً، لم أفهم. من فضلك اكتب رقم الخدمة:\n{services}",
    },
    "ask_date": {
        "en": "What day works for you? (e.g. today, tomorrow, Friday, 14/12)",
        "tr": "Hangi gün uygun? (ör. bugün, yarın, cuma, 14/12)",
        "ar": "أي يوم يناسبك؟ (مثلاً: اليوم، بكرة، الجمعة، 14/12)",
    },
    "closed": {
        "en": "Sorry, we are closed on {day}. Please choose another day.",
        "tr": "Üzgünüz, {day} günü kapalıyız. Lütfen başka bir gün seçin.",
        "ar": "عذراً، نحن مغلقون يوم {day}. اختر يوماً آخر من فضلك.",
    },
    "too_far": {
        "en": "We take bookings up to {n} days ahead. Please choose an earlier day.",
        "tr": "En fazla {n} gün sonrası için randevu alıyoruz. Lütfen daha yakın bir gün seçin.",
        "ar": "نستقبل الحجوزات حتى {n} يوماً مقدماً فقط. اختر يوماً أقرب من فضلك.",
    },
    "no_slots": {
        "en": "Sorry, {day} is full. Next free times:\n{options}\nReply with a number.",
        "tr": "Üzgünüz, {day} dolu. En yakın boş saatler:\n{options}\nNumara ile cevap verin.",
        "ar": "عذراً، {day} محجوز بالكامل. أقرب أوقات متاحة:\n{options}\nرد برقم.",
    },
    "nothing_free": {
        "en": "Sorry, there are no free times soon. The owner will contact you.",
        "tr": "Üzgünüz, yakın zamanda boş saat yok. İşletme sahibi size ulaşacak.",
        "ar": "عذراً، لا توجد أوقات متاحة قريباً. صاحب المحل سيتواصل معك.",
    },
    "offer": {
        "en": "Free times for {service} on {day}:\n{options}\nReply with a number.",
        "tr": "{day} için {service} boş saatler:\n{options}\nNumara ile cevap verin.",
        "ar": "الأوقات المتاحة لـ{service} يوم {day}:\n{options}\nرد برقم.",
    },
    "offer_exact": {
        "en": "{time} on {day} is free for {service}. Shall I book it? (yes / no)",
        "tr": "{day} saat {time} {service} için uygun. Rezerve edeyim mi? (evet / hayır)",
        "ar": "الساعة {time} يوم {day} متاحة لـ{service}. أحجزها؟ (نعم / لا)",
    },
    "booked": {
        "en": "✅ Booked! {service} on {day} at {time}. See you then! Reply \"cancel\" if you need to cancel.",
        "tr": "✅ Randevunuz alındı! {day} saat {time}, {service}. Görüşmek üzere! İptal için \"iptal\" yazın.",
        "ar": "✅ تم الحجز! {service} يوم {day} الساعة {time}. نراك قريباً! للإلغاء اكتب \"إلغاء\".",
    },
    "rescheduled": {
        "en": "✅ Changed! Your new time: {service} on {day} at {time}.",
        "tr": "✅ Değiştirildi! Yeni randevunuz: {day} saat {time}, {service}.",
        "ar": "✅ تم التغيير! موعدك الجديد: {service} يوم {day} الساعة {time}.",
    },
    "slot_gone": {
        "en": "Sorry, that time was just taken. Please choose another:\n{options}",
        "tr": "Üzgünüz, o saat az önce doldu. Lütfen başka birini seçin:\n{options}",
        "ar": "عذراً، هذا الوقت انحجز للتو. اختر وقتاً آخر:\n{options}",
    },
    "pick_number": {
        "en": "Please reply with one of the numbers above.",
        "tr": "Lütfen yukarıdaki numaralardan biriyle cevap verin.",
        "ar": "من فضلك رد بأحد الأرقام أعلاه.",
    },
    "no_bookings": {
        "en": "You have no upcoming bookings. Would you like to book one?",
        "tr": "Yaklaşan randevunuz yok. Randevu almak ister misiniz?",
        "ar": "ليس لديك حجوزات قادمة. هل تريد أن تحجز؟",
    },
    "your_bookings": {
        "en": "Your bookings:\n{options}",
        "tr": "Randevularınız:\n{options}",
        "ar": "حجوزاتك:\n{options}",
    },
    "which_cancel": {
        "en": "Which booking should I cancel?\n{options}\nReply with a number.",
        "tr": "Hangi randevuyu iptal edeyim?\n{options}\nNumara ile cevap verin.",
        "ar": "أي حجز أُلغي؟\n{options}\nرد برقم.",
    },
    "which_change": {
        "en": "Which booking do you want to change?\n{options}\nReply with a number.",
        "tr": "Hangi randevuyu değiştirmek istiyorsunuz?\n{options}\nNumara ile cevap verin.",
        "ar": "أي حجز تريد تغييره؟\n{options}\nرد برقم.",
    },
    "confirm_cancel": {
        "en": "Cancel {service} on {day} at {time}? (yes / no)",
        "tr": "{day} saat {time} {service} randevusu iptal edilsin mi? (evet / hayır)",
        "ar": "إلغاء {service} يوم {day} الساعة {time}؟ (نعم / لا)",
    },
    "cancelled": {
        "en": "❌ Your booking is cancelled. Write any time to book again.",
        "tr": "❌ Randevunuz iptal edildi. Tekrar randevu için istediğiniz zaman yazın.",
        "ar": "❌ تم إلغاء حجزك. راسلنا في أي وقت لتحجز من جديد.",
    },
    "kept": {
        "en": "OK, nothing changed. Anything else?",
        "tr": "Tamam, bir şey değişmedi. Başka bir şey?",
        "ar": "تمام، لم يتغير شيء. شي ثاني؟",
    },
    "change_when": {
        "en": "OK. What new day and time would you like?",
        "tr": "Tamam. Yeni gün ve saat ne olsun?",
        "ar": "تمام. أي يوم ووقت جديد يناسبك؟",
    },
    "human": {
        "en": "OK, I've told the owner. They will reply to you here soon. (Write \"menu\" to talk to the bot again.)",
        "tr": "Tamam, işletme sahibine haber verdim. Size buradan yakında dönecek. (Bota dönmek için \"menu\" yazın.)",
        "ar": "تمام، أبلغت صاحب المحل وسيرد عليك هنا قريباً. (اكتب \"menu\" للرجوع إلى المساعد.)",
    },
    "reminder": {
        "en": "⏰ Reminder: {service} at {biz} on {day} at {time}. Reply \"cancel\" if you can't come.",
        "tr": "⏰ Hatırlatma: {biz}, {day} saat {time}, {service}. Gelemeyecekseniz \"iptal\" yazın.",
        "ar": "⏰ تذكير: {service} في {biz} يوم {day} الساعة {time}. إذا لا تستطيع الحضور اكتب \"إلغاء\".",
    },
}

DAYS = {
    "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    "tr": ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"],
    "ar": ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"],
}


def t(key: str, lang: str, **kw) -> str:
    return T[key].get(lang, T[key]["en"]).format(**kw)


def day_label(d, lang: str) -> str:
    return f"{DAYS.get(lang, DAYS['en'])[d.weekday()]} {d.day:02d}.{d.month:02d}"
