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
        "name_uz": "Margarita",
        "emoji": "🍅",
        "image": "/images/margherita.jpg",
        "description": "Томатный соус, моцарелла, свежий базилик, оливковое масло.",
        "description_uz": "Pomidor sousi, motsarella, yangi rayhon, zaytun moyi.",
        "prices": {"small": 55000, "medium": 72000, "large": 89000},
    },
    {
        "id": "pepperoni",
        "name": "Пепперони",
        "name_uz": "Pepperoni",
        "emoji": "🍕",
        "image": "/images/pepperoni.jpg",
        "description": "Пикантная колбаса пепперони, моцарелла, томатный соус.",
        "description_uz": "Achchiq pepperoni kolbasasi, motsarella, pomidor sousi.",
        "prices": {"small": 65000, "medium": 85000, "large": 105000},
    },
    {
        "id": "four_cheese",
        "name": "Четыре сыра",
        "name_uz": "To'rt pishloq",
        "emoji": "🧀",
        "image": "/images/four_cheese.jpg",
        "description": "Моцарелла, пармезан, горгонзола, чеддер и сливочный соус.",
        "description_uz": "Motsarella, parmezan, gorgonzola, chedder va qaymoqli sous.",
        "prices": {"small": 69000, "medium": 89000, "large": 110000},
    },
    {
        "id": "caesar",
        "name": "Цезарь",
        "name_uz": "Sezar",
        "emoji": "🥗",
        "image": "/images/caesar.jpg",
        "description": "Куриное филе, салат айсберг, пармезан, черри, соус Цезарь.",
        "description_uz": "Tovuq filesi, aysberg salati, parmezan, cherri, Sezar sousi.",
        "prices": {"small": 68000, "medium": 88000, "large": 108000},
    },
    {
        "id": "meat",
        "name": "Мясная",
        "name_uz": "Go'shtli",
        "emoji": "🥩",
        "image": "/images/meat.jpg",
        "description": "Говядина, пепперони, ветчина, охотничьи колбаски, моцарелла.",
        "description_uz": "Mol go'shti, pepperoni, vetchina, ovchi kolbasalar, motsarella.",
        "prices": {"small": 75000, "medium": 96000, "large": 118000},
    },
    {
        "id": "bbq_chicken",
        "name": "Барбекю с курицей",
        "name_uz": "BBQ Tovuqli",
        "emoji": "🍗",
        "image": "/images/bbq_chicken.jpg",
        "description": "Копчёная курица, красный лук, моцарелла, соус BBQ.",
        "description_uz": "Dudlangan tovuq, qizil piyoz, motsarella, BBQ sousi.",
        "prices": {"small": 66000, "medium": 86000, "large": 106000},
    },
]

DRINKS_MENU: list[dict[str, Any]] = [
    {
        "id": "cola_05",
        "name": "Coca-Cola 0.5L",
        "name_uz": "Coca-Cola 0.5L",
        "image": "/images/drinks/cola.jpg",
        "description": "Охлаждённый классический напиток.",
        "description_uz": "Salqin klassik gazli ichimlik.",
        "price": 12000,
    },
    {
        "id": "cola_15",
        "name": "Coca-Cola 1.5L",
        "name_uz": "Coca-Cola 1.5L",
        "image": "/images/drinks/cola.jpg",
        "description": "Большая бутылка для компании.",
        "description_uz": "Katta davra uchun katta shisha.",
        "price": 20000,
    },
    {
        "id": "fanta_05",
        "name": "Fanta Orange 0.5L",
        "name_uz": "Fanta Apelsin 0.5L",
        "image": "/images/drinks/fanta.jpg",
        "description": "Апельсиновый газированный напиток.",
        "description_uz": "Apelsinli salqin gazli ichimlik.",
        "price": 12000,
    },
    {
        "id": "sprite_05",
        "name": "Sprite 0.5L",
        "name_uz": "Sprite 0.5L",
        "image": "/images/drinks/sprite.jpg",
        "description": "Освежающий вкус лайма и лимона.",
        "description_uz": "Laym va limonli tetiklashtiruvchi ta'm.",
        "price": 12000,
    },
    {
        "id": "ice_tea",
        "name": "Fuse Tea Персик 0.5L",
        "name_uz": "Fuse Tea Shaftoli 0.5L",
        "image": "/images/drinks/ice_tea.jpg",
        "description": "Холодный чай со вкусом персика.",
        "description_uz": "Shaftoli ta'mli muzdek choy.",
        "price": 13000,
    },
    {
        "id": "lemonade",
        "name": "Домашний лимонад 0.4L",
        "name_uz": "Uy limonadi 0.4L",
        "image": "/images/drinks/lemonade.jpg",
        "description": "Свежий лимон, мята и тростниковый сахар.",
        "description_uz": "Yangi limon, yalpiz va shakar.",
        "price": 18000,
    },
    {
        "id": "water",
        "name": "Вода без газа 0.5L",
        "name_uz": "Gazsiz suv 0.5L",
        "image": "/images/drinks/sprite.jpg",
        "description": "Чистая артезианская вода.",
        "description_uz": "Toza ichimlik suvi.",
        "price": 6000,
    },
]

SAUCES_MENU: list[dict[str, Any]] = [
    {
        "id": "garlic",
        "name": "Чесночный соус",
        "name_uz": "Sarimsoqli sous",
        "image": "/images/sauces/garlic.jpg",
        "description": "Сливочный соус со свежим чесноком и зеленью.",
        "description_uz": "Yangi sarimsoq va ko'katli qaymoqli sous.",
        "price": 5000,
    },
    {
        "id": "cheese",
        "name": "Сырный соус",
        "name_uz": "Pishloqli sous",
        "image": "/images/sauces/cheese.jpg",
        "description": "Нежный тёплый соус на основе чеддера.",
        "description_uz": "Chedder pishlog'i asosidagi mayin sous.",
        "price": 5000,
    },
    {
        "id": "bbq",
        "name": "Соус Барбекю",
        "name_uz": "Barbekyu sousi",
        "image": "/images/sauces/bbq.jpg",
        "description": "Дымный сладковато-пряный соус BBQ.",
        "description_uz": "Tutunli shirin-achchiq BBQ sousi.",
        "price": 5000,
    },
    {
        "id": "chili",
        "name": "Острый Чили соус",
        "name_uz": "Achchiq Chili sousi",
        "image": "/images/sauces/chili.jpg",
        "description": "Для любителей яркой остринки.",
        "description_uz": "Achchiq ta'm ishqibozlari uchun.",
        "price": 5000,
    },
]

PIZZA_EXTRAS: list[dict[str, Any]] = [
    {"id": "extra_cheese", "name": "Доп. моцарелла", "name_uz": "Qo'shimcha pishloq", "price": 10000},
    {"id": "cheese_crust", "name": "Сырный борт", "name_uz": "Pishloqli bort", "price": 15000},
    {"id": "extra_pepperoni", "name": "Доп. пепперони", "name_uz": "Qo'shimcha pepperoni", "price": 12000},
    {"id": "jalapeno", "name": "Халапеньо", "name_uz": "Xalapenyo", "price": 7000},
]

PIZZA_EXCLUSIONS: list[dict[str, Any]] = [
    {"id": "no_onion", "name": "Без лука", "name_uz": "Piyozsiz"},
    {"id": "no_tomato", "name": "Без томатов", "name_uz": "Pomidorsiz"},
    {"id": "no_olives", "name": "Без оливок", "name_uz": "Zaytunsiz"},
    {"id": "no_spicy", "name": "Без острого", "name_uz": "Achchiqsiz"},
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


def calculate_extras_price(extras: list[str] | None) -> int:
    if not extras:
        return 0
    by_key = {}
    for ex in PIZZA_EXTRAS:
        by_key[ex["id"].lower()] = int(ex["price"])
        by_key[ex["name"].lower()] = int(ex["price"])
        by_key[ex["name_uz"].lower()] = int(ex["price"])
    return sum(by_key.get(str(x).strip().lower(), 0) for x in extras)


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
