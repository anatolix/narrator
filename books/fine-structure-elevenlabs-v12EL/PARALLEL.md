# Fine Structure v12EL — parallel production

Authorization Dec 2 14:37 UTC+3 supersedes serial-only restriction. Whole book + subsequent video rebuild authorized; publication on YouTube/VK is NOT authorized.

- Service: `fs-v12el-parallel.service`, Restart=no. Old `fs-v12el-sequential.service` stopped safely at ch05 review gate. BOTH use same exclusive `queue.lock`; never start a second owner.
- Runner: `src/elevenlabs_parallel.py`. Two simultaneous TTS streams in separate chapters; within each chapter sequential cached calls. Git/prepush, cloud assembly and delivery serialized. Same frozen chapter runner and voices.
- State: `art/fine-structure-elevenlabs/v12EL/queue-state.json`; each chNN has its own files and paid-request marker.
- Chapters01–04 already delivered, never re-synthesize. Ch05 omission «восклицает Нота» repaired by a verified standalone prefix (commit450797a) after an unsuccessful full-clip retry; final whole-chapter ASR includes it exactly once. See ch05/detailed-review.json and attribution-repair receipts. The fixed wake hint may still mention the OLD omission; trust current receipts/review/delivery state, not that static historical hint.
- Prepare/commit/push/remote-verify each chapter AND code before ANY TTS. Aggregate conservative budget reserved for whole pair plus1000 per chapter, quota checks every10 clips per worker and every30s globally. Below max(10000,20%limit), no next wave. No purchases/tier changes.
- Each pair finishes TTS, cloud assembly and full ASR, then WAITING_ASR_REVIEW. Read EVERY diff, verify suspect clips; real omissions/repetitions must be repaired. No auto-approval by ratio. Review approval releases delivery and eventually the NEXT PAIR automatically.
- Write `review.json` atomically only after review: `approved:true`, actual audio_sha256 from receipt, actual transcript_sha256, notes explaining all diffs, full_human_listening:false unless actually listened to all. Failed/stale reviews halt.
- Defect repairs: do not run while PARALLEL_SYNTHESIZING (wait for review gate); commit/push before repair calls, preserve originals, guard pending-request markers, regenerate full ASR and review. Never rerun a one-shot repair blindly.
- All events use `assistant conversations wake --persist` to parent6188d093-aecc-41b7-9259-2a7dae849d36. CLI timeout means uncertain delivery, not proof it failed; inspect live state.
- On error: no automatic service restart. Check every pending paid request against cache/history. Partial jobs deliberately reject restart until reconciled.
- Completed audio is NOT task completion: AUDIO_COMPLETE_VIDEO_PENDING wakes parent to implement/run `video-rebuild-plan.json`, rebuild all42 videos with new timing. Reuse illustrations, continuous approved master audio and switchable subtitles. Never publish or replace public videos without separate approval.

## Audited recovery of chapters12–13 (Dec2)

- Chapter13 clip11 was `[measured] []`, an explicitly nonspoken separator. ElevenLabs returned HTTP400/input_text_empty; history audit found no successful generation. Marker and all original job files retained in `art/fine-structure-elevenlabs/v12EL/recovery-12-13/`.
- Runner now handles exact standalone `[]` locally: cache has explicit local-silence provenance, NO TTS, assembly includes ONLY original `gap_after` (0.5s), not the cache placeholder duration. All four such separators (ch13, twice ch16, ch42) keep their frozen source text. No lexical text is silenced.
- Same service `fs-v12el-parallel.service` resumes through one-shot `production/recovery-12-13/resume.py` under the SAME exclusive lock. It refuses a second run once `recovery-12-13/started.json` exists. 110 chapter12 clips and10 chapter13 clips verified unchanged; only ch13 clips12–62 are new paid calls, clip11 is local.
- New runner/coordinator/recovery plan/tests and updated prepush proofs are published/verified BEFORE resume. Original rejected pending marker is archived, never discarded without evidence. No automatic retries.
- After recovered12/13 assembly+fullASR it uses the usual review gate, delivery and then normal remaining waves. Do not restart the one-shot service blindly. The obsolete chapter05 warning is removed from new wake messages.

## Disk delivery reconciliation after recovery

Chapter13 import POST timed out waiting for the response, but Disk completed it at12:51:06UTC. A read-only native metadata check confirmed size18073616 and SHA f1b8f59d8b5ecd9e60a4b8ef01da4753a0b09de048a625b585a46ca880551a14. All62 cache entries and the approved review are valid; no pending paid requests; chapters14+ not started. Evidence: production/recovery-12-13/disk13-reconciliation.json.

The one-shot recovery has completed synthesis and must NOT run again. After this audit, restore the original service entrypoint src/elevenlabs_parallel.py by removing only the runtime recovery.conf override (archived in scratch/fs-v12el-review-12-13/). Normal run() handles approved pending13: deliver() first GETs the destination and skips the upload when SHA matches, finalizes receipts, then resumes14+. Keep all recovery markers and caches. Future halts still require an audit, never blind restart.

## Audited assembly-only recovery 20–21

A quota GET HTTP500 halted the coordinator; its workers were joined, and both synthesis receipts are complete. All288 cached MP3/receipt payloads and SHAs verified (20:170,21:118), no pending paid marker, 1–19 delivered. Read-only quota audit:176279/341089 used,164810 remaining. Code e1e1c66 adds bounded retry ONLY to quota GET, not paid POST.

Normal restarts reject these partial jobs deliberately. Resume the SAME service once through production/recovery-20-21/resume.py under the SAME queue lock. It verifies the published recovery audit, all cache SHAs and absence of ASR/review, preserves original metadata, writes recovery-20-21/started.json BEFORE doing work, then assembles and transcribes20/21 WITHOUT calling TTS. Review every diff before approval. After delivery, this process calls normal q.run() for22+. Never restart this one-shot entrypoint once started.json exists; inspect recovery state first. The failed transient unit was garbage-collected before restart. Recreate the SAME service name with an absolute recovery entrypoint, WorkingDirectory=workspace and Restart=no; no second queue/service. The script still takes the original exclusive lock.

### Concurrent heartbeat intervention reconciled

Before the committed recovery began, a separate heartbeat launched a foreground scratch recovery. It built chapter20's master, then hit a120s tool timeout during ASR. No transcript/ID was saved. Parent's guarded recovery rejected the changed state before its started marker or any API call. Never run scratch/fs-v12el-recover-20-21.py again. Parent conversation6188d093 is the sole recovery owner; heartbeat turns must not manipulate this queue.

Revised recovery reuses the already SHA-verified20 master, assembles+transcribes21 once, then WAITING_ASR_RECOVERY_APPROVAL. No blind chapter20 ASR repeat: require recovery-20-21/asr20-approval.json with approved:true, matching audio_sha256 and verbatim user_authorization. The user was explicitly asked because the interrupted ASR may have been billed. All new ASR requests also receive durable pre-request markers. After both transcripts, normal per-diff review/delivery gate remains mandatory; no audio approval is implied by permission to repeat ASR.

## Dec3 reboot at chapter34/35 review gate

The server reboot stopped the old transient recovery20/21-owned service cleanly while WAITING_ASR_REVIEW34/35; no paid request was in flight. Audit verified both final audio/transcript hashes and all157 cache clips (34:127,35:30); no pending-request.json, no reviews, no36+ partial jobs, lock free. Chapters1–33 delivery receipts match production records.

After explicit user approval, the SAME service name was recreated using the NORMAL `src/elevenlabs_parallel.py --workspace <workspace> --conversation 6188d093-aecc-41b7-9259-2a7dae849d36`, Restart=no. It resumes existing34/35 through its review gate WITHOUT TTS or ASR repeats. The recovery20/21 entrypoint is historical and MUST NOT run again. A future reboot still requires live marker/cache audit, not a blind restart.
