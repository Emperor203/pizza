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

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
FALLBACK_GEMINI_MODELS = ["gemini-3.5-flash", "gemini-3.6-flash"]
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

    def _build_system_instruction(self, user_name: str = "", preferred_lang: str = "") -> str:
        menu_text = format_menu_for_prompt(self.storage)
        name_line = f"Имя клиента: {user_name}." if user_name else "Имя клиента пока не указано."
        lang_hint = (
            "Предпочтительный язык клиента: русский (если клиент пишет на узбекском, отвечай на узбекском)."
            if preferred_lang == "ru"
            else "Предпочтительный язык клиента: узбекский (если клиент пишет на русском, отвечай на русском)."
            if preferred_lang == "uz"
            else "Отвечай на языке клиента (узбекский или русский)."
        )
        return (
            "Ты — быстрый ИИ-оператор пиццерии «Pizza bot».\n"
            f"{name_line}\n"
            f"{lang_hint}\n"
            "Отвечай коротко (1-3 предложения).\n"
            "ВАЖНО: ты МОЖЕШЬ и ОБЯЗАН сам оформлять заказы клиентов в системе!\n"
            "Если клиент говорит, что хочет заказать (пиццу, напиток или соус):\n"
            "1) Если не указан адрес доставки — коротко попроси указать адрес или отправить локацию кнопкой ниже.\n"
            "2) Если указан заказ и адрес (или GPS-координаты) — НИЧЕГО лишнего не спрашивай (ни телефон, ни подъезд, ни подтверждение)! Сразу оформи заказ (размер по умолчанию medium, количество 1) и В КОНЦЕ ответа добавь ровно один тег:\n"
            '[[ORDER:{"pizza":"Пепперони","size":"medium","quantity":1,"drink":"","sauce":"","address":"адрес клиента"}]]\n'
            "ВАЖНО: Если клиент НЕ просил напиток или соус — ОБЯЗАТЕЛЬНО оставляй \"drink\":\"\" и \"sauce\":\"\"! Ничего не добавляй от себя!\n"
            "Значения size: только small, medium или large. Названия пиццы, напитка и соуса бери точно из меню ниже.\n\n"
            "Меню:\n"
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
        gen_config: dict[str, Any] = {
            "temperature": 0.5,
            "maxOutputTokens": 450,
        }
        if target_model.startswith(("gemini-3.6", "gemini-3.7", "gemini-3.8")):
            gen_config["thinkingConfig"] = {"thinkingLevel": "minimal"}

        payload = {
            "system_instruction": {"parts": [{"text": system_instruction}]},
            "contents": contents,
            "generationConfig": gen_config,
        }
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            body = json.loads(resp.read().decode("utf-8"))

        candidates = body.get("candidates") or []
        if not candidates:
            raise RuntimeError(f"Empty Gemini response: {body}")
        parts = candidates[0].get("content", {}).get("parts") or []
        text = "".join(part.get("text", "") for part in parts).strip()
        return text or "Kechirasiz, javob bera olmadim."

    def ask_with_order(
        self,
        chat_id: int,
        user_message: str,
        user_name: str = "",
        preferred_lang: str = "",
    ) -> tuple[str, dict[str, Any] | None]:
        clean_msg = user_message.strip()
        if not clean_msg:
            return ("Напишите ваш вопрос 🍕" if preferred_lang == "ru" else "Savolingizni yozing 🍕"), None

        if not self.is_configured:
            return (
                "AI yordamchi hozircha sozlanmagan (GEMINI_API_KEY kiritilmagan). "
                "Iltimos, Vercel yoki .env da GEMINI_API_KEY ni qo'shing.",
                None,
            )

        history = self.storage.get_chat_history(chat_id, limit=6)
        contents: list[dict[str, Any]] = []
        for item in history:
            role = "model" if item.get("role") == "model" else "user"
            contents.append({"role": role, "parts": [{"text": item.get("content", "")}]})
        contents.append({"role": "user", "parts": [{"text": clean_msg}]})

        sys_prompt = self._build_system_instruction(user_name, preferred_lang=preferred_lang)
        reply = ""
        models_to_try = [self.model] + [
            m for m in FALLBACK_GEMINI_MODELS if m != self.model
        ]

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
