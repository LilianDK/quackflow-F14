"""Anbindung an die interne KI (OpenAI-kompatibel).

  prompts.py  was an die KI geht (System-Prompt, Aufgabe, Antwortschema)
  answer.py   was zurückkommt (JSON lösen, Werte den Variablen zuordnen)
  api_key.py  API-Schlüssel bereinigen und Probleme beschreiben
  client.py   HTTP-Aufrufe, Verbindungstest, Fehlertexte
"""
from .answer import parse_json
from .api_key import ApiKeyError
from .client import check, error_text, extract_variables
from .prompts import DEFAULT_SYSTEM_PROMPT, ROWS_KEY, build_messages, format_rule, response_schema, split_variables

__all__ = ["ApiKeyError", "DEFAULT_SYSTEM_PROMPT", "ROWS_KEY", "build_messages", "check", "error_text",
           "extract_variables", "format_rule", "parse_json", "response_schema", "split_variables"]
