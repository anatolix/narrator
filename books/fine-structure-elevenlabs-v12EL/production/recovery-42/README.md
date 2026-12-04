# Chapter42 quota-GET recovery — authorized 2026-12-04

Anatoly: «Восстанавливай». Same fs-v12el-parallel.service and queue.lock, Restart=no.
Original immutable audit recorded before permission; authorization.json supersedes its resume_authorized:false.

Failure: readonly quota GET ReadTimeout before clip341, no paid POST started.
702 chunk positions; 340 valid (339 distinct cache MP3s due payload reuse); missing341–702.
Recovery preserves audio AND receipt hashes of all340, unchanged source/plan/cast/voices/stress.
Reserve69572+1000 credits for missing text, not the full original chapter cost.

Runner: at most5 readonly GET attempts on Timeout/ConnectionError or5xx, waits2/4/8/16s.
All other HTTP statuses fail immediately (including429); redirects disabled. No global session retry adapter.
TTS and ASR POST still single attempt. Pending markers retained on paid uncertainty.

Publish and remote-verify runner, tests and this folder BEFORE launch.
Run resume.py --check-only for live quota/source/cache validation without starting synthesis.
One-shot marker art/fine-structure-elevenlabs/v12EL/recovery-42/started.json prevents reruns.
Backup all old metadata/proof/log before refreshing proof. Keep original synthesis receipt in before/.
Cloud assembly then single guarded full-ASR, all differences individually reviewed BEFORE runtime approval.
No automatic approvals. Review gate then ordinary queue finalization; all42 video rebuild remains required.
Do not restart this one-shot after any failure or completed run; audit first.
