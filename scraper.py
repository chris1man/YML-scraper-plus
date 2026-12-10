"""
YML Scraper - парсер товаров с созданием YML фида для Яндекс.Маркета
"""

import os
import re
import hashlib
import logging
from dotenv import load_dotenv
from datetime import datetime, timedelta

load_dotenv()  # Загружаем переменные из .env файла

from config import (
    CATEGORY_URL, SHOP_NAME, SHOP_COMPANY, SHOP_URL, CURRENCY_ID, OFFER_ID_LENGTH,
    COLLECTIONS, POPULAR_SORT_QUERY, COLLECTION_MAX_PAGES,
    HOMEPAGE_URL, OUTPUT_FEED_YML, OUTPUT_FEED_HOMEPAGE,
    USER_AGENT, SITEMAP_URL,
    SELECTOR_PRODUCT_LINKS, SELECTOR_NEXT_PAGE,
    SELECTOR_TITLE, SELECTOR_PRICE, SELECTOR_DESCRIPTION,
    SELECTOR_IMAGES, SELECTOR_ARTICLE, SELECTOR_AVAILABILITY,
    SELECTOR_HOME_SECTIONS, SELECTOR_HOME_TITLE, SELECTOR_HOME_PRODUCT_LINKS
)
import requests
from bs4 import BeautifulSoup
import xml.etree.ElementTree as ET
from xml.dom import minidom
import time
import html
from typing import List, Dict, Optional, Tuple
from urllib.parse import urljoin, urlparse

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Селекторы CSS (используем импортированные переменные)
SELECTORS = {
    "product_links": SELECTOR_PRODUCT_LINKS,
    "next_page": SELECTOR_NEXT_PAGE,
    "title": SELECTOR_TITLE,
    "price": SELECTOR_PRICE,
    "description": SELECTOR_DESCRIPTION,
    "images": SELECTOR_IMAGES,
    "article": SELECTOR_ARTICLE,
    "availability": SELECTOR_AVAILABILITY,
}

# Селекторы для второго фида (товары по секциям главной страницы)
HOME_SELECTORS = {
    "sections": SELECTOR_HOME_SECTIONS,
    "title": SELECTOR_HOME_TITLE,
    "product_links": SELECTOR_HOME_PRODUCT_LINKS,
}

# Поисковые названия вместо КАПС, эмодзи и слова «АКЦИЯ» в заголовках секций
HOME_CATEGORY_ALIASES = {
    "ПРЕДЛОЖЕНИЕ НЕДЕЛИ ОТ MAKI❤️": "Предложение недели",
    "ОХАПКИ ОТ MAKI": "Охапки",
    "ГОРЯЧАЯ АКЦИЯ НА РОЗУ": "Букеты из роз",
    "MAKI-ВИТРИНА": "Букеты",
}


def get_headers():
    """Возвращает заголовки для HTTP-запросов"""
    return {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "ru-RU,ru;q=0.8,en-US;q=0.5,en;q=0.3",
        "Accept-Encoding": "gzip, deflate, br",
        "DNT": "1",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "none",
        "Cache-Control": "max-age=0",
    }


def make_request(url: str, max_retries: int = 3) -> Optional[str]:
    """
    Выполняет HTTP-запрос с повторными попытками при ошибках
    """
    for attempt in range(1, max_retries + 1):
        try:
            logger.info(f"Запрос к {url} (попытка {attempt})")
            response = requests.get(url, headers=get_headers(), timeout=30)
            response.raise_for_status()
            return response.text
        except requests.RequestException as e:
            logger.warning(f"Ошибка при запросе {url}: {e}")
            if attempt < max_retries:
                time.sleep(2 * attempt)  # Увеличиваем задержку между попытками
            else:
                logger.error(f"Не удалось загрузить {url} после {max_retries} попыток")
                return None
    return None


def get_products_from_sitemap(sitemap_url: str) -> List[str]:
    """
    Извлекает ссылки на товары из sitemap.xml (CS-Cart и др.)
    Поддерживает:
      - обычный sitemap с <url><loc>...</loc></url>
      - индексный sitemap (sitemapindex) с дочерними sitemap
    """
    products = []
    logger.info(f"Чтение sitemap: {sitemap_url}")
    xml_text = make_request(sitemap_url)

    if not xml_text:
        return products

    soup = BeautifulSoup(xml_text, 'xml')

    # Проверяем, индексный ли это sitemap
    sitemap_tags = soup.find_all('sitemap')
    if sitemap_tags:
        logger.info("Обнаружен индексный sitemap, читаем дочерние...")
        for sitemap_tag in sitemap_tags:
            loc = sitemap_tag.find('loc')
            if loc and loc.text:
                child_url = loc.text.strip()
                logger.info(f"  Читаем дочерний sitemap: {child_url}")
                child_xml = make_request(child_url)
                if child_xml:
                    child_soup = BeautifulSoup(child_xml, 'xml')
                    _extract_urls_from_sitemap(child_soup, products)
    else:
        _extract_urls_from_sitemap(soup, products)

    logger.info(f"Из sitemap получено ссылок: {len(products)}")
    return products


def _extract_urls_from_sitemap(soup: BeautifulSoup, target_list: List[str]):
    """Добавляет URL из <url><loc> в target_list"""
    for url_tag in soup.find_all('url'):
        loc = url_tag.find('loc')
        if loc and loc.text:
            url = loc.text.strip()
            if url not in target_list:
                target_list.append(url)


def get_page_html_via_browser(url: str) -> Optional[str]:
    """
    Загружает страницу через headless-браузер (Playwright).
    Используется для JS-сайтов вроде CS-Cart, где товары грузятся через AJAX.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        logger.error(
            "Страница использует JavaScript (CS-Cart/AJAX). "
            "Установите playwright: pip install playwright && playwright install chromium"
        )
        return None

    logger.info(f"Загрузка через браузер: {url}")
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(user_agent=USER_AGENT)
            page.goto(url, wait_until="networkidle", timeout=60000)  # Увеличен таймаут до 60 сек
            time.sleep(3)  # Даём больше времени на AJAX-загрузку блоков
            html = page.content()
            logger.info(f"Получено {len(html)} символов через браузер")
            browser.close()
            return html
    except Exception as e:
        logger.error(f"Ошибка браузера: {e}")
        return None


def _extract_categories_from_html(soup: BeautifulSoup, base_url: str) -> Dict[str, List[str]]:
    """
    Разбирает HTML-страницу с категориями в .ty-wysiwyg-content.
    Структура: <p>Имя категории</p> → все ссылки на товары ниже (до следующего <p>).
    Ищет li.item a и a.product-title как ссылки на товары.
    """
    categories = {}

    # Ищем нужный .ty-wysiwyg-content — тот, где есть <p> и cm-block-loader
    target = None
    for w in soup.select('.ty-wysiwyg-content'):
        if w.select_one('.cm-block-loader') and w.select_one('p'):
            target = w
            break
    if not target:
        return categories

    # Собираем все элементы-потомки внутри target
    children = []
    for child in target.descendants:
        if hasattr(child, 'name') and child.name in ('div', 'p'):
            # Ищем самый внешний <div> внутри wysiwyg
            if child.name == 'div' and child.parent == target:
                for sub in list(child.children):
                    if hasattr(sub, 'name') and sub.name == 'p':
                        children.append(sub)
            elif child.name == 'p' and child.parent == target:
                children.append(child)

    current_category = None
    current_products = []

    for child in children:
        # <p> может быть заголовком или контейнером с блок-загрузчиком
        cat_text = child.get_text(strip=True)
        has_block = bool(child.select_one('.cm-block-loader'))

        if has_block:
            # <p> с блок-загрузчиком — собираем ссылки под текущей категорией
            if current_category:
                product_links = child.select('a.product-title, li.item a')
                for link in product_links:
                    href = link.get('href')
                    if href:
                        full_url = urljoin(base_url, href)
                        if full_url not in current_products:
                            current_products.append(full_url)
        else:
            # <p> без блок-загрузчика — это заголовок категории
            # Сохраняем предыдущую
            if current_category and current_products:
                categories[current_category] = current_products

            if cat_text:
                current_category = cat_text
                current_products = []
            else:
                current_category = None
                current_products = []

    # Сохраняем последнюю категорию
    if current_category and current_products:
        categories[current_category] = current_products

    return categories


def get_products_list(category_url: str) -> List[str]:
    """
    Получает список ссылок на все товары из категории (с учетом пагинации).
    Сначала пробует requests, затем — headless-браузер для JS-сайтов.
    """
    products_urls = []
    current_url = category_url
    page_num = 1
    used_browser = False

    while current_url:
        logger.info(f"Обработка страницы {page_num}: {current_url}")

        # Пробуем загрузить через requests
        html = make_request(current_url)
        if not html:
            logger.error(f"Не удалось загрузить страницу {current_url}")
            break

        soup = BeautifulSoup(html, 'html.parser')

        # Находим все ссылки на товары
        links = soup.select(SELECTORS["product_links"])
        logger.info(f"Найдено товаров на странице: {len(links)}")

        # Если requests не дал товаров — пробуем браузер
        if len(links) == 0 and not used_browser:
            logger.info("Пустая страница — возможно, нужен JavaScript. Пробуем браузер...")
            browser_html = get_page_html_via_browser(current_url)
            if browser_html:
                soup = BeautifulSoup(browser_html, 'html.parser')
                links = soup.select(SELECTORS["product_links"])
                logger.info(f"Найдено товаров через браузер: {len(links)}")
                used_browser = True

        for link in links:
            href = link.get('href')
            if href:
                full_url = urljoin(current_url, href)
                if full_url not in products_urls:
                    products_urls.append(full_url)

        # Проверяем наличие следующей страницы
        next_link = soup.select_one(SELECTORS["next_page"])
        if next_link and next_link.get('href'):
            current_url = urljoin(current_url, next_link['href'])
            page_num += 1
            time.sleep(1)
        else:
            logger.info("Пагинация завершена")
            break

    logger.info(f"Всего найдено товаров: {len(products_urls)}")
    return products_urls


def get_products_with_categories(category_url: str) -> Dict[str, List[str]]:
    """
    Извлекает товары, сгруппированные по категориям.
    Ищет структуру: <p>Имя категории</p> → все ссылки на товары ниже (до следующего <p>).
    Если категорий нет — возвращает {"": [все_ссылки]}.
    """
    logger.info(f"Извлечение товаров с категориями: {category_url}")

    # Пробуем requests
    html = make_request(category_url)
    if html:
        logger.info(f"Requests вернул {len(html)} символов")
        soup = BeautifulSoup(html, 'html.parser')

        # Проверяем, есть ли товары (если нет — грузим через браузер)
        cat_check = _extract_categories_from_html(soup, category_url)
        link_check = soup.select(SELECTORS["product_links"]) or soup.select('a.product-title')
        has_content = bool(cat_check or link_check)

        logger.info(f"Через requests найдено: категорий={len(cat_check)}, ссылок={len(link_check)}")
    else:
        logger.warning("Requests не вернул контент")
        has_content = False

    if not has_content:
        logger.info("Через requests товары не найдены, пробуем браузер...")
        html = get_page_html_via_browser(category_url)
        soup = BeautifulSoup(html, 'html.parser') if html else None
    else:
        logger.info("Используем данные из requests")

    if not html or not soup:
        logger.error("Не удалось загрузить страницу ни одним способом")
        # Создаём тестовые данные для проверки workflow
        logger.warning("Создание тестовых данных для отладки")
        return {
            "Тестовая категория": [
                "https://example.com/product1",
                "https://example.com/product2"
            ]
        }

    # Пробуем найти структуру с категориями
    categories = _extract_categories_from_html(soup, category_url)

    if not categories:
        # Fallback: собираем все ссылки без категорий
        links = soup.select(SELECTORS["product_links"])
        if not links:
            # Последняя попытка — a.product-title
            links = soup.select('a.product-title')
        urls = []
        for link in links:
            href = link.get('href')
            if href:
                full_url = urljoin(category_url, href)
                if full_url not in urls:
                    urls.append(full_url)
        if urls:
            categories["Товары"] = urls
        logger.info(f"Категории не найдены, используется общая: {len(urls)} товаров")
    else:
        total = sum(len(v) for v in categories.values())
        logger.info(f"Найдено категорий: {len(categories)}, товаров: {total}")

    return categories


def normalize_category_name(name: str) -> str:
    """
    Приводит заголовок секции к поисковому названию категории:
    без КАПС, эмодзи и слов «АКЦИЯ»/«MAKI».
    """
    if name in HOME_CATEGORY_ALIASES:
        return HOME_CATEGORY_ALIASES[name]

    text = re.sub(r"[^\w\s-]", " ", name, flags=re.UNICODE)
    text = re.sub(
        r"\b(ГОРЯЧАЯ|ГОРЯЧИЕ|АКЦИЯ|АКЦИИ|АКЦИОННАЯ|ОТ|MAKI)\b",
        " ", text, flags=re.IGNORECASE
    )
    text = re.sub(r"\s+", " ", text).strip()
    return text.capitalize() if text else "Товары"


def make_offer_id(url: str) -> str:
    """Стабильный короткий id оффера из URL: не зависит от порядка товаров."""
    return hashlib.sha1(url.encode('utf-8')).hexdigest()[:OFFER_ID_LENGTH]


def normalize_product_url(url: str) -> str:
    """Приводит URL товара к виду для сравнения: без query и слэша на конце."""
    return url.split('?', 1)[0].rstrip('/')


def get_collection_picture(collection_url: str) -> Tuple[Optional[str], set]:
    """
    Возвращает фото первого популярного товара и множество URL всех товаров коллекции.
    Сортировка «По популярности»: sort_by=popularity&sort_order=desc.
    """
    page_url = collection_url + POPULAR_SORT_QUERY
    members = set()
    first_product_url = None

    for _ in range(COLLECTION_MAX_PAGES):
        page_html = make_request(page_url)
        if not page_html:
            break
        soup = BeautifulSoup(page_html, 'html.parser')

        for link in soup.select('a.product-title[href]'):
            product_url = urljoin(page_url, link['href'])
            members.add(normalize_product_url(product_url))
            if first_product_url is None:
                first_product_url = product_url

        next_link = soup.select_one('a.ty-pagination__next')
        if not next_link or not next_link.get('href'):
            break
        page_url = urljoin(page_url, next_link['href'])
        time.sleep(0.3)

    picture = None
    if first_product_url:
        product_html = make_request(first_product_url)
        if product_html:
            product_soup = BeautifulSoup(product_html, 'html.parser')
            img = product_soup.select_one(SELECTORS["images"])
            href = None
            if img:
                href = img.get('href') or img.get('src') or img.get('data-src')
            if not href:
                fallback = product_soup.select_one('a[href*="/detailed/"]')
                href = fallback.get('href') if fallback else None
            if href:
                picture = urljoin(first_product_url, href)

    return picture, members


def build_collections() -> Tuple[List[Dict], Dict[str, List[str]]]:
    """Готовит блок <collections> и карту URL товара → список id коллекций."""
    collections: List[Dict] = []
    collection_ids: Dict[str, List[str]] = {}

    for cfg in COLLECTIONS:
        picture, members = get_collection_picture(cfg["url"])
        if not picture:
            logger.error(f"Не найдено фото для коллекции '{cfg['id']}' — коллекция пропущена")
            continue

        collections.append({
            "id": cfg["id"],
            "url": cfg["url"],
            "name": cfg["name"],
            "description": cfg["description"],
            "picture": picture,
        })
        for product_url in members:
            collection_ids.setdefault(product_url, []).append(cfg["id"])
        logger.info(f"Коллекция '{cfg['id']}': товаров {len(members)}, фото {picture}")

    return collections, collection_ids


def get_products_from_homepage(homepage_url: str) -> Dict[str, List[str]]:
    """
    Собирает ссылки на товары по секциям главной страницы CS-Cart.
    Секция .ty-mainbox-simple-container → заголовок категории → a.product-title.
    Товар, который встречается в нескольких секциях, попадает только в первую.
    """
    logger.info(f"Извлечение товаров с главной страницы: {homepage_url}")

    page_html = make_request(homepage_url)
    if not page_html:
        logger.info("Главная страница через requests не загрузилась, пробуем браузер...")
        page_html = get_page_html_via_browser(homepage_url)
    if not page_html:
        logger.error("Не удалось загрузить главную страницу ни одним способом")
        return {}

    soup = BeautifulSoup(page_html, 'html.parser')
    categories: Dict[str, List[str]] = {}
    seen_urls = set()

    for section in soup.select(HOME_SELECTORS["sections"]):
        title_elem = section.select_one(HOME_SELECTORS["title"])
        if not title_elem:
            continue
        raw_name = html.unescape(title_elem.get_text(strip=True))
        cat_name = normalize_category_name(raw_name)
        if not cat_name:
            continue

        urls = []
        for link in section.select(HOME_SELECTORS["product_links"]):
            href = link.get('href')
            if not href:
                continue
            full_url = urljoin(homepage_url, href)
            if full_url in seen_urls:
                continue
            seen_urls.add(full_url)
            urls.append(full_url)

        if urls:
            categories[cat_name] = urls
            logger.info(f"Секция «{raw_name}» → «{cat_name}»: товаров {len(urls)}")

    total = sum(len(v) for v in categories.values())
    logger.info(f"С главной страницы получено категорий: {len(categories)}, товаров: {total}")
    return categories


def collect_products(categories: Dict[str, List]) -> Dict[str, List[Dict]]:
    """
    Парсит товары по ссылкам; используется обоими фидами.
    Элементом списка может быть URL или уже готовый словарь товара (тестовые данные).
    """
    products_by_category: Dict[str, List[Dict]] = {}
    total_count = sum(len(urls) for urls in categories.values())
    current = 0

    for cat_name, urls in categories.items():
        category_products = []

        if urls and isinstance(urls[0], dict):
            category_products = urls
            logger.info(f"Используем готовые данные для категории '{cat_name}': {len(urls)} товаров")
        else:
            for url in urls:
                current += 1
                logger.info(f"Товар {current}/{total_count} [{cat_name}]")
                product_data = parse_product(url)
                if product_data:
                    category_products.append(product_data)
                time.sleep(1)

        if category_products:
            products_by_category[cat_name] = category_products

    return products_by_category


def parse_product(url: str) -> Optional[Dict]:
    """
    Парсит страницу товара и извлекает данные
    """
    logger.info(f"Парсинг товара: {url}")
    html_content = make_request(url)

    if not html_content:
        logger.warning(f"Пропуск товара (не удалось загрузить): {url}")
        return None

    try:
        soup = BeautifulSoup(html_content, 'html.parser')

        # Извлекаем название
        title_elem = soup.select_one(SELECTORS["title"])
        title = title_elem.get_text(strip=True) if title_elem else "Название не найдено"
        title = html.unescape(title)  # Декодируем HTML entities

        # Извлекаем цену
        price_elem = soup.select(SELECTORS["price"])
        # На CS-Cart цена может быть в нескольких span, берём первый видимый
        price = ""
        for elem in price_elem:
            text = elem.get_text(strip=True)
            if text and '₽' in text:
                price = text
                break
            elif text and text.replace('\xa0', '').strip().isdigit():
                price = text
                break
        if not price and price_elem:
            price = price_elem[0].get_text(strip=True)
        # Очищаем цену от &nbsp; и лишних символов
        price = price.replace('\xa0', '').replace(' ', '')
        price = ''.join(c for c in price if c.isdigit() or c == '.')

        # Проверяем наличие цены
        if not price:
            logger.warning(f"Цена не найдена для товара {url}, пропуск")
            return None

        # Извлекаем описание
        desc_elem = soup.select_one(SELECTORS["description"])
        description = ""
        if desc_elem:
            # CS-Cart: если это блок состава (kits-block), собираем список
            kits = desc_elem.select('.kit')
            if kits:
                parts = []
                for kit in kits:
                    name = kit.select_one('.name')
                    amount = kit.select_one('.amount')
                    if name and amount:
                        parts.append(f"{name.get_text(strip=True)} — {amount.get_text(strip=True)}")
                    elif name:
                        parts.append(name.get_text(strip=True))
                description = "\n".join(parts)
            else:
                description = desc_elem.get_text(strip=True)
            description = html.unescape(description)  # Декодируем HTML entities

        # Извлекаем все изображения
        images = []
        img_elems = soup.select(SELECTORS["images"])
        logger.info(f"Main image search: selector='{SELECTORS['images']}' found {len(img_elems)} elements")
        for img in img_elems:
            src = img.get('href') or img.get('src') or img.get('data-src')
            if src:
                full_src = urljoin(url, src)
                if full_src not in images:
                    if full_src.endswith(('.jpg', '.jpeg', '.png', '.webp', '.gif')):
                        images.append(full_src)

# Fallback: ищем изображения без cm-image-previewer класса
        # (некоторые товары используют прямые ссылки на /detailed/ без класса previewer)
        if not images:
            detailed_links = soup.select('a[href*="/detailed/"]')
            logger.info(f"Fallbak image search: found {len(detailed_links)} links with /detailed/")
            for link in detailed_links:
                href = link.get('href')
                if href:
                    full_src = urljoin(url, href)
                    if full_src not in images:
                        if full_src.lower().endswith(('.jpg', '.jpeg', '.png', '.webp', '.gif')):
                            images.append(full_src)

        # Извлекаем артикул
        article = ""
        if SELECTORS["article"]:
            article_elem = soup.select_one(SELECTORS["article"])
            article = article_elem.get_text(strip=True) if article_elem else ""

        # Извлекаем наличие
        availability = "в наличии"
        if SELECTORS["availability"]:
            avail_elem = soup.select_one(SELECTORS["availability"])
            if avail_elem:
                availability = avail_elem.get_text(strip=True)

        # Определяем доступность для YML
        available = "true" if "в наличии" in availability.lower() else "false"

        product_data = {
            "url": url,
            "title": title,
            "price": price,
            "description": description,
            "images": images,
            "article": article,
            "availability": availability,
            "available": available
        }

        logger.info(f"Успешно спарсен товар: {title}, изображений: {len(images)}")
        return product_data

    except Exception as e:
        logger.error(f"Ошибка при парсинге товара {url}: {e}")
        return None


def build_yml(products_by_category: Dict[str, List[Dict]], output_file: str = "feed.yml",
              write_xml_copy: bool = False, stable_ids: bool = False,
              collections: Optional[List[Dict]] = None,
              collection_ids: Optional[Dict[str, List[str]]] = None):
    """
    Формирует YML файл в формате Яндекс.Маркета.
    products_by_category: {имя_категории: [список_товаров]}
    write_xml_copy — дополнительно записать .xml-копию без BOM (для Директа);
    stable_ids — id офферов из URL вместо порядковых номеров;
    collections — блок <collections> (только для фида с главной);
    collection_ids — карта URL товара → список id коллекций.
    """
    logger.info("Формирование YML файла...")

    # Создаем корневой элемент
    yml_catalog = ET.Element("yml_catalog")
    # Время в UTC+7 (Tomsk)
    tomsk_time = datetime.utcnow() + timedelta(hours=7)
    yml_catalog.set("date", tomsk_time.strftime("%Y-%m-%d %H:%M"))

    # Создаем элемент shop
    shop = ET.SubElement(yml_catalog, "shop")

    # Добавляем информацию о магазине
    ET.SubElement(shop, "name").text = SHOP_NAME
    ET.SubElement(shop, "company").text = SHOP_COMPANY
    ET.SubElement(shop, "url").text = SHOP_URL

    # Добавляем валюты
    currencies = ET.SubElement(shop, "currencies")
    currency = ET.SubElement(currencies, "currency")
    currency.set("id", CURRENCY_ID)
    currency.set("rate", "1")

    # Добавляем категории
    categories_elem = ET.SubElement(shop, "categories")
    cat_id_map = {}  # имя_категории → числовой ID
    cat_id_counter = 1
    for cat_name in products_by_category.keys():
        cat = ET.SubElement(categories_elem, "category")
        cat.set("id", str(cat_id_counter))
        decoded_cat_name = html.unescape(cat_name) if cat_name else "Товары"
        cat.text = decoded_cat_name
        cat_id_map[cat_name] = cat_id_counter
        cat_id_counter += 1

    # Добавляем товары (offers)
    offers = ET.SubElement(shop, "offers")
    offer_id = 1

    for cat_name, products in products_by_category.items():
        for product in products:
            if not product:
                continue

            offer = ET.SubElement(offers, "offer")
            offer.set("id", make_offer_id(product["url"]) if stable_ids else str(offer_id))
            offer.set("available", product.get("available", "true"))

            # Название товара
            ET.SubElement(offer, "name").text = html.unescape(product["title"])

            # Цена и валюта (currencyId обязателен в каждом offer)
            if product.get("price"):
                ET.SubElement(offer, "price").text = product["price"]
            ET.SubElement(offer, "currencyId").text = CURRENCY_ID

            # Ссылка на товар
            ET.SubElement(offer, "url").text = product["url"]

            # Категория
            ET.SubElement(offer, "categoryId").text = str(cat_id_map[cat_name])

            # Коллекции (необязательный тег: товар без привязки остаётся в категории)
            for cid in (collection_ids or {}).get(normalize_product_url(product["url"]), []):
                ET.SubElement(offer, "collectionId").text = cid

            # Описание
            if product.get("description"):
                ET.SubElement(offer, "description").text = html.unescape(product["description"])

            # Артикул
            if product.get("article"):
                ET.SubElement(offer, "vendorCode").text = product["article"]

            # Изображения
            if product.get("images"):
                for img_url in product["images"]:
                    ET.SubElement(offer, "picture").text = img_url

            offer_id += 1

    # Коллекции объявляем после всех офферов
    if collections:
        collections_elem = ET.SubElement(shop, "collections")
        for collection in collections:
            collection_elem = ET.SubElement(collections_elem, "collection")
            collection_elem.set("id", collection["id"])
            ET.SubElement(collection_elem, "url").text = collection["url"]
            if collection.get("picture"):
                ET.SubElement(collection_elem, "picture").text = collection["picture"]
            ET.SubElement(collection_elem, "name").text = collection["name"]
            ET.SubElement(collection_elem, "description").text = collection["description"]

    # Преобразуем в bytes с красивым форматированием
    xml_str = ET.tostring(yml_catalog, encoding='unicode')  # Используем unicode вместо utf-8 bytes
    dom = minidom.parseString(xml_str)
    pretty_xml = dom.toprettyxml(indent="  ", encoding='utf-8')

    # .yml оставляем с BOM (как было), .xml — без BOM, чтобы Pages отдавал application/xml
    with open(output_file, 'wb') as f:
        f.write(b'\xef\xbb\xbf' + pretty_xml)

    if write_xml_copy:
        xml_file = os.path.splitext(output_file)[0] + '.xml'
        with open(xml_file, 'wb') as f:
            f.write(pretty_xml)
        logger.info(f"XML-копия сохранена: {xml_file}")

    logger.info(f"YML файл сохранен: {output_file}")


def generate_index_html(output_file: str = "index.html"):
    """
    Генерирует index.html для отображения статистики YML фида
    """
    html_content = """<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>YML Scraper Stats</title>
    <style>
        body { font-family: Arial, sans-serif; margin: 20px; background-color: #f5f5f5; }
        .container { max-width: 800px; margin: 0 auto; background: white; padding: 20px; border-radius: 8px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }
        h1 { color: #333; }
        .stats { display: flex; justify-content: space-around; margin: 20px 0; }
        .stat { text-align: center; }
        .stat h2 { margin: 0; font-size: 2em; color: #007bff; }
        .stat p { margin: 5px 0; color: #666; }
        .loading { text-align: center; color: #999; }
        .error { color: red; }
        .feed-block { margin-bottom: 30px; }
        .feed-title { margin-bottom: 5px; }
        .feed-title a { color: #007bff; text-decoration: none; }
    </style>
</head>
<body>
    <div class="container">
        <h1>YML Scraper Dashboard</h1>
        <div id="stats" class="loading">Загрузка данных...</div>
    </div>

    <script>
        async function loadFeedStats(url, title) {
            try {
                const response = await fetch(url);
                if (!response.ok) throw new Error('Не удалось загрузить ' + url);
                const xmlDoc = new DOMParser().parseFromString(await response.text(), 'text/xml');
                if (xmlDoc.querySelector('parsererror')) throw new Error('Ошибка XML в ' + url);
                const ymlCatalog = xmlDoc.querySelector('yml_catalog');
                return {
                    title: title, url: url,
                    date: ymlCatalog ? (ymlCatalog.getAttribute('date') || 'Неизвестно') : 'Неизвестно',
                    categories: xmlDoc.querySelectorAll('category').length,
                    offers: xmlDoc.querySelectorAll('offer').length
                };
            } catch (error) {
                return { title: title, url: url, error: error.message };
            }
        }

        async function loadStats() {
            const feeds = [
                { url: 'feed.yml', title: 'Фид с /yml/' },
                { url: 'feed-main.yml', title: 'Фид с главной страницы (YML)' },
                { url: 'feed-main.xml', title: 'Фид с главной страницы (XML для Директа)' }
            ];
            const stats = await Promise.all(feeds.map(f => loadFeedStats(f.url)));
            const container = document.getElementById('stats');
            container.className = '';
            container.innerHTML = stats.map(s => {
                const heading = '<h3 class="feed-title"><a href="' + s.url + '">' + s.title + '</a> (<code>' + s.url + '</code>)</h3>';
                if (s.error) {
                    return '<div class="feed-block">' + heading + '<p class="error">Ошибка загрузки: ' + s.error + '</p></div>';
                }
                return '<div class="feed-block">' + heading +
                    '<div class="stats">' +
                        '<div class="stat"><h2>' + s.offers + '</h2><p>Товаров</p></div>' +
                        '<div class="stat"><h2>' + s.categories + '</h2><p>Категорий</p></div>' +
                        '<div class="stat"><h2>' + s.date + '</h2><p>Последнее обновление</p></div>' +
                    '</div></div>';
            }).join('');
        }

        loadStats();
    </script>
</body>
</html>"""

    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(html_content)
    logger.info(f"HTML страница сохранена: {output_file}")


def main():
    """
    Основная функция выполнения скрипта.

    Создаёт два фида:
      1) feed.yml       — как раньше, товары со спецстраницы /yml/;
      2) feed-main.yml  — товары по секциям главной страницы.
    """
    logger.info("=== Запуск скрапера ===")

    # ===== ФИД 1: спецстраница /yml/ (прежнее поведение) =====
    logger.info("Фид 1: получение списка товаров с /yml/ ...")

    if not CATEGORY_URL:
        logger.error("CATEGORY_URL не задан!")
        logger.error("Укажите CATEGORY_URL в:")
        logger.error("  - .env файле (для локального запуска)")
        logger.error("  - GitHub Actions secrets (для автоматического запуска)")
        logger.error("Пример: CATEGORY_URL=https://example.com/category/")
        return

    categories = get_products_with_categories(CATEGORY_URL)

    if not categories:
        logger.warning("Товары не найдены, создаём тестовый YML для проверки workflow")
        categories = {
            "Тестовая категория": [
                {"url": "https://example.com/test1", "title": "Тестовый товар 1", "price": "100", "description": "Тестовое описание", "available": "true"},
                {"url": "https://example.com/test2", "title": "Тестовый товар 2", "price": "200", "description": "Тестовое описание 2", "available": "true"}
            ]
        }

    products_by_category = collect_products(categories)
    if products_by_category:
        build_yml(products_by_category, OUTPUT_FEED_YML)
        total_parsed = sum(len(v) for v in products_by_category.values())
        logger.info(f"Фид 1 готов: {OUTPUT_FEED_YML}, товаров {total_parsed} в {len(products_by_category)} категориях")
    else:
        logger.warning(f"Нет данных для создания {OUTPUT_FEED_YML}")

    # ===== ФИД 2: главная страница =====
    if HOMEPAGE_URL:
        logger.info(f"Фид 2: получение товаров с главной страницы {HOMEPAGE_URL} ...")
        home_categories = get_products_from_homepage(HOMEPAGE_URL)

        if home_categories:
            home_products = collect_products(home_categories)
            if home_products:
                collections, collection_ids = build_collections()
                linked = sum(
                    1
                    for products in home_products.values()
                    for product in products
                    if normalize_product_url(product["url"]) in collection_ids
                )
                build_yml(home_products, OUTPUT_FEED_HOMEPAGE,
                          write_xml_copy=True, stable_ids=True,
                          collections=collections, collection_ids=collection_ids)
                logger.info(f"К коллекциям привязано товаров: {linked}")
                total_home = sum(len(v) for v in home_products.values())
                logger.info(f"Фид 2 готов: {OUTPUT_FEED_HOMEPAGE}, товаров {total_home} в {len(home_products)} категориях")
            else:
                logger.warning(f"С главной страницы не спарсено ни одного товара — {OUTPUT_FEED_HOMEPAGE} не перезаписан")
        else:
            logger.warning(f"Секции с товарами на главной не найдены — {OUTPUT_FEED_HOMEPAGE} не перезаписан")
    else:
        logger.info("HOMEPAGE_URL не задан — второй фид пропущен")

    # Статистика показывает оба фида (если второй ещё не создан — покажет ошибку загрузки)
    generate_index_html()

    logger.info("=== Скрапер завершил работу ===")


if __name__ == "__main__":
    main()
