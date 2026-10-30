# План исследования · версия 1

Бизнес: Учебная студия ремонта. Цель: Сравнить снятие тревоги о смете и путь до первой консультации
Режим: deep; GEO: UZ; период: Учебный снимок на дату запуска

| Конкурент | Выбор и подтверждение | Модули и предел объёма |
|---|---|---|
| Пример leadgen — прямой | прямой: Совпадают продукт, контекст покупки и GEO; идентичность учебная; confirmed; https://example.org/, http://127.0.0.1:63138/ | ads: scan, до 8 операций, источники scrapecreators; social: profile and selected public posts/comments, до 12 операций, источники tikhub; creative: два слайда и три кадра видео, до 4 операций, источники media; landing: одна посадочная без отправки формы, до 1 операций, источники browser |

**Пример leadgen — прямой**: Page ID 10001; Instagram @fixture_shop; основание идентичности: synthetic-control.
- ads: operations: ['companies', 'company_ads', 'details']; max_pages: 4
- social: operations: ['profile', 'posts', 'reels', 'details', 'comments']; max_pages: 3; page_size: 2; max_posts: 2; max_comments: 2
- creative: max_bytes: 2000000; max_video_seconds: 5
| Пример leadgen — косвенный | косвенный: Иной способ удовлетворить потребность; confirmed; https://indirect.example.org/ | ads: scan, до 8 операций, источники scrapecreators |

**Пример leadgen — косвенный**: Page ID 10002; Instagram @fixture_shop; основание идентичности: synthetic-control.
- ads: operations: ['companies', 'company_ads', 'details']; max_pages: 4
| Пример leadgen — зарубежный референс | зарубежный референс: Референс сообщения из другого рынка, не локальный ценовой конкурент; confirmed; https://foreign.example.org/ | ads: scan, до 8 операций, источники scrapecreators |

**Пример leadgen — зарубежный референс**: Page ID 10003; Instagram @fixture_shop; основание идентичности: synthetic-control.
- ads: operations: ['companies', 'company_ads', 'details']; max_pages: 4

Ожидаемые дополнительные затраты: 4 кредитов. Максимум за всё время этого рабочего проекта, включая прошлые расходы и резервы: 6 кредитов.
Результат: Один REPORT.md с примерами, гипотезами и границами проверки

Внешние действия требуют отдельных grants. Ожидается явное решение пользователя по этой версии.
Контрольная сумма плана: 877acbec6cdd2cd22afff8d0279da45fc4e73117b36cf0808e46f163b46ebe40
USD: ожидается дополнительно 0.004; совокупный максимум проекта 0.005. Неизвестные списания остаются резервами.
Бизнес изучен по сохранённым источникам: 4946f3de33d778465531e34f6cbf46e73201a4c571959f5afe44765679bd6dbc
