# AGENTS.md — YML-scraper-plus

Парсер товаров с сайта на CS-Cart (maki-tomsk.ru), который генерирует **два** YML-фида для Яндекс.Маркета и страницу статистики. Прод-запуск — GitHub Actions каждые 20 минут: скрапер коммитит `feed.yml`, `feed-main.yml`, `index.html` и публикует их на GitHub Pages. Чистый Python, фронтенд-сборки нет (`package.json` — заглушка с `"type": "module"`).

## Структура

- `scraper.py` — основной скрипт: фид 1 со страницы `CATEGORY_URL` (`/yml/`), фид 2 с секций главной (`HOMEPAGE_URL`) → общий `parse_product()` → `build_yml()` → `generate_index_html()`
- `config.py` — все настройки; каждая читается из env-переменной с тем же именем (`HOMEPAGE_URL`, `OUTPUT_FEED_*`, `SELECTOR_HOME_*` — для второго фида)
- `scraper/` — устаревшая копия старой версии скрипта, НЕ редактировать и не запускать
- `.github/workflows/scraper.yml` — CI: scrape → git-auto-commit → deploy-pages
- `.env.example` — шаблон конфигурации (реальный `.env` в git не входит)

## Запуск локально

```bash
pip install -r requirements.txt
playwright install chromium   # только если нужен fallback через headless-браузер
python scraper.py             # точка входа; создаёт feed.yml и index.html в корне
```

Требуется `CATEGORY_URL` в `.env` (см. `.env.example`); без него скрипт не работает. `HOMEPAGE_URL` по умолчанию уже заполнен и включает второй фид. Все селекторы и параметры магазина переопределяются через env (`SELECTOR_*`, `SELECTOR_HOME_*`, `SHOP_*`, `USER_AGENT`, `SITEMAP_URL`) — менять значения по умолчанию в `config.py` не нужно.

Python 3.11+ (в CI — 3.11). Тестов и линтеров в репо нет; проверка корректности — успешный прогон `python scraper.py` и валидность полученного `feed.yml`.

## Конвенции (наблюдаемые в коде)

- Язык кода, комментариев, логов и commit-сообщений — русский
- Логирование через `logging` (`logger.info/warning/error`), формат `%(asctime)s - %(levelname)s - %(message)s`
- HTTP-запросы только через `make_request()` (3 попытки, нарастающая задержка)
- Парсинг HTML/XML — BeautifulSoup (`lxml`/`xml` парсеры), YML собирается `xml.etree.ElementTree` + `minidom`
- Типизация: аннотации `List[Dict]`, `Optional` из `typing`
- Автокоммиты бота имеют суффикс `[skip ci]`; сообщения вида «Обновление YML фида и страницы [skip ci]»

## Подводные камни

- `feed.yml`, `feed-main.yml` и `index.html` — ГЕНЕРИРУЕМЫЕ файлы, но они коммитятся в репо и публикуются на Pages. Не править руками — изменения перезапишутся следующим прогоном.
- `feed-main.yml` берёт товары из секций `.ty-mainbox-simple-container` главной страницы (категория = `.ty-mainbox-simple-title`, ссылки = `a.product-title`). Дубли между секциями отсекаются; если главная недоступна или товаров нет, файл не перезаписывается, а дашборд показывает ошибку загрузки.
- Метаданные `<shop>` (`SHOP_NAME=MAKI`, `SHOP_COMPANY=Цветочный салон`, `SHOP_URL=https://maki-tomsk.ru`) заданы в env шага запуска workflow и в `.env`/`.env.example`; дефолты в `config.py` — заглушки.
- Workflow триггерится на push только при изменении `scraper.py`, `config.py`, `.env`, `requirements.txt` — правка других файлов CI не запускает.
- Расписание `*/20 * * * *` в Actions: свежий `feed.yml` может появиться в репо сам — перед коммитом своих изменений делайте `git pull` (ветка часто впереди).
- Изображения в фид идут ссылками (без скачивания); есть резервный путь извлечения картинок без `a.cm-image-previewer`.
- Playwright используется как опциональный fallback внутри `scraper.py`; обычный прогон работает на requests и браузер не требует.
