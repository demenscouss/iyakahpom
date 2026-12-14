import csv,hashlib,json,re
from pathlib import Path
import pymupdf
R=Path(__file__).resolve().parents[2];D=R/'data';T=D/'extracted_text';T.mkdir(exist_ok=True)
rows=list(csv.DictReader(open(D/'manifests/source_register.csv',encoding='utf-8-sig')))
statuses=[]
with (D/'manifests/documents.jsonl').open('w',encoding='utf-8') as out:
 for r in rows:
    path=D/'raw_pdf'/r['filename']
    item=dict(r);item['extraction_status']='failed'
    try:
        binary=path.read_bytes()
        if hashlib.sha256(binary).hexdigest()!=r['sha256']:raise ValueError('SHA-256 mismatch')
        with pymupdf.open(path) as pdf:
            pages=[{'page':i+1,'text':p.get_text('text',sort=True)} for i,p in enumerate(pdf)]
            n=sum(len(x['text'].strip()) for x in pages)
            if n<100:
                ocr_pages=[]
                for i,p in enumerate(pdf):
                    try:
                        tp=p.get_textpage_ocr(language='ind')
                        ocr_pages.append({'page':i+1,'text':p.get_text(textpage=tp,sort=True)})
                    except Exception:
                        try:
                            tp=p.get_textpage_ocr(language='eng')
                            ocr_pages.append({'page':i+1,'text':p.get_text(textpage=tp,sort=True)})
                        except Exception:
                            ocr_pages.append({'page':i+1,'text':''})
                n_ocr=sum(len(x['text'].strip()) for x in ocr_pages)
                if n_ocr>=100:
                    pages=ocr_pages;n=n_ocr;item['ocr_applied']=True
        item['pages']=len(pages);item['characters']=n
        if n<100:raise ValueError('likely scanned PDF; OCR produced insufficient text')
        item['extraction_status']='success'
        (T/(r['document_id']+'.txt')).write_text('\n\n'.join(f"[PAGE {x['page']}]\n{x['text']}" for x in pages),encoding='utf-8')
        out.write(json.dumps({'document_id':r['document_id'],'metadata':r,'pages':pages},ensure_ascii=False)+'\n')
    except Exception as e:item['error']=str(e)
    statuses.append(item)
with (D/'manifests/extraction_audit.csv').open('w',newline='',encoding='utf-8-sig') as f:
 fields=list(dict.fromkeys(k for r in statuses for k in r));w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(statuses)
print('PDFs:',len(rows),'extractable:',sum(x['extraction_status']=='success' for x in statuses),'needs attention:',sum(x['extraction_status']!='success' for x in statuses))
