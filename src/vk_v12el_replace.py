#!/usr/bin/env python3
"""Sequential VK replacement. No retries of uncertain uploads/deletes; no CAPTCHA retries."""
import fcntl,hashlib,json,os,pathlib,subprocess,sys,time,traceback
import requests
W=pathlib.Path.cwd();ROOT=W/'scratch/vk-v12el';STATE=ROOT/'state.json';G=241955746;A=1
class Halt(Exception):pass
def read(p):return json.loads(p.read_text())
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def atomic(p,x):
 t=p.with_suffix('.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2));t.chmod(0o600);os.replace(t,p)
def expected(old,records,current=None):return [records[str(n)]['id'] if records.get(str(n),{}).get('done') or n==current else v for n,v in enumerate(old,1)]
def deleted(items,id):
 if not items:return True
 if len(items)!=1:return False
 v=items[0];r=v.get('restriction',{})
 return v.get('id')==id and v.get('owner_id')==-G and v.get('content_restricted')==1 and v.get('duration')==0 and r.get('can_play')==0 and r.get('icon_name')=='delete_outline' and r.get('title')=='Видео удалено'
def ready(v,src,title):
 return v.get('owner_id')==-G and v.get('title')==title and not v.get('processing') and not v.get('converting') and not v.get('is_private') and not v.get('is_restricted') and not v.get('content_restricted') and v.get('can_play',1)!=0 and abs(v.get('duration',0)-src['duration'])<=3 and 'Версия: v12EL' in v.get('description','')
class Runner:
 def __init__(self):
  self.pre=read(ROOT/'preflight.json');self.old=[v['id'] for v in self.pre['old']];assert len(set(self.old))==42
  self.token=(W/'.secrets/vk_user_token').read_text().strip()
  self.st=read(STATE) if STATE.exists() else {'phase':'READY','records':{},'preflight_sha256':sha(ROOT/'preflight.json')}
  assert self.st['preflight_sha256']==sha(ROOT/'preflight.json');self.save()
 def save(self):self.st['updated']=time.time();atomic(STATE,self.st)
 def phase(self,p,ch=None):
  self.st['phase']=p
  if ch:self.st['chapter']=ch
  self.save();print(time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),p,ch or '',flush=True)
 def api(self,method,**params):
  readonly=method in ('video.get','video.getAlbumById')
  for attempt in range(4 if readonly else 1):
   try:
    r=requests.post('https://api.vk.com/method/'+method,data={**params,'access_token':self.token,'v':'5.199'},timeout=(30,90));r.raise_for_status();d=r.json()
   except (requests.RequestException,ValueError):
    if readonly and attempt<3:time.sleep(5*(attempt+1));continue
    raise Halt('Uncertain API result '+method+'; reconcile before retry') from None
   time.sleep(.45)
   if 'error' not in d:return d['response']
   e=d['error'];code=e.get('error_code');self.st['last_error']={'method':method,'code':code};self.save()
   if code in (9,14):raise Halt('VK verification/rate challenge; human review required, no automated retry')
   if readonly and code==6 and attempt<3:time.sleep(10*(attempt+1));continue
   raise Halt('VK '+method+' error '+str(code))
 def album(self):
  out=[]
  for offset in range(0,1000,100):
   d=self.api('video.get',owner_id=-G,album_id=A,count=100,offset=offset);out+=d['items']
   if len(out)>=d['count']:break
  assert len({x['id'] for x in out})==len(out),'Duplicate album items'
  return out
 def ids(self):return [x['id'] for x in self.album()]
 def video(self,id):return self.api('video.get',videos=f'-{G}_{id}',count=1)['items']
 def intent(self,rec,key):rec[key]=time.time();self.save()
 def wait_order(self,want,allowed):
  for _ in range(30):
   ids=self.ids();assert set(ids)<=set(allowed),'Unexpected video in album'
   if ids==want:return
   time.sleep(3)
  raise Halt('Album order did not converge; old video preserved')
 def run(self):
  for ch,old in enumerate(self.pre['old'],1):
   rec=self.st['records'].setdefault(str(ch),{})
   if rec.get('done'):continue
   self.phase('PREFLIGHT',ch);src=self.pre['sources'][ch-1];d=W/f'art/fine-structure-elevenlabs/video-v12EL/ch{ch:02d}';mp4=d/'output.mp4';q=read(d/'qc.json')
   assert q['full_decode']=='PASS' and sha(mp4)==src['sha256']==q['sha256'] and mp4.stat().st_size==src['bytes']
   assert old['owner_id']==-G and old['title'].startswith(f'Глава {ch:02d}.')
   before=expected(self.old,self.st['records']);oldid=old['id']
   if not rec.get('id'):
    assert self.ids()==before,'Album changed before upload'
    if rec.get('save_pending'):raise Halt('Uncertain video.save; do not create duplicate')
    self.intent(rec,'save_pending');self.phase('CREATE',ch)
    desc=old.get('description','').rstrip()+'\n\nВерсия: v12EL\nОзвучка: ElevenLabs.'
    res=self.api('video.save',group_id=G,album_id=A,name=old['title'],description=desc,wallpost=0,repeat=0,no_comments=0)
    assert res['owner_id']==-G and res['video_id'] not in self.old
    rec.update(id=res['video_id'],upload_url=res['upload_url'],source_sha256=src['sha256'],old_id=oldid);rec.pop('save_pending');self.save()
   assert rec['id'] not in self.old and rec['source_sha256']==src['sha256']
   if not rec.get('upload_started'):
    self.phase('UPLOADING',ch);self.intent(rec,'upload_started')
    # URL is secret: supply it over stdin, not command line; never print raw response.
    cfg='url = '+json.dumps(rec['upload_url'])+'\n'
    proc=subprocess.run(['curl','--silent','--show-error','--fail','--connect-timeout','30','--max-time','1200','--config','-','--form',f'video_file=@{mp4}'],input=cfg,capture_output=True,text=True)
    if proc.returncode:raise Halt('Upload transport uncertain; preserve video id and inspect; curl code '+str(proc.returncode))
    try:res=json.loads(proc.stdout)
    except ValueError:raise Halt('Upload response not JSON; inspect existing video') from None
    if res.get('error') or not ('video_id' in res or 'size' in res):raise Halt('Upload response not confirmed; inspect existing video')
    if 'video_id' in res:assert int(res['video_id'])==rec['id']
    rec['upload_ack']=time.time();self.save()
   self.phase('PROCESSING',ch)
   for _ in range(180):
    vs=self.video(rec['id'])
    if len(vs)==1 and ready(vs[0],src,old['title']):break
    time.sleep(10)
   else:raise Halt('Processing not confirmed; old video untouched')
   rec['processed_duration']=vs[0]['duration'];rec['processed_at']=time.time();self.save()
   self.phase('REORDER',ch);after=expected(self.old,self.st['records'],ch);inserted=before[:ch-1]+[rec['id']]+before[ch-1:]
   ids=self.ids();assert len(ids)==len(set(ids)) and set(ids) in (set(inserted),set(after)),'Unexpected album membership'
   if oldid in ids:
    assert [i for i in ids if i!=rec['id']]==before,'Other chapter order changed'
    if ids!=inserted:
     self.intent(rec,'reorder_intent');self.api('video.reorderVideos',target_id=-G,album_id=A,owner_id=-G,video_id=rec['id'],before_owner_id=-G,before_video_id=oldid)
    self.wait_order(inserted,inserted)
    # Deletion restricted to snapshot old id AFTER exact new+old album order and readiness.
    vs=self.video(rec['id']);assert len(vs)==1 and ready(vs[0],src,old['title'])
    orig=self.video(oldid);assert len(orig)==1 and orig[0]['owner_id']==-G and orig[0]['title']==old['title']
    self.phase('DELETE_OLD',ch);self.intent(rec,'delete_intent');assert self.api('video.delete',owner_id=-G,video_id=oldid)==1
   self.wait_order(after,inserted)
   for _ in range(20):
    if deleted(self.video(oldid),oldid):break
    time.sleep(3)
   else:raise Halt('Old video still returned; inspect before next chapter')
   rec['done']=True;rec['completed']=time.time();rec.pop('upload_url',None);self.save();self.phase('REPLACED',ch);time.sleep(20)
  assert self.ids()==expected(self.old,self.st['records']);self.phase('COMPLETE')
if __name__=='__main__':
 if '--test' in sys.argv:
  old=list(range(1,43));rs={'1':{'id':101,'done':True},'2':{'id':102}}
  assert expected(old,rs)==[101]+old[1:];assert expected(old,rs,2)==[101,102]+old[2:]
  v={'owner_id':-G,'title':'test','duration':10,'description':'Версия: v12EL'};assert ready(v,{'duration':10},'test')
  for bad in ({'processing':1},{'duration':0},{'owner_id':123},{'title':'wrong'},{'can_play':0},{'is_private':1}):assert not ready({**v,**bad},{'duration':10},'test')
  tomb={'id':1,'owner_id':-G,'content_restricted':1,'duration':0,'restriction':{'can_play':0,'icon_name':'delete_outline','title':'Видео удалено'}}
  assert deleted([tomb],1) and deleted([],1)
  assert not deleted([tomb],2) and not deleted([v],1)
  assert not deleted([{**tomb,'restriction':{'can_play':0,'title':'Доступ запрещён'}}],1)
  print('Readiness, chapter and deletion-tombstone guards PASS');sys.exit(0)
 ROOT.mkdir(exist_ok=True);lock=(ROOT/'queue.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);r=Runner()
 try:r.run()
 except Exception as e:
  r.st['halt_reason']=str(e) if isinstance(e,(Halt,AssertionError)) else type(e).__name__
  r.st['halt_location']=[{'line':x.lineno,'function':x.name} for x in traceback.extract_tb(e.__traceback__)]
  r.phase('HALTED_ERROR');print(r.st['halt_reason'],r.st['halt_location'],flush=True);sys.exit(1)
