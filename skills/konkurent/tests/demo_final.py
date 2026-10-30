"""Three realistic fictional research projects. Official SDK mocks + local browser/media only."""
import argparse
import copy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import threading
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import analysis
import ads
import browser
import core
import instagram
import media
import report
import research
from fixture_support import prepare_business, ad, ads_page
from test_instagram import social_plan, post, profile_payload, factory

CASES = {
 'commerce': {'business':'Учебная лавка подарков','audience':'Покупатели подарка к определённой дате','offer':'Наборы от 250 000 сум, доставка на следующий день в городе','goal':'Сравнить способы объяснить состав, цену и срок до заказа','message':'Подарочный набор 250 000 сум. Состав и доставка завтра до заказа','question':'Можно ли выбрать состав и успеть к пятнице?','alt':'Конструктор подарка от 220 000 сум','foreign':'Gift box with scheduled delivery','need':'Успеть с подходящим подарком к событию','segment':'Покупатель с конкретным получателем и датой','own_limit':'Доставка только в одном городе; персональная сборка не подтверждена'},
 'fmcg': {'business':'Учебный производитель питьевой воды','audience':'Семьи, регулярно заказывающие воду домой','offer':'Питьевая вода 19 л, доставка по району; цена в брифе неизвестна','goal':'Понять, как конкуренты объясняют качество и удобство заказа','message':'Вода 19 л с доставкой. Протокол анализа по запросу. Закажите повторную доставку','question':'Есть ли анализ воды и сколько стоит доставка в наш район?','alt':'Фильтр для воды: установка и сменные картриджи','foreign':'Water subscription for families','need':'Уверенность в качестве воды и удобное пополнение запасов','segment':'Семья, которой регулярно нужна питьевая вода дома','own_limit':'Цена и гарантии сроков не подтверждены; нельзя обещать их по аналогии'},
 'leadgen': {'business':'Учебная студия ремонта','audience':'Владельцы квартиры перед началом ремонта','offer':'Ремонт квартир; предварительный расчёт после описания задачи','goal':'Сравнить снятие тревоги о смете и путь до первой консультации','message':'Ремонт с поэтапной сметой. Получите пример расчёта перед консультацией','question':'Пример сметы бесплатный? Материалы включены?','alt':'Бригада отделки: оценка по фото','foreign':'Renovation checklist before booking','need':'Снизить неопределённость бюджета и состава работ','segment':'Владелец квартиры, сравнивающий подрядчиков до договора','own_limit':'У нас нет подтверждённого лид-магнита; форму не отправляем автоматически'}
}

class Landing(BaseHTTPRequestHandler):
    message='';question='';posts=0
    def log_message(self,*_):pass
    def do_GET(self):
        body=f'<!doctype html><html lang="ru"><meta charset="utf-8"><body><h1 id="offer">{self.message}</h1><p>Условия и комплектация уточняются до заказа.</p><a href="#contact">Получить подробности</a><section id="contact">Оставьте вопрос менеджеру. Форма не отправлялась.</section></body></html>'
        self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.end_headers();self.wfile.write(body.encode())
    def do_POST(self):type(self).posts+=1;self.send_error(403)


def picture(title,subtitle,color):
    from PIL import Image,ImageDraw,ImageFont
    image=Image.new('RGB',(640,360),color);draw=ImageDraw.Draw(image)
    draw.rounded_rectangle((24,24,616,336),radius=20,outline='white',width=3)
    font=ImageFont.truetype('/System/Library/Fonts/Helvetica.ttc',30)
    draw.text((48,90),title,fill='white',font=font);draw.text((48,170),subtitle,fill='white',font=font)
    out=io.BytesIO();image.save(out,format='PNG');return out.getvalue()


def prepare(root):
    root=Path(root).resolve()
    if root.exists():raise ValueError('Choose a NEW directory; existing project state is never reset')
    root.mkdir(parents=True)
    for name,case in CASES.items():
        project=root/name;project.mkdir()
        handler=type('ScenarioLanding',(Landing,),{'message':case['message'],'posts':0})
        server=ThreadingHTTPServer(('127.0.0.1',0),handler);threading.Thread(target=server.serve_forever,daemon=True).start()
        url=f'http://127.0.0.1:{server.server_port}/'
        p=social_plan();p['id']='demo-'+name;p['mode']='deep';p['brief']={k:case[k] for k in ('business','audience','offer','goal')};p['brief']['limitations']=case['own_limit']
        p['budget']={'expected_credits':4,'max_credits':6,'expected_usd':'0.004','max_usd':'0.005'}
        primary=p['competitors'][0];primary['name']='Пример '+name+' — прямой';primary['reason']='Совпадают продукт, контекст покупки и GEO; идентичность учебная';primary['modules']['creative']={'depth':'два слайда и три кадра видео','sources':['media'],'max_units':4,'media_hosts':['media.example.org'],'max_bytes':2000000,'max_video_seconds':5}
        primary['modules']['landing']={'depth':'одна посадочная без отправки формы','sources':['browser'],'max_units':1}
        primary['modules']['social'].update(max_posts=2,max_comments=2)
        primary['targets']=['127.0.0.1','example.org'];primary['identity']['urls'].append(url)
        for cid,kind in [('indirect','косвенный'),('foreign','зарубежный референс')]:
            c=copy.deepcopy(primary);c.update(id=cid,name='Пример '+name+' — '+kind,type=kind,reason='Иной способ удовлетворить потребность' if cid=='indirect' else 'Референс сообщения из другого рынка, не локальный ценовой конкурент')
            c['identity']['urls']=['https://'+cid+'.example.org/'];c['identity']['page_id']='10002' if cid=='indirect' else '10003';c['modules']={'ads':copy.deepcopy(primary['modules']['ads'])};c['targets']=[cid+'.example.org'];p['competitors'].append(c)
        config=core.read_json(core.HERE/'templates/config.example.json');config.update(setup_status='ready',business={'name':case['business'],'audience':case['audience'],'offer':case['offer'],'goal':case['goal']},competitors=[{'id':c['id'],'urls':c['identity']['urls']} for c in p['competitors']]);config['browser']['headed']=False
        core.write_json(core.confined(project,'config.json'),config)
        brief_ev=core.evidence(project,json.dumps(p['brief'],ensure_ascii=False),'text','https://own.example.org/brief','FICTIONAL owner brief, not real client data');research.record_business(project,p['brief'],[brief_ev['id']])
        rejected=[{'name':'Пример Wholesale','decision':'исключён','reason':'Опт, другой контекст покупки'},{'name':'Похожее название','decision':'не включён','reason':'Идентичность не подтверждена'}]
        core.write_json(project/'CANDIDATES.json',{'fictional':True,'selected':[{'name':c['name'],'type':c['type'],'reason':c['reason']} for c in p['competitors']],'rejected':rejected})
        rec=research.propose(project,p);(project/'PROPOSAL.md').write_text(research.proposal_text(rec));core.write_json(project/'PLAN.json',p)
        blocked=False
        try:ads.collect(project,'fixture','UZ',transport=lambda *_:(_ for _ in ()).throw(AssertionError('Network before approval')))
        except (ValueError,OSError):blocked=True
        assert blocked
        research.approve(project,rec['version'],rec['digest'],'Учебный владелец','SIMULATED explicit approval for this fictional demo only')
        for ci,c in enumerate(p['competitors']):
            first=ad(str(21001+ci*10),body=case['message'] if ci==0 else case['alt'] if ci==1 else case['foreign'],page_id=c['identity']['page_id'],start_date=1785542400,end_date=None)
            first['snapshot']['link_url']=url if ci==0 else 'https://'+c['id']+'.example.org/'+name
            if ci==0:
                second=ad('21002',body='Выберите вариант под свою ситуацию',format='DPA');second['snapshot']['cards']=[{'title':'Базовый вариант','original_image_url':'https://media.example.org/one.png'},{'title':'Расширенный вариант','original_image_url':'https://media.example.org/two.png'}]
                third=ad('21003',body='Уточните условия до заказа',format='VIDEO');third['snapshot']['videos']=[{'video_sd_url':'https://media.example.org/video.mp4'}]
                second['snapshot']['link_url']=url;third['snapshot']['link_url']=url
                second['start_date']=1788134400;second['end_date']=None;third['start_date']=1790000000
                pages=[([first,second],'next'),([second,third],None)]
            else:pages=[([first],None)]
            def transport(op,params,pages=pages):
                page=pages[1] if params.get('cursor') else pages[0]
                return 200,ads_page(page[0],page[1],3 if len(pages)>1 else 1)
            ads.collect(project,c['id'],'UZ',transport=transport)
        carousel=post('SYNTHCAR','31001',kind='GraphSidecar');carousel.pop('video_url');carousel.pop('display_url');carousel['edge_media_to_caption']['edges'][0]['node']['text']=case['message'];carousel['edge_sidecar_to_children']={'edges':[{'node':{'display_url':'https://media.example.org/one.png'}},{'node':{'display_url':'https://media.example.org/two.png'}}]}
        reel=post('SYNTHVIDEO','31002');reel['video_url']='https://media.example.org/video.mp4';reel.pop('display_url');reel['edge_media_to_caption']['edges'][0]['node']['text']='Уточните условия до заказа'
        import httpx
        def sdk_handler(req):
            op=req.url.path.rsplit('/',1)[-1]
            if 'fetch_user_info' in op:payload=profile_payload(items=[carousel,reel])
            elif 'fetch_post_comments' in op:payload={'code':200,'data':{'comments':[{'id':'41001','text':case['question'],'comment_like_count':2,'created_at':1790000100}],'has_more_comments':False}}
            elif 'fetch_post_by_url' in op:payload={'code':200,'data':{'data':{'username':'fixture_shop','caption':case['message'],'taken_at_timestamp':carousel['taken_at_timestamp'],'like_count':9,'comment_count':1,'medias':[{'type':'image','link':'https://media.example.org/one.png'},{'type':'image','link':'https://media.example.org/two.png'}]}}}
            else:raise AssertionError('Unexpected SDK operation')
            return httpx.Response(200,json=payload,headers={'x-request-id':'fictional-'+name})
        sdk=factory(sdk_handler);instagram.request(project,'fixture','profile',{'username':'fixture_shop'},sdk_factory=sdk)
        instagram.request(project,'fixture','details',{'post_url':'https://www.instagram.com/p/SYNTHCAR/'},sdk_factory=sdk)
        instagram.collect(project,'fixture','comments','31001',sdk_factory=sdk)
        # Decoder input is an actual image/video file; comments and copy remain separate evidence.
        files={'https://media.example.org/one.png':picture('WHAT IS INCLUDED','Choose a clear offer','#164456'),'https://media.example.org/two.png':picture('DELIVERY AND CONDITIONS','Ask before ordering','#605025')}
        image_file=project/'video-source.png';image_file.write_bytes(picture('ASK BEFORE ORDERING','Check terms and next step','#4b3159'))
        movie=project/'source.mp4';subprocess.run(['ffmpeg','-v','error','-loop','1','-i',str(image_file),'-t','1.2','-r','10','-c:v','libx264','-pix_fmt','yuv420p','-y',str(movie)],check=True,capture_output=True);files['https://media.example.org/video.mp4']=movie.read_bytes()
        selected=[]
        for asset,links in [('SYNTHCAR',['https://media.example.org/one.png','https://media.example.org/two.png']),('SYNTHVIDEO',['https://media.example.org/video.mp4'])]:
            for link in links:
                receipt=media.download(project,'fixture','UZ',asset,link,source='instagram',transport=lambda u,limit:files[u]);key=next(k for k,r in research.ledger(project)['requests'].items() if r.get('media_path')==receipt['media_path']);selected.append({'key':key,'asset_id':asset,'inspection':receipt['inspection']})
        try:
            core.start_flow(project,'landing','fixture',url,module='landing');bp=core.confined(project,'plans/landing.json');core.write_json(bp,{'flow_id':'landing','steps':[{'action':'navigate','url':url,'success_selector':'#offer'},{'action':'snapshot','success_selector':'#contact','next_state':'completed'}]});br=browser.run(project,bp);assert br['flow_completed'] and not br['registration_verified'] and handler.posts==0
        finally:server.shutdown();server.server_close()
        core.write_json(project/'DEMO-STATE.json',{'case':name,'selected':selected,'preapproval_blocked':blocked,'local_browser':True,'real_api_calls':0,'landing_post_requests':handler.posts})
        image_file.unlink();movie.unlink()
    return root


def finalize(root, reviews):
    root=Path(root).resolve()
    manifest=core.read_json(reviews)
    if not manifest.get("reviewed_by") or not manifest.get("observations_by_sha256"):raise ValueError("Actual image/frame review manifest required")
    for name,case in CASES.items():
        project=root/name;state=core.read_json(project/'DEMO-STATE.json');rec=research.current(project);p=rec['plan'];book=research.ledger(project)
        # This stage is called only after the agent actually opens the five selected images/frames.
        visual=[]
        for selection in state['selected']:
            info=selection['inspection'];ids=info.get('frame_evidence_ids') or [info['image_evidence_id']]
            observations=[]
            for eid in ids:
                ref=core.verify_evidence(project,eid)
                if ref["sha256"] not in manifest["observations_by_sha256"]:raise ValueError("Open every selected image/frame before finalizing")
                observations.append(manifest["observations_by_sha256"][ref["sha256"]])
            media.review(project,selection['key'],{'evidence_ids':ids,'reviewed_by':manifest['reviewed_by'],'view_scope':'sampled_frames' if info['kind']=='video' else 'image','observations':observations,'audio_claims':[]})
            visual.append({'kind':'visual','request_key':selection['key'],'evidence_id':ids[0],'detail':observations[0],'view_scope':'sampled_frames' if info['kind']=='video' else 'image'})
        social=instagram.summary(project,'fixture');profile=social['profiles'][-1];adfile=core.read_json(core.confined(project,f"research/ads/{p['id']}-fixture-UZ.json"));eid=adfile['ads']['21001'][0]['evidence_id']
        anchor={'evidence_id':eid,'pointer':'/results/0/snapshot/body/text','quote':case['message']}
        comment=next(iter(social['comments'].values()))[-1];comment_anchor={'evidence_id':comment['evidence_id'],'pointer':'/data/comments/0/text','quote':case['question']}
        landing_ids=analysis.bound_evidence(project,'fixture');landing_eid=next(e for e in landing_ids if core.verify_evidence(project,e)['kind']=='text' and case['message'] in core.confined(project,core.verify_evidence(project,e)['path']).read_text())
        landing_anchor={'evidence_id':landing_eid,'quote':case['message']}
        evs=[eid,comment['evidence_id'],landing_eid]+[v['evidence_id'] for v in visual]
        review={'competitor':'fixture','asset_id':'21001 + SYNTHCAR + SYNTHVIDEO','confidence':'medium','unknowns':['Фактический таргетинг, продажи и прибыльность неизвестны','Весь ролик не просмотрен, речь не исследована'],'evidence_ids':evs,'anchors':[anchor,comment_anchor,landing_anchor]+visual,'audience_status':'interpretation','awareness_levels':['solution_aware','product_aware'],'business_fit':case['goal']+'. '+case['own_limit'],'dimensions':{'message':case['message'],'product':case['offer'],'hook':'В первых выбранных кадрах: ASK BEFORE ORDERING. Первые секунды непрерывно не просматривались.','segment':case['segment'],'need':case['need'],'offer':'Коммерческое обещание конкурента из цитаты; выполнение заказом не проверялось','price':'250 000 сум в учебной рекламе' if name=='commerce' else 'Точная цена в выбранной рекламе не указана','format':'IMAGE, VIDEO и один DPA с двумя карточками; Instagram-карусель из двух изображений','cta':'Подробнее; уточнение условий до заказа','trust':'Конкретное обещание в тексте; внешняя проверка качества не проводилась','next_step':'Посадочная открыта локальным браузером; форму не отправляли','landing':'Ключевое сообщение рекламы повторено в заголовке посадочной','barrier':'Наличие формы/контакта наблюдаемо; влияние на конверсию неизвестно'}}
        review['landing_match']={'ad_id':'21001','country':'UZ','landing_evidence_id':landing_eid}
        review['unknowns'].append('Визуально рассмотрены Instagram-карусель и кадры Reels; файлы изображений Meta Ads отдельно не просмотрены')
        findings=[{'competitor':'fixture','title':'Потребность из сообщения встречается и в вопросе пользователя','observation':f'Реклама: «{case["message"]}». В публичной выборке комментарий: «{case["question"]}». Посадочная повторяет обещание в заголовке.','interpretation':'Это согласуется с потребностью «'+case['need']+'». Один комментарий не устанавливает распространённость проблемы.','business_meaning':case['goal']+'. Учитывать ограничение: '+case['own_limit'],'evidence_ids':evs,'anchors':[anchor,comment_anchor,landing_anchor],'confidence':'medium','unknowns':['Распространённость потребности и влияние на конверсию неизвестны'],'ad_ids':['21001']}]
        findings[0]['landing_match']=review['landing_match']
        comparisons=[]
        for ci,c in enumerate(p['competitors']):
            data=core.read_json(core.confined(project,f"research/ads/{p['id']}-{c['id']}-UZ.json"));a=data['ads'][str(21001+ci*10)][0];quote=a['body'];ae=a['evidence_id']
            comparisons.append({'competitor':c['id'],'criterion':'Как объясняется предложение до контакта','observation':quote,'business_meaning':('Прямое сравнение условий в нашем GEO' if ci==0 else 'Альтернативный способ закрыть потребность' if ci==1 else 'Идея структуры сообщения; цены и модель покупки другого рынка не переносим'),'confidence':'medium','unknowns':['Эффективность подхода неизвестна'],'anchors':[{'evidence_id':ae,'pointer':'/results/0/snapshot/body/text','quote':quote}],'evidence_ids':[ae]})
        coverage=[]
        for c in p['competitors']:
            for module in c['modules']:
                ids=list(analysis.bound_evidence(project,c['id']));coverage.append({'competitor':c['id'],'module':module,'status':'partial' if module in {'social','creative'} else 'observed','detail':{'ads':'Учебная пагинация исчерпана; полнота оригинальной Meta не проверялась','social':'Профиль, две публикации, детали карусели, один комментарий; не весь аккаунт','creative':'Два изображения карусели и три кадра видео действительно открыты. Полный ролик и звук не оценивались','landing':'Два шага локального браузера; сообщение и контакт видны, форма не отправлялась'}[module],'evidence_ids':ids})
        a={'schema_version':2,'coverage':coverage,'findings':findings,'creative_reviews':[review],'comparisons':comparisons,'hypotheses':[{'competitor':'fixture','title':'Уточнить собственные условия до обращения','priority':1,'why_for_business':case['goal'],'test':'Маркетолог может отдельно проверить ясность собственного предложения; внедрение не выполнялось','evidence_ids':[eid,comment['evidence_id']],'anchors':[anchor,comment_anchor],'confidence':'low','unknowns':['Эффект проверки заранее неизвестен']}],'limitations':['Все бизнесы, источники, Ad ID и комментарии вымышлены; API ответы подставлены в официальный SDK. Реальных расходов нет.','Бесплатный поиск конкурентов имитирован по учебным кандидатам, оригинальная Meta не открывалась.','Проверен сам локальный путь исполнения и защиты; это не новое live-подтверждение ScrapeCreators/TikHub.','Статус HTTP 200 и завершённый cursor не доказывают полноту реального источника.','Рассмотрены выбранные изображения и кадры. Речь, полный видеоряд и реальные потребительские действия неизвестны.']}
        output=report.build(project,a);core.verify_report(project,output);analysis.packet(project,'fixture')
        public=project/'REPORT.md';public.write_text(output.read_text().replace('../../evidence/','evidence/'),encoding='utf-8')
        evindex=core.read_json(core.confined(project,'evidence/index.json'))
        for ev in evindex.values():
            target=project/ev['path'];target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(core.confined(project,ev['path']),target)
        for folder in ('raw','instagram/raw'):
            src=core.confined(project,'research/'+folder)
            if src.exists():shutil.copytree(src,project/'raw'/folder.replace('/','-'),dirs_exist_ok=True)
        core.write_json(project/'ANALYSIS.json',a)
        summaries=[core.read_json(core.confined(project,f"research/ads/{p['id']}-{c['id']}-UZ.json")) for c in p['competitors']]
        paid_rows=[r for r in book['requests'].values() if r['source'] in {'scrapecreators','tikhub'}]
        assert all(r.get('fixture') is True for r in paid_rows)
        assert media.group_review(project,'fixture','SYNTHCAR')['state']=='reviewed'
        core.write_json(project/'PROOF.json',{'fixture_only':True,'real_paid_api_calls':0,'real_spend':0,'official_sdk':'2.2.0','preapproval_blocked':state['preapproval_blocked'],'local_browser_completed':True,'external_form_posts':0,'unique_ads':sum(v['unique_ads'] for v in summaries),'ads_pages':sum(len(v['page_requests']) for v in summaries),'duplicate_occurrences':sum(v['duplicate_occurrences'] for v in summaries),'dpa_cards':sum(rows[0]['card_count'] for v in summaries for rows in v['ads'].values()),'instagram_posts':len(social['posts']),'public_comments':len(social['comments']),'decoded_images':sum(v['inspection'].get('decoder_verified') and v['inspection'].get('kind')=='image' for v in state['selected']),'decoded_video_files':sum(v['inspection'].get('decoder_verified') and v['inspection'].get('kind')=='video' for v in state['selected']),'reviewed_sample_frames':sum(len(v['inspection'].get('frame_evidence_ids',[])) for v in state['selected']),'full_video_viewed':False,'audio_semantics_reviewed':False,'simulated_credits':research.total(book),'reserved_synthetic_usd':str(research.usd_total(book)),'report_verified':True})
    return {'root':str(root),'scenarios':list(CASES),'real_api_calls':0}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',required=True);p.add_argument('--finalize',action='store_true');p.add_argument('--reviews');args=p.parse_args()
    if args.finalize and not args.reviews:p.error('--finalize requires --reviews after actual local viewing')
    print(json.dumps(finalize(args.output,args.reviews) if args.finalize else {'prepared':str(prepare(args.output))},ensure_ascii=False))
