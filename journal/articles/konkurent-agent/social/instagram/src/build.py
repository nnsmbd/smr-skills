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

# 02 — цифры: стена из 548 меток, агент проходит по ней
def ad_wall():
    cols, step_x, step_y, w, h = 55, 17.02, 27, 11, 19
    scan_row = 6
    marks = []
    for i in range(548):
        r, c = divmod(i, cols)
        x, y = round(c * step_x, 2), r * step_y
        if r < scan_row:
            fill = "#8A8A8A"
        elif r == scan_row and c <= 33:
            fill = "#C14649"
        else:
            fill = "#2A2A2A"
        marks.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="1.5" fill="{fill}"/>')
    y_scan = scan_row * step_y + h / 2
    x_head = round(33 * step_x + w + 6, 2)
    return (f'<svg width="936" height="290" viewBox="0 0 936 290" xmlns="http://www.w3.org/2000/svg">'
            f'<defs><filter id="print" x="-5%" y="-5%" width="110%" height="110%"><feTurbulence type="fractalNoise" baseFrequency=".85" numOctaves="2" seed="7" result="n"/><feDisplacementMap in="SourceGraphic" in2="n" scale="2.2"/></filter></defs><g filter="url(#print)">{"".join(marks)}'
            f'<line x1="0" y1="{y_scan}" x2="{x_head}" y2="{y_scan}" stroke="#9E2E31" stroke-width="2" opacity=".0"/>'
            f'<rect x="{x_head}" y="{scan_row*step_y-4}" width="3" height="27" fill="#FAFAFA"/></g></svg>')

slides.append(page(2, """
<style>
.num{display:flex;align-items:center;gap:32px;padding:26px 0;border-bottom:1px solid var(--line)}
.num:first-child{padding-top:0}
.num b{font:800 120px/1 Unbounded,sans-serif;letter-spacing:-.04em;min-width:440px;white-space:nowrap}
.num b i{display:inline-block;width:.3em}
.num span{font:400 34px/1.3 Inter,sans-serif;color:var(--soft)}
.wall{margin-top:44px}
.wall .cap{display:flex;justify-content:space-between;margin-bottom:18px;font:400 20px "Geist Mono",monospace;
 letter-spacing:.08em;text-transform:uppercase;color:var(--muted)}
.wall .cap b{color:var(--accent-b);font-weight:400}
.punch{margin-top:auto;display:flex;align-items:center;gap:22px;font:600 40px/1.3 Inter,sans-serif}
</style>
<div class="content">
<div class="nums">
<div class="num"><b>548</b><span>рекламных объявлений</span></div>
<div class="num"><b>1<i></i>825</b><span>публикаций в инсте за май–октябрь</span></div>
<div class="num"><b>1<i></i>476</b><span>комментариев</span></div>
</div>
<div class="wall"><div class="cap"><span>548 объявлений - 548 меток</span><b>разбор идёт</b></div>""" + ad_wall() + """</div>
<div class="punch"><i class="oct"></i>Один рабочий день. Да, ужас.</div>
</div>
"""))

# 03 — зачем: рынок как лента карточек, прицел таргетолога на одной
def market_field():
    cards = []
    w, h, gx = 118, 136, 18
    target = (1, 4)
    for r in range(2):
        for c in range(7):
            x = c * (w + gx)
            y = r * (h + 22) + (14 if c % 2 else 0)
            hot = (r, c) == target
            stroke = "#C14649" if hot else "#262626"
            img = "url(#dots-hot)" if hot else "url(#dots)"
            cards.append(
                f'<g transform="translate({x},{y})">'
                f'<rect width="{w}" height="{h}" rx="10" fill="#111111" stroke="{stroke}" stroke-width="{2 if hot else 1.5}"/>'
                f'<rect x="10" y="10" width="{w-20}" height="78" rx="5" fill="{img}"/>'
                f'<rect x="10" y="100" width="{w-34}" height="7" rx="3.5" fill="{"#DEDEDE" if hot else "#3A3A3A"}"/>'
                f'<rect x="10" y="114" width="{w-60}" height="7" rx="3.5" fill="#2A2A2A"/></g>')
    tx = target[1] * (w + gx) + w / 2
    ty = target[0] * (h + 22) + h / 2
    reticle = (
        f'<g transform="translate({tx},{ty})" fill="none" stroke="#C14649" stroke-width="3">'
        f'<circle r="90"/><circle r="56" stroke-width="1.5" opacity=".7"/>'
        f'<line x1="-118" y1="0" x2="-66" y2="0"/><line x1="66" y1="0" x2="118" y2="0"/>'
        f'<line x1="0" y1="-118" x2="0" y2="-66"/><line x1="0" y1="66" x2="0" y2="118"/></g>')
    return (
        '<svg width="936" height="352" viewBox="-10 -10 956 352" xmlns="http://www.w3.org/2000/svg"><defs><filter id="print" x="-5%" y="-5%" width="110%" height="110%"><feTurbulence type="fractalNoise" baseFrequency=".85" numOctaves="2" seed="7" result="n"/><feDisplacementMap in="SourceGraphic" in2="n" scale="2.2"/></filter>'
        '<pattern id="dots" width="7" height="7" patternUnits="userSpaceOnUse"><circle cx="3.5" cy="3.5" r="1.6" fill="#3A3A3A"/></pattern>'
        '<pattern id="dots-hot" width="7" height="7" patternUnits="userSpaceOnUse"><rect width="7" height="7" fill="#2a1213"/><circle cx="3.5" cy="3.5" r="2.2" fill="#9E2E31"/></pattern>'
        '</defs><g filter="url(#print)">' + "".join(cards) + reticle + '</g></svg>')

slides.append(page(3, """
<style>
.s3 p{font-size:36px}
.field{margin-top:auto}
</style>
<div class="content">
<div class="kicker">Зачем мне свой агент</div>
<h2>Я таргетолог. Перед рекламой мне нужно понять рынок</h2>
<div style="margin-top:40px">
<p>Что делают конкуренты, что снимают, какие сейчас тренды и на кого вообще целиться.</p>
<p>Без этого стратегия строится на ощущениях. А ощущения - так себе аргумент, когда речь про бюджет клиента.</p>
</div>
<div class="field">""" + market_field() + """</div>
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

# 05 — стоп: агент прошёл три этапа и стоит у шлагбаума перед четвёртым
def stage_track():
    xs = [26 + i * 176.8 for i in range(6)]
    y = 196
    parts = []
    gate_x = xs[3] - 70
    parts.append(f'<line x1="{xs[0]}" y1="{y}" x2="{gate_x}" y2="{y}" stroke="#DEDEDE" stroke-width="4"/>')
    parts.append(f'<line x1="{gate_x}" y1="{y}" x2="{xs[5]}" y2="{y}" stroke="#3A3A3A" stroke-width="4" stroke-dasharray="2 14" stroke-linecap="round"/>')
    for i, x in enumerate(xs):
        done = i < 3
        parts.append(f'<circle cx="{x}" cy="{y}" r="19" fill="{"#DEDEDE" if done else "#0A0A0A"}" stroke="{"#DEDEDE" if done else "#3A3A3A"}" stroke-width="4"/>')
        parts.append(f'<text x="{x}" y="{y+66}" text-anchor="middle" font-family="Geist Mono" font-size="24" fill="{"#A0A0A0" if done else "#5A5A5A"}">0{i+1}</text>')
    # the report the agent handed over after stage 03
    dx = xs[2] - 36
    parts.append(f'<g transform="translate({dx},{y-150})"><rect width="72" height="92" rx="5" fill="#FAFAFA"/>'
                 '<rect x="13" y="18" width="46" height="6" fill="#0A0A0A"/><rect x="13" y="34" width="36" height="6" fill="#0A0A0A"/>'
                 '<rect x="13" y="50" width="42" height="6" fill="#0A0A0A"/><rect x="13" y="66" width="26" height="6" fill="#9E2E31"/></g>')
    parts.append(f'<line x1="{xs[2]}" y1="{y-58}" x2="{xs[2]}" y2="{y-22}" stroke="#DEDEDE" stroke-width="2" stroke-dasharray="3 5"/>')
    parts.append(f'<text x="{xs[2]}" y="{y-166}" text-anchor="middle" font-family="Geist Mono" font-size="22" fill="#A0A0A0">отчёт</text>')
    # the gate: post, brand stop marker, closed bar across the track
    oct_ = "M-14,-34 L14,-34 L34,-14 L34,14 L14,34 L-14,34 L-34,14 L-34,-14 Z"
    parts.append(f'<line x1="{gate_x}" y1="{y-120}" x2="{gate_x}" y2="{y+40}" stroke="#9E2E31" stroke-width="7"/>')
    parts.append(f'<path d="{oct_}" transform="translate({gate_x},{y-128})" fill="#9E2E31"/>')
    parts.append(f'<text x="{gate_x+52}" y="{y-120}" font-family="Geist Mono" font-size="24" fill="#C14649">ждёт моё «ок»</text>')
    return ('<svg width="936" height="280" viewBox="0 0 936 280" xmlns="http://www.w3.org/2000/svg"><defs><filter id="print" x="-5%" y="-5%" width="110%" height="110%"><feTurbulence type="fractalNoise" baseFrequency=".85" numOctaves="2" seed="7" result="n"/><feDisplacementMap in="SourceGraphic" in2="n" scale="2.2"/></filter></defs>'
            '<g filter="url(#print)">' + "".join(parts) + '</g></svg>')

slides.append(page(5, """
<style>.track{margin-top:56px}.s5 .after{margin-top:auto}</style>
<div class="content">
<div class="kicker">Главное в нём не объём</div>
<h2>Он не делает ни шага без&nbsp;меня</h2>
<div class="track">""" + stage_track() + """</div>
<div class="after">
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
