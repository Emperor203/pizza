import json
import logging
import os
import re
import urllib.error
import urllib.request
from typing import Any

from menu_data import (
    DRINKS_MENU,
    SAUCES_MENU,
    calculate_drink_price,
    calculate_price,
    calculate_sauce_price,
    find_drink,
    find_pizza,
    find_sauce,
    format_menu_for_prompt,
    get_all_pizzas,
)
from storage import Storage

logger = logging.getLogger(__name__)

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
FALLBACK_GEMINI_MODELS = ["gemini-3.5-flash", "gemini-3.6-flash"]
ORDER_TAG_RE = re.compile(r"\[\[ORDER:(\{.*?\})\]\]", re.DOTALL)

GEMINI_TOOLS = [
    {
        "functionDeclarations": [
            {
                "name": "checkOrder",
                "description": "Taom menyuda (PITSALAR) bormi yo'qligini tekshiradi va narxini qaytaradi.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "taom": {
                            "type": "STRING",
                            "description": "Pitsa yoki taom nomi (masalan: Маргарита, Пепперони)",
                        },
                        "soni": {
                            "type": "INTEGER",
                            "description": "Nechta buyurtma qilinayotgani",
                        },
                    },
                    "required": ["taom", "soni"],
                },
            },
            {
                "name": "saveOrder",
                "description": "Tekshirilgan buyurtmani bazaga saqlaydi.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "taom": {
                            "type": "STRING",
                            "description": "Tekshirilgan taom nomi",
                        },
                        "soni": {
                            "type": "INTEGER",
                            "description": "Buyurtma soni",
                        },
                        "manzil": {
                            "type": "STRING",
                            "description": "Yetkazib berish manzili yoki GPS koordinata",
                        },
                    },
                    "required": ["taom", "soni", "manzil"],
                },
            },
        ]
    }
]


class GeminiAssistant:
    """Gemini API client with function calling (checkOrder, saveOrder) and Neon memory."""

    def __init__(
        self,
        storage: Storage,
        api_key: str | None = None,
        model: str | None = None,
    ) -> None:
        self.storage = storage
        self.api_key = (api_key if api_key is not None else os.getenv("GEMINI_API_KEY", "")).strip()
        self.model = (
            (model if model is not None else os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)).strip()
            or DEFAULT_GEMINI_MODEL
        )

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
            "MAQSAD: buyurtmani qabul qilib bazaga yozish.\n"
            "CHEGARA: taom borligini tekshirmasdan buyurtma yozilmasin.\n"
            "Ты — быстрый ИИ-оператор пиццерии «Pizza bot».\n"
            f"{name_line}\n"
            f"{lang_hint}\n"
            "Отвечай коротко (1-3 предложения).\n"
            "Правила работы с инструментами:\n"
            "1) Когда клиент называет пиццу/блюдо, сначала вызови checkOrder(taom, soni).\n"
            "2) Если клиент ещё не указал адрес доставки — коротко попроси адрес или локацию.\n"
            "3) Как только блюдо проверено через checkOrder И есть адрес (или GPS) — вызови saveOrder(taom, soni, manzil), "
            "ничего лишнего не спрашивай (ни телефон, ни подъезд) и не добавляй напитки/соусы, которых клиент не просил.\n\n"
            "Меню:\n"
            f"{menu_text}"
        )

    def _resolve_pizza_match(self, taom: str) -> dict[str, Any] | None:
        q = taom.strip().lower()
        for item in get_all_pizzas(self.storage):
            if (
                item["id"].lower() == q
                or item["name"].lower() == q
                or item.get("name_uz", "").lower() == q
                or q in item["name"].lower()
                or (item.get("name_uz") and q in item["name_uz"].lower())
            ):
                return item
        return find_pizza(taom, storage=self.storage)

    def _execute_tool(
        self,
        fn_name: str,
        args: dict[str, Any],
        chat_id: int,
        user_name: str,
        checked_items: set[str],
        latitude: float | None = None,
        longitude: float | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any] | None]:
        if fn_name == "checkOrder":
            taom = str(args.get("taom") or "").strip()
            try:
                soni = max(1, int(args.get("soni") or 1))
            except (TypeError, ValueError):
                soni = 1

            pizza = self._resolve_pizza_match(taom)
            if pizza:
                unit_price = int(pizza["prices"].get("medium", 0))
                checked_items.add(pizza["name"].lower())
                res = {
                    "available": True,
                    "taom": pizza["name"],
                    "soni": soni,
                    "unit_price": unit_price,
                    "total_price": unit_price * soni,
                    "currency": "so'm",
                }
                print(f"checkOrder → {taom} (x{soni}) => {res}", flush=True)
                return (res, None)

            drink = find_drink(taom)
            if drink:
                unit_price = int(drink["price"])
                checked_items.add(drink["name"].lower())
                res = {
                    "available": True,
                    "taom": drink["name"],
                    "soni": soni,
                    "unit_price": unit_price,
                    "total_price": unit_price * soni,
                    "currency": "so'm",
                }
                print(f"checkOrder → {taom} (x{soni}) => {res}", flush=True)
                return (res, None)

            sauce = find_sauce(taom)
            if sauce:
                unit_price = int(sauce["price"])
                checked_items.add(sauce["name"].lower())
                res = {
                    "available": True,
                    "taom": sauce["name"],
                    "soni": soni,
                    "unit_price": unit_price,
                    "total_price": unit_price * soni,
                    "currency": "so'm",
                }
                print(f"checkOrder → {taom} (x{soni}) => {res}", flush=True)
                return (res, None)

            res = {"available": False, "error": f"'{taom}' menyuda topilmadi."}
            print(f"checkOrder → {taom} (x{soni}) => {res}", flush=True)
            return (res, None)

        if fn_name == "saveOrder":
            taom = str(args.get("taom") or "").strip()
            manzil = str(args.get("manzil") or "").strip()
            try:
                soni = max(1, int(args.get("soni") or 1))
            except (TypeError, ValueError):
                soni = 1

            pizza = self._resolve_pizza_match(taom)
            canonical = pizza["name"] if pizza else taom
            if not checked_items and pizza is None and find_drink(taom) is None and find_sauce(taom) is None:
                return (
                    {"saved": False, "error": "Avval checkOrder bilan taom borligini tekshiring."},
                    None,
                )
            if canonical.lower() not in checked_items:
                # Enforce CHEGARA: check availability before saving
                check_res, _ = self._execute_tool(
                    "checkOrder", {"taom": taom, "soni": soni}, chat_id, user_name, checked_items
                )
                if not check_res.get("available"):
                    return ({"saved": False, "error": check_res.get("error", "Taom topilmadi")}, None)
                canonical = str(check_res["taom"])

            if not manzil:
                return ({"saved": False, "error": "Yetkazib berish manzili ko'rsatilmagan."}, None)

            if pizza:
                size_label = "30 см (Средняя)"
                total_price = calculate_price(canonical, "medium", soni, storage=self.storage)
            elif find_drink(canonical):
                size_label = "-"
                total_price = calculate_drink_price(canonical, soni)
            else:
                size_label = "-"
                total_price = calculate_sauce_price(canonical, soni)

            order_id = self.storage.create_order(
                chat_id=chat_id,
                customer_name=user_name or "Mehmon",
                pizza=canonical,
                size=size_label,
                quantity=soni,
                address=manzil,
                latitude=latitude,
                longitude=longitude,
                total_price=total_price,
            )
            saved_record = {
                "order_id": order_id,
                "pizza": canonical,
                "size": size_label,
                "quantity": soni,
                "address": manzil,
                "total_price": total_price,
            }
            res = {"saved": True, **saved_record}
            print(f"saveOrder → {canonical} (x{soni}, {manzil}) => {res}", flush=True)
            return (res, saved_record)

        return ({"error": f"Unknown tool: {fn_name}"}, None)

    def _call_gemini_raw(
        self,
        contents: list[dict[str, Any]],
        system_instruction: str,
        model: str | None = None,
        use_tools: bool = True,
    ) -> dict[str, Any]:
        target_model = model or self.model
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{target_model}:generateContent?key={self.api_key}"
        )
        gen_config: dict[str, Any] = {
            "temperature": 0.4,
            "maxOutputTokens": 512,
        }
        if target_model.startswith(("gemini-3.6", "gemini-3.7", "gemini-3.8")):
            gen_config["thinkingConfig"] = {"thinkingLevel": "minimal"}

        payload: dict[str, Any] = {
            "system_instruction": {"parts": [{"text": system_instruction}]},
            "contents": contents,
            "generationConfig": gen_config,
        }
        if use_tools:
            payload["tools"] = GEMINI_TOOLS

        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=12) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _call_gemini(
        self, contents: list[dict[str, Any]], system_instruction: str, model: str | None = None
    ) -> str:
        body = self._call_gemini_raw(contents, system_instruction, model=model, use_tools=False)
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
        latitude: float | None = None,
        longitude: float | None = None,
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
        models_to_try = [self.model] + [m for m in FALLBACK_GEMINI_MODELS if m != self.model]

        checked_items: set[str] = set()
        saved_order: dict[str, Any] | None = None
        final_reply = ""

        for idx, model_name in enumerate(models_to_try):
            try:
                loop_contents = list(contents)
                for _step in range(4):
                    body = self._call_gemini_raw(
                        loop_contents, sys_prompt, model=model_name, use_tools=True
                    )
                    candidates = body.get("candidates") or []
                    if not candidates:
                        raise RuntimeError(f"Empty Gemini response: {body}")
                    content = candidates[0].get("content") or {}
                    parts = content.get("parts") or []

                    fn_calls = [p["functionCall"] for p in parts if isinstance(p, dict) and "functionCall" in p]
                    if not fn_calls:
                        final_reply = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
                        break

                    loop_contents.append({"role": "model", "parts": parts})
                    response_parts: list[dict[str, Any]] = []
                    for fc in fn_calls:
                        fn_name = str(fc.get("name") or "")
                        fn_args = fc.get("args") if isinstance(fc.get("args"), dict) else {}
                        result, maybe_saved = self._execute_tool(
                            fn_name,
                            fn_args,
                            chat_id=chat_id,
                            user_name=user_name,
                            checked_items=checked_items,
                            latitude=latitude,
                            longitude=longitude,
                        )
                        if maybe_saved:
                            saved_order = maybe_saved
                        response_parts.append(
                            {
                                "functionResponse": {
                                    "name": fn_name,
                                    "response": result,
                                }
                            }
                        )
                    loop_contents.append({"role": "user", "parts": response_parts})
                break
            except urllib.error.HTTPError as exc:
                err_body = exc.read().decode("utf-8", errors="ignore")
                logger.error("Gemini HTTP error %s (%s): %s", exc.code, model_name, err_body)
                if exc.code in (400, 429, 503) and idx + 1 < len(models_to_try):
                    continue
                return "AI bilan bog'lanishda xatolik yuz berdi. Keyinroq urinib ko'ring.", None
            except Exception as exc:
                logger.error("Gemini error (%s): %s", model_name, exc)
                if idx + 1 < len(models_to_try):
                    continue
                return "AI javob bera olmadi. Keyinroq urinib ko'ring.", None

        if not final_reply:
            final_reply = "Buyurtmangiz qabul qilindi!" if saved_order else "Kechirasiz, javob bera olmadim."

        order_data: dict[str, Any] | None = saved_order
        match = ORDER_TAG_RE.search(final_reply)
        if match:
            if order_data is None:
                try:
                    parsed = json.loads(match.group(1))
                    if isinstance(parsed, dict) and parsed.get("pizza"):
                        order_data = parsed
                except Exception:
                    pass
            final_reply = ORDER_TAG_RE.sub("", final_reply).strip()

        self.storage.append_chat_turn(chat_id, clean_msg, final_reply)
        return final_reply, order_data

    def ask(self, chat_id: int, user_message: str, user_name: str = "") -> str:
        reply, _ = self.ask_with_order(chat_id, user_message, user_name=user_name)
        return reply
