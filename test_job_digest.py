"""Small check for the profile rules. Run: python test_job_digest.py"""
import re

from job_digest import compile_profile, score, term_regex, words


def hit(term, text):
    return bool(re.search(term_regex(term), text, re.I))


# plain term: whole word, plural allowed
assert hit("plant", "Plant scientist") and hit("plant", "many plants")
assert not hit("plant", "Plantation St") and not hit("plant", "implant")
# trailing * = any ending
assert hit("phenotyp*", "high-throughput phenotyping") and hit("phenotyp*", "Phenotype")
assert not hit("phenotyp*", "genotyping")
# leading * = any beginning; both ends
assert hit("*chemistry", "Biochemistry") and hit("*chemistry", "chemistry")
assert hit("*ecolog*", "Paleoecology") and hit("*ecolog*", "ecological")
# phrase, apostrophe, hyphen, short uppercase word
assert hit("machine learning", "Machine Learning engineer") and not hit("machine learning", "machine learned")
assert hit("children's", "Children's Hospital") and not hit("children's", "children")
assert hit("post-doc*", "Post-Doctoral Fellow")
assert hit("AI", "AI methods") and not hit("AI", "ai") and not hit("AI", "maintain") and not hit("AI", "rain")
# short all-caps term: case-sensitive, no plural; symbols and leading punctuation work
assert hit("US", "Boston, US") and not hit("US", "uses") and not hit("US", "us") and not hit("AI", "AIs")
assert hit("C++", "C++ developer") and not hit("C++", "C developer") and hit(".NET", "uses .NET today")
assert hit("R", "R and Python") and not hit("R", "rice")
# a list is one OR-ed, case-insensitive regex
assert words("soybean, legume").search("Legumes") and not words("soybean, legume").search("corn")

p = compile_profile({
    "keywords": {"plant": [2, "plant"], "postdoc": [2, "postdoc*"], "AI": [1, "AI"]},
    "match": {"required": ["plant"], "min_score": 3},
    "exclude": {"employers": "medical, hospital*"},
    "search": {"sources": ["https://example.org"], "queries": ["x"], "countries": ["US"]},
})
job = {"position": "Plant Postdoc in AI", "employer": "State University", "desc": "", "location": "Ames, IA (US)"}
assert score(job, p) == (5, ["plant", "postdoc", "AI"])
# required gating: no "plant" hit -> dropped
assert score({**job, "position": "Postdoc in AI"}, p)[0] == -99
# exclude: employer match -> dropped
assert score({**job, "employer": "Mercy Hospital"}, p)[0] == -99
# country filter
assert score({**job, "location": "Leeds (UK)"}, p)[0] == -99

# ---- simple mode ----
def simple(**kw):
    return compile_profile({"search": {"queries": ["x"]}, **kw})


def labels(p, k):
    return [(l, pts) for l, pts, _ in p[k]]


# topics: list form (label = item without *) and table form; 3 points each
p = compile_profile({"topics": ["phenotyp*", "plant breeding"]})
assert labels(p, "kw") == [("phenotyp", 3), ("plant breeding", 3)]
assert p["queries"] == ['"plant breeding"'] and p["sources"] == ["https://careers.insidehighered.com"]
p = compile_profile({"topics": {"soy": "soybean, legume, phenomic*"}})
assert labels(p, "kw") == [("soy", 3)] and p["queries"] == ["soybean", "legume"]
# fields: 2 points each and every label is required; explicit [match].required is added
p = simple(fields=["plant", "crop"], match={"required": ["x"]}, keywords={"x": [1, "x"]})
assert labels(p, "kw") == [("plant", 2), ("crop", 2), ("x", 1)] and p["required"] == {"plant", "crop", "x"}
# explicit keyword overrides a derived one with the same label; unknown required label exits
p = simple(topics=["plant"], keywords={"plant": [5, "plants"]})
assert labels(p, "kw") == [("plant", 5)]
# queries: quotes for spaces, * skipped, case-insensitive dedupe, order kept
p = compile_profile({"topics": ["Soybean, plant breeding, phenotyp*"], "search": {"queries": ["soybean", '"PLANT BREEDING"', "corn"]}})
assert p["queries"] == ["Soybean", '"plant breeding"', "corn"]
# positions: chosen -> +2 keyword; others with penalty words -> "not <name>" -4; absent -> nothing derived
p = simple(positions=["postdoc"])
assert ("postdoc", 2) in labels(p, "kw")
assert [l for l, _ in labels(p, "title_pen")] == ["not faculty", "not staff", "not phd student"]
assert all(pts == -4 for _, pts in labels(p, "title_pen"))
assert simple()["kw"] == [] and simple()["title_pen"] == []
# avoid: one -3 title penalty per item
assert labels(simple(avoid=["dean", "clinical, nurs*"]), "title_pen") == [("avoid 1", -3), ("avoid 2", -3)]
# unknown position exits with the list of names
try:
    simple(positions=["wizard"])
    raise AssertionError("no exit")
except SystemExit as e:
    assert "unknown position 'wizard' (choose from: postdoc," in str(e)
# top-level countries beats [search].countries
assert simple(countries=["KR"], search={"queries": ["x"], "countries": ["US"]})["countries"] == {"KR"}
# empty required -> no gating
p = simple(keywords={"plant": [2, "plant"]})
assert p["required"] == set()
assert score({"position": "Chemist", "employer": "", "desc": "", "location": ""}, p) == (0, [])
# end to end: faculty title penalised when only postdoc is wanted
p = simple(positions=["postdoc"], topics=["plant"], fields=["crop"])
j = {"position": "Assistant Professor, Plant Science", "employer": "", "desc": "crop", "location": ""}
assert score(j, p) == (3 + 2 - 4, ["plant", "crop"])
print("ok")

# countries: a bare string and lower case both work
assert compile_profile({"topics": ["soil"], "countries": "us"})["countries"] == {"US"}
print("ok (countries)")
