import io,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import requests
import elevenlabs_chapter_audio as a

def response(status=200):
 r=Mock(status_code=status);r.json.return_value={'tier':'test','character_count':0,'character_limit':100000};return r

class QuotaTests(unittest.TestCase):
 def test_success_one_get(self):
  session=Mock();session.get.return_value=response()
  with patch.object(a.time,'sleep') as sleep:
   self.assertEqual(a.subscription_quota(session)['character_limit'],100000);sleep.assert_not_called()
  session.get.assert_called_once_with('https://api.elevenlabs.io/v1/user/subscription',timeout=40,allow_redirects=False)
  session.post.assert_not_called()
 def test_safe_retry_then_success(self):
  session=Mock();session.get.side_effect=[requests.exceptions.ReadTimeout(),response(503),requests.exceptions.ConnectionError(),response()]
  with patch.object(a.time,'sleep') as sleep:
   a.subscription_quota(session);self.assertEqual([x.args[0] for x in sleep.call_args_list],[2,4,8])
  self.assertEqual(session.get.call_count,4);session.post.assert_not_called()
 def test_exhaustion_bounded(self):
  for error in [requests.exceptions.ReadTimeout(),response(503)]:
   session=Mock()
   if isinstance(error,Exception):session.get.side_effect=error
   else:session.get.return_value=error
   with patch.object(a.time,'sleep') as sleep:
    with self.assertRaisesRegex(RuntimeError,'exhausted 5'):a.subscription_quota(session)
    self.assertEqual(sleep.call_count,4)
   self.assertEqual(session.get.call_count,5);session.post.assert_not_called()
 def test_no_retry_auth_rate_limit_redirect(self):
  for code in [301,400,401,403,429]:
   session=Mock();session.get.return_value=response(code)
   with patch.object(a.time,'sleep') as sleep:
    with self.assertRaisesRegex(RuntimeError,'HTTP '+str(code)):a.subscription_quota(session)
    sleep.assert_not_called()
   self.assertEqual(session.get.call_count,1)
 def test_invalid_json_not_retried(self):
  session=Mock();r=response();r.json.side_effect=ValueError('bad json');session.get.return_value=r
  with self.assertRaises(ValueError):a.subscription_quota(session)
  self.assertEqual(session.get.call_count,1)

class PaidRequestTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
  self.chunks=[{'id':i,'text':'test','spoken_text':'test','voice_id':'test','segment_ids':[i]} for i in [340,341]]
  self.plan={'chunks':self.chunks,'model_id':'test','language_code':'ru','voice_settings':{},'output_format':'mp3_44100_128'}
  a.write(self.root/'plan.json',self.plan)
  a.write(self.root/'prepush-proof.json',{'chapter':42,'remote_verified':True,'plan_sha256':a.sha(self.root/'plan.json'),'runner_sha256':a.sha(a.__file__)})
  self.patches=[patch.object(a,'ROOT',self.root),patch.object(a,'PLAN',self.plan),patch.object(a,'EXPECTED_CHAPTER',42),patch.object(a,'guard'),patch.object(a.sys,'stdin',io.StringIO('test-not-a-secret')),patch.object(a,'valid',side_effect=lambda c:c['id']==340)]
  for p in self.patches:p.start()
 def tearDown(self):
  for p in reversed(self.patches):p.stop()
  self.tmp.cleanup()
 def test_post_timeout_once_keeps_marker_and_skips_cached(self):
  session=Mock();session.headers={};session.get.return_value=response();session.post.side_effect=requests.exceptions.ReadTimeout()
  with patch.object(a.requests,'Session',return_value=session):
   with self.assertRaises(requests.exceptions.ReadTimeout):a.synthesize(True)
  session.post.assert_called_once()
  self.assertEqual(json.loads((self.root/'pending-request.json').read_text())['chunk'],341)
  self.assertEqual(json.loads((self.root/'synthesis-receipt.json').read_text())['reused_chunks'],[340])
 def test_quota_exhausted_before_post_creates_no_pending(self):
  session=Mock();session.headers={};session.get.side_effect=[response()]+[requests.exceptions.ReadTimeout()]*5
  with patch.object(a.requests,'Session',return_value=session),patch.object(a.time,'sleep'):
   with self.assertRaisesRegex(RuntimeError,'exhausted 5'):a.synthesize(True)
  session.post.assert_not_called();self.assertFalse((self.root/'pending-request.json').exists())
 def test_existing_uncertain_marker_blocks_post(self):
  a.write(self.root/'pending-request.json',{'chunk':341})
  session=Mock();session.headers={};session.get.return_value=response()
  with patch.object(a.requests,'Session',return_value=session):
   with self.assertRaisesRegex(AssertionError,'UNCERTAIN_PAID_REQUEST'):a.synthesize(True)
  session.post.assert_not_called();self.assertTrue((self.root/'pending-request.json').exists())

if __name__=='__main__':unittest.main()

# Recovery module import has no queue/network side effects.
import importlib.util
recovery_path=Path(__file__).resolve().parents[2]/'books/fine-structure-elevenlabs-v12EL/production/recovery-42/resume.py'
recovery_spec=importlib.util.spec_from_file_location('recovery42',recovery_path)
recovery=importlib.util.module_from_spec(recovery_spec);recovery_spec.loader.exec_module(recovery)

class RecoveryTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.job=Path(self.tmp.name)/'ch42';(self.job/'cache').mkdir(parents=True)
  self.plan={'chunks':[{'id':i} for i in range(1,703)]}
  self.spec={'source_files':{n:'ok' for n in ['plan.json','source-script.json','human.md','cast.json']},'valid_cached':[{'id':i,'sha256':'ok','receipt_sha256':'ok'} for i in range(1,341)]}
  self.patches=[patch.object(recovery,'load',return_value=self.plan),patch.object(recovery,'sha',return_value='ok'),patch.object(a,'guard'),patch.object(a,'valid',side_effect=lambda c:c['id']<=340),patch.object(a,'entry',return_value=({},Path('audio'),Path('receipt'))),patch.object(a,'ROOT'),patch.object(a,'PLAN'),patch.object(a,'EXPECTED_CHAPTER')]
  self.mocks=[p.start() for p in self.patches]
 def tearDown(self):
  for p in reversed(self.patches):p.stop()
  self.tmp.cleanup()
 def test_valid_boundary(self):self.assertEqual(recovery.verify_cache(self.job,self.spec),self.plan)
 def test_tampered_receipt_refused(self):
  self.spec['valid_cached'][0]['receipt_sha256']='bad'
  with self.assertRaisesRegex(AssertionError,'Existing cache'):recovery.verify_cache(self.job,self.spec)
 def test_extra_missing_clip_refused(self):
  self.mocks[3].side_effect=lambda c:c['id']<340
  with self.assertRaises(AssertionError):recovery.verify_cache(self.job,self.spec)
 def test_new_unexpected_cached_clip_refused(self):
  self.mocks[3].side_effect=lambda c:c['id']<=341
  with self.assertRaisesRegex(AssertionError,'Unexpected cache boundary'):recovery.verify_cache(self.job,self.spec)
 def test_pending_marker_refused(self):
  (self.job/'pending-request.json').write_text('{}')
  with self.assertRaisesRegex(AssertionError,'Uncertain paid request'):recovery.verify_cache(self.job,self.spec)
 def test_temporary_audio_refused(self):
  (self.job/'cache/chunk.tmp.mp3').write_text('partial')
  with self.assertRaisesRegex(AssertionError,'Partial cache'):recovery.verify_cache(self.job,self.spec)
 def test_complete_recovery_requires_all702(self):
  with self.assertRaisesRegex(AssertionError,'Unexpected cache boundary'):recovery.verify_cache(self.job,self.spec,True)
  self.mocks[3].side_effect=lambda c:True
  recovery.verify_cache(self.job,self.spec,True)
 def test_started_marker_prevents_preflight(self):
  audit=self.job/'recovery';audit.mkdir();(audit/'started.json').write_text('{}')
  q=Mock()
  with self.assertRaisesRegex(AssertionError,'One-shot already started'):recovery.preflight(q,Path('.'),self.spec,audit)
  q.quota.assert_not_called();q.synthesize_one.assert_not_called()
