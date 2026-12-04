#!/usr/bin/env python3
"""One-shot delivery-only continuation. No synthesis, no service restart, same lock."""
import os,sys,time,fcntl,subprocess,shutil,hashlib
from pathlib import Path
W=Path.cwd();sys.path.insert(0,str(W/'narrator/src'))
from elevenlabs_parallel import ParallelQueue,validate_review
from elevenlabs_sequential import load,save,sha
root=W/'art/fine-structure-elevenlabs/v12EL';job=root/'ch42';folder=Path(__file__).resolve().parent;audit=root/'delivery-recovery-42'
lock=(root/'queue.lock').open('a')
for attempt in range(50):
 try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);break
 except BlockingIOError:
  if attempt==49:raise RuntimeError('Original owner still holds lock; no intervention')
  time.sleep(5)
# The original process must have exited naturally; never stop it or reuse its recovery.
state=subprocess.check_output(['systemctl','--user','show','fs-v12el-parallel.service','-p','MainPID','--value'],text=True).strip();assert state=='0',state
assert load(root/'queue-state.json')['stage']=='HALTED_ERROR';assert not (audit/'started.json').exists(),'No blind retry'
assert not (job/'pending-request.json').exists() and not (job/'delivery.json').exists()
expected='50dafd87fae8414c85ea0327bce40a7db5e3febfcbb89d57e4dd23827587f25d';a=load(job/'audio-receipt.json');assert a['sha256']==expected and sha(job/a['file'])==expected
review=validate_review(job);assert review['review_commit']=='3189e3fc5366fe6e81503b2d2b5c743295b9a8b2'
# Utilities only: never construct/run a new Queue or call synthesis/recovery entrypoints.
q=object.__new__(ParallelQueue);q.w=W;q.repo=W/'narrator';q.project=q.repo/'books/fine-structure-elevenlabs-v12EL';q.root=root;q.state=root/'queue-state.json';q.runner=q.repo/'src/elevenlabs_chapter_audio.py';q.lock=lock;q.conversation='6188d093-aecc-41b7-9259-2a7dae849d36';q.cli=shutil.which('assistant');q.env={**os.environ,'GIT_SSH_COMMAND':f'ssh -i {W}/.ssh/id_ed25519 -o IdentitiesOnly=yes -o ConnectTimeout=20'}
prod=load(q.project/'production.json');assert all(prod[f'chapter_{n:02}']['status']=='DELIVERED' for n in range(1,42));assert q.pending()==[42]
head=q.git('rev-parse','HEAD');assert q.git('ls-remote','origin','refs/heads/main').split()[0]==head
for f in [Path(__file__).resolve(),folder/'audit.json',q.repo/'src/elevenlabs_sequential.py',q.repo/'src/elevenlabs_parallel.py']:
 assert hashlib.sha256(q.cmd(['git','-C',q.repo,'show',head+':'+str(f.relative_to(q.repo))])).hexdigest()==sha(f)
# Earlier failure was at the destination GET assertion, before any S3 upload/import POST.
# Once this marker exists, any new failure must be reconciled via read-only Disk metadata.
audit.mkdir(exist_ok=True);save(audit/'before-state.json',load(q.state));save(audit/'started.json',{'commit':head,'audio_sha256':expected,'started':time.time(),'scope':'finish_reviewed42 only; no TTS/ASR/run/service operations'})
try:
 q.finish_reviewed(42)
 d=load(job/'delivery.json');assert (d['sha256'],d['size'])==(expected,a['bytes'])
 prod=load(q.project/'production.json');assert all(prod[f'chapter_{n:02}']['status']=='DELIVERED' for n in range(1,43))
 q.status('AUDIO_COMPLETE_VIDEO_PENDING',video_plan=str(q.project/'video-rebuild-plan.json'))
 save(audit/'receipt.json',{'completed':time.time(),'delivery':d,'new_tts_calls':0,'new_asr_calls':0,'service_restarted':False})
 print('ALL42 AUDIO DELIVERED; VIDEO REBUILD REQUIRED',flush=True)
except Exception as e:
 q.status('HALTED_ERROR',previous_stage='DELIVERING',chapters=[42],pending_reviews=q.pending(),error_type=type(e).__name__)
 raise
