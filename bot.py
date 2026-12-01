import difflib
import html
import json
import logging
import mimetypes
import os
import re
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

BOT_NAME = "Pizza bot"
WELCOME_TEXT = f"Assalomu alaykum! {BOT_NAME}ga xush kelibsiz! 🍕"

PIZZA_SIZES = {
    "small": "25 см (Маленькая)",
    "medium": "30 см (Средняя)",
    "large": "35 см (Большая)",
}

STATE_FILE = Path("/tmp/pizza_bot_states.json")
USERS_FILE = Path("/tmp/pizza_bot_users.json")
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
    if not text:
        return False
    cleaned = re.sub(r"[^\w\s]", " ", text.lower()).strip()
    if not cleaned:
        return False
    words = cleaned.split()
    if len(words) > 3:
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


def start_inline_keyboard() -> dict[str, Any]:
    return {
        "inline_keyboard": [
            [
                {"text": "🍕 Menyu", "callback_data": "action:menu"},
                {"text": "🛒 Buyurtma berish", "callback_data": "action:order"},
            ]
        ]
    }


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
            [{"text": "📍 Отправить локацию", "request_location": True}],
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
        state_file: Path | None = STATE_FILE,
        users_file: Path | None = USERS_FILE,
    ) -> None:
        self.api = api
        self.admin_chat_id = admin_chat_id.strip()
        self.state_file = state_file
        self.users_file = users_file
        self.states: dict[int, dict[str, str]] = self._load_states()
        self.users: dict[int, dict[str, Any]] = self._load_users()

    def _load_users(self) -> dict[int, dict[str, Any]]:
        if not self.users_file or not self.users_file.exists():
            return {}
        try:
            raw = json.loads(self.users_file.read_text(encoding="utf-8"))
            return {int(k): v for k, v in raw.items() if isinstance(v, dict)}
        except Exception:
            return {}

    def _save_users(self) -> None:
        if not self.users_file:
            return
        try:
            self.users_file.write_text(
                json.dumps({str(k): v for k, v in self.users.items()}, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception:
            pass

    def _load_states(self) -> dict[int, dict[str, str]]:
        if not self.state_file or not self.state_file.exists():
            return {}
        try:
            raw = json.loads(self.state_file.read_text(encoding="utf-8"))
            return {int(k): v for k, v in raw.items() if isinstance(v, dict)}
        except Exception:
            return {}

    def _save_states(self) -> None:
        if not self.state_file:
            return
        try:
            self.state_file.write_text(
                json.dumps({str(k): v for k, v in self.states.items()}, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception:
            pass

    def handle_update(self, update: dict[str, Any]) -> None:
        self.states = self._load_states() or self.states
        self.users = self._load_users() or self.users
        if "callback_query" in update:
            self.handle_callback(update["callback_query"])
        elif "message" in update:
            self.handle_message(update["message"])
        self._save_states()
        self._save_users()

    def handle_callback(self, callback: dict[str, Any]) -> None:
        callback_id = callback["id"]
        data = callback.get("data", "")
        message = callback.get("message")
        if not message:
            self.api.answer_callback_query(callback_id)
            return

        chat_id = message["chat"]["id"]
        message_id = message["message_id"]

        if data in {"action:menu", "action:order"}:
            self.api.answer_callback_query(callback_id)
            self.api.send_message(chat_id, "Tez orada")
            return

        if data == "cancel":
            self.states.pop(chat_id, None)
            self.api.answer_callback_query(callback_id, "Заказ отменён")
            self.api.clear_inline_keyboard(chat_id, message_id)
            self.api.send_message(
                chat_id,
                "Заказ отменён. Напиши <b>пица</b>, если захочешь заказать снова.",
                reply_markup=remove_keyboard(),
            )
            return

        state = self.states.get(chat_id)
        if not state or state.get("step") != "waiting_for_size":
            recovered_pizza = extract_pizza_from_size_prompt(message.get("text"))
            if recovered_pizza and data.startswith("size:"):
                state = {"step": "waiting_for_size", "pizza": recovered_pizza}
                self.states[chat_id] = state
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
            state["step"] = "waiting_for_location"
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

        if text and text.startswith("/start"):
            self.states.pop(chat_id, None)
            user_record = self.users.get(chat_id)
            if not user_record or not user_record.get("name"):
                self.states[chat_id] = {"step": "waiting_for_name"}
                self.api.send_message(
                    chat_id,
                    f"{WELCOME_TEXT}\n\nIltimos, ismingizni kiriting:",
                    reply_markup=remove_keyboard(),
                )
                return

            self.api.send_message(
                chat_id,
                f"Assalomu alaykum, <b>{html.escape(user_record['name'])}</b>! {BOT_NAME}ga xush kelibsiz! 🍕",
                reply_markup=start_inline_keyboard(),
            )
            return

        if text and (text.startswith("/cancel") or text == "❌ Отменить заказ"):
            self.states.pop(chat_id, None)
            self.api.send_message(
                chat_id,
                "Заказ отменён. Напиши <b>пица</b>, если захочешь заказать снова.",
                reply_markup=remove_keyboard(),
            )
            return

        state = self.states.get(chat_id)

        if state is None:
            reply_msg = message.get("reply_to_message") or {}
            reply_text = reply_msg.get("text") or reply_msg.get("caption") or ""
            if text and reply_text.startswith("Какую пиццу вы хотите?"):
                state = {"step": "waiting_for_pizza"}
                self.states[chat_id] = state
            elif is_pizza_trigger(text):
                self.states[chat_id] = {"step": "waiting_for_pizza"}
                prompt_text = (
                    "Какую пиццу вы хотите? 🍕\n"
                    "Например: Маргарита, Пепперони, Четыре сыра."
                )
                reply_markup = {
                    "force_reply": True,
                    "input_field_placeholder": "Например: Маргарита",
                }
                if PIZZA_PHOTO_PATH.exists():
                    try:
                        self.api.send_photo(
                            chat_id,
                            PIZZA_PHOTO_PATH,
                            caption=prompt_text,
                            reply_markup=reply_markup,
                        )
                        return
                    except Exception as exc:
                        logger.warning("Не удалось отправить фото пиццы: %s", exc)
                self.api.send_message(
                    chat_id,
                    prompt_text,
                    reply_markup=reply_markup,
                )
                return
            elif location:
                self.api.send_message(
                    chat_id,
                    "Локация получена, но заказ не начат. Напишите <b>пица</b>, чтобы выбрать пиццу и размер 🍕",
                    reply_markup=remove_keyboard(),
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
            self.users[chat_id] = {"name": name}
            self.states.pop(chat_id, None)
            self.api.send_message(
                chat_id,
                f"Rahmat, <b>{html.escape(name)}</b>! {WELCOME_TEXT}",
                reply_markup=start_inline_keyboard(),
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
            self.states.pop(chat_id, None)

            maps_url = f"https://maps.google.com/?q={latitude},{longitude}"
            summary = (
                "✅ <b>Заказ принят!</b>\n\n"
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
                self.notify_admin(message.get("from"), pizza, size, latitude, longitude)

    def notify_admin(
        self,
        user: dict[str, Any] | None,
        pizza: str,
        size: str,
        latitude: float,
        longitude: float,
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

            self.api.send_message(
                admin_id,
                f"🆕 <b>Новый заказ от {html.escape(customer)}</b>\n\n"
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
    bot = PizzaBot(api, admin_chat_id=os.getenv("ADMIN_CHAT_ID", ""))
    bot.run()


if __name__ == "__main__":
    main()
