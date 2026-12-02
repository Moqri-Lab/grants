"""Scan the OpenAlex bulk awards snapshot (s3://openalex/data/parquet/awards, ~5.5 GB, no API
key or budget needed) and keep every award whose title or description mentions Alzheimer's
disease or a related dementia. Files are read straight from S3 one at a time, only the needed
columns, so almost nothing is stored locally.

Usage: python scripts/scan_snapshot.py OUT.parquet   (then python scripts/build_awards.py OUT.parquet)
Needs: pyarrow
"""
import json, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
import pyarrow as pa, pyarrow.compute as pc, pyarrow.fs as fs, pyarrow.parquet as pq

PREFIX = 'openalex/data/parquet/awards/'
COLS = ['id', 'display_name', 'description', 'funder_award_id', 'amount', 'currency', 'funder', 'funding_type',
        'funder_scheme', 'start_year', 'end_year', 'lead_investigator', 'institution_awarded', 'primary_topic',
        'funded_outputs_count', 'parent_awards', 'landing_page_url', 'doi', 'provenance', 'start_date', 'end_date']
AD = r"alzheimer"
DEM = r"dementia|lewy bod|frontotemporal (lobar )?degeneration|neurocognitive disorder|\badrd\b|mild cognitive impairment"


def scan(path, s3):
    t = pq.ParquetFile(path, filesystem=s3).read(columns=COLS)
    text = pc.binary_join_element_wise(pc.fill_null(t['display_name'], ''), pc.fill_null(t['description'], ''), ' ')
    ad = pc.match_substring_regex(text, AD, ignore_case=True)
    dem = pc.match_substring_regex(text, DEM, ignore_case=True)
    keep = pc.or_(ad, dem)
    t = t.filter(keep).append_column('mentions_ad', ad.filter(keep)).drop_columns(['description'])
    return t


def main(out):
    s3 = fs.S3FileSystem(anonymous=True, region='us-east-1')
    manifest = json.load(urllib.request.urlopen('https://openalex.s3.amazonaws.com/data/parquet/awards/manifest.json'))
    paths = [f['url'].replace('s3://', '') for f in manifest['files']]
    print(f"snapshot {manifest['date']}: {manifest['record_count']:,} awards in {len(paths)} files", flush=True)
    parts, done = [], 0
    with ThreadPoolExecutor(4) as ex:
        for t in ex.map(lambda p: scan(p, s3), paths):
            parts.append(t); done += 1
            if done % 10 == 0 or done == len(paths):
                print(f'{done}/{len(paths)} files, {sum(len(x) for x in parts):,} matching awards', flush=True)
    table = pa.concat_tables(parts, promote_options='permissive')
    table = table.append_column('snapshot_date', pa.array([manifest['date']] * len(table)))
    pq.write_table(table, out)
    print(f'wrote {len(table):,} awards to {out}')


if __name__ == '__main__':
    main(sys.argv[1])
