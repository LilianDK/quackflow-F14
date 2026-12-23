"""Anbindung an die interne KI (OpenAI-kompatibel).

  prompts.py  was an die KI geht (System-Prompt, Aufgabe, Antwortschema)
  answer.py   was zurückkommt (JSON lösen, Werte den Variablen zuordnen)
  client.py   HTTP-Aufrufe, Verbindungstest, Fehlertexte
"""
from .answer import parse_json
from .client import CAFileError, check, error_text, extract_variables
from .prompts import DEFAULT_SYSTEM_PROMPT, ROWS_KEY, build_messages, format_rule, response_schema, split_variables

__all__ = ["CAFileError", "DEFAULT_SYSTEM_PROMPT", "ROWS_KEY", "build_messages", "check", "error_text",
           "extract_variables", "format_rule", "parse_json", "response_schema", "split_variables"]
