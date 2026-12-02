# Alzheimer's disease funding dashboard

A static dashboard of Alzheimer's disease research funding built from the [OpenAlex](https://openalex.org) awards API.

It covers the 19,651 OpenAlex awards that match `"alzheimer's disease"`:

- **All matching awards:** counts by funder, by start year (1990–2026) and by the receiving institution's country.
- **The ~2,000 largest awards by USD amount (1,938 after dropping sub-awards, about $14.0B):** dollar totals by funder and by funding mechanism, plus a table you can filter by funder.

Dollar figures cover only those largest awards, not all funding.

## View

Open `index.html` through a local server (`python -m http.server`), or enable GitHub Pages on this repository.

## Refresh the data

```bash
python scripts/fetch_data.py
```

This rewrites the CSVs in `data/`. The current snapshot is from 2 December 2026.

## Caveats

- The most recent start years are incomplete while OpenAlex is still adding their grants.
- Grants without a dollar amount in OpenAlex can't appear in the largest-awards list.
- The text search can miss grants that don't use the exact phrase "Alzheimer's disease" (for example "AD/ADRD" or "dementia").
