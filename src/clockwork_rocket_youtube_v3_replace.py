#!/usr/bin/env python3
import json, pathlib, subprocess, time, os, sys, re
import requests

ROOT = pathlib.Path('/home/deepseek/deepseek/work/yt-v3el')
TOKEN = pathlib.Path('/tmp/google_token').read_text().strip()
PROJECT = pathlib.Path('/home/deepseek/deepseek/work/narrator/books/clockwork-rocket-elevenlabs-v3EL')
OLD = 'PLTsPp9Aofoyk'
NEW = 'PLN7lyKpXH9k0'
OLD_URL = 'https://www.youtube.com/playlist?list=' + OLD
API = 'https://www.googleapis.com/youtube/v3/'
UP = 'https://www.googleapis.com/upload/youtube/v3/videos'
PROD = json.loads((PROJECT/'video-production.json').read_text())
AUDIO = json.loads((PROJECT/'production.json').read_text())
VIDEOS = {v['chapter']: v for v in PROD['videos']}
STATE_PATH = ROOT/'replace-state.json'
STATE = json.loads(STATE_PATH.read_text()) if STATE_PATH.exists() else {'done': [], 'videos': {}}
LIMITS = {'quotaExceeded','uploadLimitExceeded','dailyLimitExceeded'}
ORDER = list(range(15,25)) + list(range(1,15))


def save():
    tmp=STATE_PATH.with_suffix('.tmp'); tmp.write_text(json.dumps(STATE,ensure_ascii=False,indent=2)); os.replace(tmp,STATE_PATH)


def err(r):
    try:
        e=r.json().get('error',{}); return [x.get('reason') for x in e.get('errors',[])],e.get('message','')
    except ValueError: return [],r.text[:300]


class Limit(Exception): pass


def title(ch): return 'Заводная ракета — глава %02d/24 | Грег Иган (Clockwork Rocket, Greg Egan)'%ch


def desc(ch):
    return '''«Заводная ракета» (The Clockwork Rocket) Грега Игана. Глава %d из 24.
Версия v3EL: нейтрализованы дикторские атрибуции, исправлены ударения.

Любительская некоммерческая AI-адаптация: 24 главы, 16 ч 47 мин, 183 иллюстрации, встроенные русские субтитры.
Озвучка: ElevenLabs eleven_v4 по ролям; иллюстрации и монтаж — ИИ-пайплайн.
Плейлист: %s
Исходники: https://github.com/anatolix/narrator
Оригинал: Greg Egan, The Clockwork Rocket (2011). Права на текст принадлежат автору и переводчику.'''%(ch,OLD_URL)


def download(ch):
    item=VIDEOS[ch]; local=ROOT/('ch%02d.mp4'%ch)
    if local.exists() and local.stat().st_size==item['bytes']: return local
    local.unlink(missing_ok=True)
    subprocess.run(['/home/deepseek/deepseek/bin/yadisk','get','disk:/Juno/clockwork rocket V3EL/'+item['file'],str(local)],check=True,stdout=subprocess.DEVNULL)
    assert local.stat().st_size==item['bytes']
    return local


def upload(ch,local):
    size=local.stat().st_size
    body={'snippet':{'title':title(ch),'description':desc(ch),'tags':['Грег Иган','Заводная ракета','аудиокнига','фантастика','AI озвучка','The Clockwork Rocket'],'categoryId':'22','defaultLanguage':'ru','defaultAudioLanguage':'ru'},'status':{'privacyStatus':'public','selfDeclaredMadeForKids':False,'embeddable':True,'license':'youtube','publicStatsViewable':True}}
    r=requests.post(UP,params={'uploadType':'resumable','part':'snippet,status','notifySubscribers':'false'},json=body,headers={'Authorization':'Bearer '+TOKEN,'X-Upload-Content-Type':'video/mp4','X-Upload-Content-Length':str(size)},timeout=60)
    if r.status_code not in (200,201):
        reasons,msg=err(r)
        if LIMITS.intersection(reasons): raise Limit(str(reasons))
        raise RuntimeError('init %s %s %s'%(r.status_code,reasons,msg))
    loc=r.headers['Location']; offset=0
    with local.open('rb') as f:
        while offset<size:
            f.seek(offset); data=f.read(8*1024*1024); end=offset+len(data)-1
            q=requests.put(loc,data=data,timeout=600,headers={'Content-Type':'video/mp4','Content-Range':'bytes %d-%d/%d'%(offset,end,size)})
            if q.status_code in (200,201): return q.json()['id']
            if q.status_code==308:
                rng=q.headers.get('Range'); offset=int(rng.split('-')[-1])+1 if rng else 0; continue
            reasons,msg=err(q)
            if LIMITS.intersection(reasons): raise Limit(str(reasons))
            raise RuntimeError('upload %s %s %s'%(q.status_code,reasons,msg))
    raise RuntimeError('no final response')


def get(path,params):
    r=requests.get(API+path,params=params,headers={'Authorization':'Bearer '+TOKEN},timeout=60)
    if r.status_code!=200:
        reasons,msg=err(r)
        if LIMITS.intersection(reasons): raise Limit(str(reasons))
        raise RuntimeError('GET %s %s %s'%(path,r.status_code,reasons or msg))
    return r.json()


def wait(vid):
    for _ in range(120):
        time.sleep(10); d=get('videos',{'part':'status','id':vid}); v=d['items'][0]; st=v['status']['uploadStatus']
        if st=='processed': return
        if st in ('failed','rejected','deleted'): raise RuntimeError('processing '+st)
    raise RuntimeError('processing timeout')


def old_map():
    d=get('playlistItems',{'part':'snippet,contentDetails','playlistId':OLD,'maxResults':50})
    out={}
    for x in d['items']:
        m=re.search(r'глава\s+(\d+)/24',x['snippet']['title'])
        if m: out[int(m.group(1))]={'item':x['id'],'video':x['contentDetails']['videoId'],'title':x['snippet']['title']}
    return out


def in_playlist(vid):
    d=get('playlistItems',{'part':'snippet,contentDetails','playlistId':OLD,'maxResults':50})
    return any(x['contentDetails']['videoId']==vid for x in d.get('items',[]))


def insert(vid,pos):
    body={'snippet':{'playlistId':OLD,'position':pos,'resourceId':{'kind':'youtube#video','videoId':vid}}}
    r=requests.post(API+'playlistItems',params={'part':'snippet'},json=body,headers={'Authorization':'Bearer '+TOKEN},timeout=60)
    if r.status_code not in (200,201):
        reasons,msg=err(r)
        if LIMITS.intersection(reasons): raise Limit(str(reasons))
        raise RuntimeError('insert %s %s %s'%(r.status_code,reasons,msg))


def delete_video(vid):
    r=requests.delete(API+'videos',params={'id':vid},headers={'Authorization':'Bearer '+TOKEN},timeout=60)
    if r.status_code not in (204,404):
        reasons,msg=err(r)
        if LIMITS.intersection(reasons): raise Limit(str(reasons))
        raise RuntimeError('delete %s %s %s'%(r.status_code,reasons,msg))


def delete_item(item_id):
    r=requests.delete(API+'playlistItems',params={'id':item_id},headers={'Authorization':'Bearer '+TOKEN},timeout=60)
    if r.status_code not in (204,404):
        reasons,msg=err(r)
        if LIMITS.intersection(reasons): raise Limit(str(reasons))
        raise RuntimeError('delete item %s %s %s'%(r.status_code,reasons,msg))


def update_video(vid,ch):
    d=get('videos',{'part':'snippet','id':vid}); sn=d['items'][0]['snippet']
    body={'id':vid,'snippet':{'title':title(ch),'description':desc(ch),'tags':sn.get('tags',[]),'categoryId':sn.get('categoryId','22'),'defaultLanguage':'ru','defaultAudioLanguage':'ru'}}
    r=requests.put(API+'videos',params={'part':'snippet'},json=body,headers={'Authorization':'Bearer '+TOKEN},timeout=60)
    if r.status_code not in (200,201):
        reasons,msg=err(r)
        if LIMITS.intersection(reasons): raise Limit(str(reasons))
        raise RuntimeError('update %s %s %s'%(r.status_code,reasons,msg))


def cleanup_new_playlist():
    d=get('playlistItems',{'part':'snippet','playlistId':NEW,'maxResults':50})
    for x in d.get('items',[]):
        requests.delete(API+'playlistItems',params={'id':x['id']},headers={'Authorization':'Bearer '+TOKEN},timeout=60)
    requests.delete(API+'playlists',params={'id':NEW},headers={'Authorization':'Bearer '+TOKEN},timeout=60)


def main():
    old=old_map(); print('old',len(old),flush=True)
    # Existing v3EL uploads 15/16 can be reused instead of burning upload quota.
    existing={15:'rRKp3L6iSzk',16:'0uGQfWz0-ag'}
    for ch in ORDER:
        if ch in STATE['done']:
            print('done',ch,flush=True); continue
        if ch not in old:
            raise RuntimeError('no old item for chapter %d'%ch)
        print('=== replace %02d ==='%ch,flush=True)
        vid=existing.get(ch) or STATE['videos'].get(str(ch))
        if not vid:
            local=download(ch); vid=upload(ch,local); STATE['videos'][str(ch)]=vid; save(); print('uploaded',vid,flush=True)
            local.unlink(missing_ok=True)
        wait(vid)
        if ch in existing:
            update_video(vid,ch)
        if not in_playlist(vid):
            insert(vid,ch-1)
        delete_item(old[ch]['item'])
        delete_video(old[ch]['video'])
        STATE['done'].append(ch); save()
        print('replaced',ch,'new',vid,'old',old[ch]['video'],flush=True)
    cleanup_new_playlist()
    print('ALL REPLACED',flush=True)


if __name__=='__main__':
    try: main()
    except Limit as e:
        print('LIMIT REACHED: %s'%e,flush=True); sys.exit(2)
