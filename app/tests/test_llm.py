import asyncio

import pytest

import llm
from conftest import cell
from storage import LLMSettings

SETTINGS = LLMSettings("http://ki.test/v1", "gemma4")
DOC_VARS = [{"name": "Rechnungsnummer", "type": "alnum", "description": "Nummer oben rechts"},
            {"name": "Datum", "type": "date"}]
ROW_VARS = [{"name": "Menge", "type": "number", "scope": "row"},
            {"name": "Leistung", "type": "text", "scope": "row"}]


def run(coro):
    return asyncio.run(coro)


def test_messages_document_first_and_format_rule_appended():
    system, user = llm.build_messages("TEXT", DOC_VARS, "Eigener Prompt")
    assert system["role"] == "system" and system["content"].startswith("Eigener Prompt")
    assert "VERBINDLICHES ANTWORTFORMAT" in system["content"]
    assert user["content"].startswith('DOKUMENT:\n"""\nTEXT')
    assert '"Rechnungsnummer" (' in user["content"] and "Nummer oben rechts" in user["content"]
    assert "positionen" not in user["content"]


def test_messages_default_prompt_and_rows():
    system, user = llm.build_messages("TEXT", DOC_VARS + ROW_VARS)
    assert system["content"].startswith(llm.DEFAULT_SYSTEM_PROMPT)
    assert '"positionen"' in user["content"] and "Tabellenzeile" in user["content"]


def test_response_schema_with_rows():
    schema = llm.response_schema(DOC_VARS + ROW_VARS)["json_schema"]["schema"]
    assert schema["required"] == ["Rechnungsnummer", "Datum", "positionen"]
    assert schema["additionalProperties"] is False
    rows = schema["properties"]["positionen"]["items"]
    assert rows["required"] == ["Menge", "Leistung"]
    assert rows["properties"]["Menge"]["properties"]["wert"]["type"] == ["number", "null"]


@pytest.mark.parametrize("content", [
    '{"a": 1}', '```json\n{"a": 1}\n```', '<think>hm</think>{"a": 1}', 'Antwort: {"a": 1} fertig', '[{"a": 1}]',
])
def test_parse_json_variants(content):
    assert llm.parse_json(content) == {"a": 1}


def test_parse_json_rejects_non_object():
    with pytest.raises(ValueError):
        llm.parse_json('"nur Text"')


def test_extract_values_quotes_and_rows(servers):
    servers.llm_answers = [{"Rechnungsnummer": cell("re 4711", "RE 4711"), "Datum": cell("15.03.2026"),
                            "positionen": [{"Menge": cell("2"), "Leistung": cell("Montage")},
                                           {"Menge": cell(None), "Leistung": cell(None)}]}]
    values, quotes, info = run(llm.extract_variables("t", DOC_VARS + ROW_VARS, None, SETTINGS))
    assert values == {"Rechnungsnummer": "RE4711", "Datum": "2026-03-15"}
    assert quotes == {"Rechnungsnummer": "RE 4711", "Datum": "15.03.2026"}
    assert info["rows"] == [{"values": {"Menge": 2, "Leistung": "Montage"}, "quotes": {"Menge": "2", "Leistung": "Montage"}}]
    assert info["prompt_tokens"] == 100
    assert servers.llm_requests[0]["response_format"]["type"] == "json_schema"


def test_extract_tolerates_other_spelling_and_nesting(servers):
    servers.llm_answers = [{"variablen": {"rechnungs_nummer": "RE-1", "DATUM": {"value": "2026-01-02"}}}]
    values, _, _ = run(llm.extract_variables("t", DOC_VARS, None, SETTINGS))
    assert values == {"Rechnungsnummer": "RE-1", "Datum": "2026-01-02"}


def test_extract_retries_once_on_wrong_format(servers):
    servers.llm_answers = [{"projekt_ids": ["X"]}, {"Rechnungsnummer": cell("A1"), "Datum": cell(None)}]
    values, _, _ = run(llm.extract_variables("t", DOC_VARS, None, SETTINGS))
    assert values["Rechnungsnummer"] == "A1"
    assert len(servers.llm_requests) == 2
    assert "falsche Format" in servers.llm_requests[1]["messages"][-1]["content"]


def test_extract_falls_back_to_json_object(servers):
    servers.reject_json_schema = True
    servers.llm_answers = [{"Rechnungsnummer": cell("A1"), "Datum": cell(None)}]
    values, _, _ = run(llm.extract_variables("t", DOC_VARS, None, SETTINGS))
    assert values["Rechnungsnummer"] == "A1"
    assert [r["response_format"]["type"] for r in servers.llm_requests] == ["json_schema", "json_object"]


def test_extract_without_json_mode(servers):
    servers.llm_answers = [{"Rechnungsnummer": cell("A1"), "Datum": cell(None)}]
    run(llm.extract_variables("t", DOC_VARS, None, LLMSettings("http://ki.test/v1", "m", json_mode=False)))
    assert "response_format" not in servers.llm_requests[0]


def test_check_finds_model_with_latest_suffix(servers):
    assert run(llm.check(SETTINGS))["llm"] == "ok"
    assert run(llm.check(LLMSettings("http://ki.test/v1", "llama")))["llm"] == "model_missing"


def test_error_text():
    import httpx
    resp = httpx.Response(500, json={"error": {"message": "kaputt"}}, request=httpx.Request("POST", "http://x"))
    assert llm.error_text(httpx.HTTPStatusError("x", request=resp.request, response=resp), SETTINGS) == "KI-Fehler 500: kaputt"
    assert llm.error_text(ValueError("x"), SETTINGS).startswith("KI-Antwort war kein gültiges JSON")


def test_multi_in_prompt_and_schema():
    variables = DOC_VARS[:1] + [{"name": "Projekt-ID", "type": "alnum", "scope": "multi"}] + ROW_VARS
    system, user = llm.build_messages("TEXT", variables)
    assert 'Die Werte von "Projekt-ID" sind jeweils eine Liste' in system["content"]
    assert "mehrfach vorkommen" in user["content"]
    schema = llm.response_schema(variables)["json_schema"]["schema"]
    assert schema["required"] == ["Rechnungsnummer", "Projekt-ID", "positionen"]
    assert schema["properties"]["Projekt-ID"]["type"] == "array"


@pytest.mark.parametrize("answer", [
    [cell("P-1"), cell("P-2")], ["P-1", "P-2"], cell("P-1, P-2"), {"wert": ["P-1", "P-2"], "fundstelle": None}, "P-1; P-2",
])
def test_multi_answer_variants(servers, answer):
    servers.llm_answers = [{"Projekt-ID": answer}]
    _, _, info = run(llm.extract_variables("t", [{"name": "Projekt-ID", "type": "alnum", "scope": "multi"}], None, SETTINGS))
    assert [c["value"] for c in info["multi"]["Projekt-ID"]] == ["P-1", "P-2"]
