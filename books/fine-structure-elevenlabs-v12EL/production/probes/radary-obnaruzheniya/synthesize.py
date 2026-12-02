import json,hashlib,time,subprocess
from pathlib import Path
import requests
w=Path.cwd();p=Path(__file__).resolve().parent;out=w/'art/fine-structure-elevenlabs/probes/radary-obnaruzheniya';out.mkdir(parents=True,exist_ok=True)
assert not (out/'request-started.json').exists(),'No blind retry of a paid POST'
head=subprocess.check_output(['git','-C',str(w/'narrator'),'rev-parse','HEAD']).decode().strip()
for name in ['human.md','request.json','synthesize.py']:
 f=p/name;blob=subprocess.check_output(['git','-C',str(w/'narrator'),'show',head+':'+str(f.relative_to(w/'narrator'))]);assert blob==f.read_bytes()
# Wait for the active chapter to finish TTS; its review gate prevents the next chapter.
for _ in range(120):
 state=json.loads((w/'art/fine-structure-elevenlabs/v12EL/queue-state.json').read_text())
 if state['stage'] in ['ASSEMBLING','TRANSCRIBING','WAITING_ASR_REVIEW']:break
 time.sleep(5)
else:raise RuntimeError('No safe serial TTS boundary reached')
key=(w/'.secrets/elevenlabs_api_key').read_text().strip();payload=json.loads((p/'request.json').read_text());voice=payload.pop('voice_id');fmt=payload.pop('output_format')
headers={'xi-api-key':key}
q=requests.get('https://api.elevenlabs.io/v1/user/subscription',headers=headers,timeout=40);q.raise_for_status();q=q.json();assert q['character_limit']-q['character_count']>1000
(out/'request-started.json').write_text(json.dumps({'commit':head,'started':time.time(),'queue_stage':state['stage']}))
r=requests.post('https://api.elevenlabs.io/v1/text-to-speech/'+voice,params={'output_format':fmt},headers=headers,json=payload,timeout=(30,180),allow_redirects=False)
assert r.status_code==200,('TTS HTTP',r.status_code)
assert 'audio' in r.headers.get('Content-Type','') and len(r.content)>1000
f=out/'radary-obnaruzheniya.mp3';f.write_bytes(r.content)
subprocess.run(['ffmpeg','-v','error','-i',str(f),'-f','null','-'],check=True)
(out/'receipt.json').write_text(json.dumps({'sha256':hashlib.sha256(r.content).hexdigest(),'bytes':len(r.content),'character_cost':r.headers.get('character-cost'),'commit':head,'human_listening':False},indent=2))
print(str(f),flush=True)
