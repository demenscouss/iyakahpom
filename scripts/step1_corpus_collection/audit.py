import csv,json,sys
from collections import Counter
from pathlib import Path
R=Path(__file__).resolve().parents[2];m=R/'data/manifests'
rows=list(csv.DictReader(open(m/'source_register.csv',encoding='utf-8-sig')))
a=list(csv.DictReader(open(m/'extraction_audit.csv',encoding='utf-8-sig')))
valid=[r for r in a if r.get('extraction_status')=='success']
print('Downloaded unique PDF:',len(rows),'Extracted:',len(valid))
print('Duplicates SHA:',sum(v-1 for v in Counter(x['sha256'] for x in rows).values() if v>1))
print('Missing title:',sum(not r['title'] for r in rows),'Missing year:',sum(not r['tahun'] for r in rows))
print('Status distribution:',dict(Counter(r.get('status_portal','') for r in rows)))
print('Distinct years:',len(set(r['tahun'] for r in rows)))
print('Valid >=300?',len(valid)>=300)
if len(valid)<300:sys.exit(2)
