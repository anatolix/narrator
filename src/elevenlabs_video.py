#!/usr/bin/env python3
"""Portable, cache-first ElevenLabs utterance/slideshow pipeline for Zombies.

No synthesis happens unless `synthesize --allow-synthesis` is explicitly used.
This module uses only Python's standard library; ffmpeg/ffprobe are needed only
for media operations. Subtitle timestamps are estimated phrase-level timings,
not word-forced alignment.

This script is designed to be copied standalone (e.g. to a rendering VM at an
arbitrary path such as /home/ubuntu/zombies/elevenlabs_video.py) and run with
just `--job`/`--output`: `render` never touches the full workspace tree.
`import-cache`, `prepare`, `synthesize` and `assemble` need the full tree (or
an explicit `--project` pointing at a project file) because they read the
mastered audio, cast, timeline and scene sources.
"""
from __future__ import annotations
import argparse, hashlib, json, os, re, shutil, subprocess, sys, tempfile
import urllib.error, urllib.request
from pathlib import Path

SCHEMA = "elevenlabs-video-v1"
DEFAULT_OUTPUT_FORMAT = "mp3_44100_128"
DEFAULT_SETTINGS = {"stability": 0.5, "similarity_boost": 0.75}
GAP_AFTER = 0.22
MASTER_LOUDNORM = {"I": -16, "TP": -1.5, "LRA": 11}
MASTER_SAMPLE_RATE = 44100
MASTER_CHANNELS = 1
MASTER_MP3_BITRATE = "192k"
MARKER = Path("narrator/books/zombies/script-elevenlabs.json")


def _discover_root(start: Path) -> Path:
    """Find the workspace root by looking for a known marker file, walking
    upward from the script's own location. Falls back to a best-effort guess
    that never raises, so a standalone copy (e.g. /home/ubuntu/zombies/
    elevenlabs_video.py) cannot crash at import time even though such a copy
    has no full tree to find; subcommands that actually need the tree will
    fail later with a clear FileNotFoundError/ValueError instead.
    """
    for candidate in [start.parent, *start.parent.parents]:
        if (candidate / MARKER).is_file():
            return candidate
    parents = list(start.parents)
    if len(parents) > 2:
        return parents[2]
    return parents[-1] if parents else start.parent


SCRIPT_FILE = Path(__file__).resolve()
ROOT = _discover_root(SCRIPT_FILE)

DEFAULT_RELATIVE_PATHS = {
    "script": "narrator/books/zombies/script-elevenlabs.json",
    "cast": "art/zombi-elevenlabs/audio-v3/cast.json",
    "source_script": "art/zombi-elevenlabs/audio-v3/source-script.json",
    "legacy_dir": "art/zombi-elevenlabs/audio-v3/segments",
    "audio": "art/zombi-elevenlabs/audio-v3/zombies-elevenlabs-v3.mp3",
    "audio_receipt": "art/zombi-elevenlabs/audio-v3/receipt.json",
    "timeline": "art/zombi-elevenlabs/audio-v3/timeline.json",
    "scenes": "art/zombi-elevenlabs/illustrations-v1/scenes.json",
    "images": "narrator/books/zombies/images",
    "utterance_cache": "art/zombi-elevenlabs/video-v1/utterance-cache",
}
# Keys as they appear in video-project.json -> internal context keys.
PROJECT_KEY_MAP = {
    "script": "script", "cast": "cast", "legacy_cache": "legacy_dir",
    "utterance_cache": "utterance_cache", "master_audio": "audio",
    "timeline": "timeline", "scenes": "scenes", "images": "images",
}
CACHE_DEFAULT = ROOT / DEFAULT_RELATIVE_PATHS["utterance_cache"]


def build_context(project: "Path | None" = None) -> dict:
    """Build the set of input paths this pipeline consumes. With no project
    file, every path is ROOT-relative (the full workspace checkout). With
    `--project path/to/video-project.json`, relative paths inside that file
    are resolved against the *project file's own directory*, not the current
    working directory, so the config is meaningful regardless of where the
    command is invoked from.
    """
    ctx = {k: ROOT / v for k, v in DEFAULT_RELATIVE_PATHS.items()}
    if project is None:
        return ctx
    project = Path(project).resolve()
    cfg = json.loads(project.read_text(encoding="utf-8"))
    base = project.parent
    for cfg_key, ctx_key in PROJECT_KEY_MAP.items():
        if cfg_key in cfg:
            p = Path(cfg[cfg_key])
            ctx[ctx_key] = p if p.is_absolute() else (base / p).resolve()
    # Not part of the project schema; conventionally siblings of the files above.
    ctx["source_script"] = ctx["legacy_dir"].parent / "source-script.json"
    ctx["audio_receipt"] = ctx["audio"].parent / "receipt.json"
    return ctx


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""): h.update(block)
    return h.hexdigest()


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def load_scene_map(path: Path, segment_ids: set[int], images: Path) -> list[dict]:
    """Load a project scene map and resolve its source images.

    The map is deliberately validated before assemble looks up cache entries or
    starts any ffmpeg work.  Its compact input shape is normalized to the
    portable job shape used by render().
    """
    try:
        raw_scenes = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read scene map {path}: {exc}") from exc
    if not isinstance(raw_scenes, list) or not raw_scenes:
        raise ValueError("scene map must be a non-empty JSON array")

    scenes = []
    seen_ids = set()
    previous_start = None
    for index, raw in enumerate(raw_scenes):
        if not isinstance(raw, dict):
            raise ValueError(f"scene map entry {index} must be an object")
        missing = {"id", "start_segment", "title", "folder"} - raw.keys()
        if missing:
            raise ValueError(f"scene map entry {index} missing: {', '.join(sorted(missing))}")
        try:
            scene_id = int(raw["id"])
            start_segment = int(raw["start_segment"])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"scene map entry {index} has non-integer id/start_segment") from exc
        if scene_id in seen_ids:
            raise ValueError(f"duplicate scene ID: {scene_id}")
        if start_segment not in segment_ids:
            raise ValueError(f"scene anchor {start_segment} missing from script")
        if previous_start is not None and start_segment <= previous_start:
            raise ValueError("scene anchors are not strictly increasing by segment order")
        folder = raw["folder"]
        if not isinstance(folder, str) or not folder or Path(folder).name != folder:
            raise ValueError(f"scene map entry {index} has invalid image folder")
        image = Path(images) / f"{folder}.jpg"
        if not image.is_file():
            raise ValueError(f"scene image missing: {image}")
        image_sha256 = sha256_file(image)
        expected_sha256 = raw.get("image_sha256")
        if expected_sha256 is not None and expected_sha256 != image_sha256:
            raise ValueError(f"scene image checksum mismatch: {image}")
        scenes.append({
            "scene_id": scene_id,
            "start_segment": start_segment,
            "title": raw["title"],
            "folder": folder,
            "image": f"images/{folder}.jpg",
            "image_sha256": image_sha256,
        })
        seen_ids.add(scene_id)
        previous_start = start_segment

    if scenes[0]["start_segment"] != 1:
        raise ValueError("first scene must anchor at segment 1")
    return scenes


def utterance_payload(text, voice_id, model="eleven_v4", language="ru", settings=None, output_format=DEFAULT_OUTPUT_FORMAT):
    return {"text": text, "voice_id": voice_id, "model_id": model, "language_code": language,
            "voice_settings": settings or DEFAULT_SETTINGS, "output_format": output_format}


def utterance_key(text, voice_id, model="eleven_v4", language="ru", settings=None, output_format=DEFAULT_OUTPUT_FORMAT):
    return hashlib.sha256(canonical(utterance_payload(text, voice_id, model, language, settings, output_format))).hexdigest()


def cache_paths(cache: Path, key: str): return cache / key[:2] / f"{key}.mp3", cache / key[:2] / f"{key}.json"


def valid_cache(cache: Path, key: str, payload: dict) -> bool:
    audio, receipt = cache_paths(cache, key)
    try:
        r = json.loads(receipt.read_text(encoding="utf-8"))
        return (r.get("schema") == SCHEMA and r.get("key") == key and r.get("payload") == payload
                and audio.is_file() and audio.stat().st_size > 0 and r.get("audio_sha256") == sha256_file(audio))
    except (OSError, ValueError, TypeError): return False


def save_cache(cache: Path, key: str, payload: dict, src: Path, provenance: dict):
    audio, receipt = cache_paths(cache, key); audio.parent.mkdir(parents=True, exist_ok=True)
    tmp = audio.with_suffix(".mp3.tmp"); shutil.copyfile(src, tmp); os.replace(tmp, audio)
    data = {"schema": SCHEMA, "key": key, "payload": payload, "audio_sha256": sha256_file(audio),
            "bytes": audio.stat().st_size, "provenance": provenance}
    receipt.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def legacy_merged_fingerprint(voice_id: str, payload: dict, ensure_ascii: bool) -> str:
    old_payload = {k: payload[k] for k in ("text", "model_id", "language_code", "voice_settings")}
    merged = {"voice_id": voice_id, **old_payload}
    return hashlib.sha256(json.dumps(merged, sort_keys=True, ensure_ascii=ensure_ascii).encode("utf-8")).hexdigest()


def legacy_list_fingerprint(voice_id: str, payload: dict, ensure_ascii: bool) -> str:
    old_payload = {k: payload[k] for k in ("text", "model_id", "language_code", "voice_settings")}
    return hashlib.sha256(json.dumps([voice_id, old_payload], sort_keys=True, ensure_ascii=ensure_ascii).encode("utf-8")).hexdigest()


def legacy_fingerprint_candidates(voice_id: str, payload: dict):
    """Real historical receipts were produced by at least three distinct
    ad hoc serializations, confirmed against actual on-disk receipts rather
    than assumed:
      - the 87 plain segments: merged dict {"voice_id": ..., **payload},
        sort_keys=True, ensure_ascii=False;
      - the 6 Dennett probe reuses: same merged-dict shape but
        ensure_ascii=True (the json.dumps default);
      - the 4 Chalmers probe reuses: a two-element list
        [voice_id, payload], sort_keys=True, ensure_ascii=False.
    We recognize all of them rather than assuming a single format.
    """
    return {
        legacy_merged_fingerprint(voice_id, payload, False),
        legacy_merged_fingerprint(voice_id, payload, True),
        legacy_list_fingerprint(voice_id, payload, False),
        legacy_list_fingerprint(voice_id, payload, True),
    }


def historical_request_path(reused_from: str, seg_id: int) -> Path:
    # reused_from is always a ROOT-relative path baked into the historical
    # receipts themselves (e.g. "art/zombi-elevenlabs/dennett-parody-test/062.mp3"),
    # independent of any --project override.
    return (ROOT / reused_from).with_name(f"{seg_id:03d}-request.json")


def verify_legacy_receipt(seg_id: int, rec: dict, vid: str, payload: dict) -> dict:
    """Validate one legacy receipt against the exact payload the current
    script/cast would produce for this segment. Supports multiple real
    historical payload-serialization schemes rather than assuming one:
      - Plain segments carry a `fingerprint` we can recompute (ensure_ascii
        True or False merged/sorted dict).
      - Reused probe-clip segments (parody tests) carry an `original_receipt`
        whose `fingerprint` was produced by a probe script whose exact
        serialization is lost; instead of guessing it, we load the actual
        historical request body saved alongside that probe's audio
        (`<id>-request.json`) and compare its real fields directly.
    """
    if "reused_from" in rec:
        original = rec.get("original_receipt")
        if not original:
            raise ValueError(f"segment {seg_id}: reused clip missing original_receipt provenance")
        if original.get("voice_id") != vid:
            raise ValueError(f"segment {seg_id}: reused clip voice mismatch")
        request_path = historical_request_path(rec["reused_from"], seg_id)
        try:
            historical = json.loads(request_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ValueError(f"segment {seg_id}: missing/corrupt historical request payload {request_path}") from exc
        expected = {k: payload[k] for k in ("text", "model_id", "language_code", "voice_settings")}
        if historical != expected:
            raise ValueError(f"segment {seg_id}: reused clip's historical request payload does not match current script text/settings")
        try:
            rel = str(request_path.relative_to(ROOT))
        except ValueError:
            rel = str(request_path)
        return {"verified_via": "historical-request-payload", "request_file": rel,
                "legacy_fingerprint": original.get("fingerprint"), "legacy_request_id": original.get("request_id")}
    fingerprint = rec.get("fingerprint")
    if fingerprint not in legacy_fingerprint_candidates(vid, payload):
        raise ValueError(f"segment {seg_id}: legacy request fingerprint mismatch")
    return {"verified_via": "fingerprint", "legacy_fingerprint": fingerprint}


def load_inputs(ctx: dict):
    script = json.loads(ctx["script"].read_text(encoding="utf-8"))
    source = json.loads(ctx["source_script"].read_text(encoding="utf-8"))
    cast = json.loads(ctx["cast"].read_text(encoding="utf-8"))
    if script["segments"] != source["segments"]: raise ValueError("source-script.json does not exactly match current dialogue segments")
    if len(script["segments"]) != 97: raise ValueError("expected 97 dialogue segments")
    return script, cast


def import_legacy(cache: Path, ctx: dict):
    script, cast = load_inputs(ctx); model = script["model_id"]; lang = script["language_code"]; imported = []
    legacy_dir = ctx["legacy_dir"]
    for seg in script["segments"]:
        i = int(seg["id"]); role = seg["role"]; text = seg["text"]
        voice = cast.get(role)
        if not voice or not voice.get("voice_id"): raise ValueError(f"missing cast voice for role {role}")
        vid = voice["voice_id"]; payload = utterance_payload(text, vid, model, lang, DEFAULT_SETTINGS, DEFAULT_OUTPUT_FORMAT)
        mp3 = legacy_dir / f"{i:03d}.mp3"; rp = legacy_dir / f"{i:03d}.json"
        try:
            rec = json.loads(rp.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ValueError(f"segment {i}: missing/corrupt legacy receipt {rp}") from exc
        if rec.get("id") != i or rec.get("voice_id") != vid: raise ValueError(f"segment {i}: receipt id/voice mismatch")
        if rec.get("status") != "ok" or not mp3.is_file() or mp3.stat().st_size == 0 or rec.get("bytes") not in (None, mp3.stat().st_size):
            raise ValueError(f"segment {i}: absent, failed, or byte-count-mismatched legacy audio")
        provenance = verify_legacy_receipt(i, rec, vid, payload)
        key = utterance_key(text, vid, model, lang, DEFAULT_SETTINGS, DEFAULT_OUTPUT_FORMAT)
        if not valid_cache(cache, key, payload):
            try: legacy_receipt_rel = str(rp.relative_to(ROOT))
            except ValueError: legacy_receipt_rel = str(rp)
            save_cache(cache, key, payload, mp3, {"import": "legacy-v3", "segment_id": i, "legacy_receipt": legacy_receipt_rel, **provenance})
        imported.append(key)
    return imported


def strip_for_subtitle(text: str) -> str:
    text = re.sub(r"\[[^\]]*\]", "", text)
    return re.sub("\\u0301", "", text).strip()


def _wrap_words(text: str, width: int):
    words = text.split(); chunks = []; cur = ""
    for word in words:
        if len(word) > width:
            if cur: chunks.append(cur); cur = ""
            chunks.extend(word[i:i + width] for i in range(0, len(word), width)); continue
        candidate = (cur + " " + word).strip()
        if len(candidate) > width and cur: chunks.append(cur); cur = word
        else: cur = candidate
    if cur: chunks.append(cur)
    return chunks


def phrase_chunks(text: str, max_chars=90):
    sentences = [x.strip() for x in re.split(r"(?<=[.!?…])\s+", text) if x.strip()]
    chunks = []
    for sent in sentences or ([text.strip()] if text.strip() else []):
        chunks.extend(_wrap_words(sent, max_chars))
    return chunks


def wrap_caption_lines(text: str, width: int = 45):
    """Wrap one subtitle cue's text (up to `max_chars` from phrase_chunks,
    default 90) into display lines of at most `width` characters each, the
    way on-screen subtitles are conventionally formatted (~2 lines)."""
    return _wrap_words(text, width)


def split_subtitles(text: str, start: float, duration: float, max_chars=90):
    chunks = phrase_chunks(strip_for_subtitle(text), max_chars)
    weights = [max(1, len(x)) for x in chunks]; total = sum(weights) or 1; pos = start; out = []
    for j, (chunk, w) in enumerate(zip(chunks, weights)):
        end = start + duration if j == len(chunks) - 1 else pos + duration * w / total
        out.append((pos, end, chunk)); pos = end
    return out


def srt_time(seconds: float):
    ms = max(0, round(seconds * 1000)); h, rem = divmod(ms, 3600000); m, rem = divmod(rem, 60000); s, ms = divmod(rem, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def write_srt(path: Path, subs, caption_width: int = 45):
    with path.open("w", encoding="utf-8") as f:
        for i, (a, b, text) in enumerate(subs, 1):
            lines = wrap_caption_lines(text, caption_width)
            f.write(f"{i}\n{srt_time(a)} --> {srt_time(b)}\n" + "\n".join(lines) + "\n\n")


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode: raise RuntimeError(f"command failed ({p.returncode}): {' '.join(map(str, cmd))}\n{p.stderr[-2500:]}")
    return p.stdout.strip()


def ffprobe_json(path: Path, *entries):
    return json.loads(run(["ffprobe", "-v", "error", "-show_entries", ",".join(entries), "-of", "json", str(path)]))


def stream_durations(path: Path):
    """Per-stream durations (not just the container `format.duration`), so a
    stream that silently got truncated/misaligned during muxing is caught
    even if the container-level duration still looks plausible."""
    info = ffprobe_json(path, "stream=codec_type,duration")
    out = {}
    for s in info.get("streams", []):
        ct = s.get("codec_type"); d = s.get("duration")
        if d not in (None, "N/A"):
            out.setdefault(ct, float(d))
    return out


def prepare(job: Path, ctx: dict):
    job = Path(job).resolve()
    script, cast = load_inputs(ctx)
    timeline = json.loads(ctx["timeline"].read_text(encoding="utf-8")); scenes = json.loads(ctx["scenes"].read_text(encoding="utf-8"))
    if len(timeline) != 97 or len(scenes) != 9: raise ValueError("expected timeline=97 and scenes=9")
    receipt = json.loads(ctx["audio_receipt"].read_text(encoding="utf-8"))
    if receipt.get("audio_sha256") != sha256_file(ctx["audio"]): raise ValueError("master audio checksum does not match its receipt")
    if not abs(float(receipt["ffprobe"]["format"]["duration"]) - 558.733061) < 0.02: raise ValueError("unexpected mastered audio duration")
    byid = {int(x["id"]): x for x in timeline}; rows = []; subs = []
    for seg in script["segments"]:
        tid = byid.get(int(seg["id"])); role = seg["role"]
        if not tid or tid["role"] != role or tid["voice"] != cast[role]["voice"]: raise ValueError(f"timeline/cast mismatch at segment {seg['id']}")
        rows.append({"id": seg["id"], "role": role, "text": seg["text"], "voice_id": cast[role]["voice_id"], "start": tid["start"], "duration": tid["duration"], "gap_after": tid["gap_after"]})
        subs.extend(split_subtitles(seg["text"], float(tid["start"]), float(tid["duration"])))
    anchors = []
    for sc in scenes:
        sid = int(sc["start_segment"])
        if sid not in byid: raise ValueError(f"scene anchor {sid} missing from timeline")
        image = ctx["images"] / (sc["folder"] + ".jpg")
        if not image.is_file(): raise ValueError(f"scene image missing: {image}")
        anchors.append({"scene_id": sc["id"], "start_segment": sid, "start": float(byid[sid]["start"]), "image": f"images/{sc['folder']}.jpg", "image_sha256": sha256_file(image), "title": sc["title"]})
    if anchors[0]["start_segment"] != 1: raise ValueError("first scene must anchor at segment 1")
    anchors[0]["start"] = 0.0
    if any(anchors[j]["start"] >= anchors[j + 1]["start"] for j in range(len(anchors) - 1)): raise ValueError("scene anchors are not strictly increasing")
    job.mkdir(parents=True, exist_ok=True); (job / "images").mkdir(exist_ok=True)
    shutil.copy2(ctx["audio"], job / "audio.mp3")
    for a, sc in zip(anchors, scenes): shutil.copy2(ctx["images"] / (sc["folder"] + ".jpg"), job / a["image"])
    write_srt(job / "subtitles.srt", subs)
    manifest = {"schema": SCHEMA, "description": "Subtitle phrase boundaries are estimated proportionally within utterance duration; NOT word-forced alignment.", "duration": 558.733061, "fps": 3, "audio": "audio.mp3", "audio_sha256": sha256_file(job / "audio.mp3"), "subtitle": "subtitles.srt", "subtitle_language": "rus", "gap_policy": "Use existing mastered audio/timeline for initial build; future changed-line restitch inserts 0.22s default gap after each utterance, overridden by timeline gap_after.", "segments": rows, "scenes": anchors, "video_cache": "video-cache", "render": {"width": 1920, "height": 1080, "fps": 3, "codec": "libx264", "preset": "veryfast", "crf": 24, "pixel_format": "yuv420p", "audio_codec": "aac", "audio_bitrate": "128k", "subtitle_codec": "mov_text", "movflags": "+faststart"}}
    (job / "job.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


NARRATOR_WATERMARK = "https://github.com/anatolix/narrator/"


def scene_video_filter(cfg: dict, watermark=False) -> str:
    """The actual filter is included in each scene's cache key.

    Contain/pad preserves authentic portrait photos; the historical cover/crop
    behavior remains the default for old jobs. The optional fixed link matches
    ~/vid/link_overlay.sh, restored on 2026-11-30.
    """
    width, height = int(cfg["width"]), int(cfg["height"])
    if cfg.get("image_fit", "cover") == "contain":
        vf = f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1"
    else:
        vf = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},setsar=1"
    if watermark or cfg.get("narrator_watermark", False):
        escaped_link = NARRATOR_WATERMARK.replace(":", r"\:")
        vf += (f",drawtext=text='{escaped_link}':fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
               ":fontsize=26:fontcolor=white@0.85:borderw=2:bordercolor=black@0.6:x=w-text_w-24:y=h-text_h-18")
    return vf


def render(job: Path, output: Path, fps=None, watermark=False):
    # Resolve to absolute paths up front: if `job` is relative, writing
    # relative paths into concat.txt would be resolved a second time by
    # ffmpeg's concat demuxer (relative to concat.txt's own directory),
    # silently doubling the prefix and failing to find the files.
    job = Path(job).resolve()
    m = json.loads((job / "job.json").read_text(encoding="utf-8")); cfg = m["render"]; fps = int(fps or cfg["fps"])
    duration = float(m["duration"]); cache = job / m["video_cache"]; cache.mkdir(parents=True, exist_ok=True)
    audio_path = job / m["audio"]
    if sha256_file(audio_path) != m["audio_sha256"]: raise ValueError(f"master audio checksum changed since prepare: {audio_path}")
    boundaries = [0.0] + [float(s["start"]) for s in m["scenes"][1:]] + [duration]
    if m["scenes"][0]["start"] != 0: raise ValueError("first frame must begin at t=0")
    cuts = [round(t * fps) for t in boundaries]
    if any(b <= a for a, b in zip(cuts, cuts[1:])): raise ValueError("scene has less than one frame")
    scene_files = []; params = {"schema": SCHEMA, "fps": fps, "width": cfg["width"], "height": cfg["height"], "codec": cfg["codec"], "preset": cfg["preset"], "crf": cfg["crf"], "pixel_format": cfg["pixel_format"], "filter": scene_video_filter(cfg, watermark), "bf": 0, "gop": fps * 24}
    for idx, scene in enumerate(m["scenes"]):
        image = job / scene["image"]; digest = sha256_file(image)
        if digest != scene["image_sha256"]: raise ValueError(f"image checksum changed: {image}")
        frames = cuts[idx + 1] - cuts[idx]
        key = hashlib.sha256(canonical({"schema": SCHEMA, "image_sha256": digest, "frames": frames, "params": params})).hexdigest()
        seg = cache / f"{key}.mp4"; receipt = cache / f"{key}.json"
        good = False
        try:
            r = json.loads(receipt.read_text()); good = r.get("schema") == SCHEMA and r.get("key") == key and r.get("frames") == frames and r.get("params") == params and r.get("video_sha256") == sha256_file(seg)
        except (OSError, ValueError): pass
        if not good:
            vf = params["filter"]
            run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-loop", "1", "-i", str(image), "-vf", vf, "-an", "-r", str(fps), "-frames:v", str(frames), "-c:v", "libx264", "-preset", cfg["preset"], "-crf", str(cfg["crf"]), "-g", str(params["gop"]), "-bf", "0", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(seg)])
            receipt.write_text(json.dumps({"schema": SCHEMA, "key": key, "frames": frames, "params": params, "video_sha256": sha256_file(seg)}, indent=2) + "\n")
        scene_files.append((seg, frames))
    listing = job / "concat.txt"
    with listing.open("w", encoding="utf-8") as f:
        for seg, frames in scene_files: f.write(f"file '{seg.as_posix()}'\nduration {frames / fps:.9f}\n")
    output = Path(output).resolve(); output.parent.mkdir(parents=True, exist_ok=True)
    # concat contains video only; master audio stays continuous and is encoded once.
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-i", str(audio_path), "-i", str(job / m["subtitle"]), "-map", "0:v:0", "-map", "1:a:0", "-map", "2:s:0", "-c:v", "copy", "-c:a", "aac", "-b:a", cfg["audio_bitrate"], "-c:s", "mov_text", "-metadata:s:s:0", "language=rus", "-t", f"{duration:.6f}", "-movflags", "+faststart", str(output)])
    fmt_info = ffprobe_json(output, "format=duration")
    vdur = float(fmt_info["format"]["duration"])
    if abs(vdur - duration) > 0.5: raise RuntimeError(f"output duration {vdur:.3f}s differs from source {duration:.3f}s")
    streams = stream_durations(output)
    for kind in ("audio", "video"):
        sd = streams.get(kind)
        if sd is None or abs(sd - duration) > 0.5:
            raise RuntimeError(f"output {kind} stream duration {sd} differs from source {duration:.3f}s (container duration alone is not sufficient)")
    return {"output": str(output), "duration": vdur, "fps": fps, "frames": cuts[-1], "scene_count": len(scene_files), "audio_stream_duration": streams.get("audio"), "video_stream_duration": streams.get("video"), "subtitle_cues": sum(1 for _ in re.finditer(r"--> ", (job / m["subtitle"]).read_text(encoding="utf-8")))}


def synthesize_changed(cache: Path, script_path: Path, ctx: dict, allow_synthesis: bool):
    if not allow_synthesis: raise ValueError("synthesis is disabled; pass --allow-synthesis explicitly")
    script = json.loads(script_path.read_text(encoding="utf-8")); cast = json.loads(ctx["cast"].read_text(encoding="utf-8")); key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        secret = ROOT / ".secrets/elevenlabs_api_key"
        if secret.exists(): key = secret.read_text().strip()
    if not key: raise ValueError("ELEVENLABS_API_KEY or workspace .secrets/elevenlabs_api_key is required")
    for seg in script["segments"]:
        role = seg["role"]; vid = cast[role]["voice_id"]; payload = utterance_payload(seg["text"], vid, script["model_id"], script["language_code"], DEFAULT_SETTINGS, DEFAULT_OUTPUT_FORMAT)
        keyhash = utterance_key(seg["text"], vid, script["model_id"], script["language_code"], DEFAULT_SETTINGS, DEFAULT_OUTPUT_FORMAT)
        if valid_cache(cache, keyhash, payload): continue
        body = {"text": seg["text"], "model_id": script["model_id"], "language_code": script["language_code"], "voice_settings": DEFAULT_SETTINGS}
        req = urllib.request.Request(f"https://api.elevenlabs.io/v1/text-to-speech/{vid}?output_format={DEFAULT_OUTPUT_FORMAT}", data=json.dumps(body, ensure_ascii=False).encode(), headers={"xi-api-key": key, "Content-Type": "application/json", "Accept": "audio/mpeg"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=90) as resp: raw = resp.read()
        except (urllib.error.URLError, urllib.error.HTTPError) as exc: raise RuntimeError(f"ElevenLabs request failed at segment {seg['id']}: {exc}") from exc
        tmp = cache / ".synthesis.tmp"; tmp.parent.mkdir(parents=True, exist_ok=True); tmp.write_bytes(raw)
        audio, receipt = cache_paths(cache, keyhash); audio.parent.mkdir(parents=True, exist_ok=True); os.replace(tmp, audio)
        receipt.write_text(json.dumps({"schema": SCHEMA, "key": keyhash, "payload": payload, "audio_sha256": sha256_file(audio), "bytes": audio.stat().st_size, "provenance": {"synthesis": "ElevenLabs API"}}, ensure_ascii=False, indent=2) + "\n")


def _ffmpeg_decode_to_wav(src_mp3: Path, dst_wav: Path):
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src_mp3), "-ar", str(MASTER_SAMPLE_RATE), "-ac", str(MASTER_CHANNELS), "-c:a", "pcm_s16le", str(dst_wav)])


def _ffmpeg_silence_wav(dst_wav: Path, seconds: float):
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"anullsrc=channel_layout=mono:sample_rate={MASTER_SAMPLE_RATE}", "-t", f"{max(seconds, 0.0):.6f}", "-c:a", "pcm_s16le", str(dst_wav)])


def _audio_stream_duration(path: Path) -> float:
    streams = stream_durations(path)
    d = streams.get("audio")
    if d is None:
        info = ffprobe_json(path, "format=duration")
        d = float(info["format"]["duration"])
    return float(d)


def assemble(script_path: Path, base_job: Path, out_job: Path, cache: Path, ctx: dict, scene_map: "Path | None" = None):
    """Cache-only assembly for a *changed* script: no API calls, no video
    frame rendering. It looks up every segment's exact (text, voice, model,
    language, voice_settings, output_format) in the cache, refuses to
    proceed on any missing/corrupt entry, decodes and concatenates the
    cached clips while preserving each segment's existing `gap_after` policy
    (read from `base_job`'s job.json, defaulting to 0.22s for ids not found
    there), masters the result (loudnorm -16 LUFS / -1.5 dBTP / LRA 11,
    44100 Hz mono, MP3 192kbps), and regenerates the timeline, subtitles and
    scene anchors from the *actual* decoded durations.

    By default scene anchors come only from `base_job`'s job.json, so new
    images added to the project's scene map (e.g. `video-inputs/scenes.json`)
    are silently ignored. Passing `scene_map` (a path to that same compact
    `id`/`start_segment`/`title`/`folder` JSON array shape) overrides the
    scene anchors with `ctx["images"]` as the source of each scene's `.jpg`.
    The override is fully validated by `load_scene_map` (unique IDs, known
    existing segment IDs, anchors increasing by segment order, image
    existence/checksum) *before* any cache lookup or ffmpeg work below, so a
    bad scene map fails fast and cheap. Without `scene_map`, behavior is
    byte-for-byte unchanged from before this override existed.
    """
    base_job = Path(base_job).resolve(); out_job = Path(out_job).resolve()
    script = json.loads(Path(script_path).read_text(encoding="utf-8"))
    segments = script["segments"]; model = script["model_id"]; lang = script["language_code"]
    cast = json.loads(ctx["cast"].read_text(encoding="utf-8"))
    base_manifest = json.loads((base_job / "job.json").read_text(encoding="utf-8"))
    gap_by_id = {int(r["id"]): float(r.get("gap_after", GAP_AFTER)) for r in base_manifest.get("segments", [])}
    if len({int(seg["id"]) for seg in segments}) != len(segments):
        raise ValueError("duplicate segment IDs")
    ids = {int(seg["id"]) for seg in segments}

    scene_map_images_root = None
    if scene_map is not None:
        scene_map_images_root = Path(ctx["images"]).resolve()
        scenes_src = load_scene_map(Path(scene_map), ids, scene_map_images_root)
    else:
        scenes_src = base_manifest["scenes"]
        if any(int(sc["start_segment"]) not in ids for sc in scenes_src):
            raise ValueError("scene anchor missing from script")

    looked_up = []
    for seg in segments:
        i = int(seg["id"]); role = seg["role"]; text = seg["text"]
        voice = cast.get(role)
        if not voice or not voice.get("voice_id"): raise ValueError(f"missing cast voice for role {role}")
        vid = voice["voice_id"]
        payload = utterance_payload(text, vid, model, lang, DEFAULT_SETTINGS, DEFAULT_OUTPUT_FORMAT)
        key = utterance_key(text, vid, model, lang, DEFAULT_SETTINGS, DEFAULT_OUTPUT_FORMAT)
        audio_path, _ = cache_paths(cache, key)
        if not valid_cache(cache, key, payload):
            raise ValueError(f"segment {i}: missing or corrupt cache entry for exact (text, voice, model, settings, output_format); synthesize it first")
        looked_up.append({"id": i, "role": role, "voice_id": vid, "text": text, "audio_path": audio_path, "gap_after": gap_by_id.get(i, GAP_AFTER)})

    out_job.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="assemble-") as td:
        tmp = Path(td)
        parts = []; rows = []; cursor = 0.0
        for row in looked_up:
            wav = tmp / f"{row['id']:04d}.wav"
            _ffmpeg_decode_to_wav(row["audio_path"], wav)
            dur = _audio_stream_duration(wav)
            rows.append({"id": row["id"], "role": row["role"], "text": row["text"], "voice_id": row["voice_id"], "start": round(cursor, 6), "duration": round(dur, 6), "gap_after": row["gap_after"]})
            parts.append(wav)
            cursor += dur
            if row["gap_after"] > 0:
                silence = tmp / f"{row['id']:04d}-gap.wav"
                _ffmpeg_silence_wav(silence, row["gap_after"])
                parts.append(silence)
                cursor += row["gap_after"]
        total_duration = cursor
        listing = tmp / "concat.txt"
        with listing.open("w", encoding="utf-8") as f:
            for p in parts: f.write(f"file '{p.as_posix()}'\n")
        concatenated = tmp / "concatenated.wav"
        run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(concatenated)])
        out_audio = out_job / "audio.mp3"
        loudnorm = f"loudnorm=I={MASTER_LOUDNORM['I']}:TP={MASTER_LOUDNORM['TP']}:LRA={MASTER_LOUDNORM['LRA']}"
        run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(concatenated), "-af", loudnorm, "-ar", str(MASTER_SAMPLE_RATE), "-ac", str(MASTER_CHANNELS), "-codec:a", "libmp3lame", "-b:a", MASTER_MP3_BITRATE, str(out_audio)])
        final_duration = _audio_stream_duration(out_audio)
        if abs(final_duration - total_duration) > 1.0:
            raise RuntimeError(f"assembled master duration {final_duration:.3f}s differs unexpectedly from concatenated {total_duration:.3f}s")

    subs = []
    for r in rows:
        subs.extend(split_subtitles(r["text"], r["start"], r["duration"]))
    write_srt(out_job / "subtitles.srt", subs)

    byid = {r["id"]: r for r in rows}
    anchors = []
    for sc in scenes_src:
        sid = int(sc["start_segment"])
        if sid not in byid: raise ValueError(f"scene anchor {sid} missing from regenerated timeline")
        image_src = (scene_map_images_root / f"{sc['folder']}.jpg") if scene_map_images_root is not None else (base_job / sc["image"])
        if sha256_file(image_src) != sc["image_sha256"]:
            raise ValueError("base scene image checksum mismatch")
        target = out_job / sc["image"]
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(image_src, target)
        anchors.append(dict(sc, start=byid[sid]["start"]))
    if anchors[0]["start_segment"] != 1: raise ValueError("first scene must anchor at segment 1")
    anchors[0]["start"] = 0.0
    if any(anchors[j]["start"] >= anchors[j + 1]["start"] for j in range(len(anchors) - 1)):
        raise ValueError("regenerated scene anchors are not strictly increasing")
    (out_job / "scenes.json").write_text(json.dumps(anchors, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    (out_job / "timeline.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    manifest = {"schema": SCHEMA, "source": "cache-only assembly; no API calls, no video frame rendering",
                "base_job": str(base_job), "script": str(Path(script_path).resolve()),
                "model_id": model, "language_code": lang, "voice_settings": DEFAULT_SETTINGS, "output_format": DEFAULT_OUTPUT_FORMAT,
                "gap_policy": "per-id gap_after from base_job/job.json, default 0.22s", "default_gap_after": GAP_AFTER,
                "mastering": {"loudnorm": MASTER_LOUDNORM, "sample_rate": MASTER_SAMPLE_RATE, "channels": MASTER_CHANNELS, "codec": "libmp3lame", "bitrate": MASTER_MP3_BITRATE},
                "duration": round(final_duration, 6), "segments": rows, "scenes": anchors, "audio": "audio.mp3", "audio_sha256": sha256_file(out_audio), "subtitle": "subtitles.srt"}
    (out_job / "assemble-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    portable = dict(base_manifest, duration=round(final_duration, 6), segments=rows,
                    scenes=anchors, audio="audio.mp3", audio_sha256=sha256_file(out_audio),
                    subtitle="subtitles.srt")
    (out_job / "job.json").write_text(json.dumps(portable, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--project", type=Path, default=None, help="Path to a video-project.json; relative paths inside it resolve against that file's own directory")
    sub = p.add_subparsers(dest="command", required=True)
    imp = sub.add_parser("import-cache", parents=[common], help="Import and validate all 97 existing audio clips without synthesis"); imp.add_argument("--cache", type=Path, default=None)
    prep = sub.add_parser("prepare", parents=[common], help="Prepare a portable render job from the mastered v3 audio"); prep.add_argument("--job", type=Path, default=None)
    rnd = sub.add_parser("render", help="Render a prepared job; run on the rendering VM (no workspace tree required)")
    rnd.add_argument("--watermark", action="store_true", help="Restore the fixed github.com/anatolix/narrator bottom-right mark"); rnd.add_argument("--job", type=Path, default=Path("render-job")); rnd.add_argument("--output", type=Path); rnd.add_argument("--fps", type=int, choices=(2, 3))
    syn = sub.add_parser("synthesize", parents=[common], help="Synthesize cache misses only; makes paid API calls"); syn.add_argument("--script", type=Path, default=None); syn.add_argument("--cache", type=Path, default=None); syn.add_argument("--allow-synthesis", action="store_true", help="required explicit opt-in for paid API calls")
    asm = sub.add_parser("assemble", parents=[common], help="Cache-only: assemble a changed script's audio/timeline/subtitles/scenes from already-cached clips; no API calls, no video render")
    asm.add_argument("--script", type=Path, required=True, help="Changed script JSON (same shape as script-elevenlabs.json)")
    asm.add_argument("--base-job", type=Path, required=True, help="A previously prepared job directory, used only to read each segment's existing gap_after policy")
    asm.add_argument("--job", type=Path, required=True, help="Output directory for the regenerated audio/timeline/subtitles/scenes")
    asm.add_argument("--cache", type=Path, default=None)
    asm.add_argument("--scene-map", type=Path, default=None, help="Optional override scene map (same id/start_segment/title/folder JSON array shape as video-inputs/scenes.json); sources images from ctx['images'] instead of base_job. Validated before any cache lookup or ffmpeg work. Omit for unchanged behavior.")
    a = p.parse_args(argv)
    ctx = build_context(getattr(a, "project", None))
    if a.command == "import-cache":
        cache = a.cache or ctx["utterance_cache"]
        print(json.dumps({"imported": len(import_legacy(cache, ctx)), "cache": str(cache)}, indent=2))
    elif a.command == "prepare":
        job = a.job or ROOT / "art/zombi-elevenlabs/video-v1/render-job"
        print(json.dumps({"job": str(job), "segments": len(prepare(job, ctx)["segments"]), "scenes": 9, "duration": 558.733061}, indent=2))
    elif a.command == "render":
        out = a.output or a.job / "zombies-elevenlabs-v3.mp4"; print(json.dumps(render(a.job, out, a.fps, watermark=a.watermark), indent=2))
    elif a.command == "assemble":
        cache = a.cache or ctx["utterance_cache"]
        m = assemble(a.script, a.base_job, a.job, cache, ctx, scene_map=getattr(a, "scene_map", None))
        print(json.dumps({"job": str(a.job), "segments": len(m["segments"]), "scenes": len(m["scenes"]), "duration": m["duration"]}, indent=2))
    else:
        cache = a.cache or ctx["utterance_cache"]; script_path = a.script or ctx["script"]
        synthesize_changed(cache, script_path, ctx, a.allow_synthesis); print("cache complete")

if __name__ == "__main__": main()
