# Alzheimer's disease funding dashboard

**Website: [moqri-lab.org/grants](https://moqri-lab.org/grants/)**

A static dashboard of Alzheimer's disease research funding, built from the [OpenAlex](https://openalex.org) bulk awards snapshot (17.9 million awards). Live at https://moqri-lab.org/grants/.

`data/awards.csv` holds every award whose title or description mentions Alzheimer's disease (about 34,600), plus about 13,500 that mention another dementia (dementia, Lewy body, frontotemporal degeneration, MCI, ADRD). The page computes every chart in the browser, so you can:

- pick any **start year, funder, country, funding mechanism, funding scheme (R01, U19…) or research area** by clicking a bar or using the menus, and the whole page follows;
- search titles, investigators and institutions;
- include other dementias, or keep only awards that name the disease in their title;
- download the filtered awards as CSV.

## How the data is built

```bash
python scripts/scan_snapshot.py /tmp/ad_awards.parquet   # reads s3://openalex/data/parquet/awards/ (~5.5 GB) file by file; no API key
python scripts/build_awards.py /tmp/ad_awards.parquet    # writes data/awards.csv, data/snapshot.txt and the packed JSON
```

The page doesn't load `data/awards.csv` itself (14 MB). `build_awards.py` also runs `scripts/pack_awards.py`, which writes the same data as compact, column-by-column JSON: `data/awards-ad.json` (about 2 MB over the network) loads when the page opens, and `data/awards-dementia.json` (about 0.9 MB) loads only when someone ticks "Include other dementias". If you edit `awards.csv` by hand, run `python scripts/pack_awards.py` afterwards.

The scan reads only the needed columns straight from OpenAlex's public S3 bucket, so it needs little disk space. It needs `pyarrow`.

- **NIH projects are merged.** The snapshot lists NIH money as one record per fiscal year and supplement (for example 5U19AG024904-18). These are added up into one row per core project number, which matches the OpenAlex API's own project totals (ADNI4: $172,327,224 in both). The institute code in the project number gives the funder (NIA, NINDS…). When NIH changed a project's activity code at a renewal (ADNI went from U01AG024904 to U19AG024904 in 2016), the codes are joined into one row, since the institute and serial number stay the same. NIH also reuses serial numbers for unrelated grants, so codes are joined only when they share a lead investigator or a title. The row keeps the title and details of the latest NIH support year, and `grant_number` lists every code.
- **Each row records its source.** `source` is the snapshot's `provenance` field, the database OpenAlex took the record from (`nih_exporter`, `kaken`, `cihr_opendata`, `gateway_to_research`, `crossref_work`…). For merged NIH projects, `source_records` counts how many snapshot records were added together. The `award_id` (G…) opens the original record at `https://openalex.org/<award_id>`.
- **Extra columns** kept from the snapshot: `grant_number` (the funder's own ID; the core project number for NIH), `topic` and `field` (OpenAlex's primary topic; filled for about 30% of awards), `start_date`, `end_date`, `amount_original` and `currency` (before conversion to USD), `pi_orcid` and `doi`. The table's Columns menu shows any of them.
- **Sub-awards are left out**, because their money is already inside the parent award.
- **Currencies** are converted to USD at fixed approximate rates (see `build_awards.py`); the snapshot has no USD amount.
- **Fonds de recherche du Québec amounts are left out**: the snapshot gives each award its program's whole budget.

## Caveats

- Matching is on text, so an award that only mentions Alzheimer's in passing is included unless you tick "Only if named in the title".
- The most recent start years are incomplete while OpenAlex is still adding their grants.
- Awards without an amount count toward award numbers but not dollar totals.
