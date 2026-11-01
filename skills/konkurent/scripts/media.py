"""Download one approved observed creative asset; verify bytes, sample frames, optionally transcribe locally."""
from __future__ import annotations
import argparse
import hashlib
import json
import io
import os
import subprocess
import shutil
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, build_opener
from ads import NoRedirect
from core import confined, evidence, read_json, slug, write_json
import research

KEYS = {"original_image_url", "resized_image_url", "image_url", "video_sd_url", "video_hd_url", "video_preview_image_url", "video_url", "display_url", "thumbnail_src", "link", "img", "src"}

def urls(value):
    found = set()
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "url" and any(k in value for k in ("width", "height")) and isinstance(item, str): found.add(item)
            elif key in KEYS and isinstance(item, str): found.add(item)
            else: found.update(urls(item))
    elif isinstance(value, list):
        for item in value: found.update(urls(item))
    return found

def file_type(data):
    if data.startswith(b'\xff\xd8\xff'): return "jpg"
    if data.startswith(b'\x89PNG\r\n\x1a\n'): return "png"
    if len(data)>12 and data[4:8] == b'ftyp': return "mp4"
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP': return "webp"
    raise ValueError("Media URL returned unsupported/non-media bytes")

def expired(url, at=None):
    """Signed Meta/Instagram CDN links carry a hex expiry (oe=); an expired link would fail, not prove a missing asset."""
    value = parse_qs(urlparse(url).query).get("oe", [None])[0]
    try: return value is not None and int(value, 16) < (at or time.time())
    except ValueError: return False

def download(project, competitor, country, ad_id, url, live=False, transport=None, source="ads"):
    record, c, spec = research.scope(project, competitor, "creative", "media")
    if country not in record["plan"]["geo"]: raise ValueError("Unapproved media GEO context")
    if live and record["plan"].get("fixture_only"): raise ValueError("No live calls in fixture-only project")
    if transport and not record["plan"].get("fixture_only"): raise ValueError("Fixtures require an isolated fixture project")
    original = verified_origin(project, competitor, country, ad_id, url, source)
    role = infer_role(original, url)
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.username or parsed.password or parsed.port not in (None,443) or parsed.hostname not in spec.get("media_hosts", []):
        raise ValueError("Approve the exact public CDN hostname in creative.media_hosts first")
    limit = spec.get("max_bytes", 200_000_000)
    if not isinstance(limit,int) or not 1 <= limit <= 500_000_000: raise ValueError("Choose a 1–500 MB media ceiling")
    if expired(url): raise ValueError("Signed CDN link has expired; download media right after collection, or record the asset as unavailable")
    if not live and transport is None: return {"dry_run":True,"ad_id":ad_id,"max_bytes":limit,"network_called":False}
    key, receipt, fresh = research.reserve(project,competitor,"creative","media",{"origin":source,"ad_id":str(ad_id),"country":country,"url_sha256":hashlib.sha256(url.encode()).hexdigest()})
    if not fresh:
        if receipt["status"] != "ok": raise ValueError("Media already attempted; no automatic retry")
        target=confined(project,receipt["media_path"])
        if hashlib.sha256(target.read_bytes()).hexdigest()!=receipt["sha256"]: raise ValueError("Saved media changed")
        return receipt
    try:
        if transport: data = transport(url,limit)
        else:
            with build_opener(NoRedirect()).open(Request(url,headers={"Accept":"image/*,video/*"}),timeout=45) as response:
                data=response.read(limit+1)
        if len(data)>limit: raise ValueError("Media size ceiling reached")
        extension=file_type(data)
        target=confined(project,f"research/media/{key}.{extension}")
        target.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        target.write_bytes(data);target.chmod(0o600)
        ev=evidence(project,data,"media",url,"Selected creative asset; magic bytes checked; full decoder/visual review still required")
        inspection=inspect_asset(project,target,key,spec,role)
        receipt=research.finish(project,key,"ok",0,origin=source,asset_id=str(ad_id),inspection=inspection,media_path=str(target.relative_to(confined(project,"."))),sha256=hashlib.sha256(data).hexdigest(),bytes=len(data),file_type=extension,evidence_id=ev["id"],decoder_verified=inspection["decoder_verified"],visual_review_verified=False)
        return receipt
    except Exception as exc:
        detail=str(exc)[:200]
        research.finish(project,key,"error",0,error_type=type(exc).__name__,error_detail=detail)
        raise ValueError(f"Media check failed: {type(exc).__name__}: {detail}; receipt {key[:12]}. No automatic retry") from None

def verified_origin(project, competitor, country, asset_id, url, source):
    from core import verify_evidence
    record = research.current(project)
    if source == "ads":
        data = read_json(confined(project, f"research/ads/{record['plan']['id']}-{slug(competitor)}-{country}.json"))
        versions = data["ads"].get(str(asset_id), [])
        from ads import rows
        for version in versions:
            ref = verify_evidence(project, version["evidence_id"])
            payload = json.loads(confined(project, ref["path"]).read_bytes())
            for original in rows("company_ads", payload):
                if str(original.get("ad_archive_id", original.get("adArchiveID", ""))) == str(asset_id) and url in urls(original.get("snapshot", {})):
                    return original
    elif source == "instagram":
        import instagram
        for row in instagram.approved_rows(project, record, competitor):
            operation = row["request"]["operation"]
            if operation not in {"profile", "posts", "reels", "details"}: continue
            payload = instagram.cached_payload(project, row)
            if operation == "details":
                if instagram.public_post_url(row["request"]["params"]["post_url"]) != str(asset_id): continue
                originals = [instagram.unwrap(payload)]
            else: originals = [n for n in instagram.nodes(payload, operation) if instagram.shortcode(n) == str(asset_id)]
            for original in originals:
                if url in urls(original): return original
    else: raise ValueError("Unsupported media origin")
    raise ValueError("Media URL absent from this competitor/asset's verified original response")


def infer_role(original, url):
    def find(value, path="", parent_video=False):
        if isinstance(value, dict):
            video = parent_video or value.get("is_video") is True or value.get("media_type") == 2 or str(value.get("type", "")).lower() == "video" or value.get("snapshot", {}).get("display_format") == "VIDEO"
            for key, item in value.items():
                current = path + "." + str(key)
                if item == url:
                    poster = any(term in current.lower() for term in ("thumbnail", "preview", ".img")) or video and (key in {"display_url","original_image_url","resized_image_url"} or "image_versions" in current)
                    return "thumbnail_only" if poster else "full_media"
                result = find(item, current, video)
                if result: return result
        elif isinstance(value, list):
            for item in value:
                result = find(item, path, parent_video)
                if result: return result
        return None
    return find(original) or "metadata_only"


def selected_urls(post):
    """One usable rendition per carousel item; covers/resolution variants are not new assets."""
    chosen = set(); thumbnails = set()
    for item in post.get("media", []):
        node = item.get("data") or item
        kind = str(item.get("type", "")).lower()
        if kind == "thumbnail" or post.get("is_video") and kind == "image":
            thumbnails.update(urls(node)); continue
        if node.get("link"): chosen.add(node["link"]); continue
        if node.get("video_url"): chosen.add(node["video_url"]); continue
        versions = node.get("video_versions")
        if versions:
            chosen.add(max(versions,key=lambda v:v.get("width",0)*v.get("height",0))["url"]); continue
        if node.get("display_url"): chosen.add(node["display_url"]); continue
        versions = node.get("image_versions2", {}).get("candidates", [])
        if versions:
            chosen.add(max(versions,key=lambda v:v.get("width",0)*v.get("height",0))["url"]); continue
        chosen.update(urls(node))
    return chosen or thumbnails


def inspect_asset(project, path, key, spec, role):
    """Local decoder validation and bounded frame/audio extraction, never a vision claim."""
    base = {"decoder_verified": False, "media_state": "metadata_only", "visual_review_verified": False, "role": role, "frame_evidence_ids": [], "audio_state": "unavailable"}
    try:
        kind = file_type(path.read_bytes()[:32])
        if kind in {"jpg", "png", "webp"}:
            from PIL import Image
            with Image.open(path) as image:
                if image.width * image.height > 20_000_000: raise ValueError("Image dimensions exceed local ceiling")
                image.load()
                output = io.BytesIO(); image.convert("RGB").save(output, format="PNG")
                ev = evidence(project, output.getvalue(), "image", "", "Decoded selected image; content not yet visually reviewed")
                base.update(decoder_verified=True, media_state=role, kind="image", width=image.width, height=image.height, image_evidence_id=ev["id"])
        else:
            probe, ffmpeg = shutil.which("ffprobe"), shutil.which("ffmpeg")
            if not probe or not ffmpeg: raise ValueError("ffmpeg/ffprobe unavailable")
            meta = json.loads(subprocess.run([probe, "-v", "error", "-protocol_whitelist", "file,pipe", "-show_streams", "-show_format", "-of", "json", str(path)], capture_output=True, check=True, timeout=20).stdout)
            video = next(v for v in meta["streams"] if v.get("codec_type") == "video")
            duration = float(meta["format"].get("duration", video.get("duration", 0)))
            # Container duration can exceed the video stream (longer audio); seek inside the video stream.
            video_duration = float(video.get("duration") or duration)
            if not 0 < duration <= spec.get("max_video_seconds", 900) or video["width"] * video["height"] > 20_000_000:
                raise ValueError("Video duration/dimensions exceed approved local ceiling")
            subprocess.run([ffmpeg, "-v", "error", "-protocol_whitelist", "file,pipe", "-i", str(path), "-map", "0:v:0", "-f", "null", "-"], capture_output=True, check=True, timeout=60)
            folder = confined(project, "research/media/" + key + "-inspection")
            folder.mkdir(parents=True, exist_ok=True, mode=0o700)
            timestamps = frame_times(video_duration, spec.get("max_frames", DEFAULT_MAX_FRAMES))
            frames = []
            for i, timestamp in enumerate(timestamps):
                frame = folder / f"frame-{i}.png"
                subprocess.run([ffmpeg, "-v", "error", "-ss", str(timestamp), "-protocol_whitelist", "file,pipe", "-i", str(path), "-frames:v", "1", "-vf", "scale=640:-2", "-y", str(frame)], capture_output=True, check=True, timeout=20)
                if not frame.is_file(): raise ValueError("Frame was not produced at " + str(timestamp) + "s")
                frame.chmod(0o600)
                ev = evidence(project, frame.read_bytes(), "video_frame", "", "Video frame at " + str(timestamp) + "s; not yet visually reviewed")
                frames.append(ev["id"])
            if len(frames) > 3: base["sheet_evidence_id"] = contact_sheet(project, folder, timestamps)
            has_audio = any(v.get("codec_type") == "audio" for v in meta["streams"])
            if has_audio:
                audio = folder / "audio.wav"
                subprocess.run([ffmpeg, "-v", "error", "-protocol_whitelist", "file,pipe", "-i", str(path), "-vn", "-ac", "1", "-ar", "16000", "-y", str(audio)], capture_output=True, check=True, timeout=30)
                audio.chmod(0o600)
                base.update(audio_state="extracted_not_transcribed", audio_path=str(audio.relative_to(confined(project, "."))))
            base.update(decoder_verified=True, media_state=role, kind="video", duration_seconds=duration, width=video["width"], height=video["height"], frame_evidence_ids=frames, frame_timestamps=timestamps, full_video_decoded=True)
    except Exception as exc:
        base["inspection_error_type"] = type(exc).__name__
    return base


DEFAULT_MAX_FRAMES = 600  # by default the whole video is sampled every ~2 s; a plan may lower it only for a reason

def frame_times(duration, max_frames=DEFAULT_MAX_FRAMES):
    """Start, end and evenly spaced frames about two seconds apart (the whole video), up to max_frames."""
    end = max(0.0, round(duration - min(0.5, duration / 4), 3))
    count = max(3, min(max_frames, int(duration // 2) + 1))
    return sorted({round(end * i / (count - 1), 3) for i in range(count)})

def contact_sheet(project, folder, timestamps):
    """One labelled grid of every sampled frame, so the reviewer actually sees them all in one view."""
    from PIL import Image, ImageDraw
    frames = [Image.open(folder / f"frame-{i}.png").convert("RGB") for i in range(len(timestamps))]
    width = 240; height = max(int(f.height * width / f.width) for f in frames)
    columns = 6; rows = -(-len(frames) // columns)
    sheet = Image.new("RGB", (columns * width, rows * (height + 18)), "white")
    draw = ImageDraw.Draw(sheet)
    for i, (frame, timestamp) in enumerate(zip(frames, timestamps)):
        x, y = i % columns * width, i // columns * (height + 18)
        sheet.paste(frame.resize((width, int(frame.height * width / frame.width))), (x, y + 18))
        draw.text((x + 4, y + 2), f"{i}: {timestamp:.1f}s", fill="black")
    output = io.BytesIO(); sheet.save(output, format="PNG")
    (folder / "sheet.png").write_bytes(output.getvalue()); (folder / "sheet.png").chmod(0o600)
    return evidence(project, output.getvalue(), "video_frame", "", f"Contact sheet of {len(frames)} sampled frames; not yet visually reviewed")["id"]

def reviewed_frames(inspection, evidence_ids):
    """A review that opened the contact sheet covers each frame on it; otherwise every frame must be listed."""
    frames = inspection.get("frame_evidence_ids") or [inspection.get("image_evidence_id")]
    sheet = inspection.get("sheet_evidence_id")
    if set(evidence_ids) == set(frames) or sheet and set(evidence_ids) == {sheet}: return set(frames) | ({sheet} if sheet else set())
    raise ValueError("Review must account for every selected image/frame (or the contact sheet of all frames)")

def whisper_binary():
    return os.environ.get("KONKURENT_WHISPER_BIN") or shutil.which("whisper-cli") or shutil.which("whisper-cpp")

def transcribe(project, request_key, language, model=None):
    """Free local ASR (whisper.cpp) of the extracted WAV; the result is an approximate transcript, never proof of listening."""
    row = research.ledger(project)["requests"][request_key]
    record, _, _ = research.scope(project, row["competitor"], "creative", "media")
    if row["study"] != record["plan"]["id"] or row["status"] != "ok" or row["source"] != "media": raise ValueError("Unscoped media receipt")
    inspection = row.get("inspection", {})
    if inspection.get("audio_state") != "extracted_not_transcribed": raise ValueError("No extracted audio track to transcribe")
    if not language or not language.isalpha() or len(language) > 3: raise ValueError("Set the spoken language explicitly (e.g. uz, ru, en); auto-detection mislabels Uzbek")
    binary, model = whisper_binary(), model or os.environ.get("KONKURENT_WHISPER_MODEL")
    if not binary or not model or not Path(model).is_file(): raise ValueError("Local whisper.cpp binary and model file are required; no paid ASR is used")
    audio = confined(project, inspection["audio_path"])
    folder = audio.parent; base = folder / f"transcript-{language}"
    subprocess.run([binary, "-m", model, "-l", language, "-f", str(audio), "-otxt", "-of", str(base), "-np"], capture_output=True, check=True, timeout=600)
    text = (folder / f"transcript-{language}.txt").read_text(encoding="utf-8").strip()
    ev = evidence(project, text or "[пусто]", "text", "", f"Automatic local transcript ({Path(binary).name}, {Path(model).name}, language {language}); approximate, verify important words")
    saved = {"request_key": request_key, "competitor": row["competitor"], "study_id": record["plan"]["id"], "language": language, "engine": Path(binary).name, "model": Path(model).name, "evidence_id": ev["id"], "audio_sha256": hashlib.sha256(audio.read_bytes()).hexdigest(), "empty": not text, "status": "asr_approximate", "created_at": __import__("core").now()}
    write_json(confined(project, "research/media/transcripts/" + request_key + ".json"), saved)
    return saved

def verified_transcript(project, request_key):
    from core import verify_evidence
    row = research.ledger(project)["requests"][request_key]
    saved = read_json(confined(project, "research/media/transcripts/" + request_key + ".json"))
    if saved.get("study_id") != research.current(project)["plan"]["id"] or saved.get("competitor") != row.get("competitor"): raise ValueError("Transcript binding changed")
    audio = confined(project, row["inspection"]["audio_path"])
    if hashlib.sha256(audio.read_bytes()).hexdigest() != saved["audio_sha256"]: raise ValueError("Transcribed audio changed")
    verify_evidence(project, saved["evidence_id"])
    return saved

def review(project, request_key, observation):
    """Record the agent's actual local image/frame review with exact evidence bindings."""
    from core import verify_evidence
    book = research.ledger(project)
    row = book["requests"][request_key]
    record, _, _ = research.scope(project, row["competitor"], "creative", "media")
    if row["study"] != record["plan"]["id"] or row["status"] != "ok" or row["source"] != "media": raise ValueError("Unscoped media receipt")
    path = confined(project, row["media_path"])
    if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]: raise ValueError("Media changed after download")
    inspection = row.get("inspection", {})
    if not inspection.get("decoder_verified") or inspection.get("media_state") not in {"full_media", "thumbnail_only"}: raise ValueError("Metadata/failed decoder cannot support a visual review")
    ids = reviewed_frames(inspection, observation.get("evidence_ids", []))
    if not observation.get("reviewed_by") or not observation.get("observations"):
        raise ValueError("Review must account for every selected image/frame with reviewer and observations")
    if inspection["kind"] == "video" and observation.get("view_scope") != "sampled_frames": raise ValueError("Extracted frames do not establish full video viewing")
    if inspection["kind"] == "image" and observation.get("view_scope") != "image": raise ValueError("Image scope required")
    check_audio_claims(project, request_key, observation)
    for eid in ids: verify_evidence(project, eid)
    output = confined(project, "research/media/reviews/" + request_key + ".json")
    review_record = {**observation, "request_key": request_key, "competitor": row["competitor"], "study_id": record["plan"]["id"], "media_state": inspection["media_state"], "reviewed_at": __import__("core").now(), "sha256": row["sha256"]}
    if output.exists():
        old = output.read_bytes()
        history = confined(project, "research/media/reviews/history/" + hashlib.sha256(old).hexdigest() + ".json")
        write_json(history, json.loads(old))
    write_json(output, review_record)
    return review_record


def check_audio_claims(project, request_key, observation):
    """Speech claims are allowed only against a saved local transcript of this file, labelled approximate."""
    if not observation.get("audio_claims"): return
    if observation.get("audio_scope") != "asr_transcript": raise ValueError("Extracted audio is not a transcript or proof of listening")
    if observation.get("audio_evidence_ids") != [verified_transcript(project, request_key)["evidence_id"]]:
        raise ValueError("Audio claims must cite this file's local transcript")

def verified_review(project, request_key):
    row = research.ledger(project)["requests"][request_key]
    saved = read_json(confined(project, "research/media/reviews/" + request_key + ".json"))
    original_time = saved.get("reviewed_at")
    # Reuse the same validation, without overwriting the original review timestamp.
    record = research.current(project)
    if saved.get("study_id") != record["plan"]["id"] or saved.get("sha256") != row.get("sha256") or saved.get("competitor") != row.get("competitor"):
        raise ValueError("Review binding changed")
    from core import verify_evidence
    if hashlib.sha256(confined(project, row["media_path"]).read_bytes()).hexdigest() != row["sha256"]: raise ValueError("Reviewed media changed")
    inspection = row.get("inspection", {})
    if not inspection.get("decoder_verified") or not saved.get("observations") or not saved.get("reviewed_by"):
        raise ValueError("Invalid visual review")
    covered = reviewed_frames(inspection, saved.get("evidence_ids", []))
    if saved.get("view_scope") != ("sampled_frames" if inspection.get("kind") == "video" else "image"):
        raise ValueError("Unsupported review scope")
    check_audio_claims(project, request_key, saved)
    for eid in covered: verify_evidence(project, eid)
    return {**saved, "covered_evidence_ids": sorted(covered)}


def group_review(project, competitor, asset_id):
    import instagram
    record, _, _ = research.scope(project, competitor, "creative", "media")
    snapshots = instagram.summary(project, competitor)["posts"].get(asset_id, [])
    if not snapshots: raise ValueError("Post not collected")
    expected = selected_urls(snapshots[-1])
    if not expected: return {"state": "unavailable", "expected_assets": 0, "reviewed_assets": 0}
    reviewed = set()
    for key, row in research.ledger(project)["requests"].items():
        if row.get("study") != record["plan"]["id"] or row.get("competitor") != competitor or row.get("source") != "media" or row.get("asset_id") != asset_id: continue
        try:
            verified_review(project, key)
            reviewed.add(row["request"]["url_sha256"])
        except (ValueError, KeyError, OSError): pass
    complete = all(hashlib.sha256(url.encode()).hexdigest() in reviewed for url in expected)
    return {"state": "reviewed" if complete else "partial", "expected_assets": len(expected), "reviewed_assets": sum(hashlib.sha256(url.encode()).hexdigest() in reviewed for url in expected)}

def main():
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "transcribe":
        p = argparse.ArgumentParser(description="Local approximate transcript of an extracted audio track")
        p.add_argument("--project", required=True); p.add_argument("--request-key", required=True); p.add_argument("--language", required=True); p.add_argument("--model")
        args = p.parse_args(sys.argv[2:])
        try:
            saved = transcribe(args.project, args.request_key, args.language, args.model)
            print(json.dumps({"saved": True, "evidence_id": saved["evidence_id"], "status": saved["status"], "empty": saved["empty"]})); return 0
        except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
            print(json.dumps({"stopped": True, "detail": str(exc)[:300]}, ensure_ascii=False)); return 1
    if len(sys.argv) > 1 and sys.argv[1] == "review":
        p = argparse.ArgumentParser(description="Record actual local image/frame viewing")
        p.add_argument("--project", required=True); p.add_argument("--request-key", required=True); p.add_argument("--file", required=True)
        args = p.parse_args(sys.argv[2:])
        try:
            saved = review(args.project, args.request_key, read_json(args.file))
            print(json.dumps({"saved": True, "view_scope": saved["view_scope"]})); return 0
        except (ValueError, KeyError, OSError) as exc:
            print(json.dumps({"stopped": True, "detail": "Review requires verified files, all selected frames and exact scope: " + str(exc)[:200]}, ensure_ascii=False)); return 1
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--project",required=True);p.add_argument("--competitor",required=True);p.add_argument("--country",required=True);p.add_argument("--ad-id",required=True);p.add_argument("--url-file",required=True);p.add_argument("--live",action="store_true");p.add_argument("--source",choices=["ads","instagram"],default="ads")
    args=p.parse_args()
    try:
        result=download(args.project,args.competitor,args.country,args.ad_id,Path(args.url_file).read_text().strip(),args.live,source=args.source)
        print(json.dumps(result,ensure_ascii=False,indent=2));return 0
    except Exception as exc:
        detail=str(exc) if isinstance(exc,ValueError) else "Check approved creative/media scope, observed asset and local receipt"
        print(json.dumps({"stopped":True,"error_type":type(exc).__name__,"detail":detail},ensure_ascii=False));return 1

if __name__ == "__main__":raise SystemExit(main())
