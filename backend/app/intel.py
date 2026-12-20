"""Read-only lookup of public advisory metadata by explicit identifier."""
import hashlib
import math
import os
import re
from datetime import datetime, timezone
import httpx

DIM = 128

def embed(text):
    v = [0.0] * DIM
    for term in re.findall(r'[a-z0-9]+', text.lower()):
        h = hashlib.sha256(term.encode()).digest(); v[int.from_bytes(h[:4], 'big') % DIM] += 1
    norm = math.sqrt(sum(x*x for x in v)) or 1
    return [x/norm for x in v]

def lookup(identifier):
    identifier = identifier.strip().upper()
    with httpx.Client(timeout=15, follow_redirects=False) as client:
        if re.fullmatch(r'CVE-\d{4}-\d{4,}', identifier):
            headers = {'apiKey': os.environ['NVD_API_KEY']} if os.getenv('NVD_API_KEY') else {}
            r = client.get('https://services.nvd.nist.gov/rest/json/cves/2.0', params={'cveId': identifier}, headers=headers); r.raise_for_status()
            entries = r.json().get('vulnerabilities', [])
            if not entries: raise LookupError('Advisory not found')
            c = entries[0]['cve']
            return {'id': identifier, 'source': 'NVD', 'summary': next((x['value'] for x in c.get('descriptions', []) if x['lang']=='en'), ''), 'updated': c.get('lastModified'), 'url': 'https://nvd.nist.gov/vuln/detail/'+identifier}
        if re.fullmatch(r'GHSA-[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}', identifier):
            r = client.get('https://api.github.com/advisories/'+identifier.lower().replace('ghsa','GHSA',1), headers={'Accept': 'application/vnd.github+json'}); r.raise_for_status(); c = r.json()
            return {'id': identifier, 'source': 'GitHub', 'summary': c.get('summary') or '', 'updated': c.get('updated_at'), 'url': 'https://github.com/advisories/'+identifier}
    raise ValueError('Enter a CVE or GHSA identifier')

def discover(query):
    query=query.strip()
    if not 3<=len(query)<=120:
        raise ValueError('Enter at least 3 and at most 120 characters to search.')
    if re.fullmatch(r'CVE-\d{4}-\d{4,}',query,re.I):
        return {'source':'NVD','retrieved_at':datetime.now(timezone.utc).isoformat(),'results':[lookup(query)]}
    if re.fullmatch(r'GHSA-[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}',query,re.I):
        return {'source':'GitHub','retrieved_at':datetime.now(timezone.utc).isoformat(),'results':[lookup(query)]}
    headers={'apiKey':os.environ['NVD_API_KEY']} if os.getenv('NVD_API_KEY') else {}
    with httpx.Client(timeout=15,follow_redirects=False) as client:
        response=client.get(
            'https://services.nvd.nist.gov/rest/json/cves/2.0',
            params={'keywordSearch':query,'resultsPerPage':10},
            headers=headers,
        )
        response.raise_for_status()
        data=response.json()
    results=[]
    for record in data.get('vulnerabilities',[]):
        cve=record.get('cve',{})
        metrics=cve.get('metrics',{})
        score=None
        for key in ('cvssMetricV40','cvssMetricV31','cvssMetricV30','cvssMetricV2'):
            entries=metrics.get(key) or []
            if entries:
                cvss=entries[0].get('cvssData',{})
                score={'base_score':cvss.get('baseScore'),'severity':cvss.get('baseSeverity') or entries[0].get('baseSeverity')}
                break
        results.append({
            'id':cve.get('id'),
            'source':'NVD',
            'summary':next((item.get('value','') for item in cve.get('descriptions',[]) if item.get('lang')=='en'),''),
            'published':cve.get('published'),
            'updated':cve.get('lastModified'),
            'cvss':score,
            'url':'https://nvd.nist.gov/vuln/detail/'+str(cve.get('id','')),
            'references':[item.get('url') for item in cve.get('references',[])[:5] if item.get('url')],
        })
    return {
        'source':'NVD',
        'retrieved_at':datetime.now(timezone.utc).isoformat(),
        'total_results':data.get('totalResults',len(results)),
        'results':results,
    }

def connect():
    import psycopg
    return psycopg.connect(os.environ['DATABASE_URL'], connect_timeout=5)

def save(item):
    from psycopg.types.json import Jsonb
    with connect() as conn:
        conn.execute('INSERT INTO advisories (id, metadata, embedding) VALUES (%s,%s,%s::vector) ON CONFLICT (id) DO UPDATE SET metadata=excluded.metadata, embedding=excluded.embedding', (item['id'], Jsonb(item), str(embed(item['summary']))))

def search(query):
    with connect() as conn:
        return [row[0] for row in conn.execute('SELECT metadata FROM advisories ORDER BY embedding <=> %s::vector LIMIT 5', (str(embed(query)),)).fetchall()]
