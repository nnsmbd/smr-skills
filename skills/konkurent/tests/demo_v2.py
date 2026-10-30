"""End-to-end synthetic demonstration; no API key, paid request or real competitor."""
import argparse
import json
from pathlib import Path
import shutil
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import ads
import core
import report
import research
from fixture_support import plan, ad, ads_page, prepare_business

def run(output):
    output=Path(output).resolve()
    if output.exists(): raise ValueError("Choose a NEW demo directory; existing project state is never overwritten")
    output.mkdir(parents=True)
    proposal=plan(mode="adaptive")
    c=proposal["competitors"][0];c["name"]="Лавка Пример";c["reason"]="Те же подарочные наборы и локальная доставка; нужен разбор ясности предложения"
    c["modules"].pop("funnel")
    c["modules"]["creative"]={"depth":"два характерных сообщения; медиа без загрузки", "sources":["manual"], "max_units":2}
    proposal["budget"]={"expected_credits":2,"max_credits":3}
    config=core.read_json(core.HERE/"templates/config.example.json")
    config.update(setup_status="ready",business={"name":proposal["brief"]["business"],"audience":proposal["brief"]["audience"],"offer":proposal["brief"]["offer"],"goal":proposal["brief"]["goal"]},competitors=[{"id":"fixture","urls":["https://example.org/"]}])
    core.write_json(core.confined(output,"config.json"),config)
    prepare_business(output,proposal)
    record=research.propose(output,proposal)
    (output/"PROPOSAL.md").write_text(research.proposal_text(record),encoding="utf-8")
    core.write_json(output/"proposed-plan.json",proposal)
    blocked=False
    try: ads.collect(output,"fixture","UZ",transport=lambda *_:(_ for _ in ()).throw(AssertionError("Preapproval network")))
    except (ValueError,OSError):blocked=True
    assert blocked
    decision=research.approve(output,record["version"],record["digest"],"Фиктивный владелец демонстрации","Смоделированное явное решение: утверждаю двухстраничную выборку, максимум 3 имитированных кредита")
    core.write_json(output/"simulated-decision.json",{**decision,"project":"<isolated-fictional-demo>","export_only":True})
    first=ad(body="Состав набора и доставка завтра — до оформления заказа")
    second=ad("20002",body="Выберите набор под повод",format="DPA")
    second["snapshot"]["cards"]=[{"title":"Набор коллеге","link_url":"https://example.org/colleague","original_image_url":"https://media.example.org/one.jpg"},{"title":"Набор семье","link_url":"https://example.org/family","original_image_url":"https://media.example.org/two.jpg"}]
    third=ad("20003",body="Напишите, поможем выбрать",format="VIDEO")
    third["snapshot"]["images"]=[];third["snapshot"]["videos"]=[{"video_sd_url":"https://media.example.org/three.mp4"}]
    def transport(operation,params):
        assert operation=="company_ads"
        return (200,ads_page([first,second],"demo-next",3)) if not params.get("cursor") else (200,ads_page([second,third],None,3))
    result=ads.collect(output,"fixture","UZ",transport=transport)
    assert result["pagination_complete"] and result["unique_ads"]==3
    data=core.read_json(result["file"])
    ids=[versions[0]["evidence_id"] for versions in data["ads"].values()]
    ids=list(dict.fromkeys(ids))
    manual_key, _, _ = research.reserve(output,"fixture","creative","manual",{"target":"https://example.org/","observation_id":"demo-copy-analysis"})
    research.finish(output, manual_key, "ok", 0, evidence_ids=ids)
    analysis={"coverage":[{"competitor":"fixture","module":"ads","status":"observed","detail":"Две фиктивные страницы: 3 Ad ID, 1 повтор, 2 товарные карточки; cursor закончился. Полнота оригинальной Meta не проверялась.","evidence_ids":ids},{"competitor":"fixture","module":"creative","status":"partial","detail":"Разобраны тексты трёх учебных объявлений и названия карточек; файлы изображения/видео не загружались и визуально не проверялись.","evidence_ids":ids}],
      "findings":[{"competitor":"fixture","title":"Объяснение состава и срока","ad_ids":["20001"],"observation":"В объявлении 20001 сказано: «Состав набора и доставка завтра — до оформления заказа». CTA — «Подробнее», ссылка ведёт на /gifts. В учебном API активный статус и платформы Facebook/Instagram; это не проверка фактических размещений.","interpretation":"Сообщение может отвечать покупателю, которому нужно быстро понять, успеет ли подарок к нужной дате. Обещание самого конкурента о сроке не проверялось заказом.","business_meaning":"Нашей лавке имеет смысл объяснять собственные подтверждённые сроки и состав до перехода к заказу: это соответствует вопросу из брифа.","evidence_ids":[ids[0]]},{"competitor":"fixture","title":"Выбор по получателю подарка","ad_ids":["20002","20003"],"observation":"Объявление 20002 содержит карточки «Набор коллеге» и «Набор семье». Это один Ad ID с двумя товарными карточками. Объявление 20003 предлагает написать для помощи с выбором; файл видео не просмотрен.","interpretation":"Повод и получатель подарка могут быть понятнее товарной классификации. Можно предположить потребность в помощи с выбором; фактический таргетинг и осознанность аудитории неизвестны.","business_meaning":"Для нашего предложения стоит сравнить объяснение по составу и по получателю подарка, не приписывая чужим объявлениям измеренную эффективность.","evidence_ids":ids}],
      "hypotheses":[{"competitor":"fixture","title":"Объяснить состав и собственные сроки до заказа","priority":1,"why_for_business":"Лавка продаёт наборы, а исследование посвящено ясности состава и доставки.","test":"В собственном объявлении показать проверенные состав и срок; сравнить долю содержательных обращений с сопоставимым текущим сообщением. Исходные показатели собрать отдельно.","evidence_ids":[ids[0]]},{"competitor":"fixture","title":"Проверить подбор подарка по получателю","priority":2,"why_for_business":"Покупатель выбирает подарок под конкретную ситуацию; карточки дают повод проверить язык выбора.","test":"Показать собственные наборы для коллеги и семьи в небольшой проверке; оценить вопросы и качество обращений. Результат заранее неизвестен.","evidence_ids":ids}],
      "limitations":["Все компании и Ad ID учебные. Оригинальная Meta Ads Library не открывалась; 100% совпадения с Meta не заявляется.","Полнота пагинации установлена только для фиктивного API, не для реального рынка.","Визуальные приёмы, звук, мелкий текст и реальное качество медиа не проверялись. DPA cards не доказывают нативную карусель.","Посадочные/форма/почта/Telegram не входили в этот план; дальнейший путь неизвестен."]}
    generated=report.build(output,analysis)
    core.verify_report(output,generated)
    public=output/"REPORT.md"
    public.write_text(generated.read_text().replace("../../evidence/","evidence/").replace("`.recon/research/`","`raw/`").replace("`.recon/evidence/`","`evidence/`"),encoding="utf-8")
    for ev in core.read_json(core.confined(output,"evidence/index.json")).values():
        destination=output/ev["path"];destination.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(core.confined(output,ev["path"]),destination)
    shutil.copytree(core.confined(output,"research/raw"),output/"raw")
    core.write_json(output/"collected-ads.json",data)
    core.write_json(output/"analysis.json",analysis)
    core.write_json(output/"proof.json",{"fixture_only":True,"preapproval_blocked":blocked,"unique_ad_ids":3,"card_records":2,"duplicate_occurrences":1,"api_pages":2,"pagination_complete":True,"simulated_credits":2,"real_paid_calls":0,"real_credits":0,"report_verified":True})
    (output/"SCENARIO.md").write_text('''# Полный учебный сценарий

Все компании и события ниже вымышлены. Это проверка локального исполнения, а не исследование реальных конкурентов.

1. Бриф: «Учебная лавка» продаёт подарочные наборы; вопрос — как объяснять состав и сроки доставки. Изучаем UZ на дату запуска.
2. Предварительный отбор: «Лавка Пример» — прямой конкурент по предложению/географии. «Пример Wholesale» исключён: опт для другого покупателя. «Пример Global» исключён: иной регион и неподтверждённая идентичность. Реальный поиск не выполнялся.
3. Adaptive: реклама одного конкурента и выборочный разбор сообщений. Воронка и социальные сети не нужны для этого брифа. План и предел объёма: [PROPOSAL.md](PROPOSAL.md), [JSON](proposed-plan.json).
4. Попытка сбора до утверждения действительно блокируется до вызова transport. Затем фиксируется **смоделированное**, а не реальное решение человека: [simulated-decision.json](simulated-decision.json).
5. Фиктивный API возвращает две страницы: 3 уникальных Ad ID, 1 повтор, 2 DPA-карточки. 2 имитированных кредита, 0 реальных запросов/расходов. Ответы сохранены побайтно в raw/; cards не превращаются в новые объявления.
6. Анализ различает увиденный текст, предполагаемую потребность и две гипотезы для лавки. Медиа не просматривались — это ограничение указано в отчёте.
7. Готов один самостоятельный [REPORT.md](REPORT.md). [proof.json](proof.json) подтверждает локальные проверки. При повторном запуске выберите новую пустую папку; существующий проект не сбрасывается.
''',encoding="utf-8")
    return {"report":str(public),"proof":str(output/"proof.json"),"live_calls":0}

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--output",required=True);args=parser.parse_args()
    print(json.dumps(run(args.output),ensure_ascii=False,indent=2))
