import json
import logging
import os
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
except ImportError:
    psycopg2 = None  # type: ignore[assignment]
    RealDictCursor = None  # type: ignore[assignment]


class Storage:
    """Stores users, bot states, AI chat history, and orders in Neon Postgres (with local JSON fallback)."""

    def __init__(
        self,
        database_url: str | None = None,
        fallback_dir: Path | None = None,
    ) -> None:
        raw_url = (database_url if database_url is not None else os.getenv("DATABASE_URL", "")).strip()
        if raw_url.startswith("postgres://"):
            raw_url = "postgresql://" + raw_url[len("postgres://"):]
        self.database_url = raw_url
        self.fallback_dir = fallback_dir or Path("/tmp/pizza_bot_data")
        self._schema_ready = False
        self._conn = None
        self._custom_pizzas_cache: tuple[float, list[dict[str, Any]]] | None = None

    @property
    def uses_postgres(self) -> bool:
        return bool(self.database_url and psycopg2 is not None)

    def _connect(self):
        if self._conn is not None and getattr(self._conn, "closed", 1) == 0:
            try:
                with self._conn.cursor() as cur:
                    cur.execute("SELECT 1")
                return self._conn
            except Exception:
                try:
                    self._conn.close()
                except Exception:
                    pass
                self._conn = None
        conn = psycopg2.connect(self.database_url, connect_timeout=5)
        if not self._schema_ready:
            self._init_schema(conn)
            self._schema_ready = True
        self._conn = conn
        return conn

    def _init_schema(self, conn) -> None:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    chat_id BIGINT PRIMARY KEY,
                    name TEXT NOT NULL,
                    username TEXT DEFAULT '',
                    lang TEXT DEFAULT '',
                    created_at TIMESTAMPTZ DEFAULT NOW(),
                    updated_at TIMESTAMPTZ DEFAULT NOW()
                );
                ALTER TABLE users ADD COLUMN IF NOT EXISTS lang TEXT DEFAULT '';

                CREATE TABLE IF NOT EXISTS bot_states (
                    chat_id BIGINT PRIMARY KEY,
                    state_json TEXT NOT NULL,
                    updated_at TIMESTAMPTZ DEFAULT NOW()
                );

                CREATE TABLE IF NOT EXISTS chat_messages (
                    id SERIAL PRIMARY KEY,
                    chat_id BIGINT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TIMESTAMPTZ DEFAULT NOW()
                );
                CREATE INDEX IF NOT EXISTS idx_chat_messages_chat_id
                    ON chat_messages (chat_id, id DESC);

                CREATE TABLE IF NOT EXISTS orders (
                    id SERIAL PRIMARY KEY,
                    chat_id BIGINT NOT NULL,
                    customer_name TEXT DEFAULT '',
                    pizza TEXT NOT NULL,
                    size TEXT NOT NULL,
                    quantity INT DEFAULT 1,
                    address TEXT DEFAULT '',
                    latitude DOUBLE PRECISION,
                    longitude DOUBLE PRECISION,
                    total_price INT DEFAULT 0,
                    status TEXT DEFAULT 'new',
                    created_at TIMESTAMPTZ DEFAULT NOW()
                );

                CREATE TABLE IF NOT EXISTS custom_pizzas (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    image TEXT DEFAULT '/images/margherita.jpg',
                    price_small INT NOT NULL,
                    price_medium INT NOT NULL,
                    price_large INT NOT NULL,
                    created_at TIMESTAMPTZ DEFAULT NOW()
                );
                """
            )
        conn.commit()

    # ---------- Local JSON fallback helpers ----------

    def _json_path(self, name: str) -> Path:
        self.fallback_dir.mkdir(parents=True, exist_ok=True)
        return self.fallback_dir / f"{name}.json"

    def _read_json(self, name: str, default: Any) -> Any:
        path = self._json_path(name)
        if not path.exists():
            return default
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return default

    def _write_json(self, name: str, data: Any) -> None:
        try:
            path = self._json_path(name)
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as exc:
            logger.warning("Failed to write fallback JSON %s: %s", name, exc)

    # ---------- Users ----------

    def get_user(self, chat_id: int) -> dict[str, Any] | None:
        if self.uses_postgres:
            with self._connect() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    "SELECT chat_id, name, username, COALESCE(lang, '') AS lang FROM users WHERE chat_id = %s",
                    (chat_id,),
                )
                row = cur.fetchone()
                return dict(row) if row else None

        users = self._read_json("users", {})
        rec = users.get(str(chat_id))
        return dict(rec) if isinstance(rec, dict) else None

    def save_user(self, chat_id: int, name: str, username: str = "", lang: str | None = None) -> None:
        if self.uses_postgres:
            with self._connect() as conn, conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO users (chat_id, name, username, lang, updated_at)
                    VALUES (%s, %s, %s, COALESCE(%s, ''), NOW())
                    ON CONFLICT (chat_id) DO UPDATE
                    SET name = EXCLUDED.name,
                        username = COALESCE(NULLIF(EXCLUDED.username, ''), users.username),
                        lang = COALESCE(NULLIF(%s, ''), users.lang),
                        updated_at = NOW()
                    """,
                    (chat_id, name, username, lang, lang or ""),
                )
                conn.commit()
            return

        users = self._read_json("users", {})
        existing = users.get(str(chat_id)) or {}
        users[str(chat_id)] = {
            "chat_id": chat_id,
            "name": name,
            "username": username or existing.get("username", ""),
            "lang": lang if lang is not None else existing.get("lang", ""),
        }
        self._write_json("users", users)

    def set_user_lang(self, chat_id: int, lang: str) -> None:
        if self.uses_postgres:
            with self._connect() as conn, conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO users (chat_id, name, lang, updated_at)
                    VALUES (%s, 'Guest', %s, NOW())
                    ON CONFLICT (chat_id) DO UPDATE
                    SET lang = EXCLUDED.lang, updated_at = NOW()
                    """,
                    (chat_id, lang),
                )
                conn.commit()
            return

        users = self._read_json("users", {})
        existing = users.get(str(chat_id)) or {"chat_id": chat_id, "name": "Guest", "username": ""}
        existing["lang"] = lang
        users[str(chat_id)] = existing
        self._write_json("users", users)

    # ---------- Bot step states ----------

    def get_state(self, chat_id: int) -> dict[str, Any] | None:
        if self.uses_postgres:
            with self._connect() as conn, conn.cursor() as cur:
                cur.execute(
                    "SELECT state_json FROM bot_states WHERE chat_id = %s",
                    (chat_id,),
                )
                row = cur.fetchone()
                if not row:
                    return None
                try:
                    data = json.loads(row[0])
                    return data if isinstance(data, dict) else None
                except Exception:
                    return None

        states = self._read_json("states", {})
        rec = states.get(str(chat_id))
        return dict(rec) if isinstance(rec, dict) else None

    def set_state(self, chat_id: int, state: dict[str, Any] | None) -> None:
        if self.uses_postgres:
            with self._connect() as conn, conn.cursor() as cur:
                if state is None:
                    cur.execute("DELETE FROM bot_states WHERE chat_id = %s", (chat_id,))
                else:
                    cur.execute(
                        """
                        INSERT INTO bot_states (chat_id, state_json, updated_at)
                        VALUES (%s, %s, NOW())
                        ON CONFLICT (chat_id) DO UPDATE
                        SET state_json = EXCLUDED.state_json, updated_at = NOW()
                        """,
                        (chat_id, json.dumps(state, ensure_ascii=False)),
                    )
                conn.commit()
            return

        states = self._read_json("states", {})
        if state is None:
            states.pop(str(chat_id), None)
        else:
            states[str(chat_id)] = state
        self._write_json("states", states)

    # ---------- AI chat history ----------

    def append_chat_message(self, chat_id: int, role: str, content: str) -> None:
        if self.uses_postgres:
            with self._connect() as conn, conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO chat_messages (chat_id, role, content) VALUES (%s, %s, %s)",
                    (chat_id, role, content),
                )
                conn.commit()
            return

        history = self._read_json("chat_messages", {})
        items = history.get(str(chat_id), [])
        items.append({"role": role, "content": content})
        history[str(chat_id)] = items[-40:]
        self._write_json("chat_messages", history)

    def append_chat_turn(self, chat_id: int, user_msg: str, model_msg: str) -> None:
        if self.uses_postgres:
            with self._connect() as conn, conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO chat_messages (chat_id, role, content) VALUES (%s, 'user', %s), (%s, 'model', %s)",
                    (chat_id, user_msg, chat_id, model_msg),
                )
                conn.commit()
            return

        history = self._read_json("chat_messages", {})
        items = history.get(str(chat_id), [])
        items.append({"role": "user", "content": user_msg})
        items.append({"role": "model", "content": model_msg})
        history[str(chat_id)] = items[-40:]
        self._write_json("chat_messages", history)

    def get_chat_history(self, chat_id: int, limit: int = 20) -> list[dict[str, str]]:
        if self.uses_postgres:
            with self._connect() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT role, content
                    FROM (
                        SELECT id, role, content
                        FROM chat_messages
                        WHERE chat_id = %s
                        ORDER BY id DESC
                        LIMIT %s
                    ) sub
                    ORDER BY id ASC
                    """,
                    (chat_id, limit),
                )
                return [{"role": r["role"], "content": r["content"]} for r in cur.fetchall()]

        history = self._read_json("chat_messages", {})
        items = history.get(str(chat_id), [])
        return [
            {"role": str(m["role"]), "content": str(m["content"])}
            for m in items[-limit:]
            if isinstance(m, dict)
        ]

    def clear_chat_history(self, chat_id: int) -> None:
        if self.uses_postgres:
            with self._connect() as conn, conn.cursor() as cur:
                cur.execute("DELETE FROM chat_messages WHERE chat_id = %s", (chat_id,))
                conn.commit()
            return

        history = self._read_json("chat_messages", {})
        history.pop(str(chat_id), None)
        self._write_json("chat_messages", history)

    # ---------- Orders ----------

    def create_order(
        self,
        chat_id: int,
        customer_name: str,
        pizza: str,
        size: str,
        quantity: int = 1,
        address: str = "",
        latitude: float | None = None,
        longitude: float | None = None,
        total_price: int = 0,
    ) -> int:
        if self.uses_postgres:
            with self._connect() as conn, conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO orders (
                        chat_id, customer_name, pizza, size, quantity,
                        address, latitude, longitude, total_price
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING id
                    """,
                    (
                        chat_id,
                        customer_name,
                        pizza,
                        size,
                        quantity,
                        address,
                        latitude,
                        longitude,
                        total_price,
                    ),
                )
                order_id = int(cur.fetchone()[0])
                conn.commit()
                return order_id

        orders = self._read_json("orders", [])
        order_id = len(orders) + 1
        orders.append(
            {
                "id": order_id,
                "chat_id": chat_id,
                "customer_name": customer_name,
                "pizza": pizza,
                "size": size,
                "quantity": quantity,
                "address": address,
                "latitude": latitude,
                "longitude": longitude,
                "total_price": total_price,
                "status": "new",
            }
        )
        self._write_json("orders", orders)
        return order_id

    def get_user_orders(self, chat_id: int, limit: int = 10) -> list[dict[str, Any]]:
        if self.uses_postgres:
            with self._connect() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT id, pizza, size, quantity, address, total_price, status, created_at
                    FROM orders
                    WHERE chat_id = %s
                    ORDER BY id DESC
                    LIMIT %s
                    """,
                    (chat_id, limit),
                )
                rows = []
                for r in cur.fetchall():
                    item = dict(r)
                    if item.get("created_at"):
                        item["created_at"] = item["created_at"].isoformat()
                    rows.append(item)
                return rows

        orders = self._read_json("orders", [])
        user_orders = [o for o in orders if o.get("chat_id") == chat_id]
        return list(reversed(user_orders[-limit:]))

    def list_all_orders(self, limit: int = 50) -> list[dict[str, Any]]:
        if self.uses_postgres:
            with self._connect() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT id, chat_id, customer_name, pizza, size, quantity,
                           address, latitude, longitude, total_price, status, created_at
                    FROM orders
                    ORDER BY id DESC
                    LIMIT %s
                    """,
                    (limit,),
                )
                rows = []
                for r in cur.fetchall():
                    item = dict(r)
                    if item.get("created_at"):
                        item["created_at"] = item["created_at"].isoformat()
                    rows.append(item)
                return rows

        orders = self._read_json("orders", [])
        return list(reversed(orders[-limit:]))

    def update_order_status(self, order_id: int, status: str) -> bool:
        if self.uses_postgres:
            with self._connect() as conn, conn.cursor() as cur:
                cur.execute(
                    "UPDATE orders SET status = %s WHERE id = %s",
                    (status, order_id),
                )
                updated = cur.rowcount > 0
                conn.commit()
                return updated

        orders = self._read_json("orders", [])
        for o in orders:
            if o.get("id") == order_id:
                o["status"] = status
                self._write_json("orders", orders)
                return True
        return False

    # ---------- Custom Pizzas (Admin Panel) ----------

    def list_custom_pizzas(self) -> list[dict[str, Any]]:
        if self._custom_pizzas_cache is not None:
            ts, cached = self._custom_pizzas_cache
            if time.monotonic() - ts < 30.0:
                return cached
        if self.uses_postgres:
            with self._connect() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT id, name, description, image, price_small, price_medium, price_large
                    FROM custom_pizzas
                    ORDER BY created_at DESC
                    """
                )
                rows = [
                    {
                        "id": r["id"],
                        "name": r["name"],
                        "emoji": "🍕",
                        "image": r["image"] or "/images/margherita.jpg",
                        "description": r["description"],
                        "prices": {
                            "small": int(r["price_small"]),
                            "medium": int(r["price_medium"]),
                            "large": int(r["price_large"]),
                        },
                        "custom": True,
                    }
                    for r in cur.fetchall()
                ]
                self._custom_pizzas_cache = (time.monotonic(), rows)
                return rows

        items = self._read_json("custom_pizzas", [])
        return [item for item in items if isinstance(item, dict)]

    def add_custom_pizza(
        self,
        pizza_id: str,
        name: str,
        description: str,
        price_small: int,
        price_medium: int,
        price_large: int,
        image: str = "/images/margherita.jpg",
    ) -> dict[str, Any]:
        self._custom_pizzas_cache = None
        clean_image = image.strip() or "/images/margherita.jpg"
        record = {
            "id": pizza_id,
            "name": name,
            "emoji": "🍕",
            "image": clean_image,
            "description": description,
            "prices": {
                "small": int(price_small),
                "medium": int(price_medium),
                "large": int(price_large),
            },
            "custom": True,
        }
        if self.uses_postgres:
            with self._connect() as conn, conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO custom_pizzas (
                        id, name, description, image, price_small, price_medium, price_large
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (id) DO UPDATE
                    SET name = EXCLUDED.name,
                        description = EXCLUDED.description,
                        image = EXCLUDED.image,
                        price_small = EXCLUDED.price_small,
                        price_medium = EXCLUDED.price_medium,
                        price_large = EXCLUDED.price_large
                    """,
                    (
                        pizza_id,
                        name,
                        description,
                        clean_image,
                        int(price_small),
                        int(price_medium),
                        int(price_large),
                    ),
                )
                conn.commit()
            return record

        items = [i for i in self._read_json("custom_pizzas", []) if i.get("id") != pizza_id]
        items.insert(0, record)
        self._write_json("custom_pizzas", items)
        return record

    def delete_custom_pizza(self, pizza_id: str) -> bool:
        self._custom_pizzas_cache = None
        if self.uses_postgres:
            with self._connect() as conn, conn.cursor() as cur:
                cur.execute("DELETE FROM custom_pizzas WHERE id = %s", (pizza_id,))
                deleted = cur.rowcount > 0
                conn.commit()
                return deleted

        items = self._read_json("custom_pizzas", [])
        new_items = [i for i in items if i.get("id") != pizza_id]
        if len(new_items) == len(items):
            return False
        self._write_json("custom_pizzas", new_items)
        return True
