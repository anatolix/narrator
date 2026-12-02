import json, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest.mock import patch
SRC=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(SRC))
import elevenlabs_parallel as m

class BudgetTests(unittest.TestCase):
    def test_sufficient_pair(self):
        self.assertTrue(m.wave_fits({'remaining':100000,'character_limit':341089},[20000,30000]))
    def test_each_fits_but_pair_does_not(self):
        q={'remaining':80000,'character_limit':341089}
        self.assertTrue(m.wave_fits(q,[50000]))
        self.assertFalse(m.wave_fits(q,[50000,50000]))
    def test_reserve_per_worker(self):
        self.assertFalse(m.wave_fits({'remaining':80000,'character_limit':100000},[39001,39000]))
    def test_low_balance_stops_even_small_wave(self):
        self.assertFalse(m.wave_fits({'remaining':60000,'character_limit':341089},[100]))

class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.job=Path(self.tmp.name)
        (self.job/'transcript.json').write_text('{}')
        (self.job/'audio-receipt.json').write_text(json.dumps({'sha256':'audio'}))
        self.review={'approved':True,'audio_sha256':'audio','transcript_sha256':m.sha(self.job/'transcript.json'),'notes':['Reviewed every diff.']}
    def write(self):
        (self.job/'review.json').write_text(json.dumps(self.review))
    def test_valid(self):
        self.write();self.assertTrue(m.validate_review(self.job)['approved'])
    def test_rejected(self):
        self.review['approved']=False;self.write()
        with self.assertRaises(AssertionError):m.validate_review(self.job)
    def test_stale_audio(self):
        self.review['audio_sha256']='old';self.write()
        with self.assertRaises(AssertionError):m.validate_review(self.job)
    def test_stale_transcript(self):
        self.review['transcript_sha256']='old';self.write()
        with self.assertRaises(AssertionError):m.validate_review(self.job)
    def test_missing_notes(self):
        self.review['notes']=[];self.write()
        with self.assertRaises(AssertionError):m.validate_review(self.job)

class ConcurrencyTests(unittest.TestCase):
    def queue(self):
        q=m.ParallelQueue.__new__(m.ParallelQueue)
        q.quota=lambda:{'remaining':100000,'character_limit':341089}
        q.status=lambda *a,**k:None
        return q
    def entries(self,n):
        return [(Path('/unused'),Path('/unused'),{'chapter':i+6,'estimated_text_characters':100},'commit') for i in range(n)]
    def test_more_than_two_rejected(self):
        with self.assertRaises(AssertionError):self.queue().synthesize_wave(self.entries(3))
    def test_two_workers_overlap(self):
        q=self.queue();barrier=threading.Barrier(2);completed=[]
        def worker(job,ch):barrier.wait(timeout=2);completed.append(ch)
        q.synthesize_one=worker;q.synthesize_wave(self.entries(2));self.assertEqual(sorted(completed),[6,7])
    def test_failed_worker_is_not_retried_other_worker_finishes(self):
        q=self.queue();calls=[];barrier=threading.Barrier(2)
        def worker(job,ch):
            calls.append(ch);barrier.wait(timeout=2)
            if ch==6:raise RuntimeError('uncertain paid POST')
        q.synthesize_one=worker
        with self.assertRaises(RuntimeError):q.synthesize_wave(self.entries(2))
        self.assertEqual(sorted(calls),[6,7])

if __name__=='__main__':unittest.main()
