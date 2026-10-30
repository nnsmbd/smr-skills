# План исследования · версия 1

Бизнес: Учебный производитель питьевой воды. Цель: Понять, как конкуренты объясняют качество и удобство заказа
Режим: deep; GEO: UZ; период: Учебный снимок на дату запуска

| Конкурент | Выбор и подтверждение | Модули и предел объёма |
|---|---|---|
| Пример fmcg — прямой | прямой: Совпадают продукт, контекст покупки и GEO; идентичность учебная; confirmed; https://example.org/, http://127.0.0.1:63136/ | ads: scan, до 8 операций, источники scrapecreators; social: profile and selected public posts/comments, до 12 операций, источники tikhub; creative: два слайда и три кадра видео, до 4 операций, источники media; landing: одна посадочная без отправки формы, до 1 операций, источники browser |

**Пример fmcg — прямой**: Page ID 10001; Instagram @fixture_shop; основание идентичности: synthetic-control.
- ads: operations: ['companies', 'company_ads', 'details']; max_pages: 4
- social: operations: ['profile', 'posts', 'reels', 'details', 'comments']; max_pages: 3; page_size: 2; max_posts: 2; max_comments: 2
- creative: max_bytes: 2000000; max_video_seconds: 5
| Пример fmcg — косвенный | косвенный: Иной способ удовлетворить потребность; confirmed; https://indirect.example.org/ | ads: scan, до 8 операций, источники scrapecreators |

**Пример fmcg — косвенный**: Page ID 10002; Instagram @fixture_shop; основание идентичности: synthetic-control.
- ads: operations: ['companies', 'company_ads', 'details']; max_pages: 4
| Пример fmcg — зарубежный референс | зарубежный референс: Референс сообщения из другого рынка, не локальный ценовой конкурент; confirmed; https://foreign.example.org/ | ads: scan, до 8 операций, источники scrapecreators |

**Пример fmcg — зарубежный референс**: Page ID 10003; Instagram @fixture_shop; основание идентичности: synthetic-control.
- ads: operations: ['companies', 'company_ads', 'details']; max_pages: 4

Ожидаемые дополнительные затраты: 4 кредитов. Максимум за всё время этого рабочего проекта, включая прошлые расходы и резервы: 6 кредитов.
Результат: Один REPORT.md с примерами, гипотезами и границами проверки

Внешние действия требуют отдельных grants. Ожидается явное решение пользователя по этой версии.
Контрольная сумма плана: 89e8431d7af2cfedd5a9557c6fa5ff1ff321d8732d43c7ebfed577ce033a6058
USD: ожидается дополнительно 0.004; совокупный максимум проекта 0.005. Неизвестные списания остаются резервами.
Бизнес изучен по сохранённым источникам: d5f58d4e2ea21ea2236a2c78891aa2959d537b4a3fae2117fb8fe4c58fc863c2
