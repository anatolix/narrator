#!/usr/bin/env python3
"""Two TTS streams, serialized publication/rendering, reviewed delivery. No automatic retries."""
import argparse, concurrent.futures, json, shutil, subprocess, sys, time, traceback
from pathlib import Path
from elevenlabs_sequential import Queue, load, save, sha

MAX_WORKERS = 2

def wave_fits(quota, costs):
    return (quota['remaining'] >= max(10000, int(.2 * quota['character_limit']))
            and quota['remaining'] >= sum(costs) + 1000 * len(costs))

def validate_review(job):
    job = Path(job)
    r = load(job / 'review.json')
    assert r['approved'] is True, 'Review rejected; repair required'
    assert r['audio_sha256'] == load(job / 'audio-receipt.json')['sha256'], 'Stale audio review'
    assert r['transcript_sha256'] == sha(job / 'transcript.json'), 'Stale transcript review'
    assert r.get('notes'), 'Review must explain differences'
    return r

class ParallelQueue(Queue):
    authorization = '2026-12-02 14:37 UTC+3: all chapters authorized; parallel TTS permitted; push-before-pay, credit guards and speech review retained'
    prepared_status = 'PREPARED_FOR_PARALLEL_SYNTHESIS'

    def __init__(self, w, conversation):
        super().__init__(w, conversation)  # SAME exclusive lock as old sequential queue
        self.publication_extras = [self.repo/'src/elevenlabs_parallel.py',
            self.repo/'src/tests/test_elevenlabs_parallel.py', self.project/'PARALLEL.md',
            self.project/'video-rebuild-plan.json']

    def wake(self, reason):
        hint = ('Fine Structure v12EL PARALLEL queue event. Read '
            'art/fine-structure-elevenlabs/v12EL/queue-state.json and '
            'narrator/books/fine-structure-elevenlabs-v12EL/PARALLEL.md. '
            + reason + ' Do not start another queue or retry a paid POST blindly.')
        try:
            out = self.cmd([self.cli, 'conversations', 'wake', self.conversation,
                '--source', 'fs-v12el-parallel', '--persist', '--hint', hint, '--json'], timeout=180)
            save(self.root/'last-wake.json', {'time':time.time(), 'result':out.decode()})
        except Exception as e:
            print('Wake delivery uncertain:', type(e).__name__, flush=True)

    def synthesize_one(self, job, ch):
        # Each worker owns a different chapter cache/marker/log. No shared Git or state writes.
        with (job/'synthesize.log').open('ab') as log:
            r = subprocess.run([sys.executable, '-u', str(self.runner), 'synthesize',
                '--job', str(job), '--chapter', str(ch), '--allow-synthesis'],
                input=(self.w/'.secrets/elevenlabs_api_key').read_bytes(),
                stdout=log, stderr=subprocess.STDOUT, env=self.env)
        assert r.returncode == 0, f'Chapter {ch} synthesis failed; inspect log and pending-request.json'

    def synthesize_wave(self, entries):
        assert 1 <= len(entries) <= MAX_WORKERS
        q = self.quota()
        costs = [e[2]['estimated_text_characters'] for e in entries]
        assert wave_fits(q, costs), 'Aggregate wave budget no longer sufficient'
        self.status('PARALLEL_SYNTHESIZING', chapters=[e[2]['chapter'] for e in entries],
            quota=q, reserved_characters=sum(costs), reserve=1000*len(entries))
        # Join every child even if one fails; never kill an in-flight paid request as a retry strategy.
        with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            futures = [pool.submit(self.synthesize_one, e[0], e[2]['chapter']) for e in entries]
            last_check = time.monotonic()
            while not all(f.done() for f in futures):
                time.sleep(5)
                if time.monotonic() - last_check >= 30:
                    q = self.quota(); save(self.root/'parallel-quota-live.json', q)
                    if self.low(q) and not (self.root/'parallel-credit-warning.json').exists():
                        save(self.root/'parallel-credit-warning.json', q)
                        self.warn(f'В ElevenLabs осталось {q["remaining"]:,} кредитов. Новую пару глав при низком остатке не запускаю. Покупок не делаю.', 'parallel-low')
                    last_check = time.monotonic()
            for f in futures: f.result()

    def pending(self):
        prod = load(self.project/'production.json')
        return [ch for ch in range(2,43)
            if prod.get(f'chapter_{ch:02}',{}).get('status') != 'DELIVERED'
            and (self.root/f'ch{ch:02}'/'speech-comparison.json').exists()]

    def finish_reviewed(self, ch):
        job = self.root/f'ch{ch:02}'; folder = self.project/'production'/f'ch{ch:02}'
        validate_review(job)
        self.status('DELIVERING', ch, pending_reviews=self.pending())
        self.deliver(job)
        names = ['prepush-proof.json','audio-receipt.json','synthesis-receipt.json',
            'speech-comparison.json','review.json','delivery.json','quota-before.json','quota-after.json',
            'repair-receipt.json','detailed-review.json']
        copied = []
        for name in names:
            if (job/name).exists(): shutil.copy2(job/name, folder/name); copied.append(folder/name)
        prod = load(self.project/'production.json')
        prod[f'chapter_{ch:02}'].update(status='DELIVERED',
            pre_synthesis_commit=load(job/'prepush-proof.json')['commit'],
            delivery=load(job/'delivery.json'), human_listening_approved=False)
        save(self.project/'production.json', prod)
        self.publish(copied+[self.project/'production.json'], f'Record reviewed v12EL chapter {ch:02} delivery')
        remote = f'/home/ubuntu/fine-structure-v12EL-ch{ch:02}'
        self.ssh(f'if test -f {remote}/OWNED_BY_SEQUENTIAL; then rm -rf -- {remote}; fi')

    def review_gate(self, required):
        self.status('WAITING_ASR_REVIEW', chapters=required, pending_reviews=self.pending(),
            legacy_repair_chapter=5)
        self.wake('Review every difference for the pending chapters, repairing real defects before approval. '
            'Chapter 05 still needs attention: its second ASR continued to omit «восклицает Нота». '
            'Writing valid review.json permits delivery. Do not waive this defect.')
        while True:
            for ch in self.pending():
                if (self.root/f'ch{ch:02}'/'review.json').exists(): self.finish_reviewed(ch)
            pending = self.pending()
            if not set(required).intersection(pending): return
            self.status('WAITING_ASR_REVIEW', chapters=required, pending_reviews=pending)
            time.sleep(15)

    def run(self):
        prod = load(self.project/'production.json'); policy = prod['execution_policy']
        assert prod['authorized_synthesis_chapters'] == list(range(1,43))
        assert policy['max_parallel_chapters'] == MAX_WORKERS and policy['max_parallel_tts_requests'] == MAX_WORKERS
        assert policy['publish_before_api'] and policy['require_asr_review_before_delivery']
        # The old service must have released queue.lock. Refuse unreviewed partial jobs on restart.
        existing = self.pending()
        for ch in range(6,43):
            job = self.root/f'ch{ch:02}'
            if job.exists() and ch not in existing and prod.get(f'chapter_{ch:02}',{}).get('status') != 'DELIVERED':
                raise RuntimeError(f'Partial job ch{ch:02}: inspect paid-request markers before any restart')
        if [ch for ch in existing if ch != 5]: self.review_gate([ch for ch in existing if ch != 5])
        todo = [ch for ch in range(6,43) if load(self.project/'production.json').get(f'chapter_{ch:02}',{}).get('status') != 'DELIVERED']
        while todo:
            chapters = todo[:MAX_WORKERS]
            costs = [sum(len(x['text'])+1 for x in load(self.project/'chapters'/f'script-ch{ch:02}.json')['segments']) for ch in chapters]
            q = self.quota()
            if not wave_fits(q,costs) and len(chapters)>1 and wave_fits(q,costs[:1]):
                chapters=chapters[:1];costs=costs[:1]
            if not wave_fits(q,costs):
                self.status('HALTED_CREDITS', chapters=chapters, quota=q, conservative_wave_characters=sum(costs))
                self.warn(f'Осталось {q["remaining"]:,} кредитов ElevenLabs. Следующие главы требуют консервативно до {sum(costs):,}; очередь остановлена, без автопокупки.', 'parallel-halt')
                self.wake('Credit guard stopped the queue. Report live balance; do not purchase or auto-restart.'); return
            entries=[]
            for ch in chapters:
                self.status('PREPARING_AND_PUSHING',ch,chapters=chapters)
                entries.append(self.prepare(ch))
            self.synthesize_wave(entries)
            for job,folder,plan,commit in entries:
                ch=plan['chapter'];self.status('ASSEMBLING',ch,chapters=chapters)
                self.assemble(job,ch)
                self.status('TRANSCRIBING',ch,chapters=chapters)
                self.local_stage('transcribe',job,ch);self.compare(job)
            self.review_gate(chapters)
            todo=todo[len(chapters):]
        if self.pending(): self.review_gate(self.pending())
        prod=load(self.project/'production.json')
        assert all(prod.get(f'chapter_{ch:02}',{}).get('status')=='DELIVERED' for ch in range(1,43))
        self.status('AUDIO_COMPLETE_VIDEO_PENDING', quota=self.quota(), video_plan=str(self.project/'video-rebuild-plan.json'))
        self.wake('All 42 audio chapters delivered. NEXT REQUIRED WORK: rebuild all 42 videos using approved v12EL audio, existing scene illustrations, newly aligned timing/subtitles. Read video-rebuild-plan.json. Publishing to YouTube/VK is NOT authorized.')

if __name__ == '__main__':
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--conversation',required=True);a=p.parse_args()
    q=ParallelQueue(a.workspace,a.conversation)
    try:q.run()
    except Exception:
        traceback.print_exc()
        previous=load(q.state) if q.state.exists() else {}
        q.status('HALTED_ERROR',previous_stage=previous.get('stage'),chapters=previous.get('chapters'),pending_reviews=q.pending())
        q.wake('Parallel queue halted. Inspect service journal and chapter logs. Preserve all caches/markers; do not retry paid calls blindly.')
        sys.exit(1)
