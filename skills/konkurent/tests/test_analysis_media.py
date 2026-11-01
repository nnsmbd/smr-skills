"""Local decoder, grounded classification and dollar-budget regression tests."""
import copy
import io
import json
import multiprocessing
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import analysis
import ads
import core
import instagram
import media
import report
import research
from fixture_support import approved, ad, ads_page
from test_instagram import social_plan, post, profile_payload, factory


def reserve_usd(path, number, queue):
    try:
        research.reserve(path, 'fixture', 'social', 'tikhub', {'parallel':number}, usd='0.001')
        queue.put('ok')
    except ValueError: queue.put('blocked')


def image_bytes(color='navy'):
    from PIL import Image
    out=io.BytesIO(); Image.new('RGB',(96,64),color).save(out,format='PNG'); return out.getvalue()


class AnalysisMedia(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.project=Path(self.temp.name)
        self.p=social_plan(); self.p['competitors'][0]['modules']['creative']={'depth':'selected actual files','sources':['media'],'max_units':8,'media_hosts':['media.example.org'],'max_bytes':1000000,'max_video_seconds':5}
        approved(self.project,self.p)
    def tearDown(self): self.temp.cleanup()
    def profile(self, nodes=None):
        import httpx
        return instagram.request(self.project,'fixture','profile',{'username':'fixture_shop'},sdk_factory=factory(lambda req:httpx.Response(200,json=profile_payload(items=nodes))))
    def download_image(self,code='SYNTHONE',url='https://media.example.org/cover.png'):
        return media.download(self.project,'fixture','UZ',code,url,source='instagram',transport=lambda *_:image_bytes())
    def record_review(self,row):
        key=next(k for k,v in research.ledger(self.project)['requests'].items() if v.get('sha256')==row['sha256'] and v['source']=='media')
        ids=row['inspection'].get('frame_evidence_ids') or [row['inspection']['image_evidence_id']]
        saved=media.review(self.project,key,{'evidence_ids':ids,'reviewed_by':'Synthetic test reviewer, not a real observation','view_scope':'sampled_frames' if row['file_type']=='mp4' else 'image','observations':['Synthetic decoder regression annotation'],'audio_claims':[]})
        return key,saved
    def test_decode_is_not_visual_review_and_cover_is_thumbnail(self):
        self.profile(); row=self.download_image()
        self.assertTrue(row['decoder_verified']);self.assertEqual(row['inspection']['media_state'],'thumbnail_only')
        self.assertFalse(row['visual_review_verified'])
        key,saved=self.record_review(row);self.assertEqual(media.verified_review(self.project,key)['view_scope'],'image')
        core.confined(self.project,row['media_path']).write_bytes(b'changed')
        with self.assertRaises(ValueError):media.verified_review(self.project,key)
    def test_magic_bytes_not_a_valid_image(self):
        self.profile();row=media.download(self.project,'fixture','UZ','SYNTHONE','https://media.example.org/cover.png',source='instagram',transport=lambda *_:b'\x89PNG\r\n\x1a\nbroken')
        self.assertFalse(row['decoder_verified'])
        key=next(k for k,r in research.ledger(self.project)['requests'].items() if r['source']=='media')
        with self.assertRaises(ValueError):media.review(self.project,key,{'evidence_ids':[],'observations':['invented'],'reviewed_by':'test','view_scope':'image'})
    def test_unobserved_url_wrong_owner_and_unapproved_host_stop_before_download(self):
        self.profile();called=[]
        for code,url in [('other','https://media.example.org/cover.png'),('SYNTHONE','https://evil.example/cover.png'),('SYNTHONE','https://media.example.org/invented.png')]:
            with self.assertRaises(ValueError):media.download(self.project,'fixture','UZ',code,url,source='instagram',transport=lambda *_:called.append(1))
        self.assertFalse(called)
    def test_reel_image_rendition_is_only_a_thumbnail(self):
        original={'media_type':2,'image_versions2':{'candidates':[{'url':'https://media.example.org/cover.png','width':200,'height':200}]},'video_versions':[{'url':'https://media.example.org/video.mp4','width':640,'height':360}]}
        self.assertEqual(media.infer_role(original,'https://media.example.org/cover.png'),'thumbnail_only')
        self.assertEqual(media.infer_role(original,'https://media.example.org/video.mp4'),'full_media')
        normalized=instagram.normalize_post(original,{'request_key':'synthetic','finished_at':core.now(),'evidence_id':'synthetic','raw_path':'synthetic'})
        self.assertEqual(media.selected_urls(normalized),{'https://media.example.org/video.mp4'})
    def test_resolution_variants_are_not_separate_carousel_images(self):
        value={'is_video':False,'media':[{'type':'image','data':{'image_versions2':{'candidates':[{'url':'small','width':50,'height':50},{'url':'large','width':500,'height':500}]}}},{'type':'image','link':'second'}]}
        self.assertEqual(media.selected_urls(value),{'large','second'})
    def test_all_carousel_images_needed(self):
        node=post(kind='GraphSidecar');node.pop('video_url');node.pop('display_url');node['edge_sidecar_to_children']={'edges':[{'node':{'display_url':'https://media.example.org/one.png'}},{'node':{'display_url':'https://media.example.org/two.png'}}]}
        self.profile([node])
        one=self.download_image(url='https://media.example.org/one.png');self.record_review(one)
        self.assertEqual(media.group_review(self.project,'fixture','SYNTHONE')['state'],'partial')
        two=media.download(self.project,'fixture','UZ','SYNTHONE','https://media.example.org/two.png',source='instagram',transport=lambda *_:image_bytes('red'));self.record_review(two)
        self.assertEqual(media.group_review(self.project,'fixture','SYNTHONE')['state'],'reviewed')
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'Local ffmpeg required')
    def test_real_mp4_decode_frames_and_audio_are_not_full_viewing(self):
        self.profile();target=self.project/'synthetic.mp4'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=c=blue:s=96x64:d=1','-f','lavfi','-i','sine=frequency=440:duration=1','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-shortest','-y',str(target)],check=True,capture_output=True)
        row=media.download(self.project,'fixture','UZ','SYNTHONE','https://media.example.org/fixture.mp4',source='instagram',transport=lambda *_:target.read_bytes())
        self.assertTrue(row['inspection']['full_video_decoded']);self.assertEqual(len(row['inspection']['frame_evidence_ids']),3)
        self.assertEqual(row['inspection']['audio_state'],'extracted_not_transcribed')
        key,saved=self.record_review(row)
        saved['view_scope']='full_video'
        with self.assertRaises(ValueError):media.review(self.project,key,saved)
        saved['view_scope']='sampled_frames';saved['audio_claims']=['voice promises delivery']
        with self.assertRaises(ValueError):media.review(self.project,key,saved)
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'Local ffmpeg required')
    def test_audio_longer_than_video_still_yields_all_frames(self):
        self.profile();target=self.project/'synthetic-long-audio.mp4'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=c=blue:s=96x64:d=1','-f','lavfi','-i','sine=frequency=440:duration=1.3','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-y',str(target)],check=True,capture_output=True)
        row=media.download(self.project,'fixture','UZ','SYNTHONE','https://media.example.org/fixture.mp4',source='instagram',transport=lambda *_:target.read_bytes())
        self.assertTrue(row['inspection']['decoder_verified'],row['inspection'])
        self.assertEqual(len(row['inspection']['frame_evidence_ids']),3)
    def test_quote_exact_field_and_competitor_binding(self):
        response=self.profile();eid=response['receipt']['evidence_id']
        anchor={'evidence_id':eid,'pointer':'/data/username','quote':'fixture_shop','value':'fixture_shop'}
        analysis.check_anchor(self.project,'fixture',anchor)
        for change in ({'quote':'made up'},{'pointer':'/data/id'},{'value':'other'}):
            with self.assertRaises(ValueError):analysis.check_anchor(self.project,'fixture',{**anchor,**change})
        with self.assertRaises(ValueError):analysis.check_anchor(self.project,'another',anchor)
    def test_unbound_evidence_is_not_verified_source(self):
        ev=core.evidence(self.project,'Invented price 100','text','https://example.org/')
        with self.assertRaises(ValueError):analysis.check_anchor(self.project,'fixture',{'evidence_id':ev['id'],'quote':'100'})
        self.p['competitors'][0]['modules']['landing']={'depth':'one page','sources':['manual'],'max_units':1};approved(self.project,self.p)
        ads.collect(self.project,'fixture','UZ',transport=lambda *_:(200,ads_page([ad()],None,1)))
        wrong=core.evidence(self.project,'Same offer text','text','https://example.org/another-page')
        key,_,_=research.reserve(self.project,'fixture','landing','manual',{'target':'https://example.org/another-page','observation_id':'landing'})
        research.finish(self.project,key,'ok',0,evidence_ids=[wrong['id']])
        with self.assertRaises(ValueError):analysis.check_landing_match(self.project,'fixture',{'ad_id':'20001','country':'UZ','landing_evidence_id':wrong['id']})
    def test_visual_anchor_needs_actual_review_scope(self):
        self.profile();row=self.download_image();key=next(k for k,r in research.ledger(self.project)['requests'].items() if r['source']=='media');eid=row['inspection']['image_evidence_id']
        anchor={'kind':'visual','request_key':key,'evidence_id':eid,'detail':'Blue rectangle'}
        with self.assertRaises((ValueError,OSError)):analysis.check_anchor(self.project,'fixture',anchor)
        self.record_review(row);analysis.check_anchor(self.project,'fixture',anchor)
    def test_awareness_is_inference_and_missing_unknowns_rejected(self):
        response=self.profile();eid=response['receipt']['evidence_id']
        item={'competitor':'fixture','asset_id':'SYNTHONE','confidence':'medium','unknowns':['Targeting unknown'],'evidence_ids':[eid],'anchors':[{'evidence_id':eid,'pointer':'/data/full_name','quote':'Фиктивная лавка'}],'dimensions':{'segment':'Gift buyers'},'awareness_levels':['product_aware'],'audience_status':'interpretation','business_fit':'Same product context'}
        analysis.validate(self.project,{'creative_reviews':[item]})
        for change in ({'audience_status':'confirmed'},{'unknowns':[]},{'awareness_levels':['ready_to_buy_unknown_level']},{'performance_verified':True}):
            with self.assertRaises(ValueError):analysis.validate(self.project,{'creative_reviews':[{**item,**change}]})
    def test_sampling_cap_preserves_raw_and_stops_paid_pagination(self):
        self.p['competitors'][0]['modules']['social']['max_posts']=1;approved(self.project,self.p)
        response=self.profile([post(),post('SYNTHTWO','30002')])
        self.assertEqual(len(instagram.summary(self.project,'fixture')['posts']),1)
        self.assertEqual(len(instagram.nodes(response['payload'],'profile')),2)
        import httpx
        calls=[]
        def handler(req):
            calls.append(req)
            return httpx.Response(200,json={'code':200,'data':{'items':[post('SYNTHREE','30003')],'end_cursor':'more','has_more':True}})
        result=instagram.collect(self.project,'fixture','posts',sdk_factory=factory(handler))
        self.assertFalse(result['pagination_complete']);self.assertEqual(len(calls),0)
        self.assertIn('item sample',result['stop_reason'])
    def test_dollars_parallel_reservations_are_atomic(self):
        self.p['budget'].update(expected_usd='0',max_usd='0.001');approved(self.project,self.p)
        ctx=multiprocessing.get_context('spawn');q=ctx.Queue();processes=[ctx.Process(target=reserve_usd,args=(str(self.project),i,q)) for i in range(4)]
        for p in processes:p.start()
        for p in processes:p.join(10);self.assertEqual(p.exitcode,0)
        results=[q.get(timeout=2) for _ in processes];self.assertEqual(results.count('ok'),1)
        self.assertEqual(str(research.usd_total(research.ledger(self.project))),'0.001')
    def test_long_running_is_attention_not_profitability(self):
        receipt={'finished_at':'2026-10-29T00:00:00+00:00','evidence_id':'synthetic','raw_path':'synthetic'}
        item=ads.normalize(ad(),receipt,'UZ','ACTIVE')
        self.assertTrue(item['long_running_attention_signal']);self.assertEqual(item['profitability'],'unknown')
    def test_partial_report_has_no_invented_metrics_and_keeps_history(self):
        response=self.profile();eid=response['receipt']['evidence_id']
        a={'schema_version':2,'coverage':[{'competitor':'fixture','module':m,'status':'partial' if m=='social' else 'not_checked','detail':'Profile only; remaining source unavailable','evidence_ids':[eid] if m=='social' else []} for m in self.p['competitors'][0]['modules']], 'findings':[],'hypotheses':[],'no_findings_reason':'Данных недостаточно для вывода','limitations':['Реальные API не вызывались']}
        path=report.build(self.project,a);text=path.read_text();self.assertIn('125',text);self.assertIn('неизвестно',text);self.assertIn('$0.001',text)
        self.assertFalse(core.read_json(core.confined(self.project,'reports/index.json'))[str(path.relative_to(core.store(self.project)))]['research_complete'])
        a['limitations'].append('Additional limit');report.build(self.project,a);self.assertEqual(len(list((path.parent/'history').glob('*.md'))),1)
    def test_repeated_study_ignores_temporary_url_change_and_keeps_global_cost(self):
        first=ad();ads.collect(self.project,'fixture','UZ',transport=lambda *_:(200,ads_page([first],None,1)))
        before=self.p['id'];self.p['id']='next-study';approved(self.project,self.p)
        second=ad();second['snapshot']['images'][0]['original_image_url']='https://media.example.org/image.jpg?expires=changed'
        ads.collect(self.project,'fixture','UZ',transport=lambda *_:(200,ads_page([second],None,1)))
        diff=core.read_json(analysis.compare_studies(self.project,before,self.p['id']))
        self.assertEqual(diff['ads'][0]['changes'],[]);self.assertEqual(research.total(research.ledger(self.project)),2)
        self.assertTrue(core.confined(self.project,'research/ads/'+before+'-fixture-UZ.json').exists())
    def test_edited_normalized_indices_cannot_change_report_facts(self):
        self.profile()
        path=instagram.summary_path(self.project,'fixture',self.p['id']);index=core.read_json(path);index['posts']['SYNTHONE'][0]['metrics']['views']['value']=9999;core.write_json(path,index)
        with self.assertRaises(ValueError):instagram.verify_index(self.project,'fixture')
        result=ads.collect(self.project,'fixture','UZ',transport=lambda *_:(200,ads_page([ad()],None,1)))
        data=core.read_json(result['file']);data['ads']['20001'][0]['body']='Invented offer'
        with self.assertRaises(ValueError):ads.verify_summary(self.project,data)
    def test_plan_rejects_unbounded_social_and_invalid_period(self):
        for field,value in [('max_comments',0),('max_pages',True),('page_size',10000)]:
            bad=copy.deepcopy(self.p);bad['competitors'][0]['modules']['social'][field]=value
            with self.assertRaises(ValueError):research.propose(self.project,bad)
        bad=copy.deepcopy(self.p);bad['period'].update(start_date='2026-10-29',end_date='2026-01-01')
        with self.assertRaises(ValueError):research.propose(self.project,bad)
    def test_packet_contains_originals_and_explicit_media_state(self):
        self.profile();self.download_image();path=analysis.packet(self.project,'fixture');value=core.read_json(path)
        self.assertEqual(value['media'][0]['inspection']['media_state'],'thumbnail_only');self.assertIsNone(value['media'][0]['review']);self.assertTrue(value['evidence'])

if __name__=='__main__':unittest.main()
