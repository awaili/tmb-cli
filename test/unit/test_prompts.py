"""tmb.prompts: prompt loading, placeholder filling, fence stripping, JSON extraction."""
import json
from pathlib import Path

import pytest

from tmb import prompts


# --- extract_body / load_prompt / system_prompt ---

def test_extract_body_after_marker():
    text = "# Header\n\n## Body\n\nreal prompt\nmore lines\n"
    # everything after the "## Body" marker, including the leading blank line
    assert prompts.extract_body(text) == "\nreal prompt\nmore lines\n"


def test_extract_body_without_marker_returns_whole():
    text = "no marker here\n"
    assert prompts.extract_body(text) == text


def test_load_prompt_returns_body(tmp_path, monkeypatch):
    f = tmp_path / "01-assess.md"
    f.write_text("# x\n\n## Body\n\nPHASE PROMPT\n")
    monkeypatch.setattr(prompts, "PROMPTS_DIR", tmp_path)
    assert prompts.load_prompt("01-assess.md") == "\nPHASE PROMPT\n"


def test_system_prompt_body(tmp_path, monkeypatch):
    f = tmp_path / "00-system.md"
    f.write_text("# sys\n\n## Body\n\nYou are the engine.\n")
    monkeypatch.setattr(prompts, "PROMPTS_DIR", tmp_path)
    assert "engine" in prompts.system_prompt()
    assert "## Body" not in prompts.system_prompt()


# --- fill ---

def test_fill_replaces_placeholders():
    out = prompts.fill("a {{X}} b {{Y}} c", X="1", Y="2")
    assert out == "a 1 b 2 c"


def test_fill_none_becomes_empty():
    out = prompts.fill("x{{A}}y", A=None)
    assert out == "xy"


def test_fill_keeps_unfilled_braces():
    out = prompts.fill("{{A}} {{B}}", A="x")
    assert out == "x {{B}}"


def test_fill_missing_placeholder_key_noop():
    out = prompts.fill("hi {{X}}", Z="ignored")
    assert out == "hi {{X}}"


def test_fill_coerces_non_string_values():
    """Ints/paths are stringified; literal {{ }} not in kw is left alone."""
    out = prompts.fill("n={{N}} p={{P}}", N=42, P=Path("/x"))
    assert out == "n=42 p=/x"


def test_fill_repeated_placeholders_all_replaced():
    out = prompts.fill("{{X}} and {{X}} again", X="ok")
    assert out == "ok and ok again"


# --- strip_fences ---

def test_strip_fences_whole_output():
    txt = "```\nline1\nline2\n```\n"
    assert prompts.strip_fences(txt) == "line1\nline2\n"


def test_strip_fences_no_fence_passthrough():
    txt = "plain text\n```\nnot whole\n"
    assert prompts.strip_fences(txt) == txt


def test_strip_fences_preserves_trailing_newline():
    assert prompts.strip_fences("```\nx\n```\n") == "x\n"
    assert prompts.strip_fences("```\nx\n```") == "x"


def test_strip_fences_language_tagged():
    """```python ... ``` fences (common from chat models) are stripped too."""
    assert prompts.strip_fences("```python\nx = 1\n```\n") == "x = 1\n"


def test_strip_fences_empty_inside():
    assert prompts.strip_fences("```\n```") == ""


# --- extract_json ---

def test_extract_json_bare_object():
    assert prompts.extract_json('{"a": 1}') == {"a": 1}


def test_extract_json_in_fences():
    txt = "```json\n{\"a\": [1, 2]}\n```"
    assert prompts.extract_json(txt) == {"a": [1, 2]}


def test_extract_json_with_prose_before_and_after():
    txt = "Here you go:\n{\"a\": 1}\n\nThat's all."
    assert prompts.extract_json(txt) == {"a": 1}


def test_extract_json_array():
    assert prompts.extract_json('[1, 2, {"k": "v"}]') == [1, 2, {"k": "v"}]


def test_extract_json_array_with_leading_prose():
    assert prompts.extract_json('here is the list:\n[1, 2, 3]\ndone') == [1, 2, 3]


def test_extract_json_picks_first_object_when_array_also_present():
    """When both { and [ appear, the FIRST opener wins (documented behavior)."""
    txt = 'first {"a": 1} then [1, 2]'
    assert prompts.extract_json(txt) == {"a": 1}


def test_extract_json_empty_object_and_array():
    assert prompts.extract_json("{}") == {}
    assert prompts.extract_json("[]") == []


def test_extract_json_nested_braces_in_string():
    txt = '{"msg": "a {nested} brace", "n": {"deep": [{"x": 1}]}}'
    assert prompts.extract_json(txt) == json.loads(txt)


def test_extract_json_escaped_quotes_and_literal_braces():
    # JSON strings may hold literal braces; only quotes need escaping
    txt = '{"s": "say \\"hi\\" and {brace}", "n": 2}'
    assert prompts.extract_json(txt) == json.loads(txt)


def test_extract_json_stray_prose_brace_raises():
    # a stray balanced {braces} in prose before the real JSON is picked first and
    # fails json.loads — the parser trusts the FIRST brace, so it raises loudly
    # rather than silently returning the wrong object (documented limitation)
    with pytest.raises(json.JSONDecodeError):
        prompts.extract_json('the value was {bad prose} now {"ok": 1}')


def test_extract_json_no_json_raises():
    with pytest.raises(ValueError, match="no JSON"):
        prompts.extract_json("just prose, nothing here")


def test_extract_json_unbalanced_raises():
    with pytest.raises(ValueError, match="unbalanced"):
        prompts.extract_json('{"a": [1, 2')  # no closing brace at all

def test_extract_json_balanced_but_invalid_json_raises():
    # braces balance but the payload isn't valid JSON -> json.loads fails loudly
    with pytest.raises(json.JSONDecodeError):
        prompts.extract_json('{"a": [1, 2}')


def test_extract_json_invalid_json_raises_jsonerror():
    # a model writing raw LaTeX \div inside a JSON string produces invalid JSON;
    # the parser must fail loudly rather than return a half-baked object
    with pytest.raises(json.JSONDecodeError):
        prompts.extract_json('{"expr": "a \\div b"}')
