#!/usr/bin/env python3
"""Карусель Instagram для konkurent-agent: 7 слайдов 1080×1350 в дизайн-системе SMR.

Пишет slide-NN.html рядом и рендерит их через render_visual.mjs в ../final/.
Тексты — только из утверждённой статьи (draft.md), без новых фактов.

    python3 build.py --web "<smr-web>" [--render]
"""
import argparse
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
RENDER = Path.home() / ".claude/skills/smr-journal/scripts/render_visual.mjs"
TOTAL = 7

CSS = """
:root{--bg:#0A0A0A;--surface:#111111;--ink:#FAFAFA;--muted:#A0A0A0;--soft:#DEDEDE;
--line:#262626;--accent:#9E2E31;--accent-b:#C14649}
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:1080px;height:1350px;background:var(--bg);color:var(--ink)}
body{position:relative;padding:72px;font-family:Inter,sans-serif;overflow:hidden}
.top,.bottom{position:absolute;left:72px;right:72px;display:flex;justify-content:space-between;
 font:400 22px/1 "Geist Mono",monospace;letter-spacing:.12em;text-transform:uppercase;color:var(--muted)}
.top{top:72px;z-index:5}.bottom{bottom:72px;z-index:5}
.top b{color:var(--accent-b);font-weight:400}
.bottom .next{color:var(--ink);letter-spacing:0}
.content{position:absolute;left:72px;right:72px;top:180px;bottom:180px;display:flex;flex-direction:column}
.kicker{font:400 22px "Geist Mono",monospace;letter-spacing:.14em;text-transform:uppercase;color:var(--accent-b)}
.kicker::before{content:"";display:block;width:72px;height:4px;background:var(--accent);margin-bottom:24px}
h1{font:800 76px/1.12 Unbounded,sans-serif;letter-spacing:-.03em}
h2{font:700 56px/1.15 Unbounded,sans-serif;letter-spacing:-.025em;margin-top:28px}
p{font:400 38px/1.42 Inter,sans-serif;color:var(--soft)}
p+p{margin-top:32px}
.oct{width:22px;height:22px;background:var(--accent);flex:none;
 clip-path:polygon(30% 0,70% 0,100% 30%,100% 70%,70% 100%,30% 100%,0 70%,0 30%)}
"""

def page(n, body, next_label="листай →"):
    body = body  # slide-scoped classes: s1…s7
    bottom_right = f'<span class="next">{next_label}</span>' if next_label else '<span></span>'
    return f"""<!doctype html><html lang="ru"><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Unbounded:wght@400;600;700;800&family=Inter:wght@400;600&display=block" rel="stylesheet">
<script>document.fonts&&["400 16px Unbounded","800 76px Unbounded","700 56px Unbounded","600 34px Unbounded","400 38px Inter","600 40px Inter"].forEach(f=>document.fonts.load(f))</script>
<style>{CSS}</style></head><body>
<div class="top"><span><b>SMR</b> / Журнал</span><span>{n:02d} / {TOTAL:02d}</span></div>
<div class="s{n}" style="position:absolute;inset:0">{body}</div>
<div class="bottom"><span>ai.bysmr.uz</span>{bottom_right}</div>
</body></html>"""

slides = []

# 01 — обложка: одобренная обложка статьи + заголовок
slides.append(page(1, """
<style>
.art{position:absolute;left:0;right:0;top:0;height:820px;
 background:url('cover-v2.webp') 72% center/cover no-repeat}
.art::after{content:"";position:absolute;inset:0;
 background:linear-gradient(180deg,rgba(10,10,10,.92) 0%,rgba(10,10,10,.35) 14%,rgba(10,10,10,0) 26%,rgba(10,10,10,0) 55%,#0A0A0A 100%)}
.top{z-index:2}
.cover{position:absolute;left:72px;right:72px;bottom:170px}
.cover h1{margin-top:28px}
</style>
<div class="art"></div>
<div class="cover"><div class="kicker">AI · Конкуренты</div>
<h1>Я собрал AI-агента, который за день изучает конкурентов</h1></div>
"""))

# 02 — цифры
slides.append(page(2, """
<style>
.nums{margin-top:8px}
.num{display:flex;align-items:center;gap:32px;padding:34px 0;border-bottom:1px solid var(--line)}
.num:first-child{padding-top:0}
.num b{font:800 132px/1 Unbounded,sans-serif;letter-spacing:-.04em;min-width:470px;white-space:nowrap}
.num b i{display:inline-block;width:.3em}
.num span{font:400 36px/1.3 Inter,sans-serif;color:var(--soft)}
.punch{margin-top:auto;display:flex;align-items:center;gap:22px;font:600 40px/1.3 Inter,sans-serif;position:relative;z-index:2}
.iris2{position:absolute;width:760px;height:760px;right:-250px;bottom:-230px;
 background:url('eye-iris.png') center/contain no-repeat;opacity:.55;transform:rotate(-12deg)}
.iris2::after{content:"";position:absolute;inset:0;background:radial-gradient(circle at 30% 20%,rgba(10,10,10,.0),rgba(10,10,10,.35))}
.content,.top,.bottom{z-index:2}
</style>
<div class="iris2"></div>
<div class="content">
<div class="nums">
<div class="num"><b>548</b><span>рекламных объявлений</span></div>
<div class="num"><b>1<i></i>825</b><span>публикаций в инсте за май–октябрь</span></div>
<div class="num"><b>1<i></i>476</b><span>комментариев</span></div>
</div>
<div class="punch"><i class="oct"></i>Один рабочий день. Да, ужас.</div>
</div>
"""))

# 03 — зачем
slides.append(page(3, """
<style>
.strip3{position:absolute;left:0;right:0;bottom:150px;height:300px;
 background:url('cover-v2.webp') 80% 42%/1500px auto no-repeat;
 clip-path:polygon(0 14%,7% 8%,15% 13%,26% 5%,38% 11%,52% 4%,63% 12%,77% 6%,88% 13%,100% 7%,100% 92%,90% 86%,78% 95%,64% 88%,50% 96%,37% 87%,24% 94%,11% 86%,0 93%)}
.strip3::after{content:"";position:absolute;inset:0;background:linear-gradient(90deg,rgba(10,10,10,.15),rgba(10,10,10,.0) 40%,rgba(10,10,10,.6))}
.s3 .content{bottom:480px}
.s3 .content>div[style]{margin-top:48px!important}
</style>
<div class="strip3"></div>
<div class="content">
<div class="kicker">Зачем мне свой агент</div>
<h2>Я таргетолог. Перед рекламой мне нужно понять рынок</h2>
<div style="margin-top:auto">
<p>Что делают конкуренты, что снимают, какие сейчас тренды и на кого вообще целиться.</p>
<p>Без этого стратегия строится на ощущениях. А ощущения - так себе аргумент, когда речь про бюджет клиента.</p>
</div>
</div>
"""))

# 04 — шесть этапов с остановками
steps = ["План", "Наш бренд и аудитория", "Выбор конкурентов", "Реклама", "Инста и покупатели", "Итоговый отчёт"]
rows = []
for i, name in enumerate(steps, 1):
    rows.append(f'<div class="st{" fin" if i == 6 else ""}"><span>{i:02d}</span><b>{name}</b></div>')
    if i < 6:
        rows.append('<div class="stop"><i class="oct"></i><em>моё «ок»</em></div>')
slides.append(page(4, """
<style>
.st{display:flex;align-items:center;gap:28px;height:84px;padding:0 32px;background:var(--surface);
 border:1px solid var(--line);border-radius:14px}
.st.fin{border-color:var(--accent)}
.st span{font:500 24px "Geist Mono",monospace;color:var(--accent-b);letter-spacing:.06em}
.st b{font:600 34px/1 Unbounded,sans-serif;letter-spacing:-.01em}
.stop{position:relative;height:40px;display:flex;align-items:center;padding-left:61px;gap:20px}
.stop::before{content:"";position:absolute;left:71px;top:0;bottom:0;width:2px;background:var(--accent)}
.stop .oct{position:relative;width:20px;height:20px}
.stop em{font:400 20px "Geist Mono",monospace;font-style:normal;color:var(--muted)}
.list{margin-top:36px}
.foot4{margin-top:auto;display:flex;align-items:center;gap:22px;font:600 34px/1.3 Inter,sans-serif;color:var(--ink)}
</style>
<div class="content">
<div class="kicker">Шесть этапов</div>
<div class="list">""" + "".join(rows) + """</div>
<p class="foot4"><i class="oct"></i>После каждого этапа - отчёт и стоп, пока я не скажу «ок»</p>
</div>
"""))

# 05 — стоп после каждого этапа
slides.append(page(5, """
<style>
.stop5{position:absolute;width:400px;height:400px;right:-40px;top:420px;background:var(--accent);
 clip-path:polygon(30% 0,70% 0,100% 30%,100% 70%,70% 100%,30% 100%,0 70%,0 30%);
 display:flex;align-items:center;padding-left:62px;font:800 112px/1 Unbounded,sans-serif;letter-spacing:-.04em;color:#fff}
.s5 .content>div[style]{position:relative;z-index:2}
.s5 h2{max-width:720px}
</style>
<div class="stop5">ок?</div>
<div class="content">
<div class="kicker">Главное в нём не объём</div>
<h2>Он не делает ни шага без&nbsp;меня</h2>
<div style="margin-top:auto">
<p>После каждого этапа агент пишет отчёт и останавливается. Дальше не пойдёт, пока я не скажу «ок, принимаю».</p>
<p>Перепрыгнуть этап тоже нельзя - это зашито в сам скилл, а не держится на честном слове модели.</p>
</div>
</div>
"""))

# 06 — нет доказательства - нет вывода
chain = ["что увидел", "где именно", "как я это понимаю", "какое может быть другое объяснение",
         "что это значит для нашего бизнеса", "насколько уверен"]
chain_html = "".join(f'<li><span>{i:02d}</span>{c}</li>' for i, c in enumerate(chain, 1))
slides.append(page(6, """
<style>
ol{list-style:none;margin-top:44px;border-top:1px solid var(--line)}
li{display:flex;gap:28px;align-items:baseline;padding:20px 0;border-bottom:1px solid var(--line);
 font:400 34px/1.3 Inter,sans-serif;color:var(--soft)}
li span{font:500 22px "Geist Mono",monospace;color:var(--accent-b)}
.note{margin-top:auto;font:400 30px/1.4 Inter,sans-serif;color:var(--muted)}
.note b{color:var(--ink);font-weight:600}
</style>
<div class="content">
<div class="kicker">Правило</div>
<h2>Нет доказательства -<br>нет вывода</h2>
<ol>""" + chain_html + """</ol>
<p class="note">Нельзя написать <b>«конкурент снимает крутые видео»</b>, если ролики фактически не разобраны.</p>
</div>
"""))

# 07 — CTA
slides.append(page(7, """
<style>
.cta{margin-top:auto}
.cta .site{font:800 84px/1 Unbounded,sans-serif;letter-spacing:-.03em;margin-top:28px}
.cta .hint{margin-top:28px;font:400 26px "Geist Mono",monospace;color:var(--muted);letter-spacing:.04em}
</style>
<style>
.eye7{position:absolute;width:700px;height:700px;right:-210px;top:560px}
.eye7 .shell{position:absolute;inset:0;background:url('eye-shell.png') center/contain no-repeat;opacity:.9}
.eye7 .iris{position:absolute;width:256px;height:256px;left:256px;top:229px;background:url('eye-iris.png') center/contain no-repeat}
.s7 .cta{position:relative;z-index:2}
</style>
<div class="eye7"><div class="iris"></div><div class="shell"></div></div>
<div class="content">
<div class="kicker">Полный разбор</div>
<h2>Как агент «смотрит» ролики, что ему нельзя без меня и что дало реальное исследование</h2>
<div class="cta">
<div class="site">ai.bysmr.uz</div>
<div class="hint">ссылка в шапке профиля</div>
</div>
</div>
""", next_label=None))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--web", required=True)
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args()
    out_dir = HERE.parent / "final"
    out_dir.mkdir(exist_ok=True)
    for i, html in enumerate(slides, 1):
        src = HERE / f"slide-{i:02d}.html"
        src.write_text(html, encoding="utf-8")
        if args.render:
            res = subprocess.run(
                ["node", str(RENDER), "--web", args.web, "--in", str(src),
                 "--out", str(out_dir / f"slide-{i:02d}.webp"), "--width", "1080", "--height", "1350",
                 "--quality", "0.95"],
                capture_output=True, text=True)
            data = json.loads(res.stdout or '{"ok":false}')
            fonts = all(f["loaded"] for f in data.get("fonts", []))
            print(i, data.get("ok"), data.get("bytes"), "fonts ok" if fonts else data)


if __name__ == "__main__":
    main()
