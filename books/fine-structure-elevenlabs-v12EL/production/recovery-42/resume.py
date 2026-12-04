#!/usr/bin/env python3
"""One-shot, explicitly authorized recovery of the quota-GET halt before clip341."""
import argparse,hashlib,shutil,sys,time,traceback
from pathlib import Path
W=Path(__file__).resolve().parents[5]
sys.path.insert(0,str(W/'narrator/src'))
import elevenlabs_chapter_audio as a
from elevenlabs_parallel import ParallelQueue,wave_fits
from elevenlabs_sequential import load,save,sha

def verify_cache(job,spec,complete=False):
 a.ROOT=job;a.PLAN=load(job/'plan.json');a.EXPECTED_CHAPTER=42;a.guard()
 assert len(a.PLAN['chunks'])==702
 for name in ['plan.json','source-script.json','human.md','cast.json']:
  assert sha(job/name)==spec['source_files'][name], 'Source changed: '+name
 for item in spec['valid_cached']:
  c=a.PLAN['chunks'][item['id']-1];_,audio,receipt=a.entry(c)
  assert a.valid(c) and sha(audio)==item['sha256'] and sha(receipt)==item['receipt_sha256'], 'Existing cache changed'
 assert [v['id'] for v in spec['valid_cached']]==list(range(1,341))
 missing=[c['id'] for c in a.PLAN['chunks'] if not a.valid(c)]
 assert missing==([] if complete else list(range(341,703))), 'Unexpected cache boundary'
 assert not list(job.parent.glob('ch*/pending-request.json')), 'Uncertain paid request'
 assert not list((job/'cache').glob('*.tmp*')), 'Partial cache file'
 return a.PLAN

def preflight(q,folder,spec,audit):
 assert not (audit/'started.json').exists(), 'One-shot already started; inspect, never rerun'
 state=load(q.state)
 assert state['stage']=='HALTED_ERROR' and state['chapters']==[42] and not state['pending_reviews']
 authorization=load(folder/'authorization.json')
 assert authorization['approved'] is True and authorization['user_message']=='Восстанавливай'
 prod=load(q.project/'production.json')
 assert all(prod[f'chapter_{n:02}']['status']=='DELIVERED' for n in range(1,42))
 assert prod['authorized_synthesis_chapters']==list(range(1,43))
 assert prod['execution_policy']['publish_before_api'] and prod['execution_policy']['require_asr_review_before_delivery']
 job=q.root/'ch42';plan=verify_cache(job,spec)
 for name,digest in spec['source_files'].items():assert sha(job/name)==digest,name
 for name in ['audio-receipt.json','transcript.json','transcript-audio.json','speech-comparison.json','review.json','delivery.json']:
  assert not (job/name).exists(), 'Unexpected stage artifact: '+name
 old=load(job/'prepush-proof.json');assert old['commit']==spec['source_commit']
 head=q.git('rev-parse','HEAD');assert q.git('ls-remote','origin','refs/heads/main').split()[0]==head
 # Verify every originally published input, plus all recovery code/evidence/tests.
 paths=set(old['files'])|{str(p.relative_to(q.repo)) for p in folder.iterdir() if p.is_file()}|{'src/tests/test_elevenlabs_quota_retry.py'}
 blobs={}
 for rel in sorted(paths):
  p=q.repo/rel;digest=sha(p)
  assert hashlib.sha256(q.cmd(['git','-C',q.repo,'show',head+':'+rel])).hexdigest()==digest, 'Unpublished '+rel
  if rel in old['files'] and rel!='src/elevenlabs_chapter_audio.py':assert digest==old['files'][rel], 'Unrelated source drift: '+rel
  blobs[rel]=digest
 cost=sum(len(c['text']) for c in plan['chunks'] if c['id']>=341)
 assert cost==spec['remaining_payload_characters']==69572
 quota=q.quota();assert wave_fits(quota,[cost]), 'Insufficient live recovery budget'
 return job,plan,head,blobs,cost,quota

def main(check_only=False):
 global q
 q=ParallelQueue(W,'6188d093-aecc-41b7-9259-2a7dae849d36')
 folder=Path(__file__).resolve().parent;spec=load(folder/'original-audit.json');audit=q.root/'recovery-42'
 job,plan,head,blobs,cost,quota=preflight(q,folder,spec,audit)
 if check_only:
  print('PREFLIGHT PASS:340 cached,362 missing; reserve',cost+1000,'live balance',quota['remaining']);return
 audit.mkdir(exist_ok=True)
 # Exclusive creation makes this one-shot even after an interrupted backup/proof refresh.
 with (audit/'started.json').open('x') as out:
  import json
  json.dump({'commit':head,'started':time.time(),'authorization':load(folder/'authorization.json'),'cached':340,'missing':362,'reserved_characters':cost,'quota':quota},out,ensure_ascii=False,indent=2)
 backup=audit/'before';backup.mkdir(exist_ok=False)
 for p in job.iterdir():
  if p.is_file() and p.suffix!='.mp3':shutil.copy2(p,backup/p.name)
 shutil.copy2(q.state,backup/'queue-state.json')
 save(job/'prepush-proof.json',{'chapter':42,'commit':head,'remote_verified':True,'plan_sha256':sha(job/'plan.json'),'runner_sha256':sha(q.runner),'files':blobs,'verified_at':time.time(),'recovery_of_commit':spec['source_commit']})
 # Only wave reservation metadata changes. The canonical plan/payloads remain byte-identical.
 reservation={**plan,'estimated_text_characters':cost}
 q.synthesize_wave([(job,q.project/'production/ch42',reservation,head)])
 verify_cache(job,spec,complete=True)
 receipt=load(job/'synthesis-receipt.json')
 assert receipt['status']=='complete' and receipt['reused_chunks']==list(range(1,341))
 assert all(341<=n<=702 for n in receipt['new_requests'])
 save(audit/'synthesis-completed.json',{'completed':time.time(),'receipt_sha256':sha(job/'synthesis-receipt.json'),'cached340_unchanged':True,'all702_valid':True,'new_requests':receipt['new_requests'],'local_silent_separators':receipt.get('local_silent_separators',[])})
 q.status('ASSEMBLING',42,chapters=[42]);q.assemble(job,42)
 assert not (job/'transcript.json').exists() and not (audit/'asr-request-started.json').exists()
 save(audit/'asr-request-started.json',{'started':time.time(),'audio_sha256':load(job/'audio-receipt.json')['sha256']})
 q.status('TRANSCRIBING',42,chapters=[42]);q.local_stage('transcribe',job,42);q.compare(job)
 save(audit/'asr-completed.json',{'completed':time.time(),'transcript_sha256':sha(job/'transcript.json')})
 verify_cache(job,spec,complete=True)
 save(audit/'receipt.json',{'commit':head,'cached340_unchanged':True,'all702_valid':True,'review':'REQUIRED','completed':time.time()})
 q.review_gate([42]);q.run()

if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--check-only',action='store_true');args=parser.parse_args()
 try:main(args.check_only)
 except Exception:
  traceback.print_exc()
  if 'q' in globals() and not args.check_only:
   previous=load(q.state);q.status('HALTED_ERROR',previous_stage=previous.get('stage'),chapters=[42],pending_reviews=q.pending())
   q.wake('One-shot recovery42 halted. Preserve cache and request markers. Do not retry or restart; inspect first.')
  raise
