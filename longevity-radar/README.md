# Longevity Radar

A phone-friendly web app with five tabs:

- **Latest:** live feed of new peer-reviewed journal articles on longevity and peptides, newest first.
- **Evidence:** 57 longevity interventions (lifestyle, drugs, supplements, procedures, tests), each graded A–D on peer-reviewed human evidence, with key trials, risks, latest developments and references.
- **Peptides:** 36 peptides and related compounds graded for the use people take them for, with US regulatory status and a 2023–2026 timeline of FDA compounding changes.
- **People:** the longevity protocols that 17 well-known wealthy people have described publicly. Every item links to its source, is marked current, stopped or unknown, and says whether the person stated it or an outlet reported it. A "shared practices" panel links each common practice to its evidence grade.

- **Stocks:** 62 companies (38 public, plus private, acquired and wound-down ones) whose products appear in the app, each linked to the evidence for those products. Peptide and evidence cards show related tickers. Not investment advice: it maps who makes what and says nothing about valuation. Researched 6 Dec 2026; tickers and deal status change.

No build step and no dependencies. Plain HTML/JS, with data in `data/`.

## How the Latest feed works

The browser queries the [Europe PMC REST API](https://europepmc.org/RestfulWebService) directly. It allows calls from any website, needs no key, and covers all of PubMed.

- **Only PubMed-indexed journal records** (`SRC:MED`). Preprints, editorials, letters, comments, news and errata are excluded.
- **Topic terms** must appear in the title or the author keywords. Abstract-only matches drifted off topic. Broad topics like supplements or exercise must also mention ageing or longevity somewhere.
- **Filters:** study type (all, trials and meta-analyses, RCTs, meta-analyses, reviews), time window (30 days, 90 days, 12 months), text filter, ★ saved papers.
- Results are cached on the device for 3 hours. Offline, or on a host that blocks outside requests, the app falls back to `data/snapshot.json` and says so.

Topics and search terms live in [`data/topics.json`](data/topics.json). Edit that file, not the code. `buildQuery()` in `index.html` and `build_query()` in `tools/build_snapshot.py` must stay in step.

```bash
python3 tools/build_snapshot.py   # rebuild the offline snapshot (standard library only)
```

The **Longevity Radar snapshot** GitHub Action rebuilds the snapshot every Monday.

## Curated data

`interventions.json`, `peptides.json` and `people.json` were researched on 3 Dec 2026 from PubMed, FDA and Federal Register records, and from people's own websites, books and podcasts. Their limits:

- **Grades are about the evidence, not the outcome.** An A can mean a large trial found no benefit. The "Benefit shown / No benefit / Mixed / Unproven" tag says which way it went.
- **Spot-check before you rely on it.** Some 2025–2026 regulatory details came from law-firm and trade-press summaries rather than FDA documents, and are marked "unverified" in the text. Some people's doses came from search excerpts of their pages.
- **People entries record choices, not evidence.** Items marked *reported* are second-hand. Some protocols are old (Thiel 2014, Dorsey 2019, Kurzweil 2015); each card shows the year it is current to. Gary Brecka, Naveen Jain, Kevin Rose and Mark Cuban were left out for lack of attributable sources. Bezos, Ellison and Brin appear for their investments only.
- These files don't update themselves. Re-review them every few months, especially the peptide regulatory status, which is changing quickly.

## Install on a phone

With GitHub Pages on (Settings → Pages → deploy from `main` / root), the app is at
`https://<owner>.github.io/<repo>/longevity-radar/`. In Safari, use Share → **Add to Home Screen**. The service worker keeps it working offline.

## Disclaimer

Information only, not medical advice. Several items are prescription-only, unapproved, or prohibited in sport.
