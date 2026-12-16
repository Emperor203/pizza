import difflib
import html
import json
import logging
import mimetypes
import os
import random
import re
import socket
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

# Vercel serverless containers lack IPv6 egress; prefer IPv4 to prevent Errno 99.
_orig_getaddrinfo = socket.getaddrinfo


def _ipv4_first_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
    try:
        res = _orig_getaddrinfo(host, port, socket.AF_INET, type, proto, flags)
        if res:
            return res
    except socket.gaierror:
        pass
    return _orig_getaddrinfo(host, port, family, type, proto, flags)


socket.getaddrinfo = _ipv4_first_getaddrinfo

from gemini_ai import GeminiAssistant
from menu_data import (
    DRINKS_MENU,
    PIZZA_SIZES,
    SAUCES_MENU,
    calculate_drink_price,
    calculate_price,
    calculate_sauce_price,
    get_all_pizzas,
)
from storage import Storage

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

BOT_NAME = "Pizza bot"
WELCOME_TEXT = f"Assalomu alaykum! {BOT_NAME}ga xush kelibsiz! 🍕"
PIZZA_PHOTO_PATH = Path(__file__).resolve().parent / "assets" / "pizza.jpg"


def load_env(env_path: Path) -> None:
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def resolve_webapp_url() -> str:
    explicit = os.getenv("WEBAPP_URL", "").strip()
    if explicit:
        return explicit
    prod_domain = os.getenv("VERCEL_PROJECT_PRODUCTION_URL", "").strip()
    if prod_domain:
        return f"https://{prod_domain}/app"
    vercel_url = os.getenv("VERCEL_URL", "").strip()
    if vercel_url:
        return f"https://{vercel_url}/app"
    return ""


class TelegramAPI:
    def __init__(self, token: str, default_timeout: int = 15) -> None:
        self.base_url = f"https://api.telegram.org/bot{token}"
        self.default_timeout = default_timeout

    def call(
        self,
        method: str,
        payload: dict[str, Any] | None = None,
        timeout: int | None = None,
    ) -> Any:
        url = f"{self.base_url}/{method}"
        data = json.dumps(payload or {}).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout or self.default_timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        if not body.get("ok"):
            raise RuntimeError(f"Telegram API error in {method}: {body}")
        return body.get("result")

    def send_message(
        self,
        chat_id: int,
        text: str,
        reply_markup: dict[str, Any] | None = None,
        parse_mode: str = "HTML",
        disable_web_page_preview: bool = False,
    ) -> Any:
        payload: dict[str, Any] = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": parse_mode,
            "disable_web_page_preview": disable_web_page_preview,
        }
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        return self.call("sendMessage", payload)

    def answer_callback_query(
        self,
        callback_query_id: str,
        text: str | None = None,
        show_alert: bool = False,
    ) -> Any:
        payload: dict[str, Any] = {
            "callback_query_id": callback_query_id,
            "show_alert": show_alert,
        }
        if text is not None:
            payload["text"] = text
        return self.call("answerCallbackQuery", payload)

    def clear_inline_keyboard(self, chat_id: int, message_id: int) -> None:
        try:
            self.call(
                "editMessageReplyMarkup",
                {
                    "chat_id": chat_id,
                    "message_id": message_id,
                    "reply_markup": {"inline_keyboard": []},
                },
            )
        except Exception:
            pass

    def send_location(self, chat_id: int, latitude: float, longitude: float) -> Any:
        return self.call(
            "sendLocation",
            {"chat_id": chat_id, "latitude": latitude, "longitude": longitude},
        )

    def send_chat_action(self, chat_id: int, action: str = "typing") -> None:
        try:
            self.call("sendChatAction", {"chat_id": chat_id, "action": action})
        except Exception:
            pass

    def delete_message(self, chat_id: int, message_id: int) -> None:
        try:
            self.call("deleteMessage", {"chat_id": chat_id, "message_id": message_id})
        except Exception:
            pass

    def send_sticker(self, chat_id: int, sticker: str) -> Any:
        return self.call("sendSticker", {"chat_id": chat_id, "sticker": sticker})

    def get_sticker_set(self, name: str) -> list[str]:
        try:
            res = self.call("getStickerSet", {"name": name}, timeout=5)
            stickers = (res or {}).get("stickers") or []
            return [s["file_id"] for s in stickers if isinstance(s, dict) and s.get("file_id")]
        except Exception as exc:
            logger.warning("Failed to load sticker set %s: %s", name, exc)
            return []

    def send_photo(
        self,
        chat_id: int,
        photo: Path | str,
        caption: str | None = None,
        reply_markup: dict[str, Any] | None = None,
        parse_mode: str = "HTML",
    ) -> Any:
        if isinstance(photo, str):
            payload: dict[str, Any] = {
                "chat_id": chat_id,
                "photo": photo,
                "parse_mode": parse_mode,
            }
            if caption is not None:
                payload["caption"] = caption
            if reply_markup is not None:
                payload["reply_markup"] = reply_markup
            return self.call("sendPhoto", payload)

        boundary = f"----PizzaBotBoundary{uuid.uuid4().hex}"
        fields: dict[str, str] = {"chat_id": str(chat_id), "parse_mode": parse_mode}
        if caption is not None:
            fields["caption"] = caption
        if reply_markup is not None:
            fields["reply_markup"] = json.dumps(reply_markup, ensure_ascii=False)

        parts: list[bytes] = []
        for name, value in fields.items():
            parts.append(
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                f"{value}\r\n".encode("utf-8")
            )

        mime_type = mimetypes.guess_type(photo.name)[0] or "image/jpeg"
        file_bytes = photo.read_bytes()
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="photo"; filename="{photo.name}"\r\n'
            f"Content-Type: {mime_type}\r\n\r\n".encode("utf-8")
            + file_bytes
            + b"\r\n"
        )
        parts.append(f"--{boundary}--\r\n".encode("utf-8"))
        body = b"".join(parts)

        req = urllib.request.Request(
            f"{self.base_url}/sendPhoto",
            data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.default_timeout) as resp:
            result = json.loads(resp.read().decode("utf-8"))
        if not result.get("ok"):
            raise RuntimeError(f"Telegram API error in sendPhoto: {result}")
        return result.get("result")


def _normalize_pizza_word(word: str) -> str:
    w = word.lower().replace("ё", "е")
    for pattern in ("тсц", "тц", "тс", "цс", "дц", "цц", "сс", "зз"):
        w = w.replace(pattern, "ц")
    w = re.sub(r"(.)\1+", r"\1", w)
    return w


def is_pizza_trigger(text: str | None) -> bool:
    if not text or "?" in text:
        return False
    cleaned = re.sub(r"[^\w\s]", " ", text.lower()).strip()
    if not cleaned:
        return False
    words = cleaned.split()
    if len(words) > 2:
        return False

    exact_forms = {
        "пица",
        "пицу",
        "пицы",
        "пице",
        "пиц",
        "pizza",
        "piza",
        "pisa",
        "pitsa",
        "pissa",
        "pica",
    }
    for word in words:
        norm = _normalize_pizza_word(word)
        if norm in exact_forms:
            return True
        if 4 <= len(norm) <= 9 and re.match(r"^(пи|пе|пы|pi)", norm):
            if norm not in {"пила", "пища", "пиво", "писк", "пирс", "пика", "пики"}:
                if difflib.SequenceMatcher(None, norm, "пица").ratio() >= 0.78:
                    return True
                if difflib.SequenceMatcher(None, norm, "piza").ratio() >= 0.78:
                    return True
    return False


def is_menu_request(text: str | None) -> bool:
    if not text:
        return False
    cleaned = re.sub(r"[^\w\s]", " ", text.lower()).strip()
    if not cleaned:
        return False
    words = cleaned.split()
    if len(words) > 3:
        return False
    menu_words = {
        "menyu", "menu", "меню", "narx", "narxlar", "narxi",
        "цена", "цены", "прайс", "каталог", "ассортимент",
    }
    if any(w in menu_words for w in words):
        return True
    return is_pizza_trigger(text)


def is_history_request(text: str | None) -> bool:
    if not text:
        return False
    cleaned = re.sub(r"[^\w\s]", " ", text.lower()).strip()
    return cleaned in {
        "tarix", "buyurtmalarim", "buyurtmalar",
        "история", "история покупок", "мои заказы", "заказы",
    }


def format_full_menu_html(storage: Storage, lang: str = "uz") -> str:
    is_ru = lang == "ru"
    cur = "сум" if is_ru else "so'm"
    lines = ["🍕 <b>Пиццы:</b>" if is_ru else "🍕 <b>Pitsalar:</b>"]
    for item in get_all_pizzas(storage):
        p = item["prices"]
        name = item["name"] if is_ru else item.get("name_uz", item["name"])
        lines.append(
            f"• <b>{html.escape(name)}</b> — "
            f"{p['small']:,} / {p['medium']:,} / {p['large']:,} {cur}"
        )
    lines.append("\n🥤 <b>Напитки:</b>" if is_ru else "\n🥤 <b>Ichimliklar:</b>")
    for d in DRINKS_MENU:
        name = d["name"] if is_ru else d.get("name_uz", d["name"])
        lines.append(f"• {html.escape(name)} — {d['price']:,} {cur}")
    lines.append("\n🥣 <b>Соусы:</b>" if is_ru else "\n🥣 <b>Souslar:</b>")
    for s in SAUCES_MENU:
        name = s["name"] if is_ru else s.get("name_uz", s["name"])
        lines.append(f"• {html.escape(name)} — {s['price']:,} {cur}")
    lines.append(
        "\n✍️ Напишите заказ сюда (например: <i>«1 средняя Пепперони, Чиланзар 5»</i>) "
        "или нажмите кнопку ниже:"
        if is_ru
        else "\n✍️ Buyurtma berish uchun yozing (masalan: <i>«1 ta o'rta Pepperoni, Chilonzor 5»</i>) "
        "yoki pastdagi tugmadan foydalaning:"
    )
    return "\n".join(lines)


def language_keyboard() -> dict[str, Any]:
    return {
        "inline_keyboard": [
            [
                {"text": "🇺🇿 O'zbekcha", "callback_data": "lang:uz"},
                {"text": "🇷🇺 Русский", "callback_data": "lang:ru"},
            ]
        ]
    }


def start_inline_keyboard(webapp_url: str = "", lang: str = "uz") -> dict[str, Any]:
    lang_btn = {
        "text": "🌐 Сменить язык / Til" if lang == "ru" else "🌐 Tilni o'zgartirish / Язык",
        "callback_data": "choose_lang",
    }
    if webapp_url:
        base = webapp_url.rstrip("/")
        sep = "&" if "?" in base else "?"
        menu_label = "🍕 Меню" if lang == "ru" else "🍕 Menyu"
        order_label = "🛒 Заказать" if lang == "ru" else "🛒 Buyurtma berish"
        return {
            "inline_keyboard": [
                [
                    {"text": menu_label, "web_app": {"url": f"{base}{sep}tab=menu&lang={lang}"}},
                    {"text": order_label, "web_app": {"url": f"{base}{sep}tab=order&lang={lang}"}},
                ],
                [lang_btn],
            ]
        }

    return {
        "inline_keyboard": [
            [
                {"text": "🍕 Меню" if lang == "ru" else "🍕 Menyu", "callback_data": "action:menu"},
                {"text": "🛒 Заказать" if lang == "ru" else "🛒 Buyurtma berish", "callback_data": "action:order"},
            ],
            [lang_btn],
        ]
    }


def welcome_message(display_name: str, lang: str) -> str:
    safe_name = html.escape(display_name)
    if lang == "ru":
        return (
            f"Привет, <b>{safe_name}</b>! Добро пожаловать в {BOT_NAME}! 🍕\n\n"
            "Если трудно выбрать или заказать, просто напишите сюда в чат — "
            "наш ИИ-помощник подскажет и сам оформит заказ 🤖\n\n"
            "<i>Сменить язык: /lang</i>"
        )
    return (
        f"Assalomu alaykum, <b>{safe_name}</b>! {BOT_NAME}ga xush kelibsiz! 🍕\n\n"
        "Buyurtma berishda qiynalsangiz, shu chatga yozing — "
        "AI yordamchimiz o'zi tanlashga va buyurtma berishga yordam beradi 🤖\n\n"
        "<i>Tilni almashtirish: /lang</i>"
    )


def size_keyboard() -> dict[str, Any]:
    rows = [
        [{"text": label, "callback_data": f"size:{key}"}]
        for key, label in PIZZA_SIZES.items()
    ]
    rows.append([{"text": "❌ Отменить", "callback_data": "cancel"}])
    return {"inline_keyboard": rows}


def location_keyboard() -> dict[str, Any]:
    return {
        "keyboard": [
            [{"text": "📍 Joylashuvni yuborish", "request_location": True}],
            [{"text": "❌ Отменить заказ"}],
        ],
        "resize_keyboard": True,
        "one_time_keyboard": True,
    }


def remove_keyboard() -> dict[str, Any]:
    return {"remove_keyboard": True}


def extract_pizza_from_size_prompt(text: str | None) -> str | None:
    if not text:
        return None
    match = re.search(r"Отлично,\s*(.+?)!\s*Какой размер\?", text)
    return match.group(1).strip() if match else None


class PizzaBot:
    def __init__(
        self,
        api: TelegramAPI,
        admin_chat_id: str = "",
        storage: Storage | None = None,
        assistant: GeminiAssistant | None = None,
        webapp_url: str | None = None,
    ) -> None:
        self.api = api
        self.admin_chat_id = admin_chat_id.strip()
        self.storage = storage or Storage()
        self.assistant = assistant or GeminiAssistant(self.storage)
        self.webapp_url = webapp_url if webapp_url is not None else resolve_webapp_url()
        self.sticker_set_name = os.getenv("MENU_STICKER_SET", "Pizza_bot").strip()
        self._menu_stickers: list[str] | None = None

    def _send_menu_sticker(self, chat_id: int) -> None:
        if not self.sticker_set_name:
            return
        if self._menu_stickers is None:
            self._menu_stickers = self.api.get_sticker_set(self.sticker_set_name)
        if not self._menu_stickers:
            return
        try:
            self.api.send_sticker(chat_id, random.choice(self._menu_stickers))
        except Exception as exc:
            logger.warning("Failed to send menu sticker: %s", exc)

    def handle_update(self, update: dict[str, Any]) -> None:
        if "callback_query" in update:
            self.handle_callback(update["callback_query"])
        elif "message" in update:
            self.handle_message(update["message"])

    def handle_callback(self, callback: dict[str, Any]) -> None:
        callback_id = callback["id"]
        data = callback.get("data", "")
        message = callback.get("message")
        if not message:
            self.api.answer_callback_query(callback_id)
            return

        chat_id = message["chat"]["id"]
        message_id = message["message_id"]

        if data == "choose_lang":
            self.api.answer_callback_query(callback_id)
            self.api.send_message(
                chat_id,
                "Tilni tanlang / Выберите язык:",
                reply_markup=language_keyboard(),
            )
            return

        if data in {"lang:uz", "lang:ru"}:
            lang = data.split(":", 1)[1]
            self.storage.set_user_lang(chat_id, lang)
            self.api.answer_callback_query(
                callback_id,
                "Язык: Русский 🇷🇺" if lang == "ru" else "Til: O'zbekcha 🇺🇿",
            )
            self.api.clear_inline_keyboard(chat_id, message_id)
            user_record = self.storage.get_user(chat_id) or {}
            display_name = user_record.get("name") or "Mehmon"
            self.api.send_message(
                chat_id,
                welcome_message(display_name, lang),
                reply_markup=start_inline_keyboard(self.webapp_url, lang=lang),
            )
            return

        if data in {"action:menu", "action:order"}:
            self.api.answer_callback_query(callback_id)
            self.api.send_message(chat_id, "Tez orada")
            return

        if data == "cancel":
            self.storage.set_state(chat_id, None)
            self.api.answer_callback_query(callback_id, "Заказ отменён")
            self.api.clear_inline_keyboard(chat_id, message_id)
            self.api.send_message(
                chat_id,
                "Заказ отменён. Напиши <b>пица</b>, если захочешь заказать снова.",
                reply_markup=remove_keyboard(),
            )
            return

        state = self.storage.get_state(chat_id)
        if not state or state.get("step") != "waiting_for_size":
            recovered_pizza = extract_pizza_from_size_prompt(message.get("text"))
            if recovered_pizza and data.startswith("size:"):
                state = {"step": "waiting_for_size", "pizza": recovered_pizza}
                self.storage.set_state(chat_id, state)
            else:
                self.api.answer_callback_query(callback_id, "Сначала напишите «пица»")
                return

        if data.startswith("size:"):
            size_key = data.split(":", 1)[1]
            size_label = PIZZA_SIZES.get(size_key)
            if not size_label:
                self.api.answer_callback_query(
                    callback_id, "Неизвестный размер", show_alert=True
                )
                return

            state["size"] = size_label
            state["size_key"] = size_key
            state["step"] = "waiting_for_location"
            self.storage.set_state(chat_id, state)
            self.api.answer_callback_query(callback_id, f"Выбран размер: {size_label}")
            self.api.clear_inline_keyboard(chat_id, message_id)
            self.api.send_message(
                chat_id,
                f"Размер: <b>{html.escape(size_label)}</b>.\n\n"
                "Теперь отправьте адрес доставки — нажмите кнопку "
                "<b>«📍 Отправить локацию»</b> ниже:",
                reply_markup=location_keyboard(),
            )

    def handle_message(self, message: dict[str, Any]) -> None:
        chat_id = message["chat"]["id"]
        text = message.get("text")
        location = message.get("location")
        from_user = message.get("from") or {}
        username = from_user.get("username", "")

        if text and text.startswith("/start"):
            self.storage.set_state(chat_id, None)
            full_name = " ".join(
                part
                for part in [from_user.get("first_name"), from_user.get("last_name")]
                if part
            ).strip()
            display_name = full_name or (f"@{username}" if username else "Mehmon")
            existing = self.storage.get_user(chat_id)
            lang = (existing or {}).get("lang") or ""
            self.storage.save_user(chat_id, name=display_name, username=username)

            if lang not in {"uz", "ru"}:
                self.api.send_message(
                    chat_id,
                    "Tilni tanlang / Выберите язык:",
                    reply_markup=language_keyboard(),
                )
                return

            self.api.send_message(
                chat_id,
                welcome_message(display_name, lang),
                reply_markup=start_inline_keyboard(self.webapp_url, lang=lang),
            )
            return

        if text and (text.startswith("/lang") or text.startswith("/til")):
            self.api.send_message(
                chat_id,
                "Tilni tanlang / Выберите язык:",
                reply_markup=language_keyboard(),
            )
            return

        if text and text.startswith("/clear"):
            self.storage.clear_chat_history(chat_id)
            self.api.send_message(chat_id, "AI suhbat tarixi tozalandi 🧹")
            return

        if text and (text.startswith("/buyurtmalarim") or is_history_request(text)):
            orders = self.storage.get_user_orders(chat_id, limit=5)
            if not orders:
                self.api.send_message(chat_id, "Sizda hali buyurtmalar tarixi bo'sh 🍕")
                return
            status_map = {
                "new": "Yangi",
                "cooking": "Tayyorlanmoqda",
                "delivering": "Yetkazilmoqda",
                "done": "Yetkazildi",
                "cancelled": "Bekor qilindi",
            }
            lines = ["🧾 <b>Buyurtmalar tarixi:</b>"]
            for o in orders:
                st = status_map.get(str(o.get("status") or "new"), str(o.get("status") or "Yangi"))
                lines.append(
                    f"• <b>#{o['id']}</b> — {html.escape(str(o['pizza']))} ({html.escape(str(o['size']))}) · "
                    f"<b>{int(o.get('total_price') or 0):,} so'm</b> [{st}]"
                )
            self.api.send_message(
                chat_id,
                "\n".join(lines),
                reply_markup=start_inline_keyboard(self.webapp_url),
            )
            return

        if text and (text.startswith("/cancel") or text == "❌ Отменить заказ"):
            self.storage.set_state(chat_id, None)
            self.api.send_message(
                chat_id,
                "Заказ отменён. Напиши <b>пица</b>, если захочешь заказать снова.",
                reply_markup=remove_keyboard(),
            )
            return

        state = self.storage.get_state(chat_id)

        if state is None:
            reply_msg = message.get("reply_to_message") or {}
            reply_text = reply_msg.get("text") or reply_msg.get("caption") or ""
            if text and reply_text.startswith("Какую пиццу вы хотите?"):
                state = {"step": "waiting_for_pizza"}
                self.storage.set_state(chat_id, state)
            elif is_menu_request(text):
                user_record = self.storage.get_user(chat_id) or {}
                lang = user_record.get("lang") or "uz"
                self._send_menu_sticker(chat_id)
                self.api.send_message(
                    chat_id,
                    format_full_menu_html(self.storage, lang=lang),
                    reply_markup=start_inline_keyboard(self.webapp_url, lang=lang),
                )
                return
            elif location:
                history = self.storage.get_chat_history(chat_id, limit=4)
                if not history:
                    self.api.send_message(
                        chat_id,
                        "Локация получена, но заказ не начат. Напишите <b>пица</b> или напишите ИИ-помощнику 🍕",
                        reply_markup=remove_keyboard(),
                    )
                    return

                latitude = float(location["latitude"])
                longitude = float(location["longitude"])
                user_record = self.storage.get_user(chat_id)
                user_name = user_record.get("name", "") if user_record else ""
                loc_text = (
                    f"Yetkazib berish manzilim (GPS): {latitude:.6f}, {longitude:.6f}. "
                    "Manzil tayyor, buyurtmani darhol tasdiqla va rasmiylashtir!"
                )
                self._handle_ai_turn(
                    chat_id,
                    loc_text,
                    user_name=user_name,
                    from_user=from_user,
                    latitude=latitude,
                    longitude=longitude,
                    show_thinking=False,
                )
                return
            elif text and not text.startswith("/"):
                user_record = self.storage.get_user(chat_id)
                user_name = user_record.get("name", "") if user_record else ""
                self._handle_ai_turn(
                    chat_id, text, user_name=user_name, from_user=from_user
                )
                return
            else:
                return

        step = state.get("step")

        if step == "waiting_for_name":
            if not text or not text.strip():
                self.api.send_message(chat_id, "Iltimos, ismingizni matn ko‘rinishida kiriting.")
                return
            name = text.strip()
            self.storage.save_user(chat_id, name=name, username=username)
            self.storage.set_state(chat_id, None)
            self.api.send_message(
                chat_id,
                f"Rahmat, <b>{html.escape(name)}</b>! {WELCOME_TEXT}",
                reply_markup=start_inline_keyboard(self.webapp_url),
            )
            return

        if step == "waiting_for_pizza":
            if not text or not text.strip():
                self.api.send_message(
                    chat_id,
                    "Пожалуйста, напишите название пиццы текстом (например: Маргарита).",
                )
                return

            pizza_name = text.strip()
            state["pizza"] = pizza_name
            state["step"] = "waiting_for_size"
            self.storage.set_state(chat_id, state)
            self.api.send_message(
                chat_id,
                f"Отлично, <b>{html.escape(pizza_name)}</b>! Какой размер?",
                reply_markup=size_keyboard(),
            )
            return

        if step == "waiting_for_size":
            self.api.send_message(
                chat_id,
                "Пожалуйста, выберите размер, нажав на одну из кнопок ниже 👇",
                reply_markup=size_keyboard(),
            )
            return

        if step == "waiting_for_location":
            if not location:
                self.api.send_message(
                    chat_id,
                    "Для адреса нужно отправить именно <b>локацию</b> 📍.\n"
                    "Нажмите кнопку «📍 Отправить локацию» ниже "
                    "(или прикрепите геопозицию через скрепку).",
                    reply_markup=location_keyboard(),
                )
                return

            latitude = float(location["latitude"])
            longitude = float(location["longitude"])
            pizza = state.get("pizza", "Не указана")
            size = state.get("size", "Не указан")
            size_key = state.get("size_key", size)
            self.storage.set_state(chat_id, None)

            user_record = self.storage.get_user(chat_id)
            customer_name = (user_record or {}).get("name") or from_user.get("first_name", "")
            total_price = calculate_price(pizza, size_key, quantity=1)
            order_id = self.storage.create_order(
                chat_id=chat_id,
                customer_name=customer_name,
                pizza=pizza,
                size=size,
                quantity=1,
                latitude=latitude,
                longitude=longitude,
                total_price=total_price,
            )

            maps_url = f"https://maps.google.com/?q={latitude},{longitude}"
            summary = (
                f"✅ <b>Заказ #{order_id} принят!</b>\n\n"
                f"🍕 Пицца: <b>{html.escape(pizza)}</b>\n"
                f"📏 Размер: <b>{html.escape(size)}</b>\n"
                f"📍 Локация: <code>{latitude:.6f}, {longitude:.6f}</code>\n"
                f'🗺 <a href="{maps_url}">Открыть на карте</a>'
            )
            self.api.send_message(
                chat_id,
                summary,
                reply_markup=remove_keyboard(),
                disable_web_page_preview=True,
            )

            if self.admin_chat_id:
                self.notify_admin(from_user, pizza, size, latitude, longitude, order_id)

    def _extract_order_from_context(self, chat_id: int) -> dict[str, Any] | None:
        recent = self.storage.get_chat_history(chat_id, limit=8)
        text_blob = " ".join(m.get("content", "").lower() for m in recent)
        matched_pizza = ""
        for item in get_all_pizzas(self.storage):
            p_ru = item["name"].lower()
            p_uz = item.get("name_uz", "").lower()
            if p_ru in text_blob or (p_uz and p_uz in text_blob):
                matched_pizza = item["name"]
                break
        if not matched_pizza:
            return None
        size_key = "medium"
        if any(w in text_blob for w in ("kichik", "маленьк", "25")):
            size_key = "small"
        elif any(w in text_blob for w in ("katta", "больш", "35")):
            size_key = "large"
        return {
            "pizza": matched_pizza,
            "size": size_key,
            "quantity": 1,
            "drink": "",
            "sauce": "",
        }

    def _handle_ai_turn(
        self,
        chat_id: int,
        text: str,
        user_name: str,
        from_user: dict[str, Any],
        latitude: float | None = None,
        longitude: float | None = None,
        show_thinking: bool = True,
    ) -> None:
        user_record = self.storage.get_user(chat_id) or {}
        lang = user_record.get("lang") or "uz"
        thinking_msg_id: int | None = None
        if show_thinking:
            try:
                sent_thinking = self.api.send_message(
                    chat_id,
                    "⏳ Готовлю ответ..." if lang == "ru" else "⏳ Javob tayyorlanmoqda...",
                )
                if isinstance(sent_thinking, dict):
                    thinking_msg_id = sent_thinking.get("message_id")
            except Exception:
                pass

        try:
            ai_reply, order_data = self.assistant.ask_with_order(
                chat_id,
                text,
                user_name=user_name,
                preferred_lang=lang,
                latitude=latitude,
                longitude=longitude,
            )
        finally:
            if thinking_msg_id is not None:
                self.api.delete_message(chat_id, thinking_msg_id)

        if not order_data and latitude is not None and longitude is not None:
            fallback = self._extract_order_from_context(chat_id)
            if fallback:
                fallback["address"] = f"GPS: {latitude:.6f}, {longitude:.6f}"
                order_data = fallback
                ai_reply = (
                    "Joylashuv qabul qilindi!"
                    if lang != "ru"
                    else "Локация получена!"
                )

        if order_data:
            # If saveOrder tool already persisted the order to DB, avoid duplicate insert
            if order_data.get("order_id"):
                order_id = int(order_data["order_id"])
                pizza = str(order_data.get("pizza") or "")
                size_label = str(order_data.get("size") or "30 см (Средняя)")
                qty = int(order_data.get("quantity") or 1)
                address = str(order_data.get("address") or "")
                total_price = int(order_data.get("total_price") or 0)
                customer_name = user_name or from_user.get("first_name", "")
                self.storage.clear_chat_history(chat_id)
                self.api.send_message(
                    chat_id,
                    html.escape(ai_reply),
                    reply_markup=remove_keyboard(),
                )
                if self.admin_chat_id:
                    try:
                        admin_id = int(self.admin_chat_id)
                        self.api.send_message(
                            admin_id,
                            f"🆕 <b>AI buyurtma #{order_id}</b> ({html.escape(customer_name or str(chat_id))})\n"
                            f"🍕 {html.escape(pizza)} x{qty} ({html.escape(size_label)})\n"
                            f"📍 {html.escape(address)}\n"
                            f"💰 {total_price:,} so'm",
                        )
                        if latitude is not None and longitude is not None:
                            self.api.send_location(admin_id, latitude, longitude)
                    except Exception as exc:
                        logger.warning("Failed to notify admin of AI order: %s", exc)
                return
            pizza = str(order_data.get("pizza") or "").strip()
            size_key = str(order_data.get("size") or "medium").strip()
            if size_key not in PIZZA_SIZES:
                size_key = "medium"
            size_label = PIZZA_SIZES[size_key]
            try:
                qty = max(1, int(order_data.get("quantity") or 1))
            except (TypeError, ValueError):
                qty = 1
            drink = str(order_data.get("drink") or "").strip()
            sauce = str(order_data.get("sauce") or "").strip()

            # Hard guard: never include unrequested drink or sauce
            recent_msgs = self.storage.get_chat_history(chat_id, limit=6)
            user_ctx = " ".join(
                m.get("content", "").lower()
                for m in recent_msgs
                if m.get("role") == "user"
            ) + " " + text.lower()
            drink_kw = ("cola", "кола", "fanta", "фанта", "sprite", "спрайт", "tea", "choy", "чай", "limonad", "лимонад", "suv", "вода", "ichimlik", "напиток", "fuse")
            sauce_kw = ("sous", "соус", "sarimsoq", "чесноч", "pishloq", "сырн", "bbq", "барбекю", "chili", "чили")
            if drink and not any(k in user_ctx for k in drink_kw):
                drink = ""
            if sauce and not any(k in user_ctx for k in sauce_kw):
                sauce = ""
            address = str(order_data.get("address") or "Ko'rsatilmagan").strip()
            customer_name = user_name or from_user.get("first_name", "")
            total_price = (
                calculate_price(pizza, size_key, qty, storage=self.storage)
                + (calculate_drink_price(drink, 1) if drink else 0)
                + (calculate_sauce_price(sauce, 1) if sauce else 0)
            )
            extras = [x for x in [drink, sauce] if x]
            order_label = f"{pizza} + {', '.join(extras)}" if extras else pizza
            order_id = self.storage.create_order(
                chat_id=chat_id,
                customer_name=customer_name,
                pizza=order_label,
                size=size_label,
                quantity=qty,
                address=address,
                latitude=latitude,
                longitude=longitude,
                total_price=total_price,
            )
            self.storage.clear_chat_history(chat_id)
            drink_line = f"\n🥤 Ichimlik: <b>{html.escape(drink)}</b>" if drink else ""
            sauce_line = f"\n🥣 Sous: <b>{html.escape(sauce)}</b>" if sauce else ""
            confirm = (
                f"{html.escape(ai_reply)}\n\n"
                f"✅ <b>Buyurtma #{order_id} rasmiylashtirildi!</b>\n"
                f"🍕 Pitsa: <b>{html.escape(pizza)}</b> x{qty}\n"
                f"📏 O'lcham: <b>{html.escape(size_label)}</b>"
                f"{drink_line}"
                f"{sauce_line}\n"
                f"📍 Manzil: <b>{html.escape(address)}</b>\n"
                f"💰 Jami: <b>{total_price:,} so'm</b>"
            )
            self.api.send_message(chat_id, confirm, reply_markup=remove_keyboard())
            if self.admin_chat_id:
                try:
                    admin_id = int(self.admin_chat_id)
                    self.api.send_message(
                        admin_id,
                        f"🆕 <b>AI buyurtma #{order_id}</b> ({html.escape(customer_name or str(chat_id))})\n"
                        f"🍕 {html.escape(order_label)} x{qty} ({html.escape(size_label)})\n"
                        f"📍 {html.escape(address)}\n"
                        f"💰 {total_price:,} so'm",
                    )
                    if latitude is not None and longitude is not None:
                        self.api.send_location(admin_id, latitude, longitude)
                except Exception as exc:
                    logger.warning("Failed to notify admin of AI order: %s", exc)
            return

        asks_address = any(
            kw in ai_reply.lower()
            for kw in ("manzil", "joylashuv", "адрес", "локац")
        )
        reply_markup = location_keyboard() if asks_address else None
        self.api.send_message(chat_id, html.escape(ai_reply), reply_markup=reply_markup)

    def notify_admin(
        self,
        user: dict[str, Any] | None,
        pizza: str,
        size: str,
        latitude: float,
        longitude: float,
        order_id: int | None = None,
    ) -> None:
        try:
            admin_id = int(self.admin_chat_id)
            if user and user.get("username"):
                customer = f"@{user['username']}"
            elif user:
                customer = " ".join(
                    part for part in [user.get("first_name"), user.get("last_name")] if part
                ) or "Неизвестный клиент"
            else:
                customer = "Неизвестный клиент"

            prefix = f"🆕 <b>Новый заказ #{order_id}" if order_id else "🆕 <b>Новый заказ"
            self.api.send_message(
                admin_id,
                f"{prefix} от {html.escape(customer)}</b>\n\n"
                f"🍕 Пицца: <b>{html.escape(pizza)}</b>\n"
                f"📏 Размер: <b>{html.escape(size)}</b>\n"
                f"📍 Координаты: <code>{latitude:.6f}, {longitude:.6f}</code>",
            )
            self.api.send_location(admin_id, latitude, longitude)
        except Exception as exc:
            logger.error("Не удалось отправить заказ администратору: %s", exc)

    def run(self) -> None:
        me = self.api.call("getMe", timeout=15)
        username = me.get("username", "unknown")
        logger.info("Бот @%s запущен и ждёт сообщения...", username)

        offset: int | None = None
        while True:
            try:
                payload: dict[str, Any] = {
                    "timeout": 30,
                    "allowed_updates": ["message", "callback_query"],
                }
                if offset is not None:
                    payload["offset"] = offset
                updates = self.api.call("getUpdates", payload, timeout=35)
                for update in updates:
                    offset = update["update_id"] + 1
                    try:
                        self.handle_update(update)
                    except Exception as exc:
                        logger.exception("Ошибка при обработке обновления: %s", exc)
            except urllib.error.HTTPError as exc:
                logger.error("HTTP ошибка Telegram API: %s %s", exc.code, exc.reason)
                time.sleep(3)
            except Exception as exc:
                logger.warning("Ошибка polling (%s), повтор через 3 сек...", exc)
                time.sleep(3)


def main() -> None:
    load_env(Path(__file__).resolve().parent / ".env")
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError(
            "Не задан BOT_TOKEN. Скопируйте .env.example в .env и укажите токен бота."
        )

    api = TelegramAPI(token)
    storage = Storage()
    assistant = GeminiAssistant(storage)
    bot = PizzaBot(
        api,
        admin_chat_id=os.getenv("ADMIN_CHAT_ID", ""),
        storage=storage,
        assistant=assistant,
    )
    bot.run()


if __name__ == "__main__":
    main()
