from typing import Any

PIZZA_SIZES: dict[str, str] = {
    "small": "25 см (Маленькая)",
    "medium": "30 см (Средняя)",
    "large": "35 см (Большая)",
}

PIZZA_MENU: list[dict[str, Any]] = [
    {
        "id": "margherita",
        "name": "Маргарита",
        "emoji": "🍅",
        "image": "/images/margherita.jpg",
        "description": "Томатный соус, моцарелла, свежий базилик, оливковое масло.",
        "prices": {"small": 55000, "medium": 72000, "large": 89000},
    },
    {
        "id": "pepperoni",
        "name": "Пепперони",
        "emoji": "🍕",
        "image": "/images/pepperoni.jpg",
        "description": "Пикантная колбаса пепперони, моцарелла, томатный соус.",
        "prices": {"small": 65000, "medium": 85000, "large": 105000},
    },
    {
        "id": "four_cheese",
        "name": "Четыре сыра",
        "emoji": "🧀",
        "image": "/images/four_cheese.jpg",
        "description": "Моцарелла, пармезан, горгонзола, чеддер и сливочный соус.",
        "prices": {"small": 69000, "medium": 89000, "large": 110000},
    },
    {
        "id": "caesar",
        "name": "Цезарь",
        "emoji": "🥗",
        "image": "/images/caesar.jpg",
        "description": "Куриное филе, салат айсберг, пармезан, черри, соус Цезарь.",
        "prices": {"small": 68000, "medium": 88000, "large": 108000},
    },
    {
        "id": "meat",
        "name": "Мясная",
        "emoji": "🥩",
        "image": "/images/meat.jpg",
        "description": "Говядина, пепперони, ветчина, охотничьи колбаски, моцарелла.",
        "prices": {"small": 75000, "medium": 96000, "large": 118000},
    },
    {
        "id": "bbq_chicken",
        "name": "Барбекю с курицей",
        "emoji": "🍗",
        "image": "/images/bbq_chicken.jpg",
        "description": "Копчёная курица, красный лук, моцарелла, соус BBQ.",
        "prices": {"small": 66000, "medium": 86000, "large": 106000},
    },
]


def find_pizza(query: str) -> dict[str, Any] | None:
    q = query.strip().lower()
    for item in PIZZA_MENU:
        if item["id"] == q or item["name"].lower() == q:
            return item
    return None


def calculate_price(pizza_name: str, size_key_or_label: str, quantity: int = 1) -> int:
    item = find_pizza(pizza_name)
    if not item:
        return 0
    size_key = size_key_or_label
    if size_key not in PIZZA_SIZES:
        for k, label in PIZZA_SIZES.items():
            if label.lower() == size_key_or_label.lower():
                size_key = k
                break
    unit_price = int(item["prices"].get(size_key, 0))
    return unit_price * max(1, quantity)


def format_menu_for_prompt() -> str:
    lines = []
    for item in PIZZA_MENU:
        p = item["prices"]
        lines.append(
            f"- {item['name']} ({item['description']}) — "
            f"25 см: {p['small']:,} сум, 30 см: {p['medium']:,} сум, 35 см: {p['large']:,} сум"
        )
    return "\n".join(lines)
