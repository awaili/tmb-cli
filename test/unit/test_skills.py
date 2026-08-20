"""tmb.skills: frontmatter parsing, skill discovery, domain-guide resolution."""
import pytest

from tmb import skills


# --- parse_frontmatter ---

def test_parse_frontmatter_basic():
    text = '---\nname: foo\ntarget: "TDSQL for PG"\nintensity: medium\nlanguages: [java, python]\n# comment\n\nscope: [application]\n---\n\nbody text\n'
    fm, body = skills.parse_frontmatter(text)
    assert fm["name"] == "foo"
    assert fm["target"] == "TDSQL for PG"       # quoted scalar unquoted
    assert fm["intensity"] == "medium"
    assert fm["languages"] == ["java", "python"]  # bracket list -> list
    assert fm["scope"] == ["application"]
    assert body == "\nbody text\n"


def test_parse_frontmatter_single_string_language():
    text = "---\nlanguages: sql\n---\nx"
    fm, _ = skills.parse_frontmatter(text)
    assert fm["languages"] == "sql"  # scalar stays a string; callers coerce


def test_parse_frontmatter_list_items_unquoted_and_quoted_mixed():
    text = '---\nlanguages: ["java", \'cpp\', sql]\n---\n'
    fm, _ = skills.parse_frontmatter(text)
    assert fm["languages"] == ["java", "cpp", "sql"]


def test_parse_frontmatter_no_frontmatter():
    text = "no frontmatter\n"
    fm, body = skills.parse_frontmatter(text)
    assert fm == {}
    assert body == text


def test_parse_frontmatter_empty_value():
    fm, _ = skills.parse_frontmatter("---\nname:\n---\nbody")
    assert fm["name"] == ""


# --- list_skills ---

def test_list_skills_covers_all_expected():
    lst = skills.list_skills()
    ids = {s["id"] for s in lst}
    assert ids >= {
        "aws-sdk-to-tencent", "azure-sdk-to-tencent", "gcp-sdk-to-tencent",
        "aliyun-sdk-to-tencent", "onprem-to-tencent",
        "mysql-to-tdsql-pg", "mysql-to-tencentdb-mysql",
        "oracle-to-tdsql-pg-ora", "oracle-to-tdsql-pg-pure", "oracle-to-tdsql-c",
        "sqlserver-to-tdsql-pg",
        "lang-modernize", "sql-modernize-tencent",
    }
    # every entry has the fields the CLI renders
    for s in lst:
        assert s["id"] and s["name"] and s["target"]
        langs = s["languages"]
        assert isinstance(langs, list)


# --- get_skill ---

def test_get_skill_found():
    s = skills.get_skill("aws-sdk-to-tencent")
    assert s and s["id"] == "aws-sdk-to-tencent"
    assert "name" in s["fm"]
    assert (s["dir"] / "SKILL.md").exists()


def test_get_skill_missing():
    assert skills.get_skill("does-not-exist") is None


# --- domain guides ---

def test_domain_guide_paths_single_string():
    s = {"fm": {"domain_guide": "domains/sql.md"}}
    assert skills.domain_guide_paths(s) == [skills.REPO / "domains/sql.md"]


def test_domain_guide_paths_list():
    s = {"fm": {"domain_guide": ["domains/java.md", "domains/python.md"]}}
    assert len(skills.domain_guide_paths(s)) == 2


def test_domain_guide_text_sql():
    s = {"fm": {"domain_guide": "domains/sql.md"}}
    txt = skills.domain_guide_text(s)
    assert txt and "TDSQL" in txt  # real domain content loaded


def test_domain_guide_text_language_pick_for_multi():
    s = {"fm": {"domain_guide": ["domains/java.md", "domains/python.md", "domains/cpp.md"]}}
    py = skills.domain_guide_text(s, language="python")
    # the language pick returns exactly the python guide file's contents (not a
    # substring-absence check that would break if python.md ever mentions java)
    assert py == (skills.REPO / "domains/python.md").read_text()
    assert "python" in py.lower()


def test_skill_languages_coerces_scalar():
    assert skills.skill_languages({"fm": {"languages": "sql"}}) == ["sql"]
    assert skills.skill_languages({"fm": {"languages": ["java"]}}) == ["java"]


# --- regression guard: every installed skill's guides must resolve ---

def test_every_skill_domain_and_base_guide_resolves():
    """A skill whose frontmatter domain_guide/base_guide path does not exist
    under the repo silently injects NO guide at runtime (the path is dropped by
    the `if p.exists()` filter in domain_guide_text). Catch that here — e.g. a
    `../../domains/...` path in frontmatter resolves outside the repo and
    vanishes, so the skill runs with no domain knowledge."""
    found = list(skills.list_skills())
    assert found, "no skills discovered under skills/"
    for s in found:
        sid = s.get("id") or s.get("name", "?")
        dg = skills.domain_guide_paths(s)
        assert dg, f"{sid}: frontmatter has no domain_guide"
        for p in dg:
            assert p.exists(), f"{sid}: domain_guide path does not exist: {p}"
        for p in skills.base_guide_paths(s):
            assert p.exists(), f"{sid}: base_guide path does not exist: {p}"
