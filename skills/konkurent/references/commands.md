# Рабочие команды и схемы

Все команды выполняет агент из папки навыка. `PYTHON` — Python виртуальной среды получателя, `PROJECT` — отдельная папка проекта, не домашний каталог. Приведённые ниже угловые скобки — параметры для подстановки, не shell-синтаксис.

```bash
python3 scripts/core.py --project <проект> init
python3 scripts/core.py --project <проект> validate
python3 scripts/core.py --project <проект> flow-start --id <воронка> --competitor <конкурент-id> --url <вход>
<python-venv> scripts/browser.py --project <проект> --plan <локальный-план.json>
<python-venv> scripts/mail.py --project <проект> read --flow <воронка> --since <начало-шага-ISO-с-поясом> --link-host <точный-хост>
<python-venv> scripts/browser.py --project <проект> --plan <продолжение-план.json>
```

Планы лежат в `.recon/plans/`. Используй fresh selectors текущей страницы. Структура:

```json
{
  "flow_id": "funnel-1",
  "steps": [
    {"action":"navigate","url":"https://example.org/"},
    {"action":"fill","selector":"input[type=email]","identity_field":"email"},
    {"action":"click","selector":"button[type=submit]","intent":"register","success_selector":"#check-email","next_state":"awaiting_email"}
  ]
}
```

Это пример формы, не известные селекторы всех сайтов. Поля имени/email/номера бери из `identity`; пароли — `value_env` с отдельной переменной получателя `RECON_FORM_*`. Пароли почты и Telegram в формы конкурента не передаются. Иной публичный выбор можно задать `value`, но конфиг/план никогда не хранит пароль. CAPTCHA агентом не выполняется. Действие `human` сохраняет страницу и `awaiting_human`, затем закрывает адаптер. Для участия человека в том же отдельном браузере получатель запускает команду с `--interactive-human` из собственного интерактивного терминала, при `headed=true`. В шаге `human` поле `intent` указывает уже разрешённое действие: navigate, register или confirm_email. Браузер остаётся открытым до Enter человека; результат снова фиксируется и проверяется `success_selector`. Коды/пароли вводятся на самой странице. Чужой личный браузер не подключается.

Письмо сохраняется в `.recon/mail/<имя>.json`. Полный URL/код не печатается. Продолжение:

```json
{
  "flow_id":"funnel-1",
  "steps":[
    {"action":"navigate","url":"https://example.org/continue"},
    {"action":"confirm_email","mail_file":"mail/<имя>.json","link_index":0,"success_selector":"#verified","next_state":"verified"},
    {"action":"snapshot","success_selector":"#lead-material","next_state":"completed"}
  ]
}
```

`verified` означает наблюдаемое подтверждение email; `completed` задавай только после действительно достигнутого оговорённого конца цепочки. Один полученный файл может оказаться лишь промежуточным этапом; последующие сообщения/предложения наблюдай за выбранный период. Не меняй воронку на completed вручную без доказательства.

Досье:

```bash
python3 scripts/core.py --project <проект> evidence --file <копия> --kind text --url <источник> --note <что-проверено>
python3 scripts/core.py --project <проект> snapshot --competitor <id> --file <наблюдения.json>
python3 scripts/core.py --project <проект> report --ideas <3-идеи.json> --scope <период-и-выборка> --limitations <границы-проверки>
```

Наблюдения — список объектов `key` (устойчивый смысл, например offer.price), `value`, при необходимости `unit`, `kind` (`observed`, `inference`, `owner_report`), `evidence_ids`. Новое время/доказательство того же значения не считается изменением бизнеса. История неизменяемыми снимками в `.recon/competitors/<id>/`, `latest-diff.json` содержит добавленные/убранные/поменявшиеся значения.

Доставка и аккаунт:

```bash
<python-venv> scripts/mail.py --project <проект> send-report --report <отчёт.md>
<python-venv> scripts/telegram_account.py --project <проект> login
<python-venv> scripts/telegram_account.py --project <проект> read --peer <разрешённый-peer> --flow <воронка> --limit 10
<python-venv> scripts/telegram_account.py --project <проект> join --peer <разрешённый-публичный-peer> --flow <воронка>
<python-venv> scripts/telegram_account.py --project <проект> message --peer <разрешённый-peer> --flow <воронка> --message-file <проект>/.recon/planned-messages/<файл.txt>
<python-venv> scripts/telegram_account.py --project <проект> send-report --report <отчёт.md>
```

Получатель подтверждает один конкретный peer. В `login` нужна его собственная интерактивная консоль, коды в чат не нужны. Разрешённые funnel peers задаются отдельно от owner delivery peer. Результат принятия Telegram/SMTP и факт прочтения различаются.

Реализация выбранной идеи:

```bash
python3 scripts/core.py --project <проект> experiment --id <idea-id> --stage approved --target <собственный-домен-или-ресурс> --evidence <id-решения-владельца>
python3 scripts/core.py --project <проект> experiment --id <idea-id> --stage implemented --target <ресурс> --evidence <id-фактической-реализации>
python3 scripts/core.py --project <проект> experiment --id <idea-id> --stage tested --target <ресурс> --evidence <id-результата-теста>
python3 scripts/core.py --project <проект> experiment --id <idea-id> --stage measured --target <ресурс> --evidence <id-замера> --metric-file <замер.json>
```

Саму реализацию проводи доступными инструментами в разрешённом бизнесе после утверждения плана. `experiment` фиксирует доказательства, не разворачивает неизвестный сайт. Замер содержит `name`, `baseline`, `actual`, `unit`, `window`, `source`. Не выдавай прогнозный target за actual.

Офлайн-проверка:

```bash
python3 -B -m unittest discover -s tests -p 'test_*.py' -v
<python-venv> -B tests/browser_fixture.py --output <временная-папка>
<python-venv> -B tests/redirect_fixture.py --output <новая-временная-папка>
```

Второй прогон включает настоящий локальный браузер и свой HTTP/MIME fixture, ни одного реального конкурента/аккаунта/рассылки. Это доказательство исполнимости цепочки, а не live-авторизация получателя.
