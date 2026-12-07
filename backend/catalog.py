from catalog import MASTERS, SERVICES

GROUPS = {
    "haircut": "Стрижки", "color": "Окрашивание", "tone": "Тонирование",
    "balayage": "Сложное окрашивание", "styling": "Укладки", "care": "Уход",
    "brows": "Брови и ресницы", "nails": "Маникюр и педикюр", "spa": "SPA",
}

HAIR_GROUPS = ("haircut", "color", "tone", "balayage", "styling")
PEOPLE = {}
for group, names in MASTERS.items():
    for index, name in enumerate(names):
        ident = f"{group}-{index + 1}"
        PEOPLE[ident] = {
            "id": ident, "legacy": name, "name": name.split(" — ")[0],
            "specialty": name.split(" — ")[1], "experience": 7 + index * 2,
            "active": True, "start_hour": 10, "end_hour": 20, "weekdays": list(range(7)),
        }

ITEMS = {}

def register(ident, name, category, price, minutes, image, description, team="hair", from_price=False):
    ITEMS[ident] = {
        "id": ident, "name": name, "category": category, "price": price, "minutes": minutes,
        "image": image, "description": description, "from_price": from_price,
        "master_ids": [f"{team}-{index + 1}" for index in range(len(MASTERS[team]))],
        "active": True,
    }

register("women-cut", "Женская стрижка", "haircut", 3500, 60, "haircut-blonde.webp",
         "Консультация, мытьё, подбор формы и укладка по текстуре волос.")
register("color", "Окрашивание", "color", 5000, 120, "color-caramel.webp",
         "Подбор оттенка и окрашивание в один тон. Для демонстрационной записи цена фиксирована.", from_price=True)
register("toning", "Тонирование", "tone", 3800, 75, "color-caramel.webp",
         "Мягкое обновление оттенка с сохранением естественного блеска.")
register("balayage", "Балаяж", "balayage", 8500, 180, "balayage-blonde.webp",
         "Плавные переходы цвета и светлые акценты по длине.")
register("styling", "Укладка", "styling", 2300, 45, "haircut-brunette.webp",
         "Форма, объём и текстура для повседневного образа или события.")
register("hair-care", "Восстанавливающий уход", "care", 3200, 60, "care.svg",
         "Индивидуальный уход для мягкости, увлажнения и блеска волос.")

for group, (_, entries) in SERVICES.items():
    for index, (name, price, duration) in enumerate(entries):
        category = ("haircut" if index == 0 else "color") if group == "hair" else group
        image = ("haircut-brunette.webp" if index == 0 else "color-caramel.webp") if group == "hair" else f"{group}.svg"
        display = "Классическое окрашивание" if group == "hair" and index == 1 else name
        register(f"classic-{group}-{index + 1}", display, category, price, duration, image,
                 f"Демонстрационная процедура салона · {GROUPS[category].lower()}.", group)

LEGACY_SERVICES = {
    (name, price, minutes): f"classic-{group}-{index + 1}"
    for group, (_, entries) in SERVICES.items()
    for index, (name, price, minutes) in enumerate(entries)
}
LEGACY_MASTERS = {item["legacy"]: ident for ident, item in PEOPLE.items()}

GALLERY = [
    {"image": "haircut-brunette.webp", "name": "Мягкие слои", "category": "haircut"},
    {"image": "haircut-blonde.webp", "name": "Светлая текстура", "category": "blond"},
    {"image": "balayage-blonde.webp", "name": "Светлый балаяж", "category": "balayage"},
    {"image": "color-caramel.webp", "name": "Карамельный тон", "category": "tone"},
    {"image": "hero-brunette.webp", "name": "Естественная укладка", "category": "styling"},
    {"image": "salon-interior.webp", "name": "Студия LUMIÈRE", "category": "other"},
]
