#!/usr/bin/env python3
"""One paid prefix POST, manual verification, then guarded composition and whole-chapter ASR."""
import argparse, hashlib, json, os, shutil, subprocess, sys, time
from pathlib import Path
import requests
W=Path.cwd();repo=W/'narrator';job=W/'art/fine-structure-elevenlabs/v12EL/ch05'
folder=Path(__file__).resolve().parent;out=job/'attribution-repair'
sys.path.insert(0,str(repo/'src'))
import elevenlabs_chapter_audio as a
import elevenlabs_sequential as seq
load=seq.load;save=seq.save;sha=seq.sha

def gate():
    s=load(job.parent/'queue-state.json')
    assert s['stage']=='WAITING_ASR_REVIEW' and 5 in s['pending_reviews']
    for ch in [5,6,7]:
        assert not (job.parent/f'ch{ch:02}'/'review.json').exists(), 'Do not release the wave while repairing'

def setup():
    gate();out.mkdir(exist_ok=True)
    a.ROOT=job;a.PLAN=load(job/'plan.json');a.EXPECTED_CHAPTER=5;a.guard()
    spec=load(folder/'repair-plan.json');payload=load(folder/'request.json')
    assert spec['chapter']==5 and spec['chunk']==96
    assert payload['text']==spec['prefix_text']=='восклица́ет Но́та.'
    c=a.PLAN['chunks'][95];assert c['spoken_text'].startswith(payload['text'])
    assert payload['voice_id']==c['voice_id']
    for k in ['model_id','voice_settings','language_code','output_format']:assert payload[k]==a.PLAN[k]
    env={**os.environ,'GIT_SSH_COMMAND':f'ssh -i {W}/.ssh/id_ed25519 -o IdentitiesOnly=yes'}
    def git(*args):return subprocess.check_output(['git','-C',str(repo),*args],env=env)
    head=git('rev-parse','HEAD').decode().strip()
    assert git('ls-remote','origin','refs/heads/main').decode().split()[0]==head
    paths=[folder/'repair.py',folder/'repair-plan.json',folder/'request.json',folder/'human.md',repo/'src/elevenlabs_chapter_audio.py',repo/'src/elevenlabs_sequential.py',folder.parent/'human.md',folder.parent/'source-script.json']
    for p in paths:assert hashlib.sha256(git('show',head+':'+str(p.relative_to(repo)))).hexdigest()==sha(p)
    assert load(job/'prepush-proof.json')['runner_sha256']==sha(repo/'src/elevenlabs_chapter_audio.py')
    q=object.__new__(seq.Queue);q.w=W;q.repo=repo;q.runner=repo/'src/elevenlabs_chapter_audio.py';q.env=env
    return spec,payload,head,q,c

def synthesize():
    spec,payload,head,q,c=setup()
    assert not (out/'request-started.json').exists(), 'No blind retry of paid prefix POST'
    _,old,_=a.entry(c);assert sha(old)==spec['source_chunk_sha256']
    quota=q.quota();assert quota['remaining']>=len(payload['text'])+1000
    save(out/'request-started.json',{'commit':head,'payload':payload,'time':time.time(),'quota':quota})
    body={k:v for k,v in payload.items() if k not in ['voice_id','output_format']}
    r=requests.post('https://api.elevenlabs.io/v1/text-to-speech/'+payload['voice_id'],
        params={'output_format':payload['output_format']},json=body,
        headers={'xi-api-key':(W/'.secrets/elevenlabs_api_key').read_text().strip()},
        timeout=(30,180),allow_redirects=False)
    assert r.status_code==200,('TTS HTTP',r.status_code)
    assert 'audio' in r.headers.get('Content-Type','') and len(r.content)>1000
    p=out/'prefix.mp3';p.write_bytes(r.content)
    subprocess.run(['ffmpeg','-v','error','-i',str(p),'-f','null','-'],check=True)
    save(out/'prefix-receipt.json',{'sha256':sha(p),'bytes':p.stat().st_size,'payload':payload,
        'request_id':r.headers.get('request-id'),'character_cost':r.headers.get('character-cost'),'commit':head})
    print('PREFIX READY; independently verify before apply',flush=True)

def apply():
    spec,payload,head,q,c=setup()
    assert not (out/'apply-started.json').exists(), 'One-shot composition; inspect results, never blind retry'
    prefix=out/'prefix.mp3';pr=load(out/'prefix-receipt.json');review=load(out/'prefix-review.json')
    assert pr['payload']==payload and sha(prefix)==pr['sha256']==review['audio_sha256']
    assert review['approved'] is True and review['heard_text']=='восклицает Нота'
    _,audio,receipt=a.entry(c)
    assert sha(audio)==spec['source_chunk_sha256']
    assert load(job/'audio-receipt.json')['sha256']==spec['source_master_sha256']
    backup=out/'before';backup.mkdir(exist_ok=False)
    for p in job.iterdir():
        if p.is_file():shutil.copy2(p,backup/p.name)
    (backup/'cache').mkdir()
    for p in [audio,receipt]:shutil.copy2(p,backup/'cache'/p.name)
    save(out/'apply-started.json',{'time':time.time(),'commit':head,'spec':spec})
    # Only a ~15-second repair clip is decoded locally; full chapter mastering remains on YC.
    def pcm(p):return subprocess.check_output(['ffmpeg','-v','error','-i',str(p),'-f','s16le','-ac','1','-ar','44100','-'])
    joined=pcm(prefix)+b'\0\0'*4410+pcm(audio)
    temp=out/'composed.mp3'
    subprocess.run(['ffmpeg','-v','error','-y','-f','s16le','-ar','44100','-ac','1','-i','-',
        '-c:a','libmp3lame','-b:a','128k',str(temp)],input=joined,check=True)
    subprocess.run(['ffmpeg','-v','error','-i',str(temp),'-f','null','-'],check=True)
    duration=float(json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','json',str(temp)]))['format']['duration'])
    gate();shutil.copy2(temp,audio);r=load(receipt)
    source_request_id=r.pop('request_id',None)
    r.update(sha256=sha(audio),bytes=audio.stat().st_size,duration=duration,request_id=None,
        composed_audio=True,repair={'method':'prepend_verified_missing_attribution','source_chunk_sha256':spec['source_chunk_sha256'],
        'source_request_id':source_request_id,'actual_prefix_payload':payload,'prefix_request_id':pr['request_id'],
        'prefix_sha256':pr['sha256'],'gap_seconds':.1,'note':'payload is intended full chunk; audio is composite, NOT a single provider response'})
    save(receipt,r)
    q.assemble(job,5)
    # Full paid ASR is deliberately invoked exactly once here, not auto-retried after uncertainty.
    with (out/'transcribe.log').open('wb') as log:
        result=subprocess.run([sys.executable,'-u',str(q.runner),'transcribe','--job',str(job),'--chapter','5'],
            input=(W/'.secrets/elevenlabs_api_key').read_bytes(),stdout=log,stderr=subprocess.STDOUT,env=q.env)
    assert result.returncode==0,'Full ASR failed; inspect before retry'
    save(job/'transcript-audio.json',{'sha256':load(job/'audio-receipt.json')['sha256']});q.compare(job)
    old=load(backup/'timeline.json');new=load(job/'timeline.json')
    unchanged=[n['id'] for o,n in zip(old,new) if o['audio_sha256']==n['audio_sha256']]
    assert len(unchanged)==107 and 96 not in unchanged
    rec={'chapter':5,'chunk':96,'method':'prepend_verified_missing_attribution','commit':head,
        'prefix':pr,'original_master_sha256':spec['source_master_sha256'],
        'new_master_sha256':load(job/'audio-receipt.json')['sha256'],'unchanged_chunks':unchanged,
        'new_tts_requests':1,'full_human_listening':False,'review':'REQUIRED'}
    save(out/'repair-receipt.json',rec)
    prev=load(job/'repair-receipt.json');prev['attribution_followup']=rec;save(job/'repair-receipt.json',prev)
    print('COMPOSITION COMPLETE; review all new diffs before approving chapter',flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['synthesize','apply']);args=p.parse_args()
    {'synthesize':synthesize,'apply':apply}[args.stage]()
