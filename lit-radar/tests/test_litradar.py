from datetime import date
from pathlib import Path

import pytest

from litradar import europepmc, openalex, pipeline, pubmed
from litradar.config import Config, ConfigError
from litradar.dedupe import dedupe
from litradar.digest import render_markdown, to_json
from litradar.models import Paper
from litradar.rank import feedback_weight, minmax, score, study_boost
from litradar.store import Store
from litradar.themes import match_themes

CFG_PATH = Path(__file__).resolve().parent.parent / "lit_radar_config.yaml"
TODAY = date(2026, 11, 29)
FLAGS = {"RetractionIn": "Retracted", "ExpressionOfConcernIn": "Expression of concern"}


@pytest.fixture
def cfg():
    return Config.load(CFG_PATH)


# ---- config ----------------------------------------------------------------
def test_queries_expand_fully(cfg):
    for s in ("phd", "cardiothoracic"):
        qs = cfg.pubmed_queries(s, *cfg.window(TODAY))
        for name, q in qs.items():
            assert "{" not in q and "#" not in q, name
            assert q.count("(") == q.count(")"), name
            assert "2026/11/22:2026/11/29[edat] OR 2026/11/22:2026/11/29[mhda]" in q


def test_letters_excluded_only_from_ct(cfg):
    w = cfg.window(TODAY)
    assert '"letter"[pt]' not in cfg.pubmed_queries("phd", *w)["core"]
    assert '"letter"[pt]' in cfg.pubmed_queries("cardiothoracic", *w)["core_journals"]


def test_adjacent_journals_reach_phd_stream(cfg):
    q = cfg.pubmed_queries("phd", *cfg.window(TODAY))["adjacent_journals"]
    assert '"ASAIO J"[ta]' in q and '"Perfusion"[ta]' in q


def test_jto_is_topic_filtered(cfg):
    qs = cfg.pubmed_queries("cardiothoracic", *cfg.window(TODAY))
    assert '"J Thorac Oncol"[ta]' not in qs["core_journals"]
    assert '"J Thorac Oncol"[ta]' in qs["topic_filtered"] and "lobectomy[tiab]" in qs["topic_filtered"]


def test_comment_inside_block_is_rejected(cfg):
    cfg.raw["phd"]["blocks"]["ecmo"] = "(ECMO[tiab]\n# oops)"
    with pytest.raises(ConfigError, match="YAML comment"):
        cfg.validate()


def test_unknown_template_rejected(cfg):
    cfg.raw["phd"]["queries"]["bad"] = "{nope} AND {ecmo}"
    with pytest.raises(ConfigError, match="nope"):
        cfg.validate()


# ---- themes ----------------------------------------------------------------
@pytest.mark.parametrize("text,themes,expect", [
    ("We were making progress", {"renal": ["AKI"]}, []),
    ("AKI occurred in 30%", {"renal": ["AKI"]}, ["renal"]),
    ("aki occurred", {"renal": ["AKI"]}, []),                       # acronyms case-sensitive
    ("studied in rats", {"lc": ["RATS"]}, []),
    ("RATS lobectomy", {"lc": ["RATS"]}, ["lc"]),
    ("across centres", {"valve": ["Ross procedure"]}, []),
    ("further research", {"aorta": ["aortic arch"]}, []),
    ("total aortic arch replacement", {"aorta": ["aortic arch"]}, ["aorta"]),
    ("after oesophagectomy", {"t": ["oesophag*"]}, ["t"]),
    ("off pump CABG", {"c": ["off-pump"]}, ["c"]),
    ("Weaning was achieved", {"w": ["wean*"]}, ["w"]),
    ("SOFA score at 24h", {"p": ["risk score", "prediction model"]}, []),
])
def test_theme_matching(text, themes, expect):
    assert match_themes(text, themes) == expect


def test_config_themes_compile(cfg):
    for s in ("phd", "cardiothoracic"):
        match_themes("anything", cfg.themes(s))


# ---- sources ---------------------------------------------------------------
PUBMED_XML = b"""<?xml version="1.0"?>
<PubmedArticleSet>
 <PubmedArticle>
  <MedlineCitation>
   <PMID>40000001</PMID>
   <Article>
    <Journal><JournalIssue><PubDate><Year>2026</Year><Month>Dec</Month></PubDate></JournalIssue>
      <ISOAbbreviation>J Thorac Cardiovasc Surg</ISOAbbreviation></Journal>
    <ArticleTitle>Postcardiotomy <i>VA-ECMO</i> weaning outcomes</ArticleTitle>
    <Abstract>
     <AbstractText Label="BACKGROUND">Postcardiotomy shock.</AbstractText>
     <AbstractText Label="RESULTS">Survival to discharge was 41%.</AbstractText>
    </Abstract>
    <ArticleDate><Year>2026</Year><Month>11</Month><Day>24</Day></ArticleDate>
    <PublicationTypeList>
     <PublicationType>Journal Article</PublicationType>
     <PublicationType>Multicenter Study</PublicationType>
    </PublicationTypeList>
   </Article>
   <MedlineJournalInfo><MedlineTA>J Thorac Cardiovasc Surg</MedlineTA></MedlineJournalInfo>
   <CommentsCorrectionsList>
    <CommentsCorrections RefType="ExpressionOfConcernIn"><PMID>40000099</PMID></CommentsCorrections>
    <CommentsCorrections RefType="CommentIn"><PMID>40000098</PMID></CommentsCorrections>
   </CommentsCorrectionsList>
  </MedlineCitation>
  <PubmedData><ArticleIdList>
   <ArticleId IdType="pubmed">40000001</ArticleId>
   <ArticleId IdType="doi">10.1016/J.JTCVS.2026.01.001</ArticleId>
  </ArticleIdList></PubmedData>
 </PubmedArticle>
</PubmedArticleSet>"""


def test_parse_pubmed_xml():
    [p] = pubmed.parse_xml(PUBMED_XML, FLAGS)
    assert p.pmid == "40000001"
    assert p.doi == "10.1016/j.jtcvs.2026.01.001"
    assert p.title == "Postcardiotomy VA-ECMO weaning outcomes"
    assert "BACKGROUND: Postcardiotomy shock." in p.abstract and "RESULTS:" in p.abstract
    assert p.journal == "J Thorac Cardiovasc Surg"
    assert p.pub_date == "2026-11-24"
    assert "Multicenter Study" in p.pub_types
    assert p.flags == ["Expression of concern"]


def test_europepmc_drops_preprints():
    assert europepmc.parse_result({"source": "PPR", "title": "x"}) is None
    assert europepmc.parse_result({"source": "MED", "title": "x",
                                   "pubTypeList": {"pubType": ["Preprint"]}}) is None
    p = europepmc.parse_result({"source": "MED", "pmid": "1", "doi": "10.1/A", "title": "T.",
                                "abstractText": "<h4>Methods</h4>We did it",
                                "journalInfo": {"journal": {"medlineAbbreviation": "Perfusion"}}})
    assert p.pmid == "1" and p.doi == "10.1/a" and p.title == "T" and p.journal == "Perfusion"
    assert p.abstract == "Methods: We did it"
    assert "SRC:PPR" in europepmc.build_query("ecmo", date(2026, 11, 1), TODAY)


def test_openalex_parse():
    w = {"type": "article", "title": "ECPELLA after surgery", "doi": "https://doi.org/10.2/B",
         "ids": {"pmid": "https://pubmed.ncbi.nlm.nih.gov/123"},
         "abstract_inverted_index": {"Impella": [1], "We": [0], "used": [2]},
         "primary_location": {"source": {"display_name": "ASAIO Journal"}}}
    p = openalex.parse_work(w)
    assert p.pmid == "123" and p.doi == "10.2/b" and p.abstract == "We Impella used"
    assert openalex.parse_work({**w, "type": "preprint"}) is None


# ---- dedupe ----------------------------------------------------------------
def test_dedupe_chains_identifiers():
    a = Paper(title="A", pmid="1", doi="10.1/x", sources={"pubmed"}, abstract="short",
              streams={"cardiothoracic"})
    b = Paper(title="A", pmid="1", sources={"europepmc"}, abstract="a much longer abstract",
              streams={"phd"})
    c = Paper(title="A", doi="10.1/X", sources={"openalex"}, streams={"phd"})
    d = Paper(title="Other", pmid="2", sources={"pubmed"})
    out = dedupe([c, b, a, d])
    assert len(out) == 2
    merged = next(p for p in out if p.pmid == "1")
    assert merged.sources == {"pubmed", "europepmc", "openalex"}
    assert merged.streams == {"phd", "cardiothoracic"}
    assert merged.abstract == "a much longer abstract"


# ---- filters ---------------------------------------------------------------
def test_text_filter_only_for_non_pubmed_hits(cfg):
    off_topic = Paper(title="ECMO for COVID ARDS", abstract="veno-venous ECMO in ARDS",
                      doi="10.9/a", streams={"phd"}, queries={"phd:openalex[0]"})
    on_topic = Paper(title="VA-ECMO after cardiac surgery", abstract="postcardiotomy",
                     doi="10.9/b", streams={"phd"}, queries={"phd:openalex[1]"})
    pubmed_hit = Paper(title="ECMO for COVID ARDS", pmid="5", streams={"phd"},
                       queries={"phd:core"})
    out = pipeline.apply_text_filters([off_topic, on_topic, pubmed_hit], cfg)
    assert off_topic not in out and on_topic in out and pubmed_hit in out


# ---- ranking ---------------------------------------------------------------
def test_minmax():
    assert minmax([0.1, 0.5, 0.9]) == pytest.approx([0.0, 0.5, 1.0])
    assert minmax([0.3, 0.3]) == [1.0, 1.0]
    assert minmax([]) == []


def test_feedback_weight_ramp():
    assert feedback_weight(5, True, 10, 50) == 0
    assert feedback_weight(30, False, 10, 50) == 0
    assert 0 < feedback_weight(10, True, 10, 50) < feedback_weight(30, True, 10, 50) < 1
    assert feedback_weight(80, True, 10, 50) == 1


def test_study_boost_text_fallback_not_doubled(cfg):
    rct_pt = Paper(title="A randomized trial", pub_types=["Randomized Controlled Trial"])
    rct_txt = Paper(title="A randomised controlled trial of X", pub_types=["Journal Article"])
    letter = Paper(title="Case series", pub_types=["Letter"])
    assert study_boost(rct_pt, cfg)[0] == pytest.approx(0.30)
    assert study_boost(rct_txt, cfg)[0] == pytest.approx(0.30)
    assert study_boost(letter, cfg)[0] == pytest.approx(-0.15)


def test_profile_ranking_and_feedback(cfg):
    good = Paper(title="Left ventricular unloading with Impella during postcardiotomy VA-ECMO",
                 abstract="Weaning and decannulation, survival, limb ischaemia and AKI.",
                 pmid="1", streams={"phd"})
    meh = Paper(title="Venoarterial CO2 gap after cardiac surgery",
                abstract="Carbon dioxide gap as a marker of perfusion.", pmid="2", streams={"phd"})
    score({"phd": [meh, good]}, cfg, [])
    assert good.scores["phd"] > meh.scores["phd"]
    assert good.score_parts["phd"]["phd_boost"] == 0.5
    # 12 ratings with both classes turns the classifier on, and it learns the direction
    ratings = ([("carbon dioxide gap perfusion marker", -1, "phd")] * 6
               + [("Impella unloading ECMO weaning", 1, "phd")] * 6)
    score({"phd": [meh, good]}, cfg, ratings)
    parts = good.score_parts["phd"]
    assert parts["feedback_weight"] > 0 and parts["feedback"] > meh.score_parts["phd"]["feedback"]


# ---- end to end ------------------------------------------------------------
def _fake_sources(monkeypatch, batches):
    """batches: list of lists of Papers, one per run(); flags dict for recheck."""
    state = {"i": 0, "recheck": {}}

    def fake_pubmed(client, queries, stream, flags):
        assert all("[edat]" in q for q in queries.values())
        return [p for p in batches[state["i"]] if any(q.startswith(stream) for q in p.queries)]

    monkeypatch.setattr(pubmed, "search", fake_pubmed)
    monkeypatch.setattr(europepmc, "search", lambda *a, **k: [])
    monkeypatch.setattr(openalex, "search", lambda *a, **k: [])
    monkeypatch.setattr(pubmed, "recheck_flags", lambda c, pmids, f: {
        k: v for k, v in state["recheck"].items() if k in pmids})
    return state


def _p(pmid, title, stream, q, **kw):
    return Paper(title=title, pmid=pmid, abstract=kw.pop("abstract", title),
                 sources={"pubmed"}, queries={f"{stream}:{q}"}, streams={stream}, **kw)


def test_run_end_to_end(cfg, tmp_path, monkeypatch):
    cfg.raw["settings"]["max_cards"]["cardiothoracic"] = 2
    week1 = [
        _p("1", "Postcardiotomy VA-ECMO weaning", "phd", "core"),
        _p("2", "Impella unloading on ECMO", "phd", "unloading_on_ecmo"),
        _p("3", "Randomised trial of off-pump CABG", "cardiothoracic", "general_high_evidence",
           pub_types=["Randomized Controlled Trial"]),
        _p("4", "VATS lobectomy learning curve", "cardiothoracic", "core_journals"),
        _p("5", "Tricuspid repair outcomes", "cardiothoracic", "core_journals"),
        # same paper found by both streams: shown once, in PhD
        _p("1", "Postcardiotomy VA-ECMO weaning", "cardiothoracic", "adjacent_ct"),
    ]
    week2 = [_p("1", "Postcardiotomy VA-ECMO weaning", "phd", "core"),      # seen → dropped
             _p("6", "ECPELLA after cardiac surgery", "phd", "core")]
    state = _fake_sources(monkeypatch, [week1, week2])
    store = Store(tmp_path / "s.db")

    r1 = pipeline.run(cfg, store, TODAY, client=object())
    assert sorted(p.pmid for p in r1.sections["phd"]) == ["1", "2"]
    assert "1" not in [p.pmid for p in r1.sections["cardiothoracic"]]
    assert len(r1.sections["cardiothoracic"]) == 2                     # capped
    # the paper with no profile overlap and no boost is the one the cap drops
    assert sorted(p.pmid for p in r1.sections["cardiothoracic"]) == ["3", "4"]
    md = render_markdown(cfg, TODAY, r1.window, r1.sections, [], r1.counts)
    assert "PhD · Postcardiotomy VA-ECMO" in md and "key `pmid:1`" in md and "Lit Radar rate paper" in md
    to_json(cfg, TODAY, r1.sections, [])

    state["i"] = 1
    state["recheck"] = {"2": ["Retracted"]}
    r2 = pipeline.run(cfg, store, date(2026, 12, 6), client=object())
    assert [p.pmid for p in r2.sections["phd"]] == ["6"]
    assert r2.newly_flagged and r2.newly_flagged[0]["pmid"] == "2"
    md2 = render_markdown(cfg, date(2026, 12, 6), r2.window, r2.sections, r2.newly_flagged,
                          r2.counts)
    assert "newly flagged" in md2 and "Retracted" in md2

    # rating round-trip
    row = store.lookup("6")
    store.rate(row["key"], 1, row["stream"], row["text"])
    assert store.ratings()[0][1] == 1
    store.close()


# ---- CLI -------------------------------------------------------------------
def test_parse_ratings():
    from litradar.cli import parse_ratings
    assert parse_ratings(["pmid:1 up, `pmid:2` DOWN;"]) == [("pmid:1", "up"), ("pmid:2", "down")]
    assert parse_ratings(["pmid:1", "up", "doi:10.1/x", "down"])[1] == ("doi:10.1/x", "down")
    with pytest.raises(ValueError):
        parse_ratings(["pmid:1"])
    with pytest.raises(ValueError):
        parse_ratings(["pmid:1 maybe"])


def test_cli_rate_batch_and_index(tmp_path):
    from litradar.cli import main, write_index
    db = tmp_path / "s.db"
    s = Store(db)
    for pmid in ("1", "2"):
        p = Paper(title=f"T{pmid}", pmid=pmid)
        s.record_shown([(p, "phd")], TODAY)
    s.close()
    assert main(["rate", "pmid:1 up, 2 down, pmid:999 up", "--state", str(db)]) == 0
    assert main(["rate", "pmid:999 up", "--state", str(db)]) == 1
    s = Store(db)
    assert sorted(r for _, r, _ in s.ratings()) == [-1, 1]
    s.close()
    (tmp_path / "2026-11-30.json").write_text('{"date":"2026-11-30","sections":{"phd":[{}]},'
                                              '"newly_flagged":[]}')
    (tmp_path / "2026-11-23.json").write_text('{"date":"2026-11-23","sections":{},'
                                              '"newly_flagged":[{}]}')
    write_index(tmp_path)
    import json
    idx = json.loads((tmp_path / "index.json").read_text())["digests"]
    assert [d["date"] for d in idx] == ["2026-11-30", "2026-11-23"]
    assert idx[0]["counts"] == {"phd": 1} and idx[1]["flagged"] == 1


def test_keys_have_no_spaces():
    from litradar.cli import parse_ratings
    k = Paper(title="A paper with  no identifiers").key
    assert " " not in k and k == Paper(title="a paper WITH no identifiers").key
    assert parse_ratings([f"{k} up"]) == [(k, "up")]


def test_clean_html():
    from litradar.models import clean_html
    assert clean_html("<i>Background and Objectives</i>: VA-ECMO &amp; IABP") == \
        "Background and Objectives: VA-ECMO & IABP"
    assert clean_html("<h4>Methods</h4>We did <b>it</b>.<h4>Results</h4>Good",
                      keep_lines=True) == "Methods: We did it.\nResults: Good"
