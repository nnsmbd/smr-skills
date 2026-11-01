"""Real official SDK + in-memory HTTP fixtures; no external calls or real keys."""
import copy
import datetime as dt
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import core
import research
import instagram
from fixture_support import plan,approved

STAMP=1790000000

def social_plan():
    p=plan();p['budget'].update(expected_usd='0.005',max_usd='0.010')
    p['sources']['tikhub']={'docs_checked_at':dt.datetime.now(dt.timezone.utc).date().isoformat(),'docs_url':'https://github.com/TikHub/TikHub-API-Python-SDK','sdk_version':'2.2.0','max_request_usd':{op:'0.001' for op in instagram.METHODS}}
    c=p['competitors'][0];c['identity']['instagram_username']='fixture_shop'
    c['modules'].pop('funnel',None)
    c['modules']['social']={'depth':'profile and selected public posts/comments','sources':['tikhub'],'max_units':12,'operations':list(instagram.METHODS),'max_pages':3,'page_size':2,'max_posts':10,'max_comments':6,'comment_sort':'popular'}
    return p

def post(code='SYNTHONE',identifier='30001',owner='fixture_shop',kind='GraphVideo'):
    return {'id':identifier,'shortcode':code,'__typename':kind,'is_video':kind=='GraphVideo','owner':{'username':owner,'id':'70001'},'taken_at_timestamp':STAMP,'edge_media_to_caption':{'edges':[{'node':{'text':'Состав подарка и доставка до заказа'}}]},'edge_liked_by':{'count':8},'edge_media_to_comment':{'count':2},'video_view_count':70,'video_url':'https://media.example.org/fixture.mp4','display_url':'https://media.example.org/cover.png'}

def profile_payload(owner='fixture_shop',items=None):
    return {'code':200,'params':{'username':owner},'data':{'username':owner,'id':'70001','full_name':'Фиктивная лавка','edge_followed_by':{'count':125},'edge_owner_to_timeline_media':{'count':20,'edges':[{'node':p} for p in (items if items is not None else [post()])]}}}

def factory(handler):
    def build():
        import httpx
        from tikhub import TikHub
        return TikHub(api_key='synthetic-not-real-token',max_retries=0,parse_response=False,transport=httpx.MockTransport(handler))
    return build

class Instagram(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.project=Path(self.temp.name);self.p=social_plan();approved(self.project,self.p)
        self.calls=[]
    def tearDown(self):self.temp.cleanup()
    def sdk(self,payload=None,status=200):
        def handler(request):
            import httpx
            self.calls.append({'path':request.url.path,'params':dict(request.url.params)})
            return httpx.Response(status,json=payload or profile_payload(),headers={'x-request-id':'synthetic-receipt'})
        return factory(handler)
    def profile(self,payload=None):return instagram.request(self.project,'fixture','profile',{'username':'fixture_shop'},sdk_factory=self.sdk(payload))
    def test_gate_before_sdk_and_wrong_handle(self):
        research.propose(self.project,self.p)
        with patch('instagram.importlib.metadata.version') as version:
            with self.assertRaises((ValueError,OSError)):self.profile()
            version.assert_not_called()
        approved(self.project,self.p)
        with self.assertRaises(ValueError):instagram.request(self.project,'fixture','profile',{'username':'other'},sdk_factory=self.sdk())
        self.assertFalse(self.calls)
    def test_dry_run_and_separate_money_budget(self):
        result=instagram.request(self.project,'fixture','profile',{'username':'fixture_shop'})
        self.assertTrue(result['dry_run']);self.assertEqual(str(research.usd_total(research.ledger(self.project))),'0')
        self.p['budget'].update(expected_usd='0',max_usd='0');approved(self.project,self.p)
        with self.assertRaises(ValueError):self.profile()
        self.assertFalse(self.calls)
    def test_official_sdk_one_request_default_user_agent_and_provenance(self):
        first=self.profile();again=instagram.request(self.project,'fixture','profile',{'username':'fixture_shop'},sdk_factory=self.sdk())
        self.assertTrue(again['reused']);self.assertEqual(len(self.calls),1)
        self.assertEqual(first['receipt']['http_requests'],1)
        self.assertEqual(research.total(research.ledger(self.project)),0)
        self.assertEqual(str(research.usd_total(research.ledger(self.project))),'0.001')
        index=instagram.summary(self.project,'fixture')
        self.assertEqual(index['profiles'][0]['followers'],125)
        item=index['posts']['SYNTHONE'][0]
        self.assertEqual(item['metrics']['views']['value'],70)
        self.assertEqual(item['media_status'],'metadata_only')
        core.verify_evidence(self.project,item['raw_evidence_id'])
    def test_query_echo_is_not_a_profile(self):
        with self.assertRaises(ValueError):self.profile({'code':200,'params':{'username':'fixture_shop'},'data':{}})
        self.assertEqual(len(self.calls),1)
        self.assertEqual(str(research.usd_total(research.ledger(self.project))),'0.001')
    def test_wrong_owner_stops_without_fabricated_normalized_records(self):
        with self.assertRaises(ValueError):self.profile(profile_payload(owner='other'))
        index=instagram.summary(self.project,'fixture');self.assertFalse(index['posts'])
    def test_mixed_post_owner_stops(self):
        with self.assertRaises(ValueError):self.profile(profile_payload(items=[post(owner='other')]))
    def test_collab_post_listing_competitor_as_coauthor_is_indexed(self):
        node=post(owner='creator_partner');node['owner']['id']='80001';node['coauthor_producers']=[{'username':'fixture_shop','id':'70001'}]
        self.profile(profile_payload(items=[node]))
        saved=instagram.summary(self.project,'fixture')['posts']['SYNTHONE'][-1]
        self.assertEqual(saved['collab_owner'],'creator_partner')
    def test_foreign_post_with_other_coauthors_still_stops(self):
        node=post(owner='creator_partner');node['coauthor_producers']=[{'username':'someone_else'}]
        with self.assertRaises(ValueError):self.profile(profile_payload(items=[node]))
    def test_http_402_and_403_no_sdk_retries_and_safe_error(self):
        for status in (402,403):
            self.p['id']='fixture-'+str(status);approved(self.project,self.p)
            with self.assertRaises(ValueError) as ctx:instagram.request(self.project,'fixture','profile',{'username':'fixture_shop'},sdk_factory=self.sdk({'detail':'synthetic failure'},status))
            self.assertNotIn('synthetic-not-real-token',str(ctx.exception))
        self.assertEqual(len(self.calls),2)
        self.assertEqual(str(research.usd_total(research.ledger(self.project))),'0')
    def test_error_fingerprint_is_not_retried(self):
        backend=self.sdk({'detail':'denied'},403)
        with self.assertRaises(ValueError):instagram.request(self.project,'fixture','profile',{'username':'fixture_shop'},sdk_factory=backend)
        with self.assertRaises(ValueError):instagram.request(self.project,'fixture','profile',{'username':'fixture_shop'},sdk_factory=backend)
        self.assertEqual(len(self.calls),1)
    def test_network_error_reservation_survives_restart(self):
        import httpx
        def fail(_):raise httpx.ReadTimeout('synthetic uncertainty')
        backend=factory(fail)
        with self.assertRaises(ValueError):instagram.request(self.project,'fixture','profile',{'username':'fixture_shop'},sdk_factory=backend)
        approved(self.project,self.p)
        with self.assertRaises(ValueError):self.profile()
        self.assertEqual(str(research.usd_total(research.ledger(self.project))),'0.001')
    def test_unknown_post_cannot_trigger_details_or_comments(self):
        self.profile()
        for op,params in [('details',{'post_url':'https://www.instagram.com/p/UNKNOWN/'}),('comments',{'code_or_url':'UNKNOWN','sort_by':'popular'})]:
            with self.assertRaises(ValueError):instagram.request(self.project,'fixture',op,params,sdk_factory=self.sdk())
        self.assertEqual(len(self.calls),1)
    def test_details_keep_metric_timestamps_and_carousel_media(self):
        self.profile()
        payload={'code':200,'data':{'data':{'username':'fixture_shop','caption':'Состав подарка и доставка до заказа','taken_at_timestamp':STAMP,'like_count':9,'comment_count':3,'medias':[{'type':'image','link':'https://media.example.org/a.png'},{'type':'image','link':'https://media.example.org/b.png'}]}}}
        response=instagram.request(self.project,'fixture','details',{'post_url':'https://www.instagram.com/p/SYNTHONE/'},sdk_factory=self.sdk(payload))
        versions=instagram.summary(self.project,'fixture')['posts']['SYNTHONE']
        self.assertEqual(len(versions),2);self.assertEqual(versions[-1]['metrics']['likes']['value'],9)
        self.assertIsNone(versions[-1]['metrics']['views']['value'])
        self.assertEqual(versions[0]['metrics']['views']['value'],70)
        self.assertEqual(len(versions[-1]['media']),2)
        self.assertNotEqual(versions[0]['raw_evidence_id'],response['receipt']['evidence_id'])
    def test_details_owner_or_caption_substitution_fails(self):
        self.profile()
        payload={'code':200,'data':{'data':{'username':'fixture_shop','caption':'A substituted text','taken_at_timestamp':STAMP}}}
        with self.assertRaises(ValueError):instagram.request(self.project,'fixture','details',{'post_url':'https://www.instagram.com/p/SYNTHONE/'},sdk_factory=self.sdk(payload))
    def test_post_and_comment_pagination_scope_and_dedup(self):
        import httpx
        def handler(request):
            self.calls.append(str(request.url.path))
            if request.url.path.endswith('fetch_user_info_by_username_v2'):payload=profile_payload()
            elif request.url.path.endswith('fetch_user_posts'):
                self.assertEqual(request.url.path,'/api/v1/instagram/v2/fetch_user_posts');self.assertEqual(request.url.params['username'],'fixture_shop')
                next_page='pagination_token' in request.url.params
                payload={'code':200,'data':{'data':{'items':[post('SYNTHTWO','30002') if next_page else post()],'user':{'username':'fixture_shop','id':'70001'}},'pagination_token':None if next_page else 'cursor-next'}}
            else:
                next_page='pagination_token' in request.url.params
                self.assertEqual(request.url.path,'/api/v1/instagram/v2/fetch_post_comments');self.assertEqual(request.url.params['code_or_url'],'SYNTHONE')
                payload={'code':200,'data':{'data':{'items':[{'id':'80002' if next_page else '80001','text':'А доставка входит в цену?','comment_like_count':2}],'count':1},'pagination_token':None if next_page else 'comment-next'}}
            return httpx.Response(200,json=payload)
        backend=factory(handler)
        self.assertTrue(instagram.collect(self.project,'fixture','posts',sdk_factory=backend)['pagination_complete'])
        self.assertTrue(instagram.collect(self.project,'fixture','comments',media_id='30001',sdk_factory=backend)['pagination_complete'])
        result=instagram.summary(self.project,'fixture');self.assertEqual(len(result['posts']),2);self.assertEqual(len(result['comments']),2)
        self.assertEqual(result['duplicate_occurrences'],1)
        self.assertEqual(len(self.calls),5)
        self.assertTrue(instagram.collect(self.project,'fixture','comments',media_id='30001',sdk_factory=backend)['pagination_complete'])
        self.assertEqual(len(self.calls),5)
    def test_reels_cursor_is_read_from_paging_info(self):
        import httpx
        def handler(request):
            self.calls.append(request.url.path)
            if request.url.path.endswith('fetch_user_info_by_username_v2'):return httpx.Response(200,json=profile_payload())
            next_page='max_id' in request.url.params
            node=post('SYNTHTWO','30002') if next_page else post()
            return httpx.Response(200,json={'code':200,'data':{'items':[{'media':node}],'paging_info':{'max_id':None if next_page else 'reel-next','more_available':not next_page}}})
        self.assertTrue(instagram.collect(self.project,'fixture','reels',sdk_factory=factory(handler))['pagination_complete'])
        self.assertEqual(sum(1 for c in self.calls if c.endswith('fetch_user_reels')),2)
    def test_foreign_cursor_and_raw_tamper_are_rejected(self):
        res=self.profile()
        with self.assertRaises(ValueError):instagram.request(self.project,'fixture','posts',{'username':'fixture_shop','user_id':'70001','pagination_token':'invented'},sdk_factory=self.sdk())
        core.confined(self.project,res['receipt']['raw_path']).write_text('{}')
        with self.assertRaises(ValueError):self.profile()
    def test_usd_budget_stops_pagination_and_reapproval_keeps_spend(self):
        import httpx
        self.p['budget'].update(expected_usd='0.002',max_usd='0.002');approved(self.project,self.p)
        def handler(request):
            self.calls.append(request.url.path)
            payload=profile_payload() if request.url.path.endswith('fetch_user_info_by_username_v2') else {'code':200,'data':{'data':{'items':[post('SYNTHTWO','30002')]},'pagination_token':'next'}}
            return httpx.Response(200,json=payload)
        result=instagram.collect(self.project,'fixture','posts',sdk_factory=factory(handler))
        self.assertFalse(result['pagination_complete']);self.assertEqual(len(self.calls),2)
        approved(self.project,self.p)
        self.assertEqual(str(research.usd_total(research.ledger(self.project))),'0.002')
    def test_fixture_project_cannot_live_and_real_project_cannot_mock(self):
        with self.assertRaises(ValueError):instagram.request(self.project,'fixture','profile',{'username':'fixture_shop'},live=True)
        self.p['fixture_only']=False;approved(self.project,self.p)
        with self.assertRaises(ValueError):self.profile()
        self.assertFalse(self.calls)
    def test_changed_business_invalidates_plan_and_sdk_stays_closed(self):
        ev=core.evidence(self.project,'Changed business terms','text','https://example.org/brief')
        research.record_business(self.project,{**self.p['brief'],'offer':'Another offer'},[ev['id']])
        with self.assertRaises(ValueError):self.profile()
        self.assertFalse(self.calls)
    def test_business_must_precede_proposal(self):
        with tempfile.TemporaryDirectory() as empty:
            with self.assertRaises(OSError):research.propose(empty,self.p)
    def test_usd_is_decimal_not_float_and_overrun_freezes_calls(self):
        self.p['budget'].update(expected_usd='0.003',max_usd='0.003');approved(self.project,self.p)
        keys=[]
        for i in range(3):
            key,_,_=research.reserve(self.project,'fixture','social','tikhub',{'synthetic':i},usd='0.001');keys.append(key)
        self.assertEqual(str(research.usd_total(research.ledger(self.project))),'0.003')
        with self.assertRaises(ValueError):research.reserve(self.project,'fixture','social','tikhub',{'synthetic':4},usd='0.001')
        research.finish(self.project,keys[0],'ok',0,charged_usd='0.005')
        with self.assertRaises(ValueError):research.reserve(self.project,'fixture','social','tikhub',{'synthetic':5},usd='0')

if __name__=='__main__':unittest.main()
