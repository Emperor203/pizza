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

DRINKS_MENU: list[dict[str, Any]] = [
    {
        "id": "cola_05",
        "name": "Coca-Cola 0.5L",
        "image": "/images/drinks/cola.jpg",
        "description": "Охлаждённый классический напиток.",
        "price": 12000,
    },
    {
        "id": "cola_15",
        "name": "Coca-Cola 1.5L",
        "image": "/images/drinks/cola.jpg",
        "description": "Большая бутылка для компании.",
        "price": 20000,
    },
    {
        "id": "fanta_05",
        "name": "Fanta Orange 0.5L",
        "image": "/images/drinks/fanta.jpg",
        "description": "Апельсиновый газированный напиток.",
        "price": 12000,
    },
    {
        "id": "sprite_05",
        "name": "Sprite 0.5L",
        "image": "/images/drinks/sprite.jpg",
        "description": "Освежающий вкус лайма и лимона.",
        "price": 12000,
    },
    {
        "id": "ice_tea",
        "name": "Fuse Tea Персик 0.5L",
        "image": "/images/drinks/ice_tea.jpg",
        "description": "Холодный чай со вкусом персика.",
        "price": 13000,
    },
    {
        "id": "lemonade",
        "name": "Домашний лимонад 0.4L",
        "image": "/images/drinks/lemonade.jpg",
        "description": "Свежий лимон, мята и тростниковый сахар.",
        "price": 18000,
    },
    {
        "id": "water",
        "name": "Вода без газа 0.5L",
        "image": "/images/drinks/sprite.jpg",
        "description": "Чистая артезианская вода.",
        "price": 6000,
    },
]

SAUCES_MENU: list[dict[str, Any]] = [
    {
        "id": "garlic",
        "name": "Чесночный соус",
        "image": "/images/sauces/garlic.jpg",
        "description": "Сливочный соус со свежим чесноком и зеленью.",
        "price": 5000,
    },
    {
        "id": "cheese",
        "name": "Сырный соус",
        "image": "/images/sauces/cheese.jpg",
        "description": "Нежный тёплый соус на основе чеддера.",
        "price": 5000,
    },
    {
        "id": "bbq",
        "name": "Соус Барбекю",
        "image": "/images/sauces/bbq.jpg",
        "description": "Дымный сладковато-пряный соус BBQ.",
        "price": 5000,
    },
    {
        "id": "chili",
        "name": "Острый Чили соус",
        "image": "/images/sauces/chili.jpg",
        "description": "Для любителей яркой остринки.",
        "price": 5000,
    },
]


def get_all_pizzas(storage: Any = None) -> list[dict[str, Any]]:
    custom: list[dict[str, Any]] = []
    if storage is not None:
        try:
            custom = storage.list_custom_pizzas()
        except Exception:
            custom = []
    return custom + list(PIZZA_MENU)


def find_pizza(query: str, storage: Any = None) -> dict[str, Any] | None:
    q = query.strip().lower()
    for item in get_all_pizzas(storage):
        if item["id"] == q or item["name"].lower() == q:
            return item
    return None


def find_drink(query: str) -> dict[str, Any] | None:
    q = query.strip().lower()
    for item in DRINKS_MENU:
        if item["id"] == q or item["name"].lower() == q:
            return item
    return None


def find_sauce(query: str) -> dict[str, Any] | None:
    q = query.strip().lower()
    for item in SAUCES_MENU:
        if item["id"] == q or item["name"].lower() == q:
            return item
    return None


def calculate_price(
    pizza_name: str, size_key_or_label: str, quantity: int = 1, storage: Any = None
) -> int:
    item = find_pizza(pizza_name, storage=storage)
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


def calculate_drink_price(drink_name: str, quantity: int = 1) -> int:
    item = find_drink(drink_name)
    if not item:
        return 0
    return int(item["price"]) * max(0, quantity)


def calculate_sauce_price(sauce_name: str, quantity: int = 1) -> int:
    item = find_sauce(sauce_name)
    if not item:
        return 0
    return int(item["price"]) * max(0, quantity)


def format_menu_for_prompt(storage: Any = None) -> str:
    lines = ["Пиццы:"]
    for item in get_all_pizzas(storage):
        p = item["prices"]
        lines.append(
            f"- {item['name']} ({item['description']}) — "
            f"25 см: {p['small']:,} сум, 30 см: {p['medium']:,} сум, 35 см: {p['large']:,} сум"
        )
    lines.append("\nНапитки:")
    for drink in DRINKS_MENU:
        lines.append(f"- {drink['name']} ({drink['description']}) — {drink['price']:,} сум")
    lines.append("\nСоусы:")
    for sauce in SAUCES_MENU:
        lines.append(f"- {sauce['name']} ({sauce['description']}) — {sauce['price']:,} сум")
    return "\n".join(lines)
