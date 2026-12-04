import json
import logging
import os
import re
import time
import urllib.error
import urllib.request
from typing import Any

from menu_data import format_menu_for_prompt
from storage import Storage

logger = logging.getLogger(__name__)

DEFAULT_GEMINI_MODEL = "gemini-3.6-flash"
FALLBACK_GEMINI_MODEL = "gemini-3.1-flash-lite"
ORDER_TAG_RE = re.compile(r"\[\[ORDER:(\{.*?\})\]\]", re.DOTALL)


class GeminiAssistant:
    """Gemini API client with Neon-backed conversation memory and order placement."""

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
        menu_text = format_menu_for_prompt(self.storage)
        name_line = f"Имя клиента: {user_name}." if user_name else "Имя клиента пока не указано."
        return (
            "Ты — дружелюбный ИИ-помощник и оператор заказов пиццерии «Pizza bot».\n"
            f"{name_line}\n"
            "Отвечай на том же языке, на котором пишет пользователь (узбекский или русский).\n"
            "Будь кратким, полезным и вежливым. Помогай выбрать пиццу и напитки, рассказывай о составе и ценах.\n"
            "Если пользователь просит тебя оформить заказ прямо здесь в чате:\n"
            "- Если не хватает названия пиццы или адреса доставки, коротко уточни их.\n"
            "- Если указаны пицца (и при желании напиток) и адрес доставки (размер по умолчанию medium, количество 1), "
            "подтверди заказ словами и в САМОМ КОНЦЕ ответа добавь ровно один служебный тег без markdown:\n"
            '[[ORDER:{"pizza":"Пепперони","size":"medium","quantity":1,"drink":"Coca-Cola 0.5L","address":"адрес клиента"}]]\n'
            "Значения size: только small, medium или large. Значение drink: точное название из меню напитков или пустая строка.\n\n"
            "Актуальное меню:\n"
            f"{menu_text}"
        )

    def _call_gemini(
        self, contents: list[dict[str, Any]], system_instruction: str, model: str | None = None
    ) -> str:
        target_model = model or self.model
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{target_model}:generateContent?key={self.api_key}"
        )
        payload = {
            "system_instruction": {"parts": [{"text": system_instruction}]},
            "contents": contents,
            "generationConfig": {
                "temperature": 0.6,
                "maxOutputTokens": 1024,
                "thinkingConfig": {"thinkingLevel": "minimal"},
            },
        }
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=12) as resp:
            body = json.loads(resp.read().decode("utf-8"))

        candidates = body.get("candidates") or []
        if not candidates:
            raise RuntimeError(f"Empty Gemini response: {body}")
        parts = candidates[0].get("content", {}).get("parts") or []
        text = "".join(part.get("text", "") for part in parts).strip()
        return text or "Kechirasiz, javob bera olmadim."

    def ask_with_order(
        self, chat_id: int, user_message: str, user_name: str = ""
    ) -> tuple[str, dict[str, Any] | None]:
        clean_msg = user_message.strip()
        if not clean_msg:
            return "Savolingizni yozing 🍕", None

        if not self.is_configured:
            return (
                "AI yordamchi hozircha sozlanmagan (GEMINI_API_KEY kiritilmagan). "
                "Iltimos, Vercel yoki .env da GEMINI_API_KEY ni qo'shing.",
                None,
            )

        history = self.storage.get_chat_history(chat_id, limit=10)
        contents: list[dict[str, Any]] = []
        for item in history:
            role = "model" if item.get("role") == "model" else "user"
            contents.append({"role": role, "parts": [{"text": item.get("content", "")}]})
        contents.append({"role": "user", "parts": [{"text": clean_msg}]})

        sys_prompt = self._build_system_instruction(user_name)
        reply = ""
        models_to_try = [self.model]
        if FALLBACK_GEMINI_MODEL != self.model:
            models_to_try.append(FALLBACK_GEMINI_MODEL)

        for idx, model_name in enumerate(models_to_try):
            try:
                reply = self._call_gemini(contents, sys_prompt, model=model_name)
                break
            except urllib.error.HTTPError as exc:
                err_body = exc.read().decode("utf-8", errors="ignore")
                logger.error("Gemini HTTP error %s (%s): %s", exc.code, model_name, err_body)
                if exc.code in (429, 503) and idx + 1 < len(models_to_try):
                    continue
                return "AI bilan bog'lanishda xatolik yuz berdi. Keyinroq urinib ko'ring.", None
            except Exception as exc:
                logger.error("Gemini error (%s): %s", model_name, exc)
                if idx + 1 < len(models_to_try):
                    continue
                return "AI javob bera olmadi. Keyinroq urinib ko'ring.", None

        order_data: dict[str, Any] | None = None
        match = ORDER_TAG_RE.search(reply)
        if match:
            try:
                parsed = json.loads(match.group(1))
                if isinstance(parsed, dict) and parsed.get("pizza"):
                    order_data = parsed
            except Exception as exc:
                logger.warning("Failed to parse AI order tag: %s", exc)
            reply = ORDER_TAG_RE.sub("", reply).strip()

        self.storage.append_chat_turn(chat_id, clean_msg, reply)
        return reply, order_data

    def ask(self, chat_id: int, user_message: str, user_name: str = "") -> str:
        reply, _ = self.ask_with_order(chat_id, user_message, user_name=user_name)
        return reply
