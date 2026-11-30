"""Offline tests for the optional `--scene-map` override on `assemble`.

These tests use tiny synthetic fixtures under a TemporaryDirectory: no
network, paid TTS, or full video rendering. The legacy-data suite separately
uses frozen v3 fixtures and checks that the revised script is rejected by
the historical load_inputs() guard.

Covers, in order:
  * load_scene_map() validation in isolation (unique IDs, existing segment
    IDs, strictly-increasing anchors by segment order, image existence,
    image checksum, first-anchor-at-segment-1).
  * validation happens before any cache lookup/ffmpeg work (assemble() must
    raise from a bad scene map with zero mp3s cached and no out_job writes).
  * assemble() without --scene-map is byte-identical in behavior to before
    this change (uses base_job's job.json scenes, as already covered by
    test_elevenlabs_video.py's AssembleCacheOnlyTests -- re-asserted here
    minimally as a regression guard).
  * assemble() with --scene-map pulls scene images from ctx['images']
    instead of base_job, and the regenerated scenes.json/job.json reflect
    the overriding map.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "elevenlabs_video.py"
spec = importlib.util.spec_from_file_location("elevenlabs_video_scene_override", MODULE)
pipeline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pipeline)


def _make_tiny_clip(path: Path, seconds: float) -> None:
    # A quiet sine tone, not true digital silence: libmp3lame's psymodel can
    # hit a divide-by-(log of)zero assertion on pure silence once loudnorm
    # is applied in assemble(), unrelated to the logic under test here.
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
         "-i", "sine=frequency=330:sample_rate=44100", "-t", f"{seconds}", "-af", "volume=0.05",
         "-ac", "1", "-codec:a", "libmp3lame", "-b:a", "64k", str(path)],
        check=True,
    )


class LoadSceneMapValidationTests(unittest.TestCase):
    """Exercises load_scene_map() directly, with no cache/ffmpeg involved."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.images = self.root / "images"
        self.images.mkdir()
        for folder in ("a", "b", "c"):
            (self.images / f"{folder}.jpg").write_bytes(f"fake-image-{folder}".encode())
        self.segment_ids = {1, 2, 3, 4, 5}

    def tearDown(self):
        self.temp.cleanup()

    def _write_map(self, entries):
        path = self.root / "scenes.json"
        path.write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
        return path

    def test_valid_map_loads_and_normalizes(self):
        entries = [
            {"id": 1, "start_segment": 1, "title": "A", "folder": "a"},
            {"id": 2, "start_segment": 3, "title": "B", "folder": "b"},
            {"id": 3, "start_segment": 5, "title": "C", "folder": "c"},
        ]
        path = self._write_map(entries)
        scenes = pipeline.load_scene_map(path, self.segment_ids, self.images)
        self.assertEqual(len(scenes), 3)
        self.assertEqual(scenes[0]["start_segment"], 1)
        self.assertEqual(scenes[1]["image"], "images/b.jpg")
        self.assertEqual(scenes[1]["image_sha256"], pipeline.sha256_file(self.images / "b.jpg"))

    def test_rejects_non_array(self):
        path = self.root / "scenes.json"
        path.write_text(json.dumps({"id": 1}), encoding="utf-8")
        with self.assertRaises(ValueError):
            pipeline.load_scene_map(path, self.segment_ids, self.images)

    def test_rejects_empty_array(self):
        path = self._write_map([])
        with self.assertRaises(ValueError):
            pipeline.load_scene_map(path, self.segment_ids, self.images)

    def test_rejects_missing_required_field(self):
        path = self._write_map([{"id": 1, "start_segment": 1, "title": "A"}])
        with self.assertRaisesRegex(ValueError, "missing"):
            pipeline.load_scene_map(path, self.segment_ids, self.images)

    def test_rejects_duplicate_scene_ids(self):
        entries = [
            {"id": 1, "start_segment": 1, "title": "A", "folder": "a"},
            {"id": 1, "start_segment": 3, "title": "B", "folder": "b"},
        ]
        path = self._write_map(entries)
        with self.assertRaisesRegex(ValueError, "duplicate scene ID"):
            pipeline.load_scene_map(path, self.segment_ids, self.images)

    def test_rejects_unknown_segment_id(self):
        entries = [
            {"id": 1, "start_segment": 1, "title": "A", "folder": "a"},
            {"id": 2, "start_segment": 999, "title": "B", "folder": "b"},
        ]
        path = self._write_map(entries)
        with self.assertRaisesRegex(ValueError, "missing from script"):
            pipeline.load_scene_map(path, self.segment_ids, self.images)

    def test_rejects_non_increasing_anchors(self):
        entries = [
            {"id": 1, "start_segment": 1, "title": "A", "folder": "a"},
            {"id": 2, "start_segment": 3, "title": "B", "folder": "b"},
            {"id": 3, "start_segment": 3, "title": "C", "folder": "c"},
        ]
        path = self._write_map(entries)
        with self.assertRaisesRegex(ValueError, "strictly increasing"):
            pipeline.load_scene_map(path, self.segment_ids, self.images)

    def test_rejects_decreasing_anchors_out_of_segment_order(self):
        entries = [
            {"id": 1, "start_segment": 1, "title": "A", "folder": "a"},
            {"id": 2, "start_segment": 5, "title": "B", "folder": "b"},
            {"id": 3, "start_segment": 3, "title": "C", "folder": "c"},
        ]
        path = self._write_map(entries)
        with self.assertRaisesRegex(ValueError, "strictly increasing"):
            pipeline.load_scene_map(path, self.segment_ids, self.images)

    def test_rejects_first_anchor_not_at_segment_1(self):
        entries = [{"id": 1, "start_segment": 2, "title": "A", "folder": "a"}]
        path = self._write_map(entries)
        with self.assertRaisesRegex(ValueError, "first scene must anchor at segment 1"):
            pipeline.load_scene_map(path, self.segment_ids, self.images)

    def test_rejects_missing_image(self):
        entries = [{"id": 1, "start_segment": 1, "title": "A", "folder": "does-not-exist"}]
        path = self._write_map(entries)
        with self.assertRaisesRegex(ValueError, "scene image missing"):
            pipeline.load_scene_map(path, self.segment_ids, self.images)

    def test_rejects_checksum_mismatch_when_declared(self):
        entries = [{"id": 1, "start_segment": 1, "title": "A", "folder": "a", "image_sha256": "0" * 64}]
        path = self._write_map(entries)
        with self.assertRaisesRegex(ValueError, "checksum mismatch"):
            pipeline.load_scene_map(path, self.segment_ids, self.images)

    def test_accepts_matching_declared_checksum(self):
        real = pipeline.sha256_file(self.images / "a.jpg")
        entries = [{"id": 1, "start_segment": 1, "title": "A", "folder": "a", "image_sha256": real}]
        path = self._write_map(entries)
        scenes = pipeline.load_scene_map(path, self.segment_ids, self.images)
        self.assertEqual(scenes[0]["image_sha256"], real)

    def test_rejects_folder_path_traversal(self):
        entries = [{"id": 1, "start_segment": 1, "title": "A", "folder": "../escape"}]
        path = self._write_map(entries)
        with self.assertRaises(ValueError):
            pipeline.load_scene_map(path, self.segment_ids, self.images)


class AssembleSceneMapOverrideTests(unittest.TestCase):
    """End-to-end: assemble() with and without --scene-map, using tiny real
    ffmpeg clips (no network, no paid TTS, no full video render)."""

    def setUp(self):
        if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
            self.skipTest("ffmpeg/ffprobe not available")
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.vid = "vid-override"
        cast_path = self.root / "cast.json"
        cast_path.write_text(json.dumps({"N": {"voice_id": self.vid, "voice": "Test"}}), encoding="utf-8")

        self.segs = [
            {"id": 1, "role": "N", "text": "Первая реплика."},
            {"id": 2, "role": "N", "text": "Вторая реплика."},
            {"id": 3, "role": "N", "text": "Третья реплика."},
        ]
        self.script_path = self.root / "script.json"
        self.script_path.write_text(
            json.dumps({"model_id": "eleven_v4", "language_code": "ru", "segments": self.segs}),
            encoding="utf-8",
        )

        self.cache = self.root / "cache"
        durations = {1: 1.0, 2: 1.2, 3: 0.8}
        for seg in self.segs:
            payload = pipeline.utterance_payload(seg["text"], self.vid)
            key = pipeline.utterance_key(seg["text"], self.vid)
            clip = self.root / f"clip{seg['id']}.mp3"
            _make_tiny_clip(clip, durations[seg["id"]])
            pipeline.save_cache(self.cache, key, payload, clip, {"test": True})

        # base_job carries the OLD (unchanged) scene map: 2 scenes.
        self.base_job = self.root / "base"
        base_scenes_src = [
            {"scene_id": 1, "start_segment": 1, "title": "Old Scene A", "folder": "old-a"},
            {"scene_id": 2, "start_segment": 2, "title": "Old Scene B", "folder": "old-b"},
        ]
        base_prepared_scenes = []
        for sc in base_scenes_src:
            image_name = sc["folder"] + ".jpg"
            image = self.base_job / image_name
            image.parent.mkdir(parents=True, exist_ok=True)
            image.write_bytes(f"base-image-{sc['folder']}".encode())
            base_prepared_scenes.append({
                "scene_id": sc["scene_id"], "start_segment": sc["start_segment"],
                "image": image_name, "image_sha256": pipeline.sha256_file(image), "title": sc["title"],
            })
        (self.base_job / "job.json").write_text(json.dumps({
            "segments": [{"id": 1, "gap_after": 0.2}, {"id": 2, "gap_after": 0.1}, {"id": 3, "gap_after": 0.0}],
            "scenes": base_prepared_scenes,
        }), encoding="utf-8")

        # Project images directory (ctx['images']) carries the NEW map's images,
        # distinct from base_job's own images -- the override must read from here.
        self.project_images = self.root / "project-images"
        self.project_images.mkdir()
        for folder in ("new-a", "new-b", "new-c"):
            (self.project_images / f"{folder}.jpg").write_bytes(f"new-image-{folder}".encode())
        self.ctx = {"cast": cast_path, "images": self.project_images}

        self.scene_map_path = self.root / "scenes-override.json"
        self.scene_map_path.write_text(json.dumps([
            {"id": 10, "start_segment": 1, "title": "New Scene A", "folder": "new-a"},
            {"id": 11, "start_segment": 2, "title": "New Scene B", "folder": "new-b"},
            {"id": 12, "start_segment": 3, "title": "New Scene C", "folder": "new-c"},
        ], ensure_ascii=False), encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def test_without_flag_behavior_is_unchanged_uses_base_job_scenes(self):
        out_job = self.root / "out-default"
        manifest = pipeline.assemble(self.script_path, self.base_job, out_job, self.cache, self.ctx)
        self.assertEqual(len(manifest["scenes"]), 2)
        self.assertEqual(manifest["scenes"][0]["image"], "old-a.jpg")
        self.assertEqual(manifest["scenes"][1]["image"], "old-b.jpg")
        self.assertTrue((out_job / "old-a.jpg").is_file())

    def test_scene_map_override_sources_images_from_ctx_images(self):
        out_job = self.root / "out-override"
        manifest = pipeline.assemble(
            self.script_path, self.base_job, out_job, self.cache, self.ctx,
            scene_map=self.scene_map_path,
        )
        self.assertEqual(len(manifest["scenes"]), 3)
        self.assertEqual([s["scene_id"] for s in manifest["scenes"]], [10, 11, 12])
        self.assertEqual([s["start_segment"] for s in manifest["scenes"]], [1, 2, 3])
        self.assertEqual(manifest["scenes"][0]["start"], 0.0)
        self.assertTrue(all(a["start"] < b["start"] for a, b in zip(manifest["scenes"], manifest["scenes"][1:])))
        for sc in manifest["scenes"]:
            copied = out_job / sc["image"]
            self.assertTrue(copied.is_file())
            self.assertEqual(pipeline.sha256_file(copied), sc["image_sha256"])
            self.assertEqual(
                pipeline.sha256_file(copied),
                pipeline.sha256_file(self.project_images / f"{sc['folder']}.jpg"),
            )
        scenes_out = json.loads((out_job / "scenes.json").read_text(encoding="utf-8"))
        self.assertEqual([s["scene_id"] for s in scenes_out], [10, 11, 12])
        job = json.loads((out_job / "job.json").read_text(encoding="utf-8"))
        self.assertEqual(len(job["scenes"]), 3)

    def test_bad_scene_map_fails_before_any_cache_lookup_or_ffmpeg_work(self):
        bad_map = self.root / "bad-scenes.json"
        bad_map.write_text(json.dumps([
            {"id": 10, "start_segment": 1, "title": "A", "folder": "new-a"},
            {"id": 11, "start_segment": 999, "title": "Unknown anchor", "folder": "new-b"},
        ], ensure_ascii=False), encoding="utf-8")
        out_job = self.root / "out-bad"
        # A broken cache dir: if assemble() reached the cache-lookup loop it
        # would raise a *different* "missing or corrupt cache entry" error.
        # Getting the scene-map error instead proves validation ran first.
        broken_cache = self.root / "no-such-cache-dir"
        with self.assertRaisesRegex(ValueError, "missing from script"):
            pipeline.assemble(
                self.script_path, self.base_job, out_job, broken_cache, self.ctx,
                scene_map=bad_map,
            )
        self.assertFalse(out_job.exists())

    def test_scene_map_with_wrong_checksum_fails_before_ffmpeg_work(self):
        bad_map = self.root / "bad-checksum-scenes.json"
        bad_map.write_text(json.dumps([
            {"id": 10, "start_segment": 1, "title": "A", "folder": "new-a", "image_sha256": "f" * 64},
        ], ensure_ascii=False), encoding="utf-8")
        out_job = self.root / "out-bad-checksum"
        with self.assertRaisesRegex(ValueError, "checksum mismatch"):
            pipeline.assemble(
                self.script_path, self.base_job, out_job, self.cache, self.ctx,
                scene_map=bad_map,
            )
        self.assertFalse(out_job.exists())


if __name__ == "__main__":
    unittest.main()
