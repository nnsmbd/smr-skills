# Локальные инструменты Статейника

Python-программы проверяют предоставленный текст/корпус и передают файл локально. Они не подключают CMS, видео, Telegram, поисковые кабинеты или генератор изображений. Node-программы в `scripts/` анализируют предоставленные SEO-данные/HTML; зависимости устанавливаются по `package.json`.

## Свой проект и явные настройки

Запускай tools из корня проекта получателя; путь установки навыка может быть другим. Настройки — `<project>/.statejnik/config.yaml` либо явный путь пользователя. Относительные paths конфига отсчитываются от корня проекта. Не хранить фото, каталог, corpus и work в общей папке навыка. `_config.py` — общий загрузчик; оставлять рядом со скриптами.

Примеры ниже требуют подставить настоящий путь установленного навыка. `--help` показывает актуальные флаги.

```bash
task_skill_dir="<путь установленного навыка>"
python3 "$task_skill_dir/tools/config-validate.py" --config .statejnik/config.yaml
python3 "$task_skill_dir/tools/structure-check.py" work/my-article/draft.md --config .statejnik/config.yaml
python3 "$task_skill_dir/tools/read-aloud-check.py" work/my-article/draft.md --config .statejnik/config.yaml --json
python3 "$task_skill_dir/tools/ai-cadence-check.py" work/my-article/draft.md --config .statejnik/config.yaml --json
python3 "$task_skill_dir/tools/originality-check.py" work/my-article/draft.md own-articles/ --config .statejnik/config.yaml --json
```

Пороги берутся из флага CLI, затем своего конфига, затем встроенного значения. Мини-парсер YAML поддерживает простую схему пакета; сложные YAML-конструкции требуют совместимого парсера. Проверяй фактический результат загрузки, не объявляй пример рабочим профилем.

## Что проверяется

| Программа | Фактическая область |
|---|---|
| `config-validate.py` | Локальная схема/применимость веток и режима; не сетевой доступ/права/выдача |
| `structure-check.py` | H1, непустые существующие H2, alt, применимые CTA/ссылки и заданные структурные ограничения |
| `read-aloud-check.py` | Механические флаги длины/сложности/канцелярита; совет для редактора |
| `ai-cadence-check.py` | Шаблонные конструкции и ритм; не определяет авторство текста |
| `originality-check.py` | Похожесть только на предоставленный корпус; не уникальность во всём интернете |
| `preview.py check` | Ответ указанного URL; HTTP 200 не доказывает компиляцию, нужную версию и визуальное качество |
| `publish.py --adapter manual` | Локальный экспорт в `ready-for-publication/`; никакого внешнего опубликования |
| `publish.py --adapter smr-web` | Конвертация в JSON для сайта smr-web (`smr_web.py`); с `--push` создаёт только черновик, см. [smr-web-adapter.md](../methodology/smr-web-adapter.md) |

H2 и раздел Sources по умолчанию необязательны; `tools.structure.require_h2`, `require_sources_section`, `min_internal_links` задают реальные требования получателя. Число внутренних ссылок по умолчанию 0. Telegram/общий CTA требуются только при применимой включённой ветке; наличие URL в выключенной ветке не навязывает блок. URL сам по себе не доказывает реальный подарок — отдельная фактическая проверка остаётся необходимой.

Ненулевой exit code — замечание или ошибка указанной программы. Разбери результат; не собирай безусловный `set -e` gate, который признаёт любое стилистическое замечание непреодолимым дефектом. Нулевой код не заменяет факты, смысл, право на внешнюю запись или независимый финальный каскад. Не исправляй точный код/URL/цитату ради механического числа.

## Локальная передача готового файла

```bash
python3 "$task_skill_dir/tools/publish.py" --adapter manual --slug my-article --status draft work/my-article/draft.md
# Только если локальная версия действительно принята:
python3 "$task_skill_dir/tools/publish.py" --adapter manual --slug my-article --status ready_for_publication work/my-article/final.md
```

`ready-for-publication/my-article.md` — локальный файл. `ready_for_publication` означает готовность передачи, не факт публикации. Скрипт не проверяет весь каскад за агента; статус задаётся только по настоящим доказательствам. `--status published` отклоняется, чтобы локальная копия не изображала внешнюю страницу.

`smr-web` — отдельный адаптер: `publish.py --adapter smr-web --slug my-article work/my-article/draft.md` пишет `ready-for-publication/my-article.smr-web.json`; `--push` (с `SMR_WEB_ADMIN_SESSION` в окружении) создаёт черновик на сайте и читает его обратно. Подробности — [methodology/smr-web-adapter.md](../methodology/smr-web-adapter.md).

`wordpress`, `ghost`, `notion`, `custom` — точки расширения, в коробке не реализованы. Их имя в YAML не доказывает подключение. Настоящий адаптер нужен для внешней записи; разрешение и итоговый readback — по [активной методологии](../methodology/search-first.md).

## Предпросмотр

```bash
python3 "$task_skill_dir/tools/preview.py" start
python3 "$task_skill_dir/tools/preview.py" check --url "http://localhost:3000/blog/my-article"
```

`start` даёт подсказку, не запускает сервер CMS. `check` — проверка доступности URL. Рендер/компиляцию и выбранную статью нужно проверить средствами собственного проекта; desktop/mobile осмотреть при доступных инструментах. Провал рендера не лечится неподтверждённой публикацией.

## SEO-программы

```bash
node "$task_skill_dir/scripts/seo-data-local.mjs" own-seo-export.json
node "$task_skill_dir/scripts/seo-selfcheck.mjs"
```

`seo-page.mjs` анализирует переданный HTML, не собирает выдачу. См. [seo-data-port.md](../methodology/seo-data-port.md). `seo-selfcheck` — синтетические локальные случаи; успех не означает живой Wordstat/Вебмастер, обновлённый каталог видео, выдачу ценности, опубликованную статью или полный Hermes runtime.

## Установка из личного распакованного архива

`install-local.py --project <проект> --client hermes` проверяет манифест и личную
лицензию, сохраняет побайтовую копию прежнего навыка/конфига и устанавливает
только файлы пакета. Он не выполняет модельный опрос, не подключает внешние
сервисы и не утверждает, что тесты или подхват Hermes уже прошли. Полный порядок
и проверка после копирования - в [INSTALL.md](../INSTALL.md).
