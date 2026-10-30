"""Anonymized historical JSON shape regressions, never new live API verification."""
import json
from pathlib import Path
import tempfile
import unittest
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import ads
import core
import instagram
from fixture_support import plan,approved
from test_instagram import social_plan,factory

FIXTURES=Path(__file__).parent/'fixtures'
def fixture(name):return json.loads((FIXTURES/name).read_text())

class HistoricalContracts(unittest.TestCase):
    def setUp(self):self.temp=tempfile.TemporaryDirectory();self.project=Path(self.temp.name)
    def tearDown(self):self.temp.cleanup()
    def test_actual_snake_case_dpa_and_reported_count_field(self):
        raw=fixture('historical-ads-page.json');p=plan();p['competitors'][0]['identity']['page_id']=str(raw['results'][0]['page_id']);p['competitors'][0]['modules']['ads']['max_pages']=1;approved(self.project,p)
        result=ads.collect(self.project,'fixture','UZ',transport=lambda *_:(200,json.dumps(raw).encode()))
        value=core.read_json(result['file']);self.assertEqual(value['unique_ads'],1);self.assertEqual(value['api_counts_by_page'],[raw['searchResultsCount']]);self.assertFalse(value['pagination_complete'])
        item=next(iter(value['ads'].values()))[0];self.assertGreater(item['card_count'],1);self.assertNotEqual(value['unique_ads'],item['card_count']);ads.verify_summary(self.project,value)
    def test_actual_camel_case_ad_details(self):
        raw=fixture('historical-ad-details.json');item=ads.normalize(ads.rows('details',raw)[0],{'finished_at':core.now(),'evidence_id':'fixture','raw_path':'fixture'},'UZ','ACTIVE')
        self.assertEqual(item['ad_id'],raw['adArchiveID']);self.assertEqual(item['page_id'],raw['pageID']);self.assertEqual(item['is_active'],raw['isActive']);self.assertEqual(item['platforms_reported'],raw['publisherPlatform'])
    def test_official_sdk_with_historical_profile_and_nested_details(self):
        import httpx
        payload=fixture('historical-instagram-profile.json');p=social_plan();p['competitors'][0]['modules']['social']['max_posts']=20;approved(self.project,p)
        sdk=factory(lambda req:httpx.Response(200,json=payload));instagram.request(self.project,'fixture','profile',{'username':'fixture_shop'},sdk_factory=sdk)
        originals=instagram.nodes(payload,'profile');self.assertEqual(len(instagram.summary(self.project,'fixture')['posts']),len(originals))
        for file in ('historical-instagram-video.json','historical-instagram-carousel.json'):
            details=fixture(file);data=instagram.unwrap(details);match=next(n for n in originals if n.get('taken_at_timestamp')==data['taken_at_timestamp']);code=instagram.shortcode(match)
            instagram.request(self.project,'fixture','details',{'post_url':'https://www.instagram.com/p/'+code+'/'},sdk_factory=factory(lambda req,body=details:httpx.Response(200,json=body)))
            item=instagram.summary(self.project,'fixture')['posts'][code][-1]
            self.assertEqual(len(item['media']),len(data['medias']));self.assertEqual(item['metrics']['likes']['value'],data['like_count']);self.assertIsNone(item['metrics']['views']['value'])
        instagram.verify_index(self.project,'fixture')
    def test_anonymized_fixtures_have_no_live_urls_or_brand_names(self):
        text='\n'.join(p.read_text() for p in FIXTURES.glob('historical*.json'))
        for value in ('perla.uz','FARFETCH','cdninstagram.com','fbcdn.net','Bearer ','/Users/'):
            self.assertNotIn(value,text)

if __name__=='__main__':unittest.main()
