#!/usr/bin/env node
// Offline contract processor: no credentials, fetch, CMS or recrawl request.
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
const number=v=>((typeof v==='number')||(typeof v==='string'&&v.trim()!==''))&&Number.isFinite(Number(v))?Number(v):null;
const count=v=>number(v)!==null&&Number.isInteger(number(v))&&number(v)>=0?number(v):null;
const clean=v=>String(v??'').trim().toLowerCase().replace(/\s+/g,' ');
const validISO=v=>{
 if(typeof v!=='string')return false;
 const m=v.match(/^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}):(\d{2}):(\d{2})(?:\.\d{1,9})?(?:Z|[+-]\d{2}:\d{2}))?$/);
 if(!m)return false;
 const y=Number(m[1]),month=Number(m[2]),day=Number(m[3]);
 const leap=y%4===0&&(y%100!==0||y%400===0);
 const days=[31,leap?29:28,31,30,31,30,31,31,30,31,30,31];
 if(month<1||month>12||day<1||day>days[month-1])return false;
 if(m[4]!==undefined&&(Number(m[4])>23||Number(m[5])>59||Number(m[6])>59))return false;
 return Number.isFinite(Date.parse(v));
};
function dataSource(part){
 const p=part??{};
 if(p.status!=='ok')return {status:'unavailable',reason:p.reason??'source not supplied',source:p.source??null};
 if(typeof p.source?.url!=='string'||typeof p.source?.capturedAt!=='string'||!p.source.url.trim()||!p.source.capturedAt.trim()||!validISO(p.source.capturedAt))return {status:'unavailable',reason:'source/date missing or invalid',source:p.source??null};
 try{if(!['https:','http:'].includes(new URL(p.source.url).protocol))throw Error();}catch{return {status:'unavailable',reason:'source URL invalid',source:p.source};}
 return {status:'ok',source:p.source};
}
export function normalizeSeo(input){
 if(!input||typeof input!=='object'||Array.isArray(input))throw Error('Expected normalized SEO export object');
 const site=new URL(input.siteUrl);if(site.protocol!=='https:')throw Error('siteUrl must be own https site');
 const own=v=>{try{const u=new URL(String(v),site);return u.origin===site.origin?u.href:null}catch{return null}};
 const brand=(input.brandTerms??[]).map(clean).filter(Boolean),junk=(input.excludedQueries??[]).map(clean).filter(Boolean);
 const ws=dataSource(input.wordstat);if(ws.status==='ok'){
  const n=count(input.wordstat.totalCount);ws.phrase=input.wordstat.phrase??null;ws.totalCount=n;
  if(n===null){ws.status='unavailable';ws.reason='invalid or unknown measured frequency';}
 }
 const pages=dataSource(input.pages);let valid=[];const issues=[];
 if(pages.status==='ok'){
  const window=input.pages.window;
  if(!window?.from||!window?.to||!validISO(window.from)||!validISO(window.to)||Date.parse(window.from)>Date.parse(window.to)){pages.status='unavailable';pages.reason='observation window missing/invalid';}
  else{
   pages.window=window;
   for(const [i,r] of (input.pages.rows??[]).entries()){
    const url=own(r.url),impressions=count(r.impressions),clicks=count(r.clicks),position=number(r.position),query=String(r.query??'').trim();
    if(!url||!query||impressions===null||clicks===null||clicks>impressions||(position!==null&&position<=0)){issues.push({row:i,reason:'foreign URL or invalid/unknown observed metrics'});continue;}
    valid.push({query,url,impressions,clicks,ctr:impressions>0?clicks/impressions:null,position,source:pages.source,window});
   }
   const eligible=valid.filter(r=>r.impressions>0&&r.position!==null&&r.position>=4&&r.position<=15&&!brand.some(t=>clean(r.query).includes(t))&&!junk.includes(clean(r.query)));
   eligible.sort((a,b)=>b.impressions-a.impressions||a.query.localeCompare(b.query));
   pages.rows=valid;pages.rejectedRows=issues;pages.mainQuery=eligible[0]??null;
   pages.selectionRule='Observed impressions descending; position4–15; configured brand/excluded filters; candidate for own-page improvement, not a success prediction';
   if(input.pages.query){const exact=valid.filter(r=>clean(r.query)===clean(input.pages.query)&&r.impressions>0);pages.exactQueryPages=exact;pages.verdict=exact.length?'existing-own-page-impressions':(valid.length?'no-exact-query-in-provided-rows':'no-valid-observations');}
  }
 }
 const serp=dataSource(input.serp);
 if(serp.status==='ok'){
  const n=input.serp.results??[];const seen=new Set();serp.results=[];serp.skipped=[];
  for(const r of n){const pos=number(r.position);let u;try{u=new URL(r.url);}catch{serp.skipped.push({reason:'invalidURL'});continue;}
   if(!['https:','http:'].includes(u.protocol)||pos===null||!Number.isInteger(pos)||pos<1){serp.skipped.push({reason:'invalidposition/URL'});continue;}
   if(u.origin===site.origin){serp.skipped.push({url:u.href,reason:'ownsite'});continue;}
   if(seen.has(u.href)){serp.skipped.push({url:u.href,reason:'duplicateURL'});continue;}seen.add(u.href);
   serp.results.push({position:pos,url:u.href,title:r.title??null,structure:r.structure??null,structureStatus:r.structure?'provided-not-refetched':'unavailable'});
  }serp.results.sort((a,b)=>a.position-b.position);serp.results=serp.results.slice(0,10);
 }
 const request=input.recrawl?.url;const recrawl=request?{status:own(request)?'planned-only':'rejected',url:own(request),requested:false,reason:own(request)?'Requires explicit permission and own connector; no request sent':'Not own-site URL'}:{status:'not-planned',requested:false};
 return {version:'seo-port0.1.0',synthetic:input.synthetic===true,siteUrl:site.href,wordstat:ws,pages,serp,recrawl,limits:{network:false,publication:false,ownProviderAdaptersRequired:true,serpPositionIsNotProofOfQuality:true,frequencyNotInferredFromImpressions:true}};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 try{if(process.argv.length!==3)throw Error('Usage: node scripts/seo-data-local.mjs <provided-export.json>');console.log(JSON.stringify(normalizeSeo(JSON.parse(readFileSync(process.argv[2],'utf8'))),null,2));}catch(e){console.error(e.message);process.exitCode=2;}
}
