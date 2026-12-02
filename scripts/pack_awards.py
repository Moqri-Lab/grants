"""Pack data/awards.csv into the compact JSON files the dashboard loads.

    python scripts/pack_awards.py data/awards.csv

Writes data/awards-ad.json (awards that mention Alzheimer's disease, loaded on
page open) and data/awards-dementia.json (other dementias, loaded only when
"Include other dementias" is ticked). Each file is column-oriented: repeated
text (funder, institution, country...) is stored once in a lookup list and
referenced by index, and link URLs are split into a shared prefix and an ID.
data/awards.csv stays the readable, full copy of the data.
"""
import csv
import json
import os
import re
import sys

DICT_COLS = ['funder', 'institution', 'country', 'funding_type', 'scheme', 'pi', 'subfield', 'topic', 'field', 'currency', 'source']
TEXT_COLS = ['award_id', 'title', 'grant_number', 'start_date', 'end_date', 'pi_orcid', 'doi']
INT_COLS = ['start_year', 'end_year', 'amount_usd', 'outputs', 'amount_original', 'source_records']
URL_SPLIT = re.compile(r'^(.*[/=#])([^/=#]*)$')


def pack(rows):
    out = {'n': len(rows), 'row': [r['row'] for r in rows]}  # position in awards.csv, to keep its order
    for c in TEXT_COLS:
        out[c] = [r[c] for r in rows]
    for c in INT_COLS:
        out[c] = [int(r[c]) if r[c] else None for r in rows]
    lookups = {}
    for c in DICT_COLS:
        values, index = [], {}
        for r in rows:
            if r[c] not in index:
                index[r[c]] = len(values)
                values.append(r[c])
        lookups[c] = values
        out[c] = [index[r[c]] for r in rows]
    prefixes, index, pre, rest = [], {}, [], []
    for r in rows:
        m = URL_SPLIT.match(r['url'])
        p, s = (m.group(1), m.group(2)) if m else ('', r['url'])
        if p not in index:
            index[p] = len(prefixes)
            prefixes.append(p)
        pre.append(index[p])
        rest.append(s)
    lookups['url'] = prefixes
    out['url_prefix'], out['url_rest'] = pre, rest
    out['lookups'] = lookups
    return out


def main(path):
    with open(path, newline='') as f:
        rows = list(csv.DictReader(f))
    for i, r in enumerate(rows):
        r['row'] = i
    folder = os.path.dirname(path)
    for scope in ('ad', 'dementia'):
        part = [r for r in rows if r['scope'] == scope]
        packed = pack(part)
        for i, r in enumerate(part):  # check that every value round-trips
            assert (packed['lookups']['url'][packed['url_prefix'][i]] + packed['url_rest'][i]) == r['url']
        dest = os.path.join(folder, f'awards-{scope}.json')
        with open(dest, 'w') as f:
            json.dump(packed, f, ensure_ascii=False, separators=(',', ':'))
        print(f'{len(part):,} awards -> {dest} ({os.path.getsize(dest) / 1e6:.1f} MB)')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'data/awards.csv')
