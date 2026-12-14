# FIKRLAR — Pizza bot

| № | Fikr (odam aytgani) | Tur | Aniqmi | Nechta odam |
|---|---|---|---|---|
| 1 | Pitsaga qo'shimcha pishloq/masalliq qo'shish yoki biror narsasiz buyurtma berish (masalan: piyozsiz, qo'shimcha pishloq) | taklif | aniq | 4 |
| 2 | Mini App dizayni, real rasmlar, stikerli menyu va O'zbek/Rus tilini tanlash juda qulay chiqqan | maqtov | aniq | 6 |
| 3 | Chatda AI orqali 1–2 soniyada buyurtma berish va GPS lokatsiyani bitta tugma bilan yuborish zo'r ishlaydi | maqtov | aniq | 5 |
| 4 | Bitta buyurtmada 2 xil pitsani (masalan, 1 ta Margarita + 1 ta Pepperoni) bitta savatga qo'shib bo'lmaydi | taklif | aniq | 3 |
| 5 | Onlayn to'lov (Click / Payme) ulanmagan, faqat naqd yoki yetkazilganda to'lov | taklif | aniq | 4 |
| 6 | Admin panelda sukut bo'yicha PIN `admin123` turibdi — production uchun alohida `ADMIN_PIN` qo'yish kerak | bug | aniq | 1 |
| 7 | Yetkazib berish vaqti va ish soatlari ko'rsatilmaydi (kechasi ham buyurtma ketaveradi) | taklif | noaniq | 2 |

## Baholash xulosasi (Kuchli tomonlar va kamchiliklar)

**Kuchli tomonlari:**
- **Tezlik va qulaylik:** `menyu`/`пица` so'zlariga AI kutmasdan stiker + to'liq menyu chiqadi; Mini App'da esa katta fotolar, 2 til (`UZ / RU`), qo'shimcha/olib tashlash chiplari va buyurtmalar tarixi (`Tarix`) bor.
- **Aqlli AI + Neon xotira:** `gemini-3.5-flash-lite` orqali chatda buyurtmani o'zi rasmiylashtiradi, Neon Postgres esa foydalanuvchi tili, dialog tarixi va buyurtmalarni saqlaydi.
- **Admin panel (`/admin`):** yangi pitsa qo'shish va kelgan buyurtmalar statusini real vaqtda boshqarish mumkin.

**Yaxshilash kerak bo'lgan joylar:**
1. Ko'p mahsulotli savat (bir nechta har xil pitsa va ichimliklarni bitta zakazga yig'ish).
2. Onlayn to'lov (Click / Payme) va taxminiy yetkazish vaqti / ish jadvali.
3. Vercel'da `ADMIN_PIN` ni kuchli parolga almashtirish.

## Aniq o'zgarish (v2)
Mini App (`public/app.html`) va buyurtma API (`api/order.py`) da har bir pitsa kartochkasida qo'shimcha masalliq (qo'shimcha pishloq, pishloqli bort, pepperoni, xalapenyo) va olib tashlash (piyozsiz, pomidorsiz, zaytunsiz, achchiqsiz) tugmalari qo'shilsin. Mavjud menyu, narx hisoblash, GPS lokatsiya, til tanlash va Neon bazaga saqlash ishlashi buzilmasin.
