"""
Configuration for YML Scraper
All settings can be overridden by environment variables with the same name
"""

import os

# ===== ОБЯЗАТЕЛЬНЫЕ НАСТРОЙКИ =====
# URL со списком ВСЕХ товаров (должен быть задан в .env или окружении)
CATEGORY_URL = os.environ.get("CATEGORY_URL", "")

# ===== ИНФОРМАЦИЯ О МАГАЗИне =====
SHOP_NAME = os.environ.get("SHOP_NAME", "My Shop")
SHOP_COMPANY = os.environ.get("SHOP_COMPANY", "My Company")
SHOP_URL = os.environ.get("SHOP_URL", "")

# ===== YML =====
# Валюта офферов; должна совпадать с id в блоке <currencies>
CURRENCY_ID = os.environ.get("CURRENCY_ID", "RUR")
# Длина стабильного id оффера, получаемого из URL (a-z0-9)
OFFER_ID_LENGTH = int(os.environ.get("OFFER_ID_LENGTH", "12"))

# ===== КОЛЛЕКЦИИ ДЛЯ ФИДА С ГЛАВНОЙ =====
# <picture> подставляется динамически: фото первого товара при сортировке по популярности
POPULAR_SORT_QUERY = os.environ.get(
    "POPULAR_SORT_QUERY", "?sort_by=popularity&sort_order=desc"
)
COLLECTION_MAX_PAGES = int(os.environ.get("COLLECTION_MAX_PAGES", "30"))

COLLECTIONS = [
    {
        "id": "hits",
        "url": "https://maki-tomsk.ru/bukety-do-2000/",
        "name": "Букеты до 2000 рублей в Томске",
        "description": "Свежие комплименты и букеты до 2000 ₽ с бесплатной доставкой по Томску от 1500 ₽.",
    },
    {
        "id": "ohapki",
        "url": "https://maki-tomsk.ru/cvety-ohapkoy/",
        "name": "Цветы охапкой и монобукеты в Томске",
        "description": "Свежие монобукеты и охапки цветов с фото перед отправкой курьера.",
    },
    {
        "id": "rozy",
        "url": "https://maki-tomsk.ru/rozy/",
        "name": "Букеты из свежих роз в Томске",
        "description": "Монобукеты и кустовые розы в тёплой упаковке с доставкой от 2 часов.",
    },
    {
        "id": "sbornye",
        "url": "https://maki-tomsk.ru/bukety/",
        "name": "Сборные авторские букеты в Томске",
        "description": "Авторские сборные букеты от флористов салона MAKI с бесплатной доставкой от 1500 ₽.",
    },
]

# ===== HTTP НАСТРОЙКИ =====
USER_AGENT = os.environ.get(
    "USER_AGENT",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
SITEMAP_URL = os.environ.get("SITEMAP_URL", "")

# ===== CSS СЕЛЕКТОРЫ =====
# На странице списка товаров: ссылки на каждый товар
SELECTOR_PRODUCT_LINKS = os.environ.get("SELECTOR_PRODUCT_LINKS", "li.item a")

# На странице списка: ссылка "следующая страница" (для пагинации)
SELECTOR_NEXT_PAGE = os.environ.get("SELECTOR_NEXT_PAGE", "a.ty-pagination__next")

# На странице товара: заголовок с названием
SELECTOR_TITLE = os.environ.get("SELECTOR_TITLE", "h1.ty-product-block-title")

# На странице товара: цена (span с числом)
SELECTOR_PRICE = os.environ.get("SELECTOR_PRICE", "span.ty-price-num")

# На странице товара: описание / состав
SELECTOR_DESCRIPTION = os.environ.get("SELECTOR_DESCRIPTION", "div.kits-block")

# На странице товара: изображения (тег <a> с href на большое фото — CS-Cart)
SELECTOR_IMAGES = os.environ.get("SELECTOR_IMAGES", "a.cm-image-previewer")

# Артикул (если есть на сайте, укажите селектор)
SELECTOR_ARTICLE = os.environ.get("SELECTOR_ARTICLE", "")

# Наличие (если есть на сайте, укажите селектор)
SELECTOR_AVAILABILITY = os.environ.get("SELECTOR_AVAILABILITY", "")

# ===== ВТОРОЙ ФИД: ТОВАРЫ С ГЛАВНОЙ СТРАНИЦЫ =====
# URL главной страницы; если пусто — второй фид не создаётся
HOMEPAGE_URL = os.environ.get("HOMEPAGE_URL", "https://maki-tomsk.ru/")

# Имена выходных файлов (публикуются на Pages рядом друг с другом)
OUTPUT_FEED_YML = os.environ.get("OUTPUT_FEED_YML", "feed.yml")
OUTPUT_FEED_HOMEPAGE = os.environ.get("OUTPUT_FEED_HOMEPAGE", "feed-main.yml")

# Селекторы секций на главной странице CS-Cart:
# контейнер секции → заголовок категории → ссылки на товары
SELECTOR_HOME_SECTIONS = os.environ.get(
    "SELECTOR_HOME_SECTIONS", ".ty-mainbox-simple-container"
)
SELECTOR_HOME_TITLE = os.environ.get(
    "SELECTOR_HOME_TITLE", ".ty-mainbox-simple-title"
)
SELECTOR_HOME_PRODUCT_LINKS = os.environ.get(
    "SELECTOR_HOME_PRODUCT_LINKS", "a.product-title"
)