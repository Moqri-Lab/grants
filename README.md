# Alzheimer's disease funding dashboard

A static dashboard of Alzheimer's disease research funding built from the [OpenAlex](https://openalex.org) awards API.

It covers every OpenAlex award that matches `"alzheimer's disease"` (about 19,700). All awards are stored as rows in `data/awards.csv`, and the page computes every chart in the browser, so you can pick any **start year, funder, country or funding mechanism**, by clicking a bar or using the menus, and the whole page follows.

- **Counts** (awards per year, by funder, by country) include every matching award.
- **Dollar totals** include only awards that list an amount (about 16,600) and leave out sub-awards to avoid double counting.

## View

Open `index.html` through a local server (`python -m http.server`), or see the live page at https://moqri-lab.org/grants/.

## Refresh the data

```bash
OPENALEX_API_KEY=your_key python scripts/fetch_data.py
```

This rewrites `data/awards.csv` (about 110 requests). Set `OPENALEX_API_KEY` to a free key from https://openalex.org/settings/api; without one, requests share a small daily budget with everyone on your network and the pull can fail with HTTP 429.

## Caveats

- The most recent start years are incomplete while OpenAlex is still adding their grants.
- Grants without a dollar amount in OpenAlex can't appear in the largest-awards list.
- The text search can miss grants that don't use the exact phrase "Alzheimer's disease" (for example "AD/ADRD" or "dementia").
