"""Claude API Client — zentrale LLM-Schnittstelle.

API-Key wird aus der Umgebungsvariable ANTHROPIC_API_KEY gelesen
oder aus einer .env-Datei im Projektroot.
"""

from __future__ import annotations

import logging
import os

from anthropic import AsyncAnthropic

logger = logging.getLogger(__name__)

_MODEL = "claude-sonnet-4-20250514"

# Lazy-Init Client (kein @lru_cache — Key kann nach .env-Load erst verfügbar sein)
_client: AsyncAnthropic | None = None
_client_checked = False


def get_llm_client() -> AsyncAnthropic | None:
    """Gibt einen Anthropic-Client zurück oder None wenn kein API-Key vorhanden.

    Kein Cache beim ersten Fehlversuch — prüft den Key bei jedem Aufruf
    bis ein Client erstellt wurde.
    """
    global _client, _client_checked

    if _client is not None:
        return _client

    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        if not _client_checked:
            logger.warning("ANTHROPIC_API_KEY nicht gesetzt — LLM-Features deaktiviert")
            _client_checked = True
        return None

    _client = AsyncAnthropic(api_key=key)
    return _client


def is_llm_available() -> bool:
    """Prüft ob ein LLM-Client verfügbar ist."""
    return get_llm_client() is not None


async def llm_complete(
    system: str,
    user_message: str,
    *,
    model: str = _MODEL,
    max_tokens: int = 2048,
    temperature: float = 0.7,
) -> str | None:
    """Einfacher Wrapper für einen Claude-API-Call.

    Gibt den Antworttext zurück oder None bei Fehler / fehlendem Key.
    """
    client = get_llm_client()
    if client is None:
        return None

    try:
        response = await client.messages.create(
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            system=system,
            messages=[{"role": "user", "content": user_message}],
        )
        return response.content[0].text
    except Exception as exc:
        logger.error("LLM-Aufruf fehlgeschlagen: %s", exc)
        return None
