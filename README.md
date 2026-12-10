# YML Scraper Plus

Парсер товаров с сайта на CS-Cart (`maki-tomsk.ru`). За один прогон создаёт **два** YML-фида и страницу статистики:

| Файл | Источник товаров | Категории |
|---|---|---|
| `feed.yml` | спецстраница `CATEGORY_URL` (по умолчанию `/yml/`) — как в прежней версии | из структуры страницы `/yml/` |
| `feed-main.yml` | главная страница `HOMEPAGE_URL` (по умолчанию `https://maki-tomsk.ru/`) | из заголовков секций `.ty-mainbox-simple-title` |
| `index.html` | — | дашборд со статистикой обоих фидов |

Оба файла коммитятся ботом и публикуются на GitHub Pages:
- `https://chris1man.github.io/YML-scraper-plus/feed.yml`
- `https://chris1man.github.io/YML-scraper-plus/feed-main.yml`

## Запуск

### GitHub Actions (основной сценарий)

Workflow `.github/workflows/scraper.yml` запускается каждые 20 минут, по ручному `workflow_dispatch` и при изменении `scraper.py`, `config.py`, `.env`, `requirements.txt`. В `secrets` достаточно `CATEGORY_URL`; остальное имеет значения по умолчанию.

### Локально

```bash
pip install -r requirements.txt
playwright install chromium   # только для fallback-загрузки через браузер
python scraper.py             # создаёт feed.yml, feed-main.yml и index.html в корне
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
| `SELECTOR_PRODUCT_LINKS`, `SELECTOR_NEXT_PAGE` | `li.item a`, `a.ty-pagination__next` | ссылки/пагинация на странице `/yml/` |
| `SELECTOR_HOME_SECTIONS`, `SELECTOR_HOME_TITLE`, `SELECTOR_HOME_PRODUCT_LINKS` | `.ty-mainbox-simple-container`, `.ty-mainbox-simple-title`, `a.product-title` | секции и товары на главной |
| `SELECTOR_TITLE`, `SELECTOR_PRICE`, `SELECTOR_DESCRIPTION`, `SELECTOR_IMAGES` | селекторы CS-Cart | парсинг страницы товара (цены, состав, фото) |

Товары, встречающиеся в нескольких секциях главной, попадают только в первую секцию.

## Структура

```
scraper.py              # два фида + дашборд; точка входа
config.py               # все настройки из env
scraper/                # устаревшая копия, не использовать
.github/workflows/      # CI: scrape → commit → Pages
.env.example            # шаблон конфигурации
feed.yml                # генерируемый фид с /yml/
feed-main.yml           # генерируемый фид с главной страницы
index.html              # генерируемый дашборд
```

Генерируемые файлы не править руками — следующий прогон их перезапишет. Если парсинг главной страницы не дал товаров, `feed-main.yml` остаётся от предыдущего успешного прогона.
