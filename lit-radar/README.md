# Lit Radar

A weekly literature digest with two streams:

- **PhD: postcardiotomy VA-ECMO.** Built to catch everything relevant, so every match is shown.
- **Cardiothoracic.** Built to show only what matters: the top 25 papers.

The searches, themes, interest profiles and boosts all live in
[`lit_radar_config.yaml`](lit_radar_config.yaml). Change that file, not the code.

## Run

```bash
cd lit-radar
pip install -r requirements.txt          # just PyYAML (+ pytest for the tests)

python -m litradar queries               # print the full PubMed queries, to paste into PubMed and check
python -m litradar run --no-record       # trial run: writes the digest but doesn't mark papers as seen
python -m litradar run                   # the weekly run → digests/YYYY-MM-DD.md and .json
python -m litradar rate pmid:40000001 up # 👍/👎 a card; each card shows the exact command
python -m pytest                         # offline tests
```

Optional environment variables. They are read from the environment so nothing personal is
stored in the repo:

| Variable | Effect |
|---|---|
| `NCBI_API_KEY` | PubMed rate limit goes from 3 to 10 requests/s |
| `NCBI_EMAIL` | Contact address NCBI asks heavy users to send |
| `OPENALEX_API_KEY`, `OPENALEX_MAILTO` | OpenAlex key / polite pool |

## What a run does

1. **Fetch.** For each stream:
   - **PubMed:** the date filter is `edat OR mhda` over `window_days`.
   - **Europe PMC and OpenAlex** (PhD stream only): the date filter covers `lookback_days`.
2. **Dedupe.** Records that share a DOI or PMID are merged into one paper. The PubMed
   record is used as the base, and the longest abstract is kept.
3. **Text filter.** Europe PMC and OpenAlex rank by relevance, so their weaker results drift
   off topic. A paper only they found must pass `phd.text_filter`.
4. **Drop already-seen papers.** Anything shown in an earlier digest is removed, using
   `state/lit_radar.db`. That is why the date windows can overlap safely. Keep this file
   between runs (on GitHub Actions it is committed to the repo).
5. **Score.** `model = (1−w)·profile similarity + w·P(👍)`, plus the study-type boosts and
   the PhD-stream boost.
   - Profile similarity is TF-IDF cosine (sentence-transformers is optional), min-max
     scaled across the week's papers.
   - `w` stays at 0 until there are 10 ratings including both 👍 and 👎. It then rises to 1
     by 50 ratings.
6. **Select.** The PhD stream shows everything. The cardiothoracic stream shows the top 25
   and leaves out papers already in the PhD section.
7. **Flags.** Retractions and expressions of concern come from the original article's
   `CommentsCorrections` links in PubMed.
   - New papers are flagged when they're fetched.
   - Papers shown in the last `recheck_days` are re-checked every run, and newly flagged
     ones are listed at the top of the digest.

## Running it on GitHub Actions

Two workflows live in `.github/workflows/`:

- **Lit Radar weekly digest** (`lit-radar.yml`) runs Mondays at 05:17 UTC. You can also
  start it by hand from the Actions tab, with an optional end date. Each run:
  1. runs the tests;
  2. builds the digest;
  3. commits `digests/` and `state/lit_radar.db` back to the repo;
  4. opens an issue linking to the digest, so you get a GitHub notification.

  If the network or a test fails, the run fails and GitHub emails you. Nothing is marked
  as shown.
- **Lit Radar rate paper** (`lit-radar-rate.yml`) runs from Actions → *Run workflow*, in
  the GitHub app or website. Enter the key from a card (e.g. `pmid:40000001`) and pick
  up/down. The rating is committed to the state file.

Both workflows share a concurrency group, so they never write the state file at the same
time.

Setup:

1. Merge the workflows into the **default branch**. GitHub only runs scheduled workflows
   from there.
2. Settings → Actions → General → Workflow permissions: allow **read and write**. The
   workflows commit and open issues.
3. Optional: add `NCBI_API_KEY` (free from your NCBI account) and `OPENALEX_API_KEY` as
   repository secrets.

The state file is committed to the repo because GitHub Actions caches are evicted. It
holds paper titles, abstracts and your ratings, so in a public repo those are public too.
If you also run locally, `git pull` first and push afterwards. Two copies of the SQLite
file can't be merged.

## Theme matching rules

- Keywords match whole words only: `AKI` does not match "making".
- A trailing `*` matches any word starting with that text: `oesophag*`.
- ALL-CAPS keywords are case-sensitive: `RATS` does not match "rats".
- Spaces and hyphens are interchangeable: `off-pump` also matches "off pump".

## Not yet verified against the live APIs

The tests run offline on fixture data. Before trusting the first digest:

- **PubMed.** Run `python -m litradar queries` and paste each query into PubMed. Any phrase
  PubMed doesn't recognise is printed during a run.
- **Europe PMC.** Check that the `FIRST_IDATE` date field behaves as expected.
- **OpenAlex.** Check the `type` filter.
