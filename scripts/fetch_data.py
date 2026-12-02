"""Pull Alzheimer's disease award data from the OpenAlex awards API and write the dashboard CSVs.

Usage: python scripts/fetch_data.py   (writes into ./data)
"""
import csv, json, os, urllib.request

Q = 'default.search:%22alzheimer%27s%20disease%22'
BASE = 'https://api.openalex.org/awards?filter=' + Q
OUT = os.path.join(os.path.dirname(__file__), '..', 'data')


def get(url):
    return json.load(urllib.request.urlopen(url, timeout=60))


def write(name, header, rows):
    with open(os.path.join(OUT, name + '.csv'), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def groups(field, n):
    return get(f'{BASE}&group_by={field}&per_page={n}')['group_by']


def main():
    os.makedirs(OUT, exist_ok=True)
    write('funders', ['funder', 'awards'], [(g['key_display_name'], g['count']) for g in groups('funder.id', 12)[:12]])
    write('countries', ['country', 'awards'], [(g['key_display_name'], g['count']) for g in groups('institution_awarded.country_code', 10)[:10]])
    years = [(int(g['key']), g['count']) for g in groups('start_year', 200) if g['key'].isdigit()]
    write('years', ['year', 'awards'], sorted(y for y in years if 1990 <= y[0] <= 2026))
    results = []
    for page in range(1, 11):  # 2,000 largest awards
        results += get(BASE + f'&per_page=200&page={page}&sort=amount_usd:desc&select=id,display_name,funder,amount_usd,start_year,funding_type,institution_awarded,parent_awards')['results']
    with_amount = get(BASE.replace(Q, Q + ',amount_usd:%3E0') + '&per_page=1&select=id')['meta']['count']
    rows = []
    for r in results:
        if r.get('parent_awards'):
            continue  # skip sub-awards to avoid double counting
        inst = (r.get('institution_awarded') or [{}])[0]
        rows.append((r['id'].split('/')[-1], r['display_name'], r['funder']['display_name'], r['start_year'],
                     round(r['amount_usd'] or 0), inst.get('display_name', ''), r.get('funding_type') or ''))
    write('top_awards', ['award_id', 'title', 'funder', 'start_year', 'amount_usd', 'institution', 'funding_type'], rows)
    total = get(BASE + '&per_page=1&select=id')['meta']['count']
    write('summary', ['total_awards', 'with_amount', 'sample_awards', 'sample_usd'], [(total, with_amount, len(rows), sum(x[4] for x in rows))])


if __name__ == '__main__':
    main()
