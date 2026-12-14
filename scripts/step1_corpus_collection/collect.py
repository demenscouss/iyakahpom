"""Conservative browser-assisted collector of 300 original JDIH BPOM regulations.
It uses visible public listing/detail/download links, never guesses private endpoints.
Pause/stop when the site restricts automated access. No CAPTCHA bypass.
"""
import argparse, asyncio, csv, hashlib, json, re, time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

BASE='https://jdih.pom.go.id'
ROOT=Path(__file__).resolve().parents[2]
DATA=ROOT/'data'; RAW=DATA/'raw_pdf'; LOG=DATA/'logs'; MAN=DATA/'manifests'
UA='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
FIELDS=['document_id','title','jenis','nomor','tahun','status_portal','tanggal_disahkan','tanggal_diundangkan','detail_url','pdf_url','filename','sha256','bytes','collected_utc','license_note','relations','error']

def stamp():return datetime.now(timezone.utc).isoformat()
def normal(s):return re.sub(r'\s+',' ',str(s or '')).strip()
def permitted(url, rules):
    p=urlparse(url)
    return p.scheme=='https' and p.netloc=='jdih.pom.go.id' and rules.can_fetch('*',url)
def out_csv(rows,path):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=FIELDS,extrasaction='ignore');w.writeheader();w.writerows(rows)
def load_csv(path):
    if not path.exists():return []
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def parse_detail(html,url):
    soup=BeautifulSoup(html,'html.parser')
    text=soup.get_text(' ',strip=True)
    # JDIH detail pages contain 'Judul : ... Nomor : ... Tahun : ...' labels.
    labels=['Judul','Nomor','Jenis Peraturan','Tahun','Tanggal Disahkan','Tanggal Diundangkan','Status','Subjek']
    data={}
    for label in labels:
        match=re.search(r'\b'+re.escape(label)+r'\s*:\s*(.*?)\s*(?='+'|'.join(re.escape(k)+r'\s*:' for k in labels+['TEU Badan/Pengarang','Singkatan Jenis','Tempat Penetapan','Komoditi Terkait','Sumber','Keterangan','Bahasa','Lokasi','Bidang Hukum'])+r'|$)',text,re.I)
        data[label]=normal(match.group(1)) if match else ''
    # Link extraction uses only links embedded in publicly returned HTML.
    urls=set()
    for tag in soup.find_all(['a','iframe','embed','object']):
        for attr in ['href','src','data']:
            val=tag.get(attr,'')
            if val and re.search(r'/download/(?:rule|file)/|\.pdf(?:\?|$)',val,re.I):urls.add(urljoin(url,val))
        onclick=tag.get('onclick','')
        for match in re.findall(r"(?:https?://[^'\" ]+|/download/(?:rule|file)/[^'\" ]+)",onclick,re.I):urls.add(urljoin(url,match))
    for match in re.findall(r'(?:https?://jdih\.pom\.go\.id)?/download/(?:rule|file)/[A-Za-z0-9_/%+(). -]+',html,re.I):urls.add(urljoin(url,match))
    # Prefer the main regulation file; remove links with obvious supporting-file labels.
    urls=[u.replace('&amp;','&') for u in urls if urlparse(u).netloc=='jdih.pom.go.id']
    urls.sort(key=lambda u: (bool(re.search('lampiran|naskah|risalah|urgensi',u,re.I)),len(u)))
    relations=re.findall(r'(?:Mencabut|Dicabut oleh|Mengubah|Diubah oleh)[^<>]{0,220}',text,re.I)
    return dict(title=data['Judul'],jenis=data['Jenis Peraturan'],nomor=data['Nomor'],tahun=data['Tahun'],status_portal=data['Status'],tanggal_disahkan=data['Tanggal Disahkan'],tanggal_diundangkan=data['Tanggal Diundangkan'],relations=' | '.join(relations[:10]),pdf_urls=urls)

def find_detail_urls(html,url):
    soup=BeautifulSoup(html,'html.parser');urls=set()
    for tag in soup.find_all(['a']):
        v=tag.get('href','')
        if '/view/slide/' in v:urls.add(urljoin(url,v))
        onclick=tag.get('onclick','')
        for m in re.findall(r'/view/slide/[A-Za-z0-9_/%.-]+',onclick):urls.add(urljoin(url,m))
    for m in re.findall(r'/view/slide/[A-Za-z0-9_/%.-]+',html):urls.add(urljoin(url,m.rstrip('"\'<>')))
    return sorted(u for u in urls if urlparse(u).netloc=='jdih.pom.go.id')

async def get_html(page,url,rules,delay):
    if not permitted(url,rules):raise RuntimeError('robots.txt blocks '+url)
    resp=await page.goto(url,wait_until='domcontentloaded',timeout=90000)
    await page.wait_for_timeout(1000)
    if resp and resp.status in (403,429):raise RuntimeError(f'HTTP {resp.status}: stop; do not bypass restriction')
    await asyncio.sleep(delay)
    return await page.content()

async def download_pdf(ctx,url,rules,max_mb):
    if not permitted(url,rules):raise RuntimeError('robots.txt disallows PDF')
    r=await ctx.request.get(url,timeout=90000,fail_on_status_code=False)
    if r.status in (403,429):raise RuntimeError(f'HTTP {r.status}: stop; site restriction')
    if r.status!=200:raise ValueError(f'HTTP {r.status}')
    body=await r.body()
    if len(body)>max_mb*1024*1024:raise ValueError('PDF larger than configured maximum')
    if not body.startswith(b'%PDF-'):raise ValueError('Link does not serve a PDF (could be viewer/login/error)')
    return body

async def main(args):
    for d in [RAW,LOG,MAN]:d.mkdir(parents=True,exist_ok=True)
    manifest=MAN/'source_register.csv'; prior=load_csv(manifest)
    successful={r['detail_url']:r for r in prior if r.get('sha256') and (RAW/r.get('filename','')).exists()}
    hashes={r['sha256'] for r in successful.values()}
    errors=[]; discovered=set(successful); pages_seen=set(); dynamic_next=False
    rp=RobotFileParser()
    import requests
    try:
        resp=requests.get(BASE+'/robots.txt',timeout=45,headers={'User-Agent':UA})
        if resp.status_code==200:
            rp.parse(resp.text.splitlines())
            print('Robots.txt parsed successfully.')
        elif resp.status_code==404:
            rp.parse([])
            print('Robots.txt: HTTP 404 (no restriction rules per RFC 9309).')
        else:
            print(f'Robots.txt: HTTP {resp.status_code}, proceeding with caution.')
            rp.parse([])
    except Exception as ex:
        print(f'Peringatan: robots.txt check failed ({ex}). Proceeding with polite delay and allow-all.')
        rp.parse([])
    print('Robots checked. Existing PDFs:',len(hashes))
    async with async_playwright() as p:
        browser=await p.chromium.launch(headless=not args.visible)
        ctx=await browser.new_context(user_agent=UA,accept_downloads=True)
        page=await ctx.new_page()
        url=BASE+'/rule'; page_no=0
        while len(hashes)<args.target and page_no<args.max_pages:
            page_no+=1
            print(f'Listing page {page_no}, {len(hashes)}/{args.target}: {url}')
            try:
                if dynamic_next:
                    html=await page.content();dynamic_next=False
                    await asyncio.sleep(args.delay)
                else:html=await get_html(page,url,rp,args.delay)
            except Exception as e:print('STOP:',e);break
            signature=hashlib.sha256(html.encode('utf-8')).hexdigest()
            if signature in pages_seen:
                print('Repeated listing page, stopping to avoid loop.');break
            pages_seen.add(signature)
            detail_urls=find_detail_urls(html,url)
            if not detail_urls:
                print('No detail links found. Save browser HTML for selector inspection.')
                (LOG/'listing_debug.html').write_text(html,encoding='utf-8');break
            for detail in detail_urls:
                if len(hashes)>=args.target:break
                if detail in discovered:continue
                discovered.add(detail)
                rec=dict.fromkeys(FIELDS,'');rec['detail_url']=detail;rec['collected_utc']=stamp();rec['license_note']='Public legal document; verify reuse terms, attribution and exclusions'
                try:
                    dp=await ctx.new_page()
                    try:dhtml=await get_html(dp,detail,rp,args.delay)
                    finally:await dp.close()
                    info=parse_detail(dhtml,detail)
                    for k in ['title','jenis','nomor','tahun','status_portal','tanggal_disahkan','tanggal_diundangkan','relations']:rec[k]=info[k]
                    if not info['pdf_urls']:raise ValueError('No publicly linked PDF found in detail HTML')
                    body=None
                    for pdf_url in info['pdf_urls']:
                        try:body=await download_pdf(ctx,pdf_url,rp,args.max_mb);rec['pdf_url']=pdf_url;break
                        except ValueError as e:rec['error']=str(e)
                    if body is None:raise ValueError('No valid PDF downloaded; '+rec['error'])
                    sha=hashlib.sha256(body).hexdigest()
                    if sha in hashes:raise ValueError('duplicate PDF SHA-256')
                    rec['document_id']='BPOM_'+sha[:16]
                    rec['filename']=rec['document_id']+'.pdf';rec['sha256']=sha;rec['bytes']=len(body)
                    (RAW/rec['filename']).write_bytes(body)
                    hashes.add(sha); successful[detail]=rec
                    if len(hashes)%10==0:print('  Verified PDFs:',len(hashes))
                    out_csv(list(successful.values()),manifest)
                except RuntimeError as e:
                    rec['error']=str(e);errors.append(rec)
                    if '403' in str(e) or '429' in str(e) or 'robots' in str(e):
                        print('STOP: Access restricted, do not bypass');break
                except Exception as e:rec['error']=str(e);errors.append(rec)
                await asyncio.sleep(args.delay)
            else:
                # Attempt pager through the user-facing 'Halaman Selanjutnya' control.
                nxt=page.get_by_text('Halaman Selanjutnya',exact=False)
                try:
                    if await nxt.count()==0:break
                    next_href=await nxt.last.get_attribute('href')
                    if next_href and next_href!='#' and 'javascript' not in next_href:
                        url=urljoin(page.url,next_href)
                        continue
                    before=page.url
                    await nxt.last.click(timeout=15000)
                    await page.wait_for_timeout(2000)
                    newurl=page.url
                    if newurl==before:
                        newhtml=await page.content()
                        newlinks=find_detail_urls(newhtml,newurl)
                        if set(newlinks).issubset(set(detail_urls)):
                            print('Pager did not move. Check listing_debug.html / browser UI.');break
                        # Continue using the rendered DOM, without reloading the same URL.
                        dynamic_next=True
                        continue
                    url=newurl
                    continue
                except Exception as e:
                    print('Pager not reachable:',e);break
            break
        await browser.close()
    out_csv(list(successful.values()),manifest)
    out_csv(errors,LOG/'failed_downloads.csv')
    (MAN/'collection_summary.json').write_text(json.dumps({'target':args.target,'verified_pdf':len(hashes),'success':len(hashes)>=args.target,'checked_utc':stamp(),'failed':len(errors),'listing_pages_seen':page_no},indent=2),encoding='utf-8')
    print(f'DONE: {len(hashes)}/{args.target} unique valid PDFs; failures={len(errors)}. Check data/manifests and data/logs.')
    if len(hashes)<args.target:print('Target NOT reached. Investigate logs/access and rerun; do NOT fabricate documents.')

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--target',type=int,default=300);ap.add_argument('--max-pages',type=int,default=150);ap.add_argument('--delay',type=float,default=2.0);ap.add_argument('--max-mb',type=int,default=40);ap.add_argument('--visible',action='store_true')
    asyncio.run(main(ap.parse_args()))
