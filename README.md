# YML Scraper Plus

Парсер товаров с сайта на CS-Cart (`maki-tomsk.ru`). За один прогон создаёт **два** фида, XML-копию второго фида и страницу статистики:

| Файл | Источник товаров | Категории |
|---|---|---|
| `feed.yml` | спецстраница `CATEGORY_URL` (по умолчанию `/yml/`) — как в прежней версии | из структуры страницы `/yml/` |
| `feed-main.yml` | главная страница `HOMEPAGE_URL` (по умолчанию `https://maki-tomsk.ru/`) | поисковые названия секций, без КАПС/эмодзи/«АКЦИЯ» |
| `feed-main.xml` | копия `feed-main.yml` без BOM (для Директа, `Content-Type: application/xml`) | те же |
| `index.html` | — | дашборд со статистикой всех трёх файлов |

Оба файла коммитятся ботом и публикуются на GitHub Pages:
- `https://chris1man.github.io/YML-scraper-plus/feed.yml`
- `https://chris1man.github.io/YML-scraper-plus/feed-main.yml`
- `https://chris1man.github.io/YML-scraper-plus/feed-main.xml` ← для Директа

## Запуск

### GitHub Actions (основной сценарий)

Workflow `.github/workflows/scraper.yml` запускается каждые 20 минут, по ручному `workflow_dispatch` и при изменении `scraper.py`, `config.py`, `.env`, `requirements.txt`. В `secrets` достаточно `CATEGORY_URL`; остальное имеет значения по умолчанию.

### Локально

```bash
pip install -r requirements.txt
playwright install chromium   # только для fallback-загрузки через браузер
python scraper.py             # создаёт feed.yml, feed-main.yml, feed-main.xml и index.html в корне
```

Без `CATEGORY_URL` скрипт не запустится. `HOMEPAGE_URL` можно задать пустым, если второй фид не нужен.

## Настройка

Все параметры читаются из env / `.env`, править константы в `scraper.py` не нужно. Полный список — в `.env.example` и `config.py`. Основные:

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `CATEGORY_URL` | — (обязательно) | страница со списком товаров для `feed.yml` |
| `HOMEPAGE_URL` | `https://maki-tomsk.ru/` | главная страница для `feed-main.yml` |
| `OUTPUT_FEED_YML` | `feed.yml` | имя основного фида |
| `OUTPUT_FEED_HOMEPAGE` | `feed-main.yml` | имя фида с главной |
| `SHOP_NAME`, `SHOP_COMPANY`, `SHOP_URL` | `MAKI`, `Цветочный салон`, `https://maki-tomsk.ru` | метаданные `<shop>`; прописаны в workflow и `.env.example` |
| `CURRENCY_ID` | `RUR` | валюта в `<currencies>` и в каждом `<offer><currencyId>` |
| `POPULAR_SORT_QUERY` | `?sort_by=popularity&sort_order=desc` | сортировка страниц коллекций при выборе фото |
| `COLLECTION_MAX_PAGES` | `30` | ограничение на число страниц при сборе товаров коллекции |
| `OFFER_ID_LENGTH` | `12` | длина стабильного id оффера из URL (a-z0-9, только для фида с главной) |
| `SELECTOR_PRODUCT_LINKS`, `SELECTOR_NEXT_PAGE` | `li.item a`, `a.ty-pagination__next` | ссылки/пагинация на странице `/yml/` |
| `SELECTOR_HOME_SECTIONS`, `SELECTOR_HOME_TITLE`, `SELECTOR_HOME_PRODUCT_LINKS` | `.ty-mainbox-simple-container`, `.ty-mainbox-simple-title`, `a.product-title` | секции и товары на главной |
| `SELECTOR_TITLE`, `SELECTOR_PRICE`, `SELECTOR_DESCRIPTION`, `SELECTOR_IMAGES` | селекторы CS-Cart | парсинг страницы товара (цены, состав, фото) |

Товары, встречающиеся в нескольких секциях главной, попадают только в первую секцию. В фиде с главной `id` оффера — стабильный хэш от URL (не съезжает при смене порядка), в `feed.yml` сохранены прежние порядковые id. У всех офферов обоих фидов есть `<currencyId>`.

### Коллекции (только в фиде с главной)

После `<offers>` добавляется блок `<collections>` с четырьмя коллекциями: `hits`, `ohapki`, `rozy`, `sbornye` (url/name/description заданы в `config.py`). `<picture>` берётся динамически — это первое фото первого товара страницы коллекции с сортировкой «По популярности».

Тег `<collectionId>` добавляется только к тем офферам, которые реально есть на страницах коллекции; один оффер может принадлежать нескольким коллекциям. Остальные товары остаются в фиде только со своим `<categoryId>` и участвуют в обычных показах — это допустимо по YML.

## Структура

```
scraper.py              # два фида + дашборд; точка входа
config.py               # все настройки из env
scraper/                # устаревшая копия, не использовать
.github/workflows/      # CI: scrape → commit → Pages
.env.example            # шаблон конфигурации
feed.yml                # генерируемый фид с /yml/
feed-main.yml           # генерируемый фид с главной страницы (с BOM)
feed-main.xml           # генерируемая XML-копия без BOM
index.html              # генерируемый дашборд
```

Генерируемые файлы не править руками — следующий прогон их перезапишет. Если парсинг главной страницы не дал товаров, `feed-main.yml` остаётся от предыдущего успешного прогона.
