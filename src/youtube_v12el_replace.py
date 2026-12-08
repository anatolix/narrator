#!/usr/bin/env python3
"""One chapter per transaction. Never delete an old video before verified replacement.
Runtime state contains resumable URLs: mode 600, never commit it.
Run from workspace. No automatic restart or retry of uncertain mutations.
"""
import fcntl, hashlib, json, os, pathlib, re, subprocess, sys, time
import requests
W=pathlib.Path.cwd(); ROOT=W/'scratch/yt-v12el'; STATE=ROOT/'state.json'
BASE='https://www.googleapis.com/youtube/v3/'
CHANNEL='UCQW45gBcnFjtfa0PXXfhz-w'
LIMITS={'quotaExceeded','uploadLimitExceeded','dailyLimitExceeded'}
def read(p): return json.loads(p.read_text())
def sha(p): return hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
def atomic(p,x):
 t=p.with_suffix('.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2));t.chmod(0o600);os.replace(t,p)
def log(*x): print(time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),*x,flush=True)
def expected(old,records,current=None):
 return [records.get(str(n),{}).get('id') if records.get(str(n),{}).get('done') or n==current else v for n,v in enumerate(old,1)]
def gate(actual,old,records,ch,new):
 before=expected(old,records);after=expected(old,records,ch)
 inserted=before[:ch-1]+[new]+before[ch-1:]
 assert new and new not in old and len(set(after))==42
 assert actual in (before,inserted,after), 'Unexpected playlist; refusing changes'
 return before,inserted,after
class Limit(Exception): pass
class Halt(Exception): pass
class Runner:
 def __init__(self):
  self.pre=read(ROOT/'preflight.json');self.pl=self.pre['playlist_id'];self.old=[x['contentDetails']['videoId'] for x in self.pre['playlist']['items']]
  self.oldvideos={x['id']:x for x in self.pre['videos']['items']};assert len(set(self.old))==42
  self.st=read(STATE) if STATE.exists() else {'version':'v12EL','preflight_sha256':sha(ROOT/'preflight.json'),'records':{},'phase':'READY'}
  assert self.st['preflight_sha256']==sha(ROOT/'preflight.json');self.token=None;self.token_at=0;self.save()
 def save(self): self.st['updated']=time.time();atomic(STATE,self.st)
 def phase(self,p,ch=None):
  self.st['phase']=p
  if ch:self.st['chapter']=ch
  self.save();log(p,ch or '')
 def tok(self):
  if not self.token or time.time()-self.token_at>1200:
   p=subprocess.run(['assistant','oauth','token','google'],capture_output=True,text=True)
   if p.returncode or not p.stdout.strip():raise Halt('Google token unavailable')
   self.token=p.stdout.strip();self.token_at=time.time()
  return self.token
 def request(self,method,url,**kw):
  h=kw.pop('headers',{});h['Authorization']='Bearer '+self.tok()
  for attempt in range(5 if method=='GET' else 1):
   try:r=requests.request(method,url,headers=h,timeout=(30,180),**kw)
   except requests.RequestException:
    if method=='GET' and attempt<4:time.sleep(2**attempt);continue
    raise Halt('Network result uncertain; inspect saved intent; no blind retry') from None
   if method=='GET' and r.status_code in (429,500,502,503,504) and attempt<4:time.sleep(2**attempt);continue
   return r
 def check(self,r,allowed=(200,201,204)):
  if r.status_code in allowed:return r.json() if r.content else {}
  try:e=r.json().get('error',{});reasons=[x.get('reason') for x in e.get('errors',[])]
  except ValueError:reasons=[]
  self.st['last_error']={'http':r.status_code,'reasons':reasons};self.save()
  if LIMITS.intersection(reasons):raise Limit(str(reasons))
  raise Halt('API '+str(r.status_code)+' '+str(reasons))
 def api(self,res,params=None,body=None,method='GET'):
  return self.check(self.request(method,BASE+res,params=params,json=body))
 def playlist(self):
  items=[];page=None;seen=set()
  for _ in range(10):
   params={'part':'snippet,contentDetails','playlistId':self.pl,'maxResults':50}
   if page:params['pageToken']=page
   p=self.api('playlistItems',params);items.extend(p['items']);page=p.get('nextPageToken')
   if not page:
    assert len({x['id'] for x in items})==len(items), 'Duplicate playlist entries across pages'
    return items
   assert page not in seen, 'Repeated pagination token'
   seen.add(page)
  raise Halt('Unexpected playlist pagination length')
 def ids(self):return [x['contentDetails']['videoId'] for x in self.playlist()]
 def wait_ids(self,target,allowed):
  for _ in range(20):
   actual=self.ids()
   if actual==target:return actual
   assert actual in allowed, 'Unexpected playlist during convergence'
   time.sleep(3)
  raise Halt('Playlist read convergence timeout; no further mutation')
 def status_body(self,ch,privacy):
  old=self.oldvideos[self.old[ch-1]]['status']
  return {**{k:old[k] for k in ('license','embeddable','publicStatsViewable') if k in old},'privacyStatus':privacy,'selfDeclaredMadeForKids':old.get('selfDeclaredMadeForKids',False)}
 def video(self,id):return self.api('videos',{'part':'snippet,status,processingDetails,contentDetails','id':id})['items']
 def intent(self,rec,key):rec[key]=time.time();self.save()
 def upload(self,ch,rec,mp4,meta):
  size=mp4.stat().st_size
  if not rec.get('session'):
   if rec.get('init_pending'):raise Halt('Uncertain upload initiation; reconcile before retry')
   self.intent(rec,'init_pending')
   r=self.request('POST','https://www.googleapis.com/upload/youtube/v3/videos',params={'uploadType':'resumable','part':'snippet,status','notifySubscribers':'false'},json=meta,headers={'X-Upload-Content-Type':'video/mp4','X-Upload-Content-Length':str(size)})
   if r.status_code>=400:
    # A definite rejection did not create an upload session. Preserve diagnostics.
    if r.status_code in (400,401,403,429):rec.pop('init_pending',None);self.save()
    self.check(r)
   self.check(r);rec['session']=r.headers['Location'];rec.pop('init_pending',None);self.save();offset=0
  else:
   r=self.request('PUT',rec['session'],headers={'Content-Length':'0','Content-Range':f'bytes */{size}'})
   if r.status_code in (200,201):rec['id']=self.check(r)['id'];self.save();return
   self.check(r,(308,));offset=int(r.headers['Range'].split('-')[-1])+1 if r.headers.get('Range') else 0
  with mp4.open('rb') as f:
   while offset<size:
    f.seek(offset);data=f.read(8*1024*1024);end=offset+len(data)-1
    r=self.request('PUT',rec['session'],data=data,headers={'Content-Type':'video/mp4','Content-Range':f'bytes {offset}-{end}/{size}'})
    if r.status_code in (200,201):rec['id']=self.check(r)['id'];self.save();log('UPLOADED',ch,rec['id']);return
    self.check(r,(308,));offset=int(r.headers['Range'].split('-')[-1])+1
  raise Halt('No final upload response; preserve session')
 def captions(self,rec,srt):
  tracks=self.api('captions',{'part':'snippet','videoId':rec['id']})['items']
  ours=[x for x in tracks if x['snippet']['language']=='ru' and x['snippet']['name']=='Русский v12EL']
  assert len(ours)<=1
  if not ours:
   if rec.get('caption_pending'):raise Halt('Uncertain caption upload; no duplicate retry')
   self.intent(rec,'caption_pending');boundary=b'juno_v12el_caption'
   meta=json.dumps({'snippet':{'videoId':rec['id'],'language':'ru','name':'Русский v12EL','isDraft':False}}).encode()
   data=b'--'+boundary+b'\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n'+meta+b'\r\n--'+boundary+b'\r\nContent-Type: application/octet-stream\r\n\r\n'+srt.read_bytes()+b'\r\n--'+boundary+b'--\r\n'
   r=self.request('POST','https://www.googleapis.com/upload/youtube/v3/captions',params={'part':'snippet','uploadType':'multipart'},data=data,headers={'Content-Type':'multipart/related; boundary=juno_v12el_caption'})
   self.check(r);rec.pop('caption_pending',None);self.save()
  for _ in range(120):
   tracks=self.api('captions',{'part':'snippet','videoId':rec['id']})['items'];ours=[x for x in tracks if x['snippet']['name']=='Русский v12EL' and x['snippet']['language']=='ru']
   if ours and ours[0]['snippet'].get('status')=='serving':rec['caption_id']=ours[0]['id'];self.save();return
   if ours and ours[0]['snippet'].get('status')=='failed':raise Halt('Caption processing failed')
   time.sleep(10)
  raise Halt('Caption processing timeout; old video preserved')
 def ready(self,rec,ch):
  v=self.video(rec['id']);assert len(v)==1;v=v[0]
  assert v['snippet']['channelId']==CHANNEL and v['snippet']['title'].startswith(f'Глава {ch:02d}.')
  assert 'Версия: v12EL' in v['snippet']['description']
  assert v['status']['uploadStatus']=='processed' and v['status']['privacyStatus']=='public'
  return v
 def run(self,stop_after=42):
  assert 1<=stop_after<=42, "Invalid chapter boundary"
  assert [x['id'] for x in self.api('channels',{'part':'id','mine':'true'})['items']]==[CHANNEL]
  for ch,oldid in enumerate(self.old,1):
   if ch>stop_after:
    self.phase('BATCH_COMPLETE',stop_after);return
   rec=self.st['records'].setdefault(str(ch),{})
   if rec.get('done'):continue
   self.phase('PREFLIGHT',ch);d=W/f'art/fine-structure-elevenlabs/video-v12EL/ch{ch:02d}'
   q=read(d/'qc.json');mp4=d/'output.mp4';srt=d/'subtitles.srt'
   assert q['full_decode']=='PASS' and q['subtitle_roundtrip']=='PASS'
   assert sha(mp4)==q['sha256'] and sha(srt)==q['subtitle_sha256']
   if rec.get('source_sha256'):assert rec['source_sha256']==q['sha256']
   rec['source_sha256']=q['sha256'];rec['old_id']=oldid;self.save()
   assert self.oldvideos[oldid]['snippet']['title'].startswith(f'Глава {ch:02d}.')
   if not rec.get('id'):
    assert self.ids()==expected(self.old,self.st['records'])
    sn={k:v for k,v in self.oldvideos[oldid]['snippet'].items() if k in ('title','description','tags','categoryId','defaultLanguage','defaultAudioLanguage')}
    sn['description']=re.sub(r'\n*Версия: [^\n]+','',sn.get('description','')).rstrip()+'\n\nВерсия: v12EL\nОзвучка: ElevenLabs.'
    self.phase('UPLOADING',ch);self.upload(ch,rec,mp4,{'snippet':sn,'status':self.status_body(ch,'private')})
   assert rec['id'] not in self.old
   self.phase('PROCESSING',ch)
   for _ in range(180):
    v=self.video(rec['id']);assert len(v)==1
    status=v[0]['status']['uploadStatus']
    if status=='processed':break
    if status in ('failed','rejected','deleted'):raise Halt('Video processing failed; old preserved')
    time.sleep(10)
   else:raise Halt('Processing timeout; old preserved')
   self.phase('CAPTIONS',ch);self.captions(rec,srt)
   if any(v[0]['status'].get(k)!=val for k,val in self.status_body(ch,'public').items()):
    self.intent(rec,'publish_intent');self.api('videos',{'part':'status'},body={'id':rec['id'],'status':self.status_body(ch,'public')},method='PUT')
   self.ready(rec,ch);self.phase('PLAYLIST',ch)
   before,inserted,after=gate(self.ids(),self.old,self.st['records'],ch,rec['id'])
   if self.ids()==before:
    if rec.get('insert_pending'):raise Halt('Uncertain playlist insertion; inspect before retry')
    self.intent(rec,'insert_pending')
    self.api('playlistItems',{'part':'snippet'},body={'snippet':{'playlistId':self.pl,'position':ch-1,'resourceId':{'kind':'youtube#video','videoId':rec['id']}}},method='POST')
   for _ in range(20):
    actual=self.ids()
    self.st['last_playlist_read']=actual;self.save()
    if actual in (inserted,after):break
    # YouTube may expose the inserted item before its requested position converges.
    assert actual==before or (actual.count(rec['id'])==1 and [x for x in actual if x!=rec['id']]==before), 'Unexpected membership/order after insertion'
    time.sleep(3)
   else:raise Halt('Inserted item position not converged; old entry preserved')
   if actual==inserted:
    items=self.playlist();olditems=[x for x in items if x['contentDetails']['videoId']==oldid];assert len(olditems)==1
    assert olditems[0]['id']==self.pre['playlist']['items'][ch-1]['id']
    self.intent(rec,'remove_playlist_intent');self.api('playlistItems',{'id':olditems[0]['id']},method='DELETE')
   self.wait_ids(after,[before,inserted])
   self.phase('DELETE_OLD',ch);self.ready(rec,ch)
   assert rec.get('caption_id') and self.ids()==after
   old=self.video(oldid)
   if old:
    assert old[0]['snippet']['channelId']==CHANNEL and old[0]['snippet']['title']==self.oldvideos[oldid]['snippet']['title']
    self.intent(rec,'delete_old_intent');self.api('videos',{'id':oldid},method='DELETE')
   for _ in range(20):
    if not self.video(oldid):break
    time.sleep(3)
   else:raise Halt('Old video deletion not yet visible; no further chapter')
   assert self.ids()==after
   rec['done']=True;rec['completed']=time.time();self.save();log('REPLACED',ch,oldid,'=>',rec['id'])
  self.phase('COMPLETE')
if __name__=='__main__':
 if '--test' in sys.argv:
  old=[str(n) for n in range(1,43)];rs={'1':{'id':'new1'}}
  for actual in [old,['new1']+old,['new1']+old[1:]]:gate(actual,old,rs,1,'new1')
  for actual in [old[::-1],old[:-1],['bad']+old[1:]]:
   try:gate(actual,old,rs,1,'new1')
   except AssertionError:pass
   else:raise AssertionError('unsafe playlist accepted')
  rs['1']['done']=True;rs['2']={'id':'new2'};assert expected(old,rs)==['new1']+old[1:];assert expected(old,rs,2)==['new1','new2']+old[2:]
  mock=Runner.__new__(Runner);mock.pl='test';calls=[]
  def fake(res,params):
   calls.append(params)
   return {'items':[{'id':'b'}]} if params.get('pageToken')=='next' else {'items':[{'id':'a'}],'nextPageToken':'next'}
  mock.api=fake;assert mock.playlist()==[{'id':'a'},{'id':'b'}];assert len(calls)==2
  mock.old=old;mock.st={'records':{str(n):{'done':True} for n in range(1,41)}}
  mock.api=lambda *args: {'items':[{'id':CHANNEL}]};phases=[];mock.phase=lambda *args:phases.append(args)
  mock.run(stop_after=40);assert phases==[('BATCH_COMPLETE',40)] and '41' not in mock.st['records']
  try:mock.run(stop_after=43)
  except AssertionError:pass
  else:raise AssertionError('Invalid chapter cap accepted')
  mock.st['records'].update({'41':{'done':True},'42':{'done':True}});phases.clear();mock.run();assert phases==[('COMPLETE',)]
  print('Playlist, pagination and batch boundary guards PASS');sys.exit(0)
 ROOT.mkdir(exist_ok=True);lock=(ROOT/'queue.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 r=Runner()
 try:r.run(stop_after=int(os.environ.get('YT_STOP_AFTER_CHAPTER','42')))
 except Limit as e:r.phase('LIMIT_REACHED');log(str(e));sys.exit(2)
 except Exception as e:
  r.st['halt_reason']=(type(e).__name__+': '+str(e)) if isinstance(e,(Halt,AssertionError)) else type(e).__name__
  import traceback
  r.st['halt_location']=[{'file':pathlib.Path(x.filename).name,'line':x.lineno,'function':x.name} for x in traceback.extract_tb(e.__traceback__)]
  r.phase('HALTED_ERROR');log(r.st['halt_reason'],r.st['halt_location']);sys.exit(1)
