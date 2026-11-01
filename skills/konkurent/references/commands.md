# Команды v2

Исполняй из каталога навыка; `<проект>` — отдельная рабочая папка бизнеса. Не используй чужой `.recon`. Python 3.10+, stdlib для scope/Ads/report. Сначала прочитай SKILL и нужный модуль.

```bash
python3 scripts/core.py --project <проект> init
python3 scripts/core.py --project <проект> validate
python3 scripts/research.py --project <проект> propose --file <план.json>
python3 scripts/research.py --project <проект> status
```

Поэтапное исследование ([research-process.md](research-process.md)): после работы этапа закрой его отчётом и остановись. Затем запиши решение владельца по хешу показанного отчёта:

```bash
python3 scripts/research.py --project <проект> checkpoint --summary <отчёт-этапа.md>
python3 scripts/research.py --project <проект> accept-stage --stage <N> --digest <хеш-отчёта> --actor <владелец> --authorization-ref <сообщение-владельца>
```

Покажи PROPOSAL пользователю и дождись решения. Только затем запиши его реальные имя и источник сообщения, версию и digest показанного плана:

```bash
python3 scripts/research.py --project <проект> approve --version <номер> --digest <хеш> --actor <владелец> --authorization-ref <сообщение-владельца>
```

Dry-run не тратит кредиты. Для живого запуска владелец локально добавляет `RECON_SCRAPECREATORS_API_KEY` в среду процесса. Не вводи ключ в чат/план, не печатай переменные; защищённый `.env` с правами 600 должен быть исключён из Git и загружен локально владельцем. Существующие credentials не изменяются при обновлении навыка. Также поддерживается приватный пользовательский `~/.config/konkurent/credentials.env` (600); настройка без вывода ключей описана в [connections.md](connections.md).

```bash
python3 scripts/ads.py --project <проект> companies --competitor <id> --query <утверждённая-строка>
python3 scripts/ads.py --project <проект> --live companies --competitor <id> --query <утверждённая-строка>
python3 scripts/ads.py --project <проект> bind-page --competitor <id> --request-key <ключ-квитанции> --page-id <id>
python3 scripts/ads.py --project <проект> collect --competitor <id> --country UZ
python3 scripts/ads.py --project <проект> --live collect --competitor <id> --country UZ
python3 scripts/ads.py --project <проект> --live details --competitor <id> --id <наблюдённый-ad-id>
```

Сверка с независимо подтверждёнными контрольными ID (исходный Meta evidence создаётся отдельно):

```bash
python3 scripts/ads.py --project <проект> quality --ads-file <путь-к-сборке.json> --baseline <контроль-Meta.json>
```

`collect` проходит cursor до окончания/предела, сохраняет частичный результат при остановке. `bind-page` не нужен для ранее подтверждённого Page ID в плане; при неоднозначном handle остановись. Повтор команды collect переиспользует успешные страницы, не повторяет ошибки. Не удаляй ledger для нового запуска.

```bash
python3 scripts/media.py --project <проект> --competitor <id> --country UZ --ad-id <id> --url-file <локальный-файл-с-url>
python3 scripts/media.py --project <проект> --live --competitor <id> --country UZ --ad-id <id> --url-file <локальный-файл-с-url>
python3 scripts/research.py --project <проект> authorize --competitor <id> --module social --source manual --target <утверждённая-страница> --observation-id <id-наблюдения>
```

После ручного просмотра сохрани evidence и заверши зарезервированное наблюдение:

```bash
python3 scripts/research.py --project <проект> complete --request-key <ключ> --evidence <ev-id>
```

Локальная приблизительная расшифровка извлечённого звука (whisper.cpp, язык обязателен):

```bash
python3 scripts/media.py transcribe --project <проект> --request-key <ключ-медиа> --language uz --model <путь-к-ggml-модели>
```

Медиа требует creative/media scope и точный media_hosts. authorize резервирует одно адресное ручное наблюдение, не разрешает платные API или внешние действия.

```bash
python3 scripts/core.py --project <проект> evidence --file <файл> --kind text --url <url> --note <что-проверено>
python3 scripts/core.py --project <проект> snapshot --competitor <id> --file <наблюдения.json>
python3 scripts/core.py --project <проект> flow-start --id <flow> --competitor <id> --url <url> --module funnel
python3 scripts/browser.py --project <проект> --plan <план-шагов.json>
python3 scripts/mail.py --project <проект> read --flow <flow> --since <ISO-с-timezone> --link-host <host>
python3 scripts/telegram_account.py --project <проект> login
python3 scripts/telegram_account.py --project <проект> read --flow <flow> --peer <peer> --limit 10
python3 scripts/report.py --project <проект> --analysis <analysis.json>
python3 scripts/report.py --project <проект> --analysis <analysis.json> --studies <v1,v2,...>   # сводный отчёт по утверждённым версиям
```

Структуры browser/grants/account env и необязательная доставка/эксперименты остаются в `browser.md`/`accounts.md`. После конкретного разрешения доставка проверенного отчёта:

```bash
python3 scripts/mail.py --project <проект> send-report --report <REPORT.md>
python3 scripts/telegram_account.py --project <проект> send-report --report <REPORT.md>
```

Локальная проверка без реальных услуг:

```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
python3 tests/demo_v2.py --output <новая-папка-демонстрации>
```

Playwright устанавливается в отдельную venv по requirements; fixture-скрипты browser_fixture, browser_gate_fixture, redirect_fixture контактируют только с локальными контролируемыми серверами. Не запускай их в настоящем рабочем проекте. `core.py report --ideas` — сохранённая совместимость v1, основной отчёт v2 формируется через report.py.

## Бизнес, Instagram, медиа и общий анализ

Выполняй Python из изолированной среды; commands без --live не обращаются к API. Предварительный brief.json — изученные факты, не выдуманный шаблон.

```bash
python scripts/research.py --project <проект> business --file <brief.json> --evidence <ev-id>
python scripts/instagram.py --project <проект> --competitor <id> profile
python scripts/instagram.py --project <проект> --competitor <id> posts
python scripts/instagram.py --project <проект> --competitor <id> reels
python scripts/instagram.py --project <проект> --competitor <id> details --url https://www.instagram.com/p/OBSERVED_CODE/
python scripts/instagram.py --project <проект> --competitor <id> comments --media-id <observed-media-id>
python scripts/media.py --project <проект> --competitor <id> --country UZ --ad-id <shortcode> --source instagram --url-file <private-url.txt>
python scripts/media.py review --project <проект> --request-key <key> --file <review.json>
python scripts/analysis.py --project <проект> packet --competitor <id>
python scripts/analysis.py --project <проект> validate --file <analysis.json>
python scripts/analysis.py --project <проект> diff --before <previous-study> --after <current-study>
```

`--live` добавляется только после явного утверждения конкретного плана и актуальной цены. Review — запись уже совершённого просмотра, не команда, которая сама смотрит картинку. Пример review: evidence_ids всех выбранных изображений/кадров, reviewed_by, view_scope=image|sampled_frames, observations, audio_claims=[].
