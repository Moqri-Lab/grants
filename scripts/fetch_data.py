"""Pull every Alzheimer's disease award from the OpenAlex awards API into data/awards.csv.

Usage: OPENALEX_API_KEY=... python scripts/fetch_data.py   (writes into ./data)
The key is optional, but the full pull (~110 requests) can exceed the small daily
budget OpenAlex shares between everyone on your network who has no key.

The dashboard computes every chart in the browser from awards.csv, so any year,
funder, country or mechanism can be selected and the rest of the page follows.
"""
import csv, json, os, urllib.request

Q = 'default.search:%22alzheimer%27s%20disease%22'
BASE = 'https://api.openalex.org/awards?filter='
OUT = os.path.join(os.path.dirname(__file__), '..', 'data')
SELECT = '&select=id,display_name,funder,amount_usd,start_year,funding_type,institution_awarded,parent_awards'
CAP = 10_000  # page paging stops here without cursor paging, which needs an API key


def get(url):
    key = os.environ.get('OPENALEX_API_KEY')
    req = urllib.request.Request(url, headers={'Authorization': f'Bearer {key}'} if key else {})
    return json.load(urllib.request.urlopen(req, timeout=60))


def fetch(filt):
    out = []
    for page in range(1, CAP // 200 + 1):
        res = get(f'{BASE}{filt}&per_page=200&page={page}' + SELECT)['results']
        out += res
        if len(res) < 200:
            break
    return out


def year_slices():
    """Group start years into ranges that each hold fewer than CAP awards."""
    groups = get(f'{BASE}{Q}&group_by=start_year&per_page=200')['group_by']
    years = sorted((int(g['key']), g['count']) for g in groups if g['key'].isdigit())
    slices, lo, n = [], None, 0
    for y, c in years:
        if lo is not None and n + c >= CAP:
            slices.append((lo, prev)); lo, n = None, 0
        lo = y if lo is None else lo
        n += c; prev = y
    if lo is not None:
        slices.append((lo, prev))
    return slices


def main():
    os.makedirs(OUT, exist_ok=True)
    total = get(f'{BASE}{Q}&per_page=1&select=id')['meta']['count']
    names = {g['key'].split('/')[-1].upper(): g['key_display_name']
             for g in get(f'{BASE}{Q}&group_by=institution_awarded.country_code&per_page=200')['group_by']}
    seen = {}
    for lo, hi in year_slices():
        seen.update((r['id'], r) for r in fetch(f'{Q},start_year:{lo}-{hi}'))
    seen.update((r['id'], r) for r in fetch(f'{Q},start_year:null'))
    rows = []
    for r in seen.values():
        inst = (r.get('institution_awarded') or [{}])[0] or {}
        code = (inst.get('country_code') or '').split('/')[-1].upper()
        rows.append((r['id'].split('/')[-1], r.get('display_name') or '',
                     (r.get('funder') or {}).get('display_name') or 'Unknown funder',
                     r.get('start_year') or '', round(r['amount_usd']) if r.get('amount_usd') else '',
                     inst.get('display_name') or '', names.get(code, code),
                     r.get('funding_type') or '', 1 if r.get('parent_awards') else 0))
    rows.sort(key=lambda x: -(x[4] or 0))
    with open(os.path.join(OUT, 'awards.csv'), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['award_id', 'title', 'funder', 'start_year', 'amount_usd', 'institution', 'country', 'funding_type', 'sub_award'])
        w.writerows(rows)
    print(f'{len(rows):,} of {total:,} awards written')
    if len(rows) < total * 0.98:
        print('WARNING: fewer awards than OpenAlex reports; a year slice may have hit the 10,000 cap')


if __name__ == '__main__':
    main()
