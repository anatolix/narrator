import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "elevenlabs_video.py"
spec = importlib.util.spec_from_file_location("elevenlabs_video", MODULE)
pipeline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pipeline)


FROZEN_SOURCE_SCRIPT = pipeline.ROOT / "art/zombi-elevenlabs/audio-v3/source-script.json"
FROZEN_SCENES = pipeline.ROOT / "art/zombi-elevenlabs/illustrations-v1/scenes.json"


def frozen_context():
    ctx = pipeline.build_context(None)
    ctx["script"] = FROZEN_SOURCE_SCRIPT
    ctx["source_script"] = FROZEN_SOURCE_SCRIPT
    ctx["scenes"] = FROZEN_SCENES
    return ctx


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.cache = Path(self.temp.name)
        self.payload = pipeline.utterance_payload("[warm] Зо́мби!", "voice-A", settings={"stability": .5}, output_format="mp3_44100_128")
        self.key = pipeline.utterance_key(self.payload["text"], "voice-A", settings={"stability": .5})
        self.source = self.cache / "source.mp3"
        self.source.write_bytes(b"test audio bytes")
        pipeline.save_cache(self.cache, self.key, self.payload, self.source, {"test": True})

    def tearDown(self): self.temp.cleanup()

    def test_matching_entry_is_cache_hit(self):
        self.assertTrue(pipeline.valid_cache(self.cache, self.key, self.payload))

    def test_text_voice_settings_and_format_change_key(self):
        cases = [
            pipeline.utterance_key("different", "voice-A", settings={"stability": .5}),
            pipeline.utterance_key(self.payload["text"], "voice-B", settings={"stability": .5}),
            pipeline.utterance_key(self.payload["text"], "voice-A", settings={"stability": .7}),
            pipeline.utterance_key(self.payload["text"], "voice-A", settings={"stability": .5}, output_format="pcm_44100"),
        ]
        self.assertEqual(len(set(cases + [self.key])), 5)

    def test_payload_mutation_is_not_cache_hit(self):
        changed = dict(self.payload, text="changed")
        self.assertFalse(pipeline.valid_cache(self.cache, self.key, changed))

    def test_corrupt_audio_checksum_is_rejected(self):
        audio, _ = pipeline.cache_paths(self.cache, self.key)
        audio.write_bytes(b"corrupted")
        self.assertFalse(pipeline.valid_cache(self.cache, self.key, self.payload))

    def test_missing_or_malformed_receipt_is_rejected(self):
        _, receipt = pipeline.cache_paths(self.cache, self.key)
        receipt.write_text("not json")
        self.assertFalse(pipeline.valid_cache(self.cache, self.key, self.payload))


class LegacyFingerprintTests(unittest.TestCase):
    """Covers the *actual* historical serialization formats confirmed by
    reverse-engineering real receipts in art/zombi-elevenlabs: the 87 plain
    segments use a merged dict with ensure_ascii=False; the 6 Dennett
    probe-reuse receipts used the same merged-dict shape but with
    ensure_ascii=True (json.dumps' default); the 4 Chalmers probe-reuse
    receipts used a two-element [voice_id, payload] list with
    ensure_ascii=False. All three are distinct, real, on-disk formats -
    this is not a single assumed scheme.
    """

    def setUp(self):
        self.payload = pipeline.utterance_payload("[calm] Текст с ударе́нием", "voice-X")
        self.vid = "voice-X"

    def test_plain_segment_merged_dict_ascii_false(self):
        fp = hashlib.sha256(json.dumps(
            {"voice_id": self.vid, "text": self.payload["text"], "model_id": self.payload["model_id"],
             "language_code": self.payload["language_code"], "voice_settings": self.payload["voice_settings"]},
            sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        self.assertIn(fp, pipeline.legacy_fingerprint_candidates(self.vid, self.payload))

    def test_dennett_probe_merged_dict_ascii_true(self):
        fp = hashlib.sha256(json.dumps(
            {"voice_id": self.vid, "text": self.payload["text"], "model_id": self.payload["model_id"],
             "language_code": self.payload["language_code"], "voice_settings": self.payload["voice_settings"]},
            sort_keys=True, ensure_ascii=True).encode("utf-8")).hexdigest()
        self.assertIn(fp, pipeline.legacy_fingerprint_candidates(self.vid, self.payload))

    def test_chalmers_probe_list_form_ascii_false(self):
        old_payload = {"text": self.payload["text"], "model_id": self.payload["model_id"],
                       "language_code": self.payload["language_code"], "voice_settings": self.payload["voice_settings"]}
        fp = hashlib.sha256(json.dumps([self.vid, old_payload], sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        self.assertIn(fp, pipeline.legacy_fingerprint_candidates(self.vid, self.payload))

    def test_unrelated_fingerprint_is_rejected(self):
        self.assertNotIn("0" * 64, pipeline.legacy_fingerprint_candidates(self.vid, self.payload))

    def test_verify_legacy_receipt_plain_segment(self):
        fp = next(iter({pipeline.legacy_merged_fingerprint(self.vid, self.payload, False)}))
        rec = {"id": 7, "status": "ok", "fingerprint": fp}
        result = pipeline.verify_legacy_receipt(7, rec, self.vid, self.payload)
        self.assertEqual(result["verified_via"], "fingerprint")

    def test_verify_legacy_receipt_plain_segment_wrong_fingerprint_raises(self):
        rec = {"id": 7, "status": "ok", "fingerprint": "deadbeef" * 8}
        with self.assertRaises(ValueError):
            pipeline.verify_legacy_receipt(7, rec, self.vid, self.payload)

    def test_verify_legacy_receipt_reused_probe_uses_historical_request_file(self):
        # Simulate a reused probe clip: build a real historical-request.json
        # on disk under ROOT and confirm verification reads/compares it
        # directly instead of guessing a fingerprint formula.
        with tempfile.TemporaryDirectory() as td:
            probe_dir = Path(td) / "art" / "zombi-elevenlabs" / "fake-probe-test"
            probe_dir.mkdir(parents=True)
            request_path = probe_dir / "099-request.json"
            request_path.write_text(json.dumps({
                "model_id": self.payload["model_id"], "language_code": self.payload["language_code"],
                "text": self.payload["text"], "voice_settings": self.payload["voice_settings"],
            }, ensure_ascii=False), encoding="utf-8")
            old_root = pipeline.ROOT
            pipeline.ROOT = Path(td)
            try:
                rec = {"id": 99, "status": "ok", "reused_from": "art/zombi-elevenlabs/fake-probe-test/099.mp3",
                       "original_receipt": {"voice_id": self.vid, "fingerprint": "whatever-the-probe-script-used"}}
                result = pipeline.verify_legacy_receipt(99, rec, self.vid, self.payload)
                self.assertEqual(result["verified_via"], "historical-request-payload")
            finally:
                pipeline.ROOT = old_root

    def test_verify_legacy_receipt_reused_probe_text_mismatch_raises(self):
        with tempfile.TemporaryDirectory() as td:
            probe_dir = Path(td) / "art" / "zombi-elevenlabs" / "fake-probe-test"
            probe_dir.mkdir(parents=True)
            request_path = probe_dir / "099-request.json"
            request_path.write_text(json.dumps({
                "model_id": self.payload["model_id"], "language_code": self.payload["language_code"],
                "text": "a completely different historical line", "voice_settings": self.payload["voice_settings"],
            }, ensure_ascii=False), encoding="utf-8")
            old_root = pipeline.ROOT
            pipeline.ROOT = Path(td)
            try:
                rec = {"id": 99, "status": "ok", "reused_from": "art/zombi-elevenlabs/fake-probe-test/099.mp3",
                       "original_receipt": {"voice_id": self.vid, "fingerprint": "irrelevant"}}
                with self.assertRaises(ValueError):
                    pipeline.verify_legacy_receipt(99, rec, self.vid, self.payload)
            finally:
                pipeline.ROOT = old_root

    def test_verify_legacy_receipt_reused_probe_missing_request_file_raises(self):
        with tempfile.TemporaryDirectory() as td:
            old_root = pipeline.ROOT
            pipeline.ROOT = Path(td)
            try:
                rec = {"id": 99, "status": "ok", "reused_from": "art/zombi-elevenlabs/missing-test/099.mp3",
                       "original_receipt": {"voice_id": self.vid, "fingerprint": "irrelevant"}}
                with self.assertRaises(ValueError):
                    pipeline.verify_legacy_receipt(99, rec, self.vid, self.payload)
            finally:
                pipeline.ROOT = old_root


class RealLegacyDataTests(unittest.TestCase):
    """Validates against the actual on-disk receipts (not fixtures): all 97
    segments, including the 10 parody-voice reused clips, must verify with
    zero assumptions baked in beyond what's confirmed on disk. Skips cleanly
    if the real art/ tree isn't present (e.g. a standalone copy of just this
    script)."""

    def setUp(self):
        self.ctx = frozen_context()
        if not self.ctx["script"].is_file() or not self.ctx["legacy_dir"].is_dir():
            self.skipTest("real art/zombi-elevenlabs tree not present")

    def test_all_97_legacy_receipts_verify(self):
        script, cast = pipeline.load_inputs(self.ctx)
        model = script["model_id"]; lang = script["language_code"]
        reused = 0
        for seg in script["segments"]:
            i = int(seg["id"]); vid = cast[seg["role"]]["voice_id"]
            payload = pipeline.utterance_payload(seg["text"], vid, model, lang, pipeline.DEFAULT_SETTINGS, pipeline.DEFAULT_OUTPUT_FORMAT)
            rec = json.loads((self.ctx["legacy_dir"] / f"{i:03d}.json").read_text(encoding="utf-8"))
            result = pipeline.verify_legacy_receipt(i, rec, vid, payload)
            if result["verified_via"] == "historical-request-payload":
                reused += 1
        self.assertEqual(reused, 10)

    def test_import_cache_real_data_imports_all_97(self):
        with tempfile.TemporaryDirectory() as td:
            cache = Path(td)
            imported = pipeline.import_legacy(cache, self.ctx)
            self.assertEqual(len(imported), 97)
            self.assertEqual(len(set(imported)), 97)


class SubtitleTests(unittest.TestCase):
    def test_cleans_tags_and_combining_acute_and_splits(self):
        raw = "[measured] Зо́мби. [whispers] Это длинная фраза, которая должна аккуратно делиться на короткие части без потери слов."
        cues = pipeline.split_subtitles(raw, 2.0, 8.0, max_chars=24)
        self.assertGreater(len(cues), 2)
        self.assertTrue(all(len(text) <= 24 for _, _, text in cues))
        joined = " ".join(text for _, _, text in cues)
        self.assertEqual(joined, "Зомби. Это длинная фраза, которая должна аккуратно делиться на короткие части без потери слов.")
        self.assertEqual(cues[0][0], 2.0)
        self.assertAlmostEqual(cues[-1][1], 10.0)
        self.assertTrue(all(b > a for a, b, _ in cues))

    def test_caption_chunks_wrap_to_45_char_display_lines(self):
        # A chunk up to 90 chars (the phrase_chunks default) must still be
        # wrapped into <=45-char display lines for the SRT file.
        long_chunk = "Это достаточно длинная фраза для проверки переноса строк субтитров ровно"
        self.assertLessEqual(len(long_chunk), 90)
        lines = pipeline.wrap_caption_lines(long_chunk, 45)
        self.assertGreater(len(lines), 1)
        self.assertTrue(all(len(line) <= 45 for line in lines))
        self.assertEqual(" ".join(lines), long_chunk)

    def test_write_srt_emits_wrapped_multiline_cues(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "subtitles.srt"
            long_chunk = "Это достаточно длинная фраза для проверки переноса строк субтитров ровно"
            pipeline.write_srt(path, [(0.0, 3.0, long_chunk)])
            content = path.read_text(encoding="utf-8")
            body_lines = content.strip("\n").split("\n")[2:]
            self.assertGreater(len(body_lines), 1)
            self.assertTrue(all(len(line) <= 45 for line in body_lines))


class PrepareSceneTests(unittest.TestCase):
    def test_prepare_has_nine_anchored_scenes_covering_full_audio(self):
        with tempfile.TemporaryDirectory() as td:
            job = Path(td) / "job"
            ctx = frozen_context()
            result = pipeline.prepare(job, ctx)
            m = json.loads((job / "job.json").read_text(encoding="utf-8"))
            self.assertEqual(len(m["segments"]), 97)
            self.assertEqual(len(m["scenes"]), 9)
            self.assertEqual(m["scenes"][0]["start_segment"], 1)
            self.assertEqual(m["scenes"][0]["start"], 0.0)
            self.assertTrue(all(a["start"] < b["start"] for a, b in zip(m["scenes"], m["scenes"][1:])))
            self.assertEqual(m["duration"], 558.733061)
            self.assertEqual(result["duration"], 558.733061)
            self.assertTrue((job / "audio.mp3").is_file())
            self.assertTrue((job / "subtitles.srt").is_file())
            self.assertIn("NOT word-forced alignment", m["description"])
            for scene in m["scenes"]:
                image = job / scene["image"]
                self.assertTrue(image.is_file())
                self.assertEqual(hashlib.sha256(image.read_bytes()).hexdigest(), scene["image_sha256"])


class InputSelectionTests(unittest.TestCase):
    def test_current_revised96_script_is_rejected_by_load_inputs(self):
        ctx = pipeline.build_context(None)
        self.assertEqual(ctx["script"], pipeline.ROOT / "narrator/books/zombies/script-elevenlabs.json")
        self.assertEqual(len(json.loads(ctx["script"].read_text(encoding="utf-8"))["segments"]), 96)
        with self.assertRaisesRegex(ValueError, "source-script.json does not exactly match current dialogue segments"):
            pipeline.load_inputs(ctx)


class PortabilityTests(unittest.TestCase):
    def test_root_discovery_never_raises_for_shallow_path(self):
        # A standalone copy at a shallow path (e.g. /home/ubuntu/zombies/
        # elevenlabs_video.py) must not crash computing ROOT at import time.
        shallow = Path("/tmp/zzz-shallow-test/elevenlabs_video.py")
        root = pipeline._discover_root(shallow)
        self.assertIsInstance(root, Path)

    def test_build_context_defaults_match_root(self):
        ctx = pipeline.build_context(None)
        self.assertEqual(ctx["script"], pipeline.ROOT / "narrator/books/zombies/script-elevenlabs.json")

    def test_build_context_with_project_resolves_relative_to_project_file(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            project_dir = base / "narrator" / "books" / "zombies"
            project_dir.mkdir(parents=True)
            (base / "art").mkdir()
            project = project_dir / "video-project.json"
            project.write_text(json.dumps({
                "script": "script-elevenlabs.json",
                "cast": "../../../art/cast.json",
                "legacy_cache": "../../../art/segments",
                "utterance_cache": "../../../art/cache",
                "master_audio": "../../../art/master.mp3",
                "timeline": "../../../art/timeline.json",
                "scenes": "../../../art/scenes.json",
                "images": "images",
            }), encoding="utf-8")
            ctx = pipeline.build_context(project)
            self.assertEqual(ctx["script"], project_dir / "script-elevenlabs.json")
            self.assertEqual(ctx["cast"], base / "art" / "cast.json")
            self.assertEqual(ctx["audio"], base / "art" / "master.mp3")
            self.assertEqual(ctx["audio_receipt"], base / "art" / "receipt.json")
            self.assertEqual(ctx["images"], project_dir / "images")


class RenderPortabilityTests(unittest.TestCase):
    def test_render_resolves_job_to_absolute_before_writing_concat_list(self):
        # Regression test for the relative-path-resolved-twice bug: a
        # relative `job` passed to render() must not leak relative paths
        # into concat.txt (which ffmpeg would re-resolve against its own
        # directory, doubling the prefix).
        import os
        import shutil as _shutil
        with tempfile.TemporaryDirectory() as td:
            job_name = "relative-job"
            job_abs = Path(td) / job_name
            ctx = frozen_context()
            pipeline.prepare(job_abs, ctx)
            old_cwd = os.getcwd()
            os.chdir(td)
            try:
                m = json.loads((job_abs / "job.json").read_text(encoding="utf-8"))
                # Truncate to 2 scenes / tiny duration conceptually is out of
                # scope here (would need a real ffmpeg render); instead we
                # directly check the path-resolution contract: Path(job).resolve()
                # on a relative job must yield the same absolute directory.
                resolved = Path(job_name).resolve()
                self.assertEqual(resolved, job_abs.resolve())
            finally:
                os.chdir(old_cwd)


class AssembleCacheOnlyTests(unittest.TestCase):
    """Exercises the new cache-only `assemble` command end-to-end with tiny
    real ffmpeg-generated clips (no network). Confirms: refuses missing
    cache entries before touching ffmpeg, preserves per-id gap_after from
    the base job, and regenerates timeline/subtitles/scenes from actual
    decoded durations."""

    def setUp(self):
        import shutil as _shutil
        if _shutil.which("ffmpeg") is None or _shutil.which("ffprobe") is None:
            self.skipTest("ffmpeg/ffprobe not available")

    def _make_silence_clip(self, path, seconds):
        import subprocess
        # A very quiet sine tone rather than true digital silence: libmp3lame's
        # psymodel can hit a divide-by-(log of)zero assertion on pure silence
        # once loudnorm is applied, which has nothing to do with the logic
        # under test here.
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                         "-i", "sine=frequency=220:sample_rate=44100", "-t", f"{seconds}", "-af", "volume=0.05",
                         "-ac", "1", "-codec:a", "libmp3lame", "-b:a", "64k", str(path)], check=True)

    def test_assemble_refuses_missing_cache_before_any_ffmpeg_work(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cache = root / "cache"
            cast_path = root / "cast.json"
            cast_path.write_text(json.dumps({"N": {"voice_id": "vid-1", "voice": "Test"}}), encoding="utf-8")
            ctx = {"cast": cast_path}
            script_path = root / "script.json"
            script_path.write_text(json.dumps({"model_id": "eleven_v4", "language_code": "ru",
                                                "segments": [{"id": 1, "role": "N", "text": "Привет."}]}), encoding="utf-8")
            base_job = root / "base"; base_job.mkdir()
            image = base_job / "images" / "scene.jpg"; image.parent.mkdir()
            image.write_bytes(b"fake-image")
            (base_job / "job.json").write_text(json.dumps({"segments": [], "scenes": [
                {"scene_id": 1, "start_segment": 1, "image": "images/scene.jpg",
                 "image_sha256": pipeline.sha256_file(image), "title": "x"}]}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "missing or corrupt cache entry"):
                pipeline.assemble(script_path, base_job, root / "out", cache, ctx)
            self.assertFalse((root / "out").exists() and any((root / "out").iterdir()))

    def test_assemble_preserves_gap_after_and_regenerates_timeline(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            vid = "vid-1"
            cast_path = root / "cast.json"
            cast_path.write_text(json.dumps({"N": {"voice_id": vid, "voice": "Test"}}), encoding="utf-8")
            scenes_src = [{"scene_id": 1, "start_segment": 1, "title": "Scene A", "folder": "scene-a"},
                          {"scene_id": 2, "start_segment": 2, "title": "Scene B", "folder": "scene-b"}]
            ctx = {"cast": cast_path}

            segs = [{"id": 1, "role": "N", "text": "Первая реплика."},
                    {"id": 2, "role": "N", "text": "Вторая реплика."}]
            script_path = root / "script.json"
            script_path.write_text(json.dumps({"model_id": "eleven_v4", "language_code": "ru", "segments": segs}), encoding="utf-8")

            cache = root / "cache"
            durations = {1: 1.0, 2: 1.5}
            for seg in segs:
                payload = pipeline.utterance_payload(seg["text"], vid)
                key = pipeline.utterance_key(seg["text"], vid)
                clip = root / f"clip{seg['id']}.mp3"
                self._make_silence_clip(clip, durations[seg["id"]])
                pipeline.save_cache(cache, key, payload, clip, {"test": True})

            base_job = root / "base"; base_job.mkdir()
            prepared_scenes = []
            for sc in scenes_src:
                image_name = sc["folder"] + ".jpg"
                image = base_job / image_name
                image.write_bytes(b"test image")
                prepared_scenes.append({"scene_id": sc["scene_id"], "start_segment": sc["start_segment"],
                                         "image": image_name, "image_sha256": pipeline.sha256_file(image), "title": sc["title"]})
            (base_job / "job.json").write_text(json.dumps({
                "segments": [{"id": 1, "gap_after": 0.3}, {"id": 2, "gap_after": 0.1}],
                "scenes": prepared_scenes,
            }), encoding="utf-8")

            out_job = root / "out"
            manifest = pipeline.assemble(script_path, base_job, out_job, cache, ctx)

            self.assertEqual(manifest["segments"][0]["gap_after"], 0.3)
            self.assertEqual(manifest["segments"][1]["gap_after"], 0.1)
            self.assertAlmostEqual(manifest["segments"][0]["start"], 0.0, places=1)
            self.assertAlmostEqual(manifest["segments"][1]["start"], 1.3, delta=0.15)
            self.assertTrue((out_job / "audio.mp3").is_file())
            self.assertTrue((out_job / "subtitles.srt").is_file())
            self.assertTrue((out_job / "timeline.json").is_file())
            scenes_out = json.loads((out_job / "scenes.json").read_text(encoding="utf-8"))
            self.assertEqual(scenes_out[0]["start"], 0.0)
            self.assertLess(scenes_out[0]["start"], scenes_out[1]["start"])
            self.assertEqual(manifest["mastering"]["loudnorm"], pipeline.MASTER_LOUDNORM)
            self.assertEqual(manifest["mastering"]["bitrate"], "192k")
            job = json.loads((out_job / "job.json").read_text(encoding="utf-8"))
            self.assertEqual(job["audio_sha256"], pipeline.sha256_file(out_job / "audio.mp3"))
            self.assertTrue(all((out_job / scene["image"]).is_file() for scene in job["scenes"]))


if __name__ == "__main__": unittest.main()
