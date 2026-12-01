#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tekst_rolika.py - текст чужого ролика по ссылке.

Берёт ссылку (YouTube, TikTok, VK, Rutube, Дзен и всё, что понимает yt-dlp)
и достаёт то, что в ролике говорят:

1. субтитры площадки: ручные или автоматические, русские или английские;
2. если субтитров нет, а в системе есть программа расшифровки речи
   (whisper, mlx_whisper или whisper-ctranslate2), скачивает звук и
   расшифровывает;
3. если нет ни того, ни другого - честно говорит, что текста нет, и просит
   прислать его вручную.

Заодно сохраняет, что известно о ролике: автор, просмотры, длина, дата. По
ним видно, залетел ли он (просмотры против подписчиков автора).

Запуск:
  python3 tekst_rolika.py "https://…" --out roliki/2026-10-01-tema/donor.md

Нужен yt-dlp (brew install yt-dlp или pip install yt-dlp). Код выхода:
0 - текст есть, 2 - текста нет (нужен ручной ввод), 3 - ошибка.
"""
import sys
import os
import re
import json
import glob
import shutil
import argparse
import subprocess
import tempfile


def run(cmd, timeout=300):
    try:
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
        return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")
    except Exception as e:
        return 1, "", str(e)


def vtt_to_text(path):
    lines = []
    for l in open(path, encoding="utf-8", errors="replace"):
        l = l.strip()
        if not l or l.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")) or "-->" in l or re.match(r"^\d+$", l):
            continue
        l = re.sub(r"<[^>]+>", "", l).strip()
        if l and (not lines or lines[-1] != l):
            lines.append(l)
    # автосубтитры повторяют хвост предыдущей строки - склеиваем без повторов
    text = " ".join(lines)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def pick_sub(files):
    def score(f):
        n = os.path.basename(f).lower()
        s = 0
        if ".ru" in n:
            s += 10
        if ".en" in n:
            s += 5
        if "orig" in n:
            s += 1
        return -s
    return sorted(files, key=score)[0] if files else None


def main():
    ap = argparse.ArgumentParser(description="Текст ролика по ссылке")
    ap.add_argument("url")
    ap.add_argument("--out", required=True, help="куда сохранить текст (.md)")
    args = ap.parse_args()

    ytdlp = shutil.which("yt-dlp")
    if not ytdlp:
        print("нет yt-dlp: поставь (brew install yt-dlp или pip install yt-dlp) или пришли текст ролика вручную")
        sys.exit(2)

    info = {}
    code, out, err = run([ytdlp, "-J", "--no-warnings", args.url], timeout=120)
    if code == 0:
        try:
            j = json.loads(out)
            info = {k: j.get(k) for k in ("title", "uploader", "channel", "view_count", "like_count",
                                          "comment_count", "duration", "upload_date", "channel_follower_count",
                                          "webpage_url")}
        except Exception:
            info = {}

    text, source = None, None
    with tempfile.TemporaryDirectory() as td:
        run([ytdlp, "--skip-download", "--write-subs", "--write-auto-subs", "--sub-langs", "ru.*,en.*,ru,en",
             "--sub-format", "vtt/best", "--convert-subs", "vtt", "--no-warnings",
             "-o", os.path.join(td, "r.%(ext)s"), args.url], timeout=180)
        sub = pick_sub(glob.glob(os.path.join(td, "*.vtt")))
        if sub:
            t = vtt_to_text(sub)
            if len(t) > 40:
                text, source = t, "субтитры площадки (%s)" % os.path.basename(sub)
        if not text:
            whisper = None
            for name in ("whisper", "mlx_whisper", "whisper-ctranslate2"):
                if shutil.which(name):
                    whisper = name
                    break
            if whisper:
                run([ytdlp, "-x", "--audio-format", "mp3", "--no-warnings", "-o",
                     os.path.join(td, "a.%(ext)s"), args.url], timeout=300)
                audio = glob.glob(os.path.join(td, "a.*"))
                if audio:
                    run([whisper, audio[0], "--output_format", "txt", "--output_dir", td], timeout=1800)
                    txts = [f for f in glob.glob(os.path.join(td, "*.txt"))]
                    if txts:
                        t = open(txts[0], encoding="utf-8", errors="replace").read().strip()
                        if len(t) > 40:
                            text, source = re.sub(r"\s+", " ", t), "расшифровка речи (%s)" % whisper

    d = os.path.dirname(os.path.expanduser(args.out))
    if d:
        os.makedirs(d, exist_ok=True)
    head = ["# Ролик-донор", "", "Ссылка: %s" % args.url]
    labels = [("uploader", "Автор"), ("channel_follower_count", "Подписчиков у автора"), ("view_count", "Просмотров"),
              ("like_count", "Лайков"), ("comment_count", "Комментариев"), ("duration", "Длина, сек"),
              ("upload_date", "Дата"), ("title", "Подпись")]
    for k, label in labels:
        if info.get(k) not in (None, ""):
            head.append("%s: %s" % (label, info[k]))
    if text:
        head += ["Откуда текст: %s" % source, "", "## Что говорят в ролике", "", text, ""]
        with open(os.path.expanduser(args.out), "w", encoding="utf-8") as f:
            f.write("\n".join(head))
        print("Текст ролика сохранён: %s (%s, %d знаков)" % (args.out, source, len(text)))
        if info.get("view_count") and info.get("channel_follower_count"):
            print("Просмотры к подписчикам: ×%.1f" % (info["view_count"] / max(1, info["channel_follower_count"])))
        sys.exit(0)
    head += ["", "Текста нет: у ролика нет субтитров, а программы расшифровки речи в системе нет."]
    with open(os.path.expanduser(args.out), "w", encoding="utf-8") as f:
        f.write("\n".join(head) + "\n")
    print("Текста нет: субтитров у ролика нет, программы расшифровки речи (whisper) нет. "
          "Попроси автора прислать текст ролика или видеофайл.")
    sys.exit(2)


if __name__ == "__main__":
    main()
