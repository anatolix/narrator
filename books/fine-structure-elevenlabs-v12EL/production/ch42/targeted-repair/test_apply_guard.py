import copy,importlib.util,json,pathlib,unittest,hashlib
D=pathlib.Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('repair42',D/'repair.py');r=importlib.util.module_from_spec(s);s.loader.exec_module(r)
load=lambda f:json.loads(f.read_text())
class GuardTest(unittest.TestCase):
 def test_all_and_mutations(self):
  spec=load(D/'repair-plan.json');m=load(D/'apply-approvals.json')
  for n in spec['chunks']:
   v=load(D/f'{n}-review.json');rec=load(D/f'{n}-receipt.json');ap=m['candidates'][str(n)];sha=rec['sha256']
   with self.subTest(n=n,kind='valid'):self.assertTrue(r.validate_candidate(n,spec,v,rec,sha,ap))
   for field,val in [('approved',False),('audio_sha256','bad'),('expected_text','bad'),('heard_text','invented'),('status','unreviewed'),('note',''),('full_human_listening',True)]:
    z=copy.deepcopy(v);z[field]=val
    with self.subTest(n=n,field=field):
     with self.assertRaises(AssertionError):r.validate_candidate(n,spec,z,rec,sha,ap)
   with self.subTest(n=n,kind='wrong_audio'):
    with self.assertRaises(AssertionError):r.validate_candidate(n,spec,v,rec,'bad',ap)
 def test_user_confirmation_required(self):
  spec=load(D/'repair-plan.json');m=load(D/'apply-approvals.json')
  for n in [52,452]:
   v=load(D/f'{n}-review.json');v['user_acceptance']['by']='ASR';rec=load(D/f'{n}-receipt.json')
   with self.assertRaises(AssertionError):r.validate_candidate(n,spec,v,rec,rec['sha256'],m['candidates'][str(n)])
 def test_exact_frozen_reviews(self):
  m=load(D/'apply-approvals.json')
  for sid,v in m['candidates'].items():self.assertEqual(hashlib.sha256((D/f'{sid}-review.json').read_bytes()).hexdigest(),v['review_sha256'])
if __name__=='__main__':unittest.main()
