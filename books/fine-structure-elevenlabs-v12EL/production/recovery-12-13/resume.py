#!/usr/bin/env python3
"""Audited one-shot recovery of 12/13; SAME queue lock, no retry of rejected empty POST."""
import hashlib,json,os,shutil,sys,time,traceback
from pathlib import Path
W=Path.cwd();repo=W/'narrator';folder=Path(__file__).resolve().parent
sys.path.insert(0,str(repo/'src'))
import elevenlabs_chapter_audio as a
from elevenlabs_parallel import ParallelQueue
from elevenlabs_sequential import load,save,sha

def main():
 global q
 q=ParallelQueue(W,'6188d093-aecc-41b7-9259-2a7dae849d36')
 audit=q.root/'recovery-12-13';spec=load(folder/'recovery-plan.json')
 assert not (audit/'started.json').exists(),'One-shot recovery; inspect state instead of blind restart'
 state=load(q.state);assert state['stage']=='HALTED_ERROR' and state['chapters']==[12,13]
 assert spec['chapters']==[12,13]
 evidence=load(folder/'provider-audit.json');assert evidence['http_status']==400 and evidence['error']=='input_text_empty' and evidence['matching_successful_history_entries']==[]
 assert sha(q.root/'ch13/pending-request.json')==spec['pending_sha256']
 head=q.git('rev-parse','HEAD');assert q.git('ls-remote','origin','refs/heads/main').split()[0]==head
 paths=[q.runner,repo/'src/elevenlabs_sequential.py',*q.publication_extras,*[p for p in folder.iterdir() if p.is_file()]]
 entries=[]
 for n in [12,13]:
  job=q.root/f'ch{n:02}';prod=q.project/'production'/f'ch{n:02}'
  assert not (job/'review.json').exists() and not (job/'audio-receipt.json').exists()
  a.ROOT=job;a.PLAN=load(job/'plan.json');a.EXPECTED_CHAPTER=n;a.guard()
  assert sha(job/'plan.json')==spec['jobs'][str(n)]['plan_sha256']
  found={str(c['id']):sha(a.entry(c)[1]) for c in a.PLAN['chunks'] if a.valid(c)}
  assert found==spec['jobs'][str(n)]['valid_cache']
  if n==12:assert load(job/'synthesis-receipt.json')['status']=='complete' and not (job/'pending-request.json').exists()
  else:assert a.is_silent_separator(a.PLAN['chunks'][10]) and load(job/'pending-request.json')['chunk']==11
  for name in ['plan.json','source-script.json','human.md','cast.json']:
   assert sha(job/name)==sha(prod/name);paths.append(prod/name)
  entries.append((job,prod,a.PLAN,head))
 blobs={}
 for p in paths:
  rel=str(p.relative_to(repo));assert hashlib.sha256(q.cmd(['git','-C',repo,'show',head+':'+rel])).hexdigest()==sha(p);blobs[rel]=sha(p)
 audit.mkdir(exist_ok=True)
 for job,_,_,_ in entries:
  backup=audit/job.name;backup.mkdir(exist_ok=False)
  for p in job.iterdir():
   if p.is_file():shutil.copy2(p,backup/p.name)
 save(audit/'started.json',{'commit':head,'spec':spec,'time':time.time()})
 for job,_,plan,_ in entries:
  proof=load(job/'prepush-proof.json');proof.update(commit=head,runner_sha256=sha(q.runner),files=blobs,remote_verified=True,recovery_commit=head,original_proof=str(audit/job.name/'prepush-proof.json'));save(job/'prepush-proof.json',proof)
 # Preserve rejected marker byte-for-byte before removing it from the active job.
 pending=q.root/'ch13/pending-request.json';assert sha(audit/'ch13/pending-request.json')==sha(pending);pending.unlink()
 q.synthesize_wave([entries[1]])  # Only chapter13 missing clips; 1..10 are reused, 11 local, 12..62 new.
 j=q.root/'ch13';r=load(j/'synthesis-receipt.json')
 assert r['new_requests']==list(range(12,63)) and r['reused_chunks']==list(range(1,11)) and r['local_silent_separators']==[11]
 r['initial_new_requests']=load(audit/'ch13/synthesis-receipt.json')['new_requests'];r['recovery_commit']=head;save(j/'synthesis-receipt.json',r)
 shutil.copy2(audit/'ch13/quota-before.json',j/'quota-before.json')
 for job,prod,plan,_ in entries:
  n=plan['chapter'];a.ROOT=job;a.PLAN=plan;a.EXPECTED_CHAPTER=n
  for sid,oldsha in spec['jobs'][str(n)]['valid_cache'].items():assert sha(a.entry(plan['chunks'][int(sid)-1])[1])==oldsha
  q.status('ASSEMBLING',n,chapters=[12,13]);q.assemble(job,n)
  q.status('TRANSCRIBING',n,chapters=[12,13]);q.local_stage('transcribe',job,n);q.compare(job)
 save(audit/'receipt.json',{'commit':head,'original_cached_chunks_unchanged':120,'new_tts_chunks_ch13':list(range(12,63)),'local_silent_separator_ch13':11,'paid_retries':0,'review':'REQUIRED'})
 q.review_gate([12,13])
 # Continue the normal queue only after the recovered pair is reviewed/delivered.
 q.run()

if __name__=='__main__':
 try:main()
 except Exception:
  traceback.print_exc()
  # Never restart/retry automatically. The service remains Restart=no.
  if 'q' in globals():
   previous=load(q.state);q.status('HALTED_ERROR',previous_stage=previous.get('stage'),chapters=previous.get('chapters'),pending_reviews=q.pending())
   q.wake('Audited recovery halted. Inspect recovery marker, logs and paid requests; no blind restart.')
  raise
