"""Turn the snapshot scan (scripts/scan_snapshot.py) into data/awards.csv for the dashboard.

Usage: python scripts/build_awards.py SCAN.parquet

The bulk snapshot gives each amount in its original currency only. Amounts are converted to
USD with the fixed rates below (approximate multi-year averages); OpenAlex's API applies its
own conversion, so totals can differ slightly from the API's amount_usd.
"""
import csv, json, os, re, sys, urllib.request
import pyarrow.fs as fs, pyarrow.parquet as pq

import pack_awards  # scripts/pack_awards.py, next to this file

OUT = os.path.join(os.path.dirname(__file__), '..', 'data', 'awards.csv')

# USD per unit of currency (approximate 2015-2025 averages).
USD = {'USD': 1, 'EUR': 1.12, 'GBP': 1.30, 'CAD': 0.76, 'AUD': 0.71, 'NZD': 0.66, 'JPY': 0.0088, 'CHF': 1.05,
       'CNY': 0.148, 'HKD': 0.128, 'TWD': 0.032, 'KRW': 0.00083, 'SGD': 0.73, 'INR': 0.013, 'SEK': 0.105,
       'NOK': 0.108, 'DKK': 0.150, 'ISK': 0.0080, 'PLN': 0.26, 'CZK': 0.044, 'HUF': 0.0031, 'RON': 0.24,
       'BRL': 0.22, 'MXN': 0.051, 'ARS': 0.02, 'CLP': 0.0013, 'COP': 0.00028, 'ZAR': 0.066, 'ILS': 0.28,
       'TRY': 0.10, 'RUB': 0.014, 'SAR': 0.267, 'AED': 0.272, 'QAR': 0.275, 'EGP': 0.04, 'NGN': 0.0018,
       'KES': 0.0085, 'THB': 0.029, 'MYR': 0.23, 'IDR': 0.000068, 'PHP': 0.019, 'VND': 0.000042,
       'PKR': 0.0055, 'BDT': 0.0105, 'UYU': 0.027}
# Funders whose snapshot 'amount' is the whole program's budget, not the award's.
PROGRAM_TOTALS = {'Fonds de recherche du Québec'}
NIH_IC = {'ag': 'National Institute on Aging', 'ns': 'National Institute of Neurological Disorders and Stroke',
          'mh': 'National Institute of Mental Health', 'aa': 'National Institute on Alcohol Abuse and Alcoholism',
          'da': 'National Institute on Drug Abuse', 'hl': 'National Heart, Lung, and Blood Institute',
          'dk': 'National Institute of Diabetes and Digestive and Kidney Diseases', 'es': 'National Institute of Environmental Health Sciences',
          'eb': 'National Institute of Biomedical Imaging and Bioengineering', 'gm': 'National Institute of General Medical Sciences',
          'ca': 'National Cancer Institute', 'nr': 'National Institute of Nursing Research',
          'hd': 'National Institute of Child Health and Human Development', 'dc': 'National Institute on Deafness and Other Communication Disorders',
          'ey': 'National Eye Institute', 'ai': 'National Institute of Allergy and Infectious Diseases',
          'ar': 'National Institute of Arthritis and Musculoskeletal and Skin Diseases', 'rr': 'National Center for Research Resources',
          'od': 'NIH Office of the Director', 'tr': 'National Center for Advancing Translational Sciences',
          'md': 'National Institute on Minority Health and Health Disparities', 'lm': 'National Library of Medicine',
          'at': 'National Center for Complementary and Integrative Health', 'hg': 'National Human Genome Research Institute',
          'de': 'National Institute of Dental and Craniofacial Research', 'rm': 'NIH Common Fund', 'tw': 'Fogarty International Center'}
# Other spellings of a country seen in the snapshot's free-text affiliation country
# (upper case), mapped to the OpenAlex country name.
COUNTRY_ALIASES = {
    'USA': 'United States', 'UNITED STATES OF AMERICA': 'United States', "ÉTATS-UNIS D'AMÉRIQUE": 'United States',
    'UK': 'United Kingdom', 'GREAT BRITAIN AND NORTHERN IRELAND': 'United Kingdom',
    "ROYAUME-UNI DE GRANDE-BRETAGNE ET D'IRLANDE DU NORD": 'United Kingdom',
    'KOREA, REPUBLIC OF': 'South Korea', 'REPUBLIC OF KOREA': 'South Korea', 'KOREA (REPUBLIC OF)': 'South Korea',
    'CZECH REPUBLIC': 'Czechia', 'THE NETHERLANDS': 'Netherlands', 'PAYS-BAS': 'Netherlands',
    'EL': 'Greece',  # the European Commission's code for Greece (ISO: GR)
    'ALLEMAGNE': 'Germany', 'AUTRICHE': 'Austria', 'DANEMARK': 'Denmark', 'INDE': 'India', 'SUÈDE': 'Sweden'}
# Funders whose snapshot 'country' is a US state code (CA, IL, MA...), not a country code.
STATE_AS_COUNTRY = {'Robert Wood Johnson Foundation'}
US_STATES = set('AL AK AZ AR CA CO CT DC DE FL GA HI IA ID IL IN KS KY LA MA MD ME MI MN MO MS MT NC ND NE NH NJ '
                'NM NV NY OH OK OR PA RI SC SD TN TX UT VA VT WA WI WV WY'.split())
NIH_CORE = re.compile(r'(?:^|[^a-z0-9])\d?([a-z]\d{2}[a-z]{2}\d{6})')
# Awards the regex scan matches but a human check found no real connection to
# Alzheimer's or dementia (see the repo's issue reports for each one).
EXCLUDED_AWARDS = {
    'G5282444089',  # Montana Tech NIOSH mining-safety training grant (OH funder, T03 mechanism)
}


def country_names():
    s3 = fs.S3FileSystem(anonymous=True, region='us-east-1')
    m = json.load(urllib.request.urlopen('https://openalex.s3.amazonaws.com/data/parquet/countries/manifest.json'))
    names = {}
    for f in m['files']:
        for r in pq.ParquetFile(f['url'][5:], filesystem=s3).read(columns=['id', 'display_name']).to_pylist():
            names[r['id'].split('/')[-1]] = r['display_name']
    return names


def country_name(raw, funder, names, by_upper):
    """Country name for an investigator's free-text affiliation country, or '' if it is not a country.

    The snapshot holds full names ('Norway'), two-letter codes ('NO'), other spellings
    ('Allemagne') and, for a few funders, things that are not countries at all (a US state,
    an institution name). names: ISO code -> name; by_upper: upper-case name or alias -> name.
    """
    c = (raw or '').strip().upper()
    if funder in STATE_AS_COUNTRY and c in US_STATES:
        return 'United States'
    if c in by_upper:
        return by_upper[c]
    return names.get(c, '') if len(c) == 2 else ''


def nih_order(award_id, m):
    """Sort key for NIH records: support year (the -18 in 5U19AG024904-18), regular award after its supplements."""
    y = re.search(r'-(\d+)(s)?', award_id.lower()[m.end():]) if m else None
    return (int(y.group(1)), 0 if y.group(2) else 1) if y else (0, 0)


def norm_title(t):
    return re.sub(r'[^a-z]', '', (t or '').lower())[:40]


def combine(p, rec):
    """Add two records of the same project together, keeping the latest one's title and details."""
    latest = rec if rec['order'] > p['order'] and rec['title'] else p
    merged = dict(latest)
    merged['usd'] = p['usd'] + rec['usd']
    merged['outputs'] = p['outputs'] + rec['outputs']
    merged['records'] = p['records'] + rec['records']
    merged['order'] = max(p['order'], rec['order'])
    merged['pis'], merged['titles'] = p['pis'] | rec['pis'], p['titles'] | rec['titles']
    merged['source'] = ';'.join(sorted(set(filter(None, p['source'].split(';') + rec['source'].split(';')))))
    merged['grant'] = '; '.join(sorted(set(filter(None, p['grant'].split('; ') + rec['grant'].split('; ')))))
    same_cur = p['currency'] == rec['currency'] or not p['amount'] or not rec['amount']
    merged['currency'] = (p['currency'] or rec['currency']) if same_cur else ''
    merged['amount'] = p['amount'] + rec['amount'] if same_cur else 0
    dates = [x for x in (p['start_date'], rec['start_date']) if x]
    merged['start_date'] = min(dates) if dates else None
    dates = [x for x in (p['end_date'], rec['end_date']) if x]
    merged['end_date'] = max(dates) if dates else None
    merged['ad'] = p['ad'] or rec['ad']
    merged['start'] = min(x for x in (p['start'], rec['start']) if x) if (p['start'] or rec['start']) else None
    merged['end'] = max(x for x in (p['end'], rec['end']) if x) if (p['end'] or rec['end']) else None
    for k in ('subfield', 'country', 'inst', 'pi', 'url', 'scheme', 'type', 'topic', 'field', 'orcid', 'doi'):
        merged[k] = merged[k] or p[k] or rec[k]
    return merged


def merge_activity_codes(projects):
    """Join NIH projects whose activity code changed at a renewal (ADNI: U01AG024904 became U19AG024904 in 2016).

    The institute and serial number (AG024904) stay the same, but NIH also reuses serial numbers for
    unrelated grants, so two codes are joined only when they share a lead investigator or a title.
    """
    groups, out = {}, {}
    for key, p in projects.items():
        if key.startswith('nih:'):
            groups.setdefault(key[7:], []).append(p)
        else:
            out[key] = p
    for serial, ps in groups.items():
        clusters = []
        for p in sorted(ps, key=lambda x: x['order']):
            hits = [c for c in clusters if c['pis'] & p['pis'] or c['titles'] & p['titles']]
            for c in hits:
                clusters.remove(c)
                p = combine(c, p)
            clusters.append(p)
        for i, c in enumerate(clusters):
            out[f'nih:{serial}:{i}'] = c
    return out


def main(scan):
    names = country_names()
    by_upper = {v.upper(): v for v in names.values()}
    by_upper.update(COUNTRY_ALIASES)
    t = pq.read_table(scan).to_pylist()
    snap = t[0]['snapshot_date'] if t else ''
    projects, unknown, not_countries = {}, {}, {}
    for r in t:
        if r.get('parent_awards'):
            continue  # sub-awards: their money is already inside the parent award
        if r['id'].split('/')[-1] in EXCLUDED_AWARDS:
            continue
        funder = (r.get('funder') or {}).get('display_name') or 'Unknown funder'
        # The snapshot lists NIH money as one record per fiscal year and supplement
        # (e.g. 5U19AG024904-18). Merge them into one row per core project number.
        m = NIH_CORE.search((r.get('funder_award_id') or '').lower()) if funder == 'National Institutes of Health' else None
        key = 'nih:' + m.group(1) if m else r['id']
        if m:
            funder = NIH_IC.get(m.group(1)[3:5], funder)
        inst = (r.get('institution_awarded') or [None])[0] or {}
        pi = r.get('lead_investigator') or {}
        aff = pi.get('affiliation') or {}
        code = (inst.get('country_code') or '').upper()
        country = names.get(code) or country_name(aff.get('country'), funder, names, by_upper)
        if not country and (aff.get('country') or '').strip():
            not_countries[aff['country'].strip()] = not_countries.get(aff['country'].strip(), 0) + 1
        amount, cur = r.get('amount'), (r.get('currency') or 'USD').upper()
        if funder in PROGRAM_TOTALS:
            amount = None
        usd = 0
        if amount and amount > 0:
            if cur in USD:
                usd = round(amount * USD[cur])
            else:
                unknown[cur] = unknown.get(cur, 0) + 1
        topic = r.get('primary_topic') or {}
        rec = {'id': r['id'].split('/')[-1], 'title': r.get('display_name') or '', 'funder': funder,
               'start': r.get('start_year'), 'end': r.get('end_year'), 'usd': usd,
               'inst': inst.get('display_name') or (aff.get('name') or '').title(), 'country': country,
               'type': r.get('funding_type') or '', 'scheme': r.get('funder_scheme') or '',
               'pi': ' '.join(x for x in (pi.get('given_name'), pi.get('family_name')) if x).title(),
               'subfield': (topic.get('subfield') or {}).get('display_name') or '', 'outputs': r.get('funded_outputs_count') or 0,
               'ad': bool(r.get('mentions_ad')), 'url': r.get('landing_page_url') or (('https://doi.org/' + r['doi']) if r.get('doi') else ''),
               'order': nih_order(r.get('funder_award_id') or '', m) + (r.get('start_year') or 0,),
               'pis': {(pi.get('family_name') or '').lower()} - {''}, 'titles': {norm_title(r.get('display_name'))} - {''},
               # Extra fields kept from the snapshot, and where each record came from.
               'grant': m.group(1).upper() if m else (r.get('funder_award_id') or ''),
               'source': r.get('provenance') or '', 'records': 1,
               'currency': cur if amount and amount > 0 else '', 'amount': amount if amount and amount > 0 else 0,
               'start_date': r.get('start_date'), 'end_date': r.get('end_date'),
               'topic': topic.get('display_name') or '', 'field': (topic.get('field') or {}).get('display_name') or '',
               'orcid': (pi.get('orcid') or '').replace('https://orcid.org/', ''), 'doi': r.get('doi') or ''}
        projects[key] = combine(projects[key], rec) if key in projects else rec
    projects = merge_activity_codes(projects)
    rows = sorted(projects.values(), key=lambda x: -x['usd'])
    with open(OUT, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['award_id', 'title', 'funder', 'start_year', 'end_year', 'amount_usd', 'institution', 'country', 'funding_type',
                    'scheme', 'pi', 'subfield', 'outputs', 'scope', 'url',
                    'grant_number', 'topic', 'field', 'start_date', 'end_date', 'amount_original', 'currency', 'pi_orcid', 'doi',
                    'source', 'source_records'])
        w.writerows((x['id'], x['title'], x['funder'], x['start'] or '', x['end'] or '', x['usd'] or '', x['inst'], x['country'],
                     x['type'], x['scheme'], x['pi'], x['subfield'], x['outputs'], 'ad' if x['ad'] else 'dementia', x['url'],
                     x['grant'], x['topic'], x['field'], x['start_date'] or '', x['end_date'] or '',
                     round(x['amount']) if x['amount'] else '', x['currency'] if x['amount'] else '', x['orcid'], x['doi'],
                     x['source'], x['records']) for x in rows)
    with open(os.path.join(os.path.dirname(OUT), 'snapshot.txt'), 'w') as f:
        f.write(snap + '\n')
    print(f'{len(rows):,} awards (snapshot {snap}) -> {OUT}')
    pack_awards.main(OUT)  # the compact JSON files the page actually loads
    if unknown:
        print('amounts left out, currency without a rate:', unknown)
    if not_countries:
        print('country left blank, not a recognised country:', not_countries)


if __name__ == '__main__':
    main(sys.argv[1])
