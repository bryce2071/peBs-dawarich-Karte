"""Reine Logik der Dawarich-Prüfung und der Punkte für die Karte (ohne Home Assistant).

1:1 aus der früheren Pyscript-Fassung (pyscript/dawarich.py) übernommen, nur so geschnitten, dass die Regeln ohne
Home Assistant prüfbar sind: Zustände kommen als einfache Wörterbücher, die Uhrzeit als ``jetzt`` (Ortszeit).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from .const import (
    AKKU_ONLINE_MIN,
    FEHLEN_ANTEIL,
    FEHLEN_MIN,
    GPS_GROB_M,
    GPS_GUT_M,
    GPS_HINWEIS_M,
    HA_QUELLE,
    HANDY_FEHLER_MIN,
    HANDY_HINWEIS_MIN,
    HANDY_ZONE_FEHLER_MIN,
    PRUEFUNGEN,
    RANG,
    REIHE,
    RUECKSTAND_MIN,
    SENDER_START_S,
)

Pruefung = tuple[str, str]  # (Stufe ok/hinweis/fehler, Text)


# ------------------------------------------------------------------ Zugang und Punkte


def zugang_aus(daten: dict[str, Any]) -> dict[str, Any]:
    """Adresse und API-Schlüssel aus den Daten der Dawarich-Integration (host „ip:port“, ssl, verify_ssl, name)."""
    host = str(daten.get("host") or "").replace("http://", "").replace("https://", "").rstrip("/")
    ssl = bool(daten.get("ssl"))
    return {
        "url": ("https://" if ssl else "http://") + host,
        "key": daten.get("api_key") or "",
        "verify": bool(daten.get("verify_ssl")) if ssl else True,
        "quelle": str(daten.get("name") or HA_QUELLE),
    }


def punkt(p: Any) -> list[Any] | None:
    """Ein Punkt aus der Antwort von /api/v1/points → [lat, lon, zeitstempel] oder None."""
    if not isinstance(p, dict):
        return None
    lat = p.get("latitude", p.get("lat"))
    lon = p.get("longitude", p.get("lon", p.get("lng")))
    if (lat is None or lon is None) and isinstance(p.get("lonlat"), str):
        try:
            teile = p["lonlat"].split("(", 1)[1].split(")", 1)[0].split()
            lon, lat = teile[0], teile[1]
        except (IndexError, ValueError):
            return None
    try:
        lat = float(lat)
        lon = float(lon)
    except (TypeError, ValueError):
        return None
    ts = p.get("timestamp")
    if isinstance(ts, str):
        try:
            ts = float(ts)
        except ValueError:
            try:
                ts = datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
            except ValueError:
                return None
    if not isinstance(ts, (int, float)) or isinstance(ts, bool):
        return None
    return [round(lat, 6), round(lon, 6), int(ts)]


class Sammler:
    """Sammelt die Punkte aller Seiten: [lat, lon, zeitstempel, quelle_nr] mit quelle_nr in ``namen``."""

    def __init__(self) -> None:
        self.punkte: list[list[Any]] = []
        self.quellen: dict[str, int] = {}
        self.namen: list[str] = []
        self.roh: Any = None

    def seite(self, daten: list[Any]) -> None:
        if self.roh is None and daten:
            self.roh = daten[0]
        for p in daten:
            x = punkt(p)
            if x is None:
                continue
            quelle = str(p.get("tracker_id") or "ohne Kennung")
            self.quellen[quelle] = self.quellen.get(quelle, 0) + 1
            if quelle not in self.namen:
                self.namen.append(quelle)
            x.append(self.namen.index(quelle))
            self.punkte.append(x)

    def ergebnis(self, reihenfolge: str = "asc", gesamt: int | None = None) -> dict[str, Any]:
        self.punkte.sort(key=lambda x: x[2], reverse=(reihenfolge == "desc"))
        return {
            "punkte": self.punkte,
            "quellen": self.quellen,
            "quellen_namen": self.namen,
            "roh": self.roh,
            "gesamt": gesamt,
            "fehler": None,
            "status": 200,
        }


def fehlertext(erg: dict[str, Any]) -> str:
    if erg.get("status") == 401:
        return "Dawarich lehnt den API-Schlüssel ab"
    return "Abfrage bei Dawarich fehlgeschlagen (" + str(erg.get("fehler")) + ")"


# ------------------------------------------------------------------ Texte


def uhr(d: datetime | None, jetzt: datetime) -> str:
    if d is None:
        return "–"
    lok = d.astimezone(jetzt.tzinfo)
    tag = jetzt.date()
    if lok.date() == tag:
        return lok.strftime("%H:%M")
    if lok.date() == tag - timedelta(days=1):
        return "gestern " + lok.strftime("%H:%M")
    return lok.strftime("%d.%m. %H:%M")


def dauer(minuten: float) -> str:
    m = int(round(minuten))
    if m < 60:
        return str(max(m, 1)) + " min"
    h = m // 60
    r = m % 60
    if h < 24:
        return str(h) + " h" + ((" " + str(r).zfill(2) + " min") if r else "")
    t = h // 24
    return str(t) + (" Tag" if t == 1 else " Tagen")


def vor(minuten: float) -> str:
    if minuten < 1:
        return "gerade eben"
    return "vor " + dauer(minuten)


# ------------------------------------------------------------------ Prüfungen


def handy_und_gps(
    tracker: dict[str, Any] | None,
    akku: dict[str, Any] | None,
    ha_heute: int | None,
    ungenau: int,
    jetzt: datetime,
) -> tuple[Pruefung, Pruefung, datetime | None]:
    """Handy → HA und GPS. tracker = {state, attrs, last_updated, last_reported}; akku = {state, last_reported}.
    Rückgabe: Prüfung Handy, Prüfung GPS, Zeitpunkt der letzten Position mit Koordinaten (oder None)."""
    if tracker is None or tracker["state"] in ("unavailable", "unknown"):
        return (
            ("fehler", "Der Standort des Handys ist in HA gerade nicht verfügbar."),
            ("fehler", "Keine Position vorhanden."),
            None,
        )
    a = tracker["attrs"]
    hat_pos = _zahl_ok(a.get("latitude")) and _zahl_ok(a.get("longitude"))
    ha_letzte = tracker["last_updated"] if hat_pos else None
    gemeldet = tracker["last_reported"]
    alter = (jetzt - gemeldet).total_seconds() / 60
    in_zone = len(a.get("in_zones") or []) > 0
    if alter <= HANDY_HINWEIS_MIN:
        handy = ("ok", "Letzte Position " + uhr(gemeldet, jetzt) + " (" + vor(alter) + ").")
    elif alter <= (HANDY_ZONE_FEHLER_MIN if in_zone else HANDY_FEHLER_MIN):
        wo = ("steht in „" + str(tracker["state"]) + "“, vermutlich Ruhezustand") if in_zone else "unterwegs"
        handy = ("hinweis", "Seit " + dauer(alter) + " keine neue Position (" + wo + ").")
    else:
        akku_alter = None
        if akku is not None and akku["state"] not in ("unavailable", "unknown"):
            akku_alter = (jetzt - akku["last_reported"]).total_seconds() / 60
        if akku_alter is not None and akku_alter <= AKKU_ONLINE_MIN:
            handy = (
                "fehler",
                "Das Handy ist online (Akku-Meldung "
                + uhr(akku["last_reported"], jetzt)
                + "), schickt aber seit "
                + dauer(alter)
                + " keine Position. Standortfreigabe der HA-App prüfen.",
            )
        else:
            handy = (
                "fehler",
                "Das Handy meldet sich seit " + dauer(alter) + " nicht (aus, ohne Netz oder HA-App beendet).",
            )

    gen = a.get("gps_accuracy")
    quelle = a.get("source_type")
    zusatz = ""
    if ha_heute and ungenau:
        zusatz = " Heute " + str(ungenau) + " von " + str(ha_heute) + " Positionen ungenauer als 100 m."
    if not hat_pos or (quelle is not None and quelle != "gps"):
        gps = ("fehler", "Die letzte Meldung hatte keine GPS-Koordinaten (Quelle: " + str(quelle) + ")." + zusatz)
    elif not _zahl_ok(gen):
        gps = ("ok", "Genauigkeit unbekannt." + zusatz)
    elif gen <= GPS_GUT_M:
        gps = ("ok", "Letzte Position auf ±" + str(int(round(gen))) + " m genau." + zusatz)
    elif gen <= GPS_GROB_M:
        gps = (
            "ok",
            "Letzte Position grob (±" + str(int(round(gen))) + " m, vermutlich WLAN/Mobilfunk statt GPS)." + zusatz,
        )
    elif gen <= GPS_HINWEIS_M:
        gps = (
            "hinweis",
            "Schlechter GPS-Empfang: letzte Position nur auf ±" + str(int(round(gen))) + " m genau." + zusatz,
        )
    else:
        gps = ("fehler", "Kein GPS: letzte Position nur auf ±" + str(int(round(gen))) + " m genau." + zusatz)
    return handy, gps, ha_letzte


def senden(sender: dict[str, Any] | None, ha_letzte: datetime | None, jetzt: datetime) -> Pruefung:
    """HA → Dawarich (Ergebnis der letzten Übertragung durch die Dawarich-Integration)."""
    if sender is None or sender["state"] == "unavailable":
        return ("fehler", "Die Dawarich-Integration in HA ist nicht geladen – es wird nichts übertragen.")
    if sender["state"] == "error":
        return (
            "fehler",
            "Die letzte Übertragung an Dawarich ist fehlgeschlagen (" + uhr(sender["last_changed"], jetzt) + ").",
        )
    if sender["state"] == "success":
        return ("ok", "Übertragung ohne Fehler seit " + uhr(sender["last_changed"], jetzt) + ".")
    if ha_letzte is not None and (ha_letzte - sender["last_changed"]).total_seconds() > SENDER_START_S:
        return (
            "fehler",
            "HA hat seit "
            + uhr(sender["last_changed"], jetzt)
            + " neue Positionen, die Integration hat aber nichts übertragen.",
        )
    return (
        "ok",
        "Seit dem Start der Integration ("
        + uhr(sender["last_changed"], jetzt)
        + ") gab es noch keine neue Position zum Übertragen.",
    )


def gespeichert(
    sender: dict[str, Any] | None,
    ha_letzte: datetime | None,
    dw_letzte: datetime | None,
    anzahl_heute: int,
    quellen: dict[str, int],
    ha_quelle: str,
    ha_heute: int | None,
    jetzt: datetime,
) -> Pruefung:
    """Kommen die Positionen aus HA in Dawarich an, vollständig und nur aus einer Quelle?"""
    stufe = "ok"
    texte = []
    # Nur Positionen zählen, die HA nach dem Start der Integration bekommen hat
    # (nach einem Neustart setzt HA die alte Position mit neuer Uhrzeit wieder ein).
    relevant = (
        ha_letzte is not None
        and sender is not None
        and sender["state"] != "unavailable"
        and (sender["state"] in ("success", "error") or (ha_letzte - sender["last_changed"]).total_seconds() > 30)
    )
    if relevant and (dw_letzte is None or (ha_letzte - dw_letzte).total_seconds() / 60 > RUECKSTAND_MIN):
        stufe = "fehler"
        texte.append(
            "Neue Positionen kommen nicht in Dawarich an: letzte Position in HA "
            + uhr(ha_letzte, jetzt)
            + ", letzter Punkt in Dawarich "
            + uhr(dw_letzte, jetzt)
            + "."
        )
    else:
        texte.append("Letzter Punkt in Dawarich " + uhr(dw_letzte, jetzt) + ".")
    # Vollständigkeit: was HA heute weitergegeben hat, muss auch in Dawarich stehen
    von_ha = quellen.get(ha_quelle, anzahl_heute) if quellen else anzahl_heute
    if ha_heute is not None:
        fehlen = ha_heute - von_ha
        if ha_heute >= FEHLEN_MIN and fehlen > max(2, ha_heute * FEHLEN_ANTEIL):
            stufe = "fehler" if stufe == "fehler" else "hinweis"
            texte.append(
                "Heute fehlen etwa "
                + str(fehlen)
                + " Positionen (HA hat "
                + str(ha_heute)
                + " weitergegeben, in Dawarich sind "
                + str(von_ha)
                + ")."
            )
    # Zweite Quelle (z. B. Tracking in der Dawarich-App) → Punkte doppelt
    andere = [k for k in quellen if k != ha_quelle]
    if ha_quelle in quellen and andere:
        stufe = "fehler" if stufe == "fehler" else "hinweis"
        texte.append(
            "Heute kommen auch Punkte aus einer zweiten Quelle ("
            + ", ".join([k + ": " + str(quellen[k]) for k in andere])
            + "). Läuft noch das Tracking in der Dawarich-App? Dann kommt jede Position doppelt an."
        )
    return (stufe, " ".join(texte))


def gesamt(p: dict[str, Pruefung]) -> tuple[str, str]:
    """Gesamtstufe und Meldung (die erste Prüfung mit der schlechtesten Stufe)."""
    stufe = "ok"
    for k in REIHE:
        if RANG[p[k][0]] > RANG[stufe]:
            stufe = p[k][0]
    if stufe == "ok":
        return stufe, "Alles in Ordnung"
    erste = [k for k in REIHE if p[k][0] == stufe][0]
    return stufe, PRUEFUNGEN[erste][1] + ": " + p[erste][1]


def _zahl_ok(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)
