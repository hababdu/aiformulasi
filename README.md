# Vazifa tekshiruvchi Telegram bot

O'qituvchi vazifa beradi, o'quvchilar bot orqali topshiradi (matn, rasm yoki fayl),
o'qituvchi esa tugmalar bilan baho qo'yadi yoki qayta topshirishni so'raydi.

## Ishga tushirish

1. @BotFather orqali bot yarating va tokenni oling.
2. `.env.example` ni `.env` ga nusxalab, `BOT_TOKEN` va `ADMIN_IDS` ni to'ldiring.
3. O'rnatish va ishga tushirish:

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python bot.py
```

## Mini App

Bot funksiyalarining hammasi Telegram Mini App'da ham bor: botdagi «📱 Ilova» tugmasi yoki chatning pastki chap
burchagidagi «Ilova» tugmasi orqali ochiladi. Dizayn Telegram mavzusiga (yorug'/qorong'i, ranglar) moslashadi. Sahifalar orasida sirpanuvchan o'tishlar bor; chapga/o'ngga surish bilan bo'limlar (tab va segmentlar) almashadi, ichki sahifada o'ngga surish — orqaga. Animatsiyani kamaytirish sozlamasi hisobga olinadi.
Manzil: Render'da `RENDER_EXTERNAL_URL` + `/app` (yoki `WEBAPP_URL` muhit o'zgaruvchisi).

- O'quvchi: vazifalar, topshirish (matn/rasm/fayl), profil va yig'ilgan ball, reyting
- O'qituvchi: vazifalar va yangi vazifa, bittadan tekshirish (1–10 yoki izoh bilan qaytarish), tekshirilganlar,
  statistika, o'quvchilar, zahira nusxa, kanal/guruh sozlamalari

Server `initData` imzosini bot tokeni bilan tekshiradi (`webapp.py`), shuning uchun faqat Telegram orqali kirish mumkin.
Fayllar yopiq kanalga (u ulanmagan bo'lsa, o'qituvchiga ovozsiz) yuklanib, Telegram `file_id` si bazada saqlanadi.

## Foydalanish

**O'qituvchi** (`ADMIN_IDS` dagi akkauntlar) pastdagi tugmalar bilan ishlaydi:
- «➕ Yangi vazifa» – nom, tavsif, muddat kiritib vazifa berish (muddatsiz bo'lsa «⏭ Muddatsiz» tugmasi); hamma o'quvchilarga yuboriladi
- «📋 Vazifalar» – faol vazifalar, tekshirilmagan ishlar soni va har biri uchun «🔒 Yopish» tugmasi
- «📥 Tekshirilmagan» – ishlar bittadan chiqadi, baholangach keyingisi keladi (yangi ish kelganda o'qituvchiga o'zi yuborilmaydi, faqat shu tugma bosilganda ko'rsatiladi); ishda 1–10 baholardan birini yoki «Qayta topshirsin» tugmasini bosing, so'ng izoh yozing (baho uchun «⏭ Izohsiz» mumkin; qaytarilgan ishga izoh majburiy, o'quvchiga «📤 Qayta topshirish» tugmasi bilan yuboriladi)
- «👥 O'quvchilar» – guruhdan yig'ilgan o'quvchilar ro'yxati
- «✅ Tekshirilganlar» – baholangan va qaytarilgan (hali qayta topshirilmagan) ishlar alohida ro'yxatda, sahifalab
- «📊 Statistika» – umumiy ko'rinish, vazifalar bo'yicha topshirish foizi, o'quvchilar reytingi va topshirmaganlar ro'yxati (bo'limlar tugmalar bilan almashadi)
- «🗂 Zahira nusxa» – zahira nusxani hozir kanalga va o'zingizga yuborish
- «⚙️ Sozlamalar» – ulangan kanal va guruhni ko'rish, «📣 Kanalni ulash» / «👥 Guruhni ulash»

Eski buyruqlar (`/newtask`, `/tasks`, `/pending`, `/close <id>`, `/students`, `/setchannel`, `/setgroup`,
`/config`, `/backup`) ham ishlaydi, lekin bot ularni ko'rsatmaydi. Har bir bosqichda «❌ Bekor qilish» tugmasi bor.

**O'quvchi:**
- `/start` bosib ro'yxatdan o'tadi
- «📚 Vazifalar» → vazifani tanlab «📤 Topshirish»
- «👤 Profilim» – yig'ilgan ball (baholangan ishlar ballari yig'indisi), o'rtacha baho, reytingdagi o'rni va har bir ish bo'yicha ballar
- «🏆 Reyting» – eng ko'p ball yig'ganlar (o'z o'rningiz bilan)
- «📊 Natijalarim» – topshirgan ishlar soni, o'rtacha baho, baholar va izohlar

## Eslatma
Ma'lumotlar `homework.db` (SQLite) faylida saqlanadi. O'quvchi botga `/start` bosmaguncha
yangi vazifa xabarini olmaydi.

## Render (bepul Web Service) da ishlatish

Render bepul rejasida fayl tizimi vaqtinchalik, shuning uchun hamma ma'lumot **yopiq Telegram kanalida**
saqlanadi. Muhit o'zgaruvchilaridan faqat `BOT_TOKEN` va `ADMIN_IDS` kerak. Kanal va guruh ID larini
o'qituvchi botning o'zida ulaydi:

1. Botga o'qituvchi sifatida `/start` bosing.
2. **Yopiq kanal** («⚙️ Sozlamalar» → «📣 Kanalni ulash»): kanal yarating va botni admin qiling (xabar yuborish va xabarlarni tahrirlash
   huquqlari bilan). Bot sizga tasdiqlash tugmasini yuboradi, «✅ Ha, ulash» ni bosing.
   Yoki kanal ID sini (`-100...`) tugmadan keyin botga yuboring.
3. **O'quvchilar guruhi** («👥 Guruhni ulash»): botni guruhga qo'shing (admin qilish tavsiya etiladi), tugmani bosing
   yoki guruh ID sini yuboring.
4. «⚙️ Sozlamalar» ulanganlarni ko'rsatadi. Sozlamalar sizning chatingizda pin qilingan «BOT_CONFIG»
   xabarida saqlanadi, uni o'chirmang.

Kanalda to'planadigan zahira:
- `homework.db` ning joriy nusxasi (pin qilingan, o'zgarishdan keyin ~30 soniyada yangilanadi).
  Qayta ishga tushganda baza shu fayldan tiklanadi. **Uni o'chirmang.**
- Har bir hodisa alohida xabar bo'lib to'planadi: yangi vazifa, o'quvchi topshirig'i (matn, rasm, fayl),
  baho va izoh, o'quvchining guruhga qo'shilishi/chiqishi.
- CSV hisobot (`oquvchilar.csv`, `vazifalar.csv`, `topshiriqlar_ballar.csv`) faqat «🗂 Zahira nusxa»
  tugmasi (yoki `/backup`) bosilganda yuboriladi, avtomatik emas.
  (Bazaning pin qilingan snapshoti esa qayta ishga tushganda ma'lumot yo'qolmasligi uchun avtomatik yangilanadi.)

Bepul Web Service 15 daqiqa trafik bo'lmasa uxlaydi, shuning uchun `keepalive.py` kichik HTTP server
ochadi va har 10 daqiqada (`PING_INTERVAL`, soniyalarda) o'z manziliga so'rov yuboradi.

Cheklov: bot to'satdan uzilsa, baza nusxasidagi oxirgi ~30 soniya o'zgarishlari yo'qolishi mumkin
(hodisa xabarlari esa kanalda qoladi). Telegram botga guruh a'zolari ro'yxatini bermaydi, shuning
uchun o'quvchilar guruhga kirganda, yozganda yoki botga `/start` bosganda ro'yxatga olinadi.

## Muddat, kechikish va tahrirlash

- Vazifa muddati `25.12.2026 18:00` ko'rinishida (O'zbekiston vaqti). Mini App'da sana tanlanadi.
- Bot muddatdan **1 kun** va **2 soat** oldin vazifani topshirmagan o'quvchilarga eslatma yuboradi (`reminders.py`).
- Muddatdan keyin: **qabul qilish** (ish «kechikdi» deb belgilanadi, ixtiyoriy 1–3 ball jarima) yoki **taqiqlash**.
- O'qituvchi berilgan bahoni/izohni o'zgartirishi mumkin (o'quvchiga xabar boradi), vazifani tahrirlashi (ixtiyoriy xabar bilan) va o'chirishi mumkin. Topshirilgan ishi bor vazifa o'chmaydi, uni yopish kerak.

## E'lonlar, tayyor izohlar va Excel jurnal

- **📣 E'lon** (bot menyusi yoki Mini App → Ko'proq → «E'lon yuborish»): matn hamma o'quvchilarga yuboriladi, tarix saqlanadi.
- **Tayyor izohlar:** baholashda izoh yozish o'rniga tugma bosiladi (botda va Mini App'da). Qaytarishda ham tayyor izohlar bor. Ro'yxat `service.py` dagi `QUICK_GOOD` / `QUICK_REDO`.
- **📒 Jurnal** (`/journal` yoki Mini App → Ko'proq → «Excel jurnal»): o'quvchilar × vazifalar jadvali (ballar, o'rtacha, kechikkanlar belgisi) `.xlsx` fayl bo'lib Telegram'ga yuboriladi.

## Nishonlar va haftalik reyting

- 8 ta nishon (`badges.py`): Birinchi qadam, Mehnatkash, Mukammal, Seriya, Intizomli, Qaytish, Uchlik, Peshqadam. Profilda (bot va Mini App) ko'rinadi, olinmaganlarida qancha qolgani yoziladi. Yangi nishon olinganda o'quvchiga baho xabari bilan birga xabar boradi.
- **Haftalik reyting**: dushanbadan (O'zbekiston vaqti) shu hafta topshirilgan va baholangan ishlar bo'yicha. Mini App → Reyting → «Hafta», botda esa «🏆 Reyting» ostida.
- Har **yakshanba 20:00** dan keyin haftalik natijalar hamma o'quvchilarga bir marta yuboriladi.

## Ko'p fayl, sinflar va o'qituvchilar

- **Ko'p fayl:** o'quvchi bir topshiriqda 5 tagacha rasm/fayl yuboradi (botda albom, Mini App'da bir nechta fayl tanlash). O'qituvchi hammasini ko'radi. O'qituvchi vazifaga ham fayl biriktira oladi (Mini App'da vazifa yaratish/tahrirlash), u o'quvchilarga ham yuboriladi.
- **Sinflar:** Mini App → O'quvchilar → Sinflar. O'quvchini bosib sinfini tanlang. Vazifa yaratganda «Hamma» yoki bitta sinfni tanlaysiz (botda ham shu savol chiqadi). Sinf vazifasini faqat shu sinf o'quvchilari ko'radi, ularga eslatma ketadi va statistikada ham faqat ular hisoblanadi. Sinfsiz o'quvchilar faqat «hamma uchun» vazifalarni ko'radi. Vazifasi bor sinfni o'chirib bo'lmaydi.
- **Bir nechta o'qituvchi:** `ADMIN_IDS` dagilar «ega» bo'lib qoladi. Ega Mini App → Sozlamalar → «Qo'shimcha o'qituvchilar» yoki botda `/addteacher @username`, `/removeteacher ID`, `/teachers` bilan o'qituvchi qo'shadi/olib tashlaydi (u avval botga /start bosgan bo'lishi kerak). Qo'shimcha o'qituvchilar bazada saqlanadi. Ular tekshiradi, vazifa beradi, e'lon yuboradi, lekin kanal/guruh sozlamalariga, o'qituvchi qo'shishga va o'qituvchilarning murojaatlariga tegmaydi.

## Muammo va takliflar

- O'quvchi ham, o'qituvchi ham botda «💬 Muammo / taklif» (yoki `/feedback`) orqali yoki Mini App'da (o'quvchi: Profil → «Muammo yoki taklif yuborish», o'qituvchi: Ko'proq) yozadi. Botda skrinshot ham yuborish mumkin. Soatiga 5 tagacha.
- O'quvchilar murojaati hamma o'qituvchilarga, o'qituvchilarniki esa faqat egalarga boradi. «📬 Murojaatlar» (`/inbox`, Mini App → Ko'proq → Murojaatlar) orqali ko'rib, javob yoziladi: javob yozgan odamga botdan yetib boradi. «Hal qilindi» belgisi ham bor.

## To'lovlar bo'limi

Bot pul qabul qilmaydi: o'qituvchi to'lovni qo'lda kiritadi, bot hisob yuritadi.

- **Hisob oy bo'yicha.** Oylik to'lov = narx × (100 − chegirma%) / 100. Narx tartibi: o'quvchining
  shaxsiy narxi → sinf narxi → umumiy narx. Qisman to'lov mumkin, qolgani qarz bo'lib turadi.
- **Mini App → Yana → To'lovlar:** oy tanlash, yig'ilgan/qarz xulosasi, filtr (hammasi / qarzdor / to'lagan),
  o'quvchi sahifasida to'lov qo'shish, o'chirish, narx va chegirma, qarz haqida eslatish.
  Sozlamalar: umumiy narx va eslatma kuni. Sinf narxi sinf sozlamasida.
- **Excel hisobot** (`tolovlar_YYYY-MM.xlsx`: oylik jadval va to'lovlar tarixi) Telegram chatiga yuboriladi.
- **Eslatma:** har oy belgilangan kuni soat 10:00 dan keyin qarzdor o'quvchilarga bir marta xabar,
  o'qituvchilarga (egalarga) xulosa. Kun 0 bo'lsa o'chiq. Sozlama saqlanganda kun o'tib ketgan bo'lsa,
  shu oy uchun darhol yuborilmaydi.
- **Bot:** o'qituvchiga `💰 To'lovlar` (`/pay`) — oylik xulosa va Excel; o'quvchiga `💰 To'lovim` (`/mypay`)
  va Mini App → Profil → To'lovlarim — faqat o'z holati.
- Hisob birinchi narx yoki to'lov kiritilgan oydan boshlanadi (undan oldingi oylar qarz hisoblanmaydi).
- To'lovlarni hamma o'qituvchilar boshqara oladi.
