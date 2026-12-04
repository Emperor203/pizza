import json
import logging
import os
import time
import urllib.error
import urllib.request
from typing import Any

from menu_data import format_menu_for_prompt
from storage import Storage

logger = logging.getLogger(__name__)

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"


class GeminiAssistant:
    """Gemini API client with Neon-backed conversation memory."""

    def __init__(
        self,
        storage: Storage,
        api_key: str | None = None,
        model: str | None = None,
    ) -> None:
        self.storage = storage
        self.api_key = (api_key if api_key is not None else os.getenv("GEMINI_API_KEY", "")).strip()
        self.model = (model if model is not None else os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)).strip() or DEFAULT_GEMINI_MODEL

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _build_system_instruction(self, user_name: str = "") -> str:
        menu_text = format_menu_for_prompt()
        name_line = f"Имя клиента: {user_name}." if user_name else "Имя клиента пока не указано."
        return (
            "Ты — дружелюбный ИИ-помощник пиццерии «Pizza bot».\n"
            f"{name_line}\n"
            "Отвечай на том же языке, на котором пишет пользователь (узбекский или русский).\n"
            "Будь кратким, полезным и вежливым. Помогай выбрать пиццу, рассказывай о составе и ценах, "
            "отвечай на вопросы. Если пользователь хочет оформить заказ в чате, напомни, что он может "
            "открыть Mini App или написать «пица» / нажать кнопку заказа.\n\n"
            "Актуальное меню:\n"
            f"{menu_text}"
        )

    def _call_gemini(self, contents: list[dict[str, Any]], system_instruction: str) -> str:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent?key={self.api_key}"
        )
        payload = {
            "system_instruction": {"parts": [{"text": system_instruction}]},
            "contents": contents,
            "generationConfig": {
                "temperature": 0.7,
                "maxOutputTokens": 600,
            },
        }
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=25) as resp:
            body = json.loads(resp.read().decode("utf-8"))

        candidates = body.get("candidates") or []
        if not candidates:
            raise RuntimeError(f"Empty Gemini response: {body}")
        parts = candidates[0].get("content", {}).get("parts") or []
        text = "".join(part.get("text", "") for part in parts).strip()
        return text or "Kechirasiz, javob bera olmadim."

    def ask(self, chat_id: int, user_message: str, user_name: str = "") -> str:
        clean_msg = user_message.strip()
        if not clean_msg:
            return "Savolingizni yozing 🍕"

        if not self.is_configured:
            return (
                "AI yordamchi hozircha sozlanmagan (GEMINI_API_KEY kiritilmagan). "
                "Iltimos, Vercel yoki .env da GEMINI_API_KEY ni qo'shing."
            )

        history = self.storage.get_chat_history(chat_id, limit=20)
        contents: list[dict[str, Any]] = []
        for item in history:
            role = "model" if item.get("role") == "model" else "user"
            contents.append({"role": role, "parts": [{"text": item.get("content", "")}]})
        contents.append({"role": "user", "parts": [{"text": clean_msg}]})

        last_err: Exception | None = None
        reply = ""
        for attempt in range(2):
            try:
                reply = self._call_gemini(contents, self._build_system_instruction(user_name))
                last_err = None
                break
            except urllib.error.HTTPError as exc:
                err_body = exc.read().decode("utf-8", errors="ignore")
                logger.error("Gemini HTTP error %s: %s", exc.code, err_body)
                last_err = exc
                if exc.code in (429, 503) and attempt == 0:
                    time.sleep(1.2)
                    continue
                return "AI bilan bog'lanishda xatolik yuz berdi. Keyinroq urinib ko'ring."
            except Exception as exc:
                logger.error("Gemini error: %s", exc)
                return "AI javob bera olmadi. Keyinroq urinib ko'ring."
        if last_err is not None:
            return "AI bilan bog'lanishda xatolik yuz berdi. Keyinroq urinib ko'ring."

        self.storage.append_chat_message(chat_id, "user", clean_msg)
        self.storage.append_chat_message(chat_id, "model", reply)
        return reply
