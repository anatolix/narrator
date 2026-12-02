#!/usr/bin/env python3
"""One-shot recovery; reuse 288 TTS clips, audit ASR and require consent for uncertain repeat."""
import hashlib,shutil,sys,time,traceback
from pathlib import Path
W=Path(__file__).resolve().parents[5]
sys.path.insert(0,str(W/'narrator/src'))
import elevenlabs_chapter_audio as a
from elevenlabs_parallel import ParallelQueue
from elevenlabs_sequential import load,save,sha

def verify(q,spec):
 assert not list(q.root.glob('ch*/pending-request.json')), 'Uncertain TTS request; do not retry'
 prod=load(q.project/'production.json')
 assert all(prod[f'chapter_{n:02}']['status']=='DELIVERED' for n in range(1,20))
 for n in [20,21]:
  job=q.root/f'ch{n}';a.ROOT=job;a.PLAN=load(job/'plan.json');a.EXPECTED_CHAPTER=n;a.guard()
  assert sha(job/'plan.json')==spec['jobs'][str(n)]['plan_sha256']
  assert load(job/'synthesis-receipt.json')['status']=='complete'
  assert all(a.valid(c) for c in a.PLAN['chunks'])
  assert {str(c['id']):sha(a.entry(c)[1]) for c in a.PLAN['chunks']}==spec['jobs'][str(n)]['cache']

def transcribe_once(q,audit,n):
 job=q.root/f'ch{n}';marker=audit/f'asr{n}-request-started.json'
 assert not marker.exists() and not (job/'transcript.json').exists(), 'No blind ASR retry'
 save(marker,{'chapter':n,'audio_sha256':load(job/'audio-receipt.json')['sha256'],'started':time.time()})
 q.status('TRANSCRIBING',n,chapters=[20,21]);q.local_stage('transcribe',job,n);q.compare(job)
 save(audit/f'asr{n}-completed.json',{'transcript_sha256':sha(job/'transcript.json'),'completed':time.time()})

def main():
 global q
 q=ParallelQueue(W,'6188d093-aecc-41b7-9259-2a7dae849d36')
 folder=Path(__file__).resolve().parent;spec=load(folder/'audit.json');audit=q.root/'recovery-20-21'
 assert not (audit/'started.json').exists(), 'One-shot recovery; inspect instead of restarting'
 assert load(q.state)['stage']=='HALTED_ERROR'
 verify(q,spec)
 for n in [20,21]:
  assert not any((q.root/f'ch{n}'/f).exists() for f in ['review.json','transcript.json'])
 job20=q.root/'ch20';assert load(job20/'audio-receipt.json')==spec['ch20_existing_audio']
 assert sha(job20/spec['ch20_existing_audio']['file'])==spec['ch20_existing_audio']['sha256']
 assert not (q.root/'ch21/audio-receipt.json').exists()
 assert not any((q.root/f'ch{n}').exists() for n in range(22,43))
 head=q.git('rev-parse','HEAD');assert q.git('ls-remote','origin','refs/heads/main').split()[0]==head
 for p in [q.runner,q.repo/'src/elevenlabs_sequential.py',*q.publication_extras,folder/'audit.json',folder/'resume.py']:
  rel=str(p.relative_to(q.repo));assert hashlib.sha256(q.cmd(['git','-C',q.repo,'show',head+':'+rel])).hexdigest()==sha(p)
 audit.mkdir(exist_ok=True)
 for n in [20,21]:
  backup=audit/f'ch{n}';backup.mkdir(exist_ok=False)
  for p in (q.root/f'ch{n}').iterdir():
   if p.is_file() and p.suffix!='.mp3':shutil.copy2(p,backup/p.name)
 save(audit/'started.json',{'commit':head,'time':time.time(),'new_tts_requests':0,'cache_count':288})
 save(audit/'asr20-original-uncertain.json',{'audio_sha256':spec['ch20_existing_audio']['sha256'],'reason':spec['concurrent_recovery'],'repeat_requires_explicit_user_approval':True})
 # Finish the untouched chapter21. Chapter20 master already exists and is reused unchanged.
 job=q.root/'ch21';q.status('ASSEMBLING',21,chapters=[20,21]);q.assemble(job,21)
 transcribe_once(q,audit,21);verify(q,spec)
 consent=audit/'asr20-approval.json'
 if not consent.exists():
  q.status('WAITING_ASR_RECOVERY_APPROVAL',20,chapters=[20,21],pending_reviews=[21])
  q.wake('Chapter21 ready for diff review. Chapter20 ASR interrupted by concurrent heartbeat; await user permission for ONE possibly billed ASR repeat. Do not retry or restart. Recovery owns the lock.')
 while not consent.exists():time.sleep(10)
 approval=load(consent)
 assert approval['approved'] is True and approval['audio_sha256']==spec['ch20_existing_audio']['sha256'] and approval.get('user_authorization'), 'Explicit user approval required'
 transcribe_once(q,audit,20);verify(q,spec)
 save(audit/'receipt.json',{'commit':head,'cached_clips_unchanged':288,'new_tts_requests':0,'asr20_repeat_authorization':approval,'review':'REQUIRED','chapters':[20,21]})
 q.review_gate([20,21]);q.run()

if __name__=='__main__':
 try:main()
 except Exception:
  traceback.print_exc()
  if 'q' in globals():
   old=load(q.state);q.status('HALTED_ERROR',previous_stage=old.get('stage'),chapters=old.get('chapters'),pending_reviews=q.pending())
   q.wake('Audited recovery20-21 halted. Inspect request markers; no blind restart or ASR retry.')
  raise
