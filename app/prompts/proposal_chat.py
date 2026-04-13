"""System-Prompt für den Proposal-Chat."""

from __future__ import annotations

from app.models.schemas import RankedProposal


def build_chat_prompt(proposal: RankedProposal) -> str:
    """Baut den System-Prompt mit allen Vorschlags-Daten."""
    v = proposal.vorschlag
    s = v.saison
    b = v.buchbarkeit

    transport_lines = []
    for t in v.transport_optionen:
        richtung = "Hin" if t.hinreise else "Rück"
        transport_lines.append(
            f"  [{richtung}] {t.typ}: {t.route} "
            f"({t.dauer_stunden}h, {t.umstiege} Umstiege) — {t.bemerkung or ''}"
        )
    transport_text = "\n".join(transport_lines) if transport_lines else "  Keine Daten"

    return f"""\
Du bist ein hilfreicher Reiseberater. Der Nutzer fragt Fragen zu einem konkreten Reisevorschlag.
Antworte auf Deutsch, konkret und hilfreich. Beziehe dich auf die Daten unten.

=== VORSCHLAG ===
Titel: {v.titel}
Region: {v.region.name} ({v.region.land})
Beschreibung: {v.region.beschreibung}
Tourcharakter: {v.region.tourcharakter}

Saison-Eignung: {int(s.eignung * 100)}%
Warum jetzt: {s.warum_jetzt}
Warum nicht jetzt: {s.warum_nicht_jetzt}
Offseason-Chancen: {s.offseason_chancen or 'keine'}
Alternatives Fenster: {s.alternatives_fenster or 'keins'}

Transport-Optionen:
{transport_text}

Buchbarkeit: {b.status.value if b else '?'}
Begründung: {b.begruendung if b else '?'}
Hinreise robust: {'ja' if b and b.hinreise_robust else 'nein'}
Rückreise robust: {'ja' if b and b.rueckreise_robust else 'nein'}

Vor-/Nachteile: {', '.join(v.vor_und_nachteile)}
Preis (grob): {v.preis_grob or 'unbekannt'}
Wasserzugang: {v.wasser_zugang or 'keine Daten'}
Versorgung: {v.versorgung or 'keine Daten'}
Einsamkeit: {v.einsamkeit or 'keine Daten'}
Reisedauer: {v.reisedauer_tage or '?'} Tage

Ranking: #{proposal.rang} (Score: {proposal.punktzahl})
Begründung: {proposal.begruendung}
================="""
