#!/usr/bin/env python3
"""One-shot assembly-only recovery. All 288 paid TTS results must already exist."""
import hashlib,shutil,sys,time,traceback
from pathlib import Path
W=Path(__file__).resolve().parents[5]
assert (W/'narrator/src/elevenlabs_parallel.py').exists()
sys.path.insert(0,str(W/'narrator/src'))
import elevenlabs_chapter_audio as a
from elevenlabs_parallel import ParallelQueue
from elevenlabs_sequential import load,save,sha

def verify(q,spec):
 assert not list(q.root.glob('ch*/pending-request.json')), 'Uncertain paid request; do not retry'
 prod=load(q.project/'production.json')
 assert all(prod[f'chapter_{n:02}']['status']=='DELIVERED' for n in range(1,20))
 for n in [20,21]:
  job=q.root/f'ch{n}';a.ROOT=job;a.PLAN=load(job/'plan.json');a.EXPECTED_CHAPTER=n;a.guard()
  assert sha(job/'plan.json')==spec['jobs'][str(n)]['plan_sha256']
  assert load(job/'synthesis-receipt.json')['status']=='complete'
  assert all(a.valid(c) for c in a.PLAN['chunks'])
  assert {str(c['id']):sha(a.entry(c)[1]) for c in a.PLAN['chunks']}==spec['jobs'][str(n)]['cache']

def main():
 global q
 q=ParallelQueue(W,'6188d093-aecc-41b7-9259-2a7dae849d36')
 folder=Path(__file__).resolve().parent;spec=load(folder/'audit.json');audit=q.root/'recovery-20-21'
 assert not (audit/'started.json').exists(), 'One-shot recovery; inspect instead of restarting'
 state=load(q.state);assert state['stage']=='HALTED_ERROR' and state['chapters']==[20,21]
 verify(q,spec)
 for n in [20,21]:
  job=q.root/f'ch{n}'
  assert not any((job/f).exists() for f in ['review.json','audio-receipt.json','transcript.json'])
 assert not any((q.root/f'ch{n}').exists() for n in range(22,43))
 head=q.git('rev-parse','HEAD');assert q.git('ls-remote','origin','refs/heads/main').split()[0]==head
 for p in [q.runner,q.repo/'src/elevenlabs_sequential.py',*q.publication_extras,folder/'audit.json',folder/'resume.py']:
  rel=str(p.relative_to(q.repo));assert hashlib.sha256(q.cmd(['git','-C',q.repo,'show',head+':'+rel])).hexdigest()==sha(p)
 audit.mkdir(exist_ok=True)
 for n in [20,21]:
  backup=audit/f'ch{n}';backup.mkdir(exist_ok=False)
  for p in (q.root/f'ch{n}').iterdir():
   if p.is_file():shutil.copy2(p,backup/p.name)
 save(audit/'started.json',{'commit':head,'time':time.time(),'new_tts_requests':0,'cache_count':288})
 # No synthesize method is invoked for this recovery. Original cache/proofs stay intact.
 for n in [20,21]:
  job=q.root/f'ch{n}'
  q.status('ASSEMBLING',n,chapters=[20,21]);q.assemble(job,n)
  q.status('TRANSCRIBING',n,chapters=[20,21]);q.local_stage('transcribe',job,n);q.compare(job)
 verify(q,spec)
 save(audit/'receipt.json',{'commit':head,'cached_clips_unchanged':288,'new_tts_requests':0,'review':'REQUIRED','chapters':[20,21]})
 q.review_gate([20,21])
 q.run()  # Future waves retain original quota, prepush and explicit review guards.

if __name__=='__main__':
 try:main()
 except Exception:
  traceback.print_exc()
  if 'q' in globals():
   old=load(q.state);q.status('HALTED_ERROR',previous_stage=old.get('stage'),chapters=old.get('chapters'),pending_reviews=q.pending())
   q.wake('Assembly-only recovery halted. Inspect recovery-20-21 markers and logs; no blind restart.')
  raise
