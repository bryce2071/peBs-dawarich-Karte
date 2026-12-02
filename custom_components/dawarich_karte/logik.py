"""Reine Logik der Dawarich-Prüfung und der Punkte für die Karte (ohne Home Assistant).

1:1 aus der früheren Pyscript-Fassung (pyscript/dawarich.py) übernommen, nur so geschnitten, dass die Regeln ohne
Home Assistant prüfbar sind: Zustände kommen als einfache Wörterbücher, die Uhrzeit als ``jetzt`` (Ortszeit).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from math import asin, cos, radians, sin, sqrt
import re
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
    KATEGORIE_ART,
    KATEGORIEN,
    LAEUFT_M,
    LAEUFT_MIN,
    LUECKE_MIN,
    MAX_KMH_STRASSE,
    MIN_FAHRT_KM,
    MODI,
    MODUS_GRENZE_KMH,
    ORTSARTEN,
    PLATZHALTER,
    POI_ARTEN,
    PRUEFUNGEN,
    RANG,
    REIHE,
    RUECKSTAND_MIN,
    SENDER_START_S,
    UMGEBUNG_M,
    UNBEKANNTER_ORT,
    ZUHAUSE,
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


# ------------------------------------------------------------------ Zeitachse (Besuche und Fahrten)


def zeit_lesen(wert: Any) -> datetime | None:
    """ISO-Zeit aus Dawarich („2026-12-02T07:14:00+01:00“ oder „…Z“) → datetime mit Zeitzone, sonst None."""
    if not isinstance(wert, str) or not wert:
        return None
    try:
        d = datetime.fromisoformat(wert.replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo is not None else d.replace(tzinfo=UTC)


def abstand_m(a_lat: float, a_lon: float, b_lat: float, b_lon: float) -> float:
    """Entfernung zweier Orte in Metern (Haversine)."""
    p1 = radians(a_lat)
    p2 = radians(b_lat)
    h = sin((p2 - p1) / 2) ** 2 + cos(p1) * cos(p2) * sin(radians(b_lon - a_lon) / 2) ** 2
    return 2 * 6371000.0 * asin(min(1.0, sqrt(h)))


def zonen_vorbereiten(zonen: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """HA-Zonen für die Zuordnung: zone.home heißt „Zuhause“, Zonen rund um zone.home gelten als Zuhause."""
    heim = next((z for z in zonen if z.get("entity_id") == "zone.home"), None)
    aus = []
    for zone in zonen:
        z = dict(zone)
        if z.get("entity_id") == "zone.home":
            z["name"] = ZUHAUSE
        z["zuhause"] = heim is not None and abstand_m(z["lat"], z["lon"], heim["lat"], heim["lon"]) <= max(
            heim["radius"], z["radius"]
        )
        aus.append(z)
    return aus


def zone_finden(lat: float, lon: float, zonen: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Die kleinste Zone, in der der Ort liegt (bei überlappenden Zonen die genauere)."""
    treffer = [z for z in zonen if abstand_m(lat, lon, z["lat"], z["lon"]) <= z["radius"]]
    return min(treffer, key=lambda z: z["radius"]) if treffer else None


def name_teilen(name: str) -> tuple[str, str]:
    """„Tankstelle, Hauptstraße, 12C, Musterstadt, Bundesland“ → („Tankstelle“, „Hauptstraße 12C, Musterstadt“).

    Wie Dawarich selbst: der erste Teil ist der Name, die Hausnummer kommt wieder an die Straße, das Bundesland
    (letzter Teil) fällt weg, außer es ist der einzige Rest.
    """
    teile = [t.strip() for t in str(name or "").split(",") if t.strip()]
    if not teile:
        return str(name or "").strip(), ""
    zusammen: list[str] = []
    for teil in teile:
        if zusammen and re.fullmatch(r"\d+[a-zA-Z]?", teil):
            zusammen[-1] += " " + teil
        else:
            zusammen.append(teil)
    haupt = zusammen.pop(0)
    if len(zusammen) > 1:
        zusammen = zusammen[:-1]
    return haupt, ", ".join(zusammen)


def _text(wert: Any) -> str:
    return wert.strip() if isinstance(wert, str) else ""


def _zahl(wert: Any) -> float | None:
    if isinstance(wert, bool):
        return None
    if isinstance(wert, (int, float)):
        return float(wert)
    if isinstance(wert, str):
        try:
            return float(wert)
        except ValueError:
            return None
    return None


def _ohne_titel(titel: str, adresse: str) -> str:
    """Adresse ohne den Titel vorne („Lindenweg 5“ + „Lindenweg 5, 12345 Musterstadt“ → „12345 Musterstadt“)."""
    if adresse.casefold() == titel.casefold():
        return ""
    if adresse.casefold().startswith(titel.casefold() + ","):
        return adresse[len(titel) + 1 :].strip()
    return adresse


def _koordinaten(e: dict[str, Any]) -> tuple[float | None, float | None]:
    """Ort eines Besuchs: Ort (place), Bereich (area), Mitte der Punkte (center) oder erster Vorschlag."""
    vorschlaege = e.get("suggested_places")
    kandidaten = [e.get("place"), e.get("area"), e.get("center")]
    if isinstance(vorschlaege, list) and vorschlaege:
        kandidaten.append(vorschlaege[0])
    for k in kandidaten:
        if isinstance(k, dict):
            lat = _zahl(k.get("lat", k.get("latitude")))
            lon = _zahl(k.get("lng", k.get("lon", k.get("longitude"))))
            if lat is not None and lon is not None:
                return lat, lon
    return None, None


def _minuten(von: datetime, bis: datetime) -> int:
    return max(0, round((bis - von).total_seconds() / 60))


def ist_platzhalter(name: str) -> bool:
    """„Unknown“, „Unknown Location“ … – Dawarich bzw. der Google-Import kennt keinen Namen."""
    return name.strip().casefold() in PLATZHALTER


def umgebung_schluessel(lat: float, lon: float) -> tuple[float, float]:
    """Merkschlüssel für die Umgebung eines Orts (auf etwa 10 m gerundet)."""
    return (round(lat, 4), round(lon, 4))


def _benennung(e: dict[str, Any], zonen: list[dict[str, Any]]) -> dict[str, Any]:
    """Was Dawarich und die HA-Zonen über den Namen eines Besuchs wissen (ohne Umgebung)."""
    ort = e.get("place") if isinstance(e.get("place"), dict) else {}
    bereich = e.get("area") if isinstance(e.get("area"), dict) else {}
    lat, lon = _koordinaten(e)
    anzeige = _text(e.get("name"))
    ortsart = ORTSARTEN.get(anzeige.casefold())
    if ist_platzhalter(anzeige) or ortsart:
        anzeige = ""
    haupt, rest = name_teilen(anzeige)
    return {
        "ort": ort,
        "bereich": bereich,
        "lat": lat,
        "lon": lon,
        "zone": zone_finden(lat, lon, zonen) if lat is not None and lon is not None else None,
        "eigener": _text(e.get("editable_name")),
        "ortsart": ortsart,
        "haupt": haupt,
        "rest": rest,
        "bereich_name": _text(bereich.get("name")),
    }


def braucht_umgebung(e: dict[str, Any], zonen: list[dict[str, Any]]) -> tuple[float, float] | None:
    """Ort eines Besuchs ohne jeden Namen (keine Zone, kein Name in Dawarich) – dafür die Umgebung abfragen."""
    n = _benennung(e, zonen)
    if n["lat"] is None or n["zone"] is not None or n["eigener"] or n["bereich_name"] or n["ortsart"] or n["haupt"]:
        return None
    return (n["lat"], n["lon"])


def orte_ohne_namen(
    antwort: Any, von: datetime, bis: datetime, zonen: list[dict[str, Any]]
) -> list[tuple[float, float]]:
    """Orte der Besuche im Zeitraum, die nur über die Umgebung einen Namen bekommen können."""
    vorbereitet = zonen_vorbereiten(zonen)
    orte: list[tuple[float, float]] = []
    for tag in _tage(antwort):
        liste = tag.get("entries")
        for e in liste if isinstance(liste, list) else []:
            if not isinstance(e, dict) or e.get("type") != "visit":
                continue
            start, ende = zeit_lesen(e.get("started_at")), zeit_lesen(e.get("ended_at"))
            if start is None or ende is None or ende <= von or start >= bis:
                continue
            ort = braucht_umgebung(e, vorbereitet)
            if ort is not None and umgebung_schluessel(*ort) not in {umgebung_schluessel(*o) for o in orte}:
                orte.append(ort)
    return orte


def _symbol_der_art(schluessel: Any, wert: Any) -> tuple[str, str | None] | None:
    if (schluessel, wert) in KATEGORIEN:
        return KATEGORIEN[(schluessel, wert)]
    return KATEGORIE_ART.get(schluessel)


def ort_aus_umgebung(daten: Any, lat: float, lon: float) -> dict[str, Any] | None:
    """Antwort von /api/v1/places/nearby (Geocoder von Dawarich) → Name, Adresse und Symbol des Orts.

    Ein benanntes Ziel (Restaurant, Tankstelle, Firma …) höchstens UMGEBUNG_M entfernt, sonst die nächste Adresse.
    """
    orte = daten.get("places") if isinstance(daten, dict) else daten
    if not isinstance(orte, list):
        return None
    kandidaten = []
    for o in orte:
        if not isinstance(o, dict):
            continue
        o_lat, o_lon = _zahl(o.get("latitude")), _zahl(o.get("longitude"))
        abstand = abstand_m(lat, lon, o_lat, o_lon) if o_lat is not None and o_lon is not None else 1e9
        kandidaten.append((abstand, o))
    kandidaten.sort(key=lambda x: x[0])

    def adresse(o: dict[str, Any]) -> tuple[str, str]:
        strasse = " ".join(t for t in (_text(o.get("street")), _text(o.get("housenumber"))) if t)
        ort = " ".join(t for t in (_text(o.get("postcode")), _text(o.get("city"))) if t)
        return strasse, ort

    for abstand, o in kandidaten:
        if abstand > UMGEBUNG_M:
            break
        name = _text(o.get("name"))
        strasse, ort = adresse(o)
        if (
            name
            and not ist_platzhalter(name)
            and o.get("osm_key") in POI_ARTEN
            and name.casefold() not in (strasse.casefold(), _text(o.get("street")).casefold(), ort.casefold())
        ):
            art = _symbol_der_art(o.get("osm_key"), o.get("osm_value"))
            return {
                "titel": name,
                "zusatz": ", ".join(t for t in (strasse, ort) if t),
                "symbol": art[0] if art else "mdi:map-marker",
                "kategorie": art[1] if art else None,
            }
    for abstand, o in kandidaten:
        if abstand > UMGEBUNG_M * 2:
            break
        strasse, ort = adresse(o)
        if strasse:
            return {"titel": strasse, "zusatz": ort, "symbol": "mdi:map-marker", "kategorie": None}
    return None


def umgebung_protokoll(lat: float, lon: float, antwort: dict[str, Any], ort: dict[str, Any] | None) -> dict[str, Any]:
    """Kurzfassung einer Abfrage der Umgebung (rohdaten): was Dawarich geliefert hat und was daraus wurde."""
    daten = antwort.get("daten")
    orte = daten.get("places") if isinstance(daten, dict) else daten
    kurz = []
    for o in orte if isinstance(orte, list) else []:
        if not isinstance(o, dict):
            continue
        o_lat, o_lon = _zahl(o.get("latitude")), _zahl(o.get("longitude"))
        kurz.append(
            {
                "name": o.get("name"),
                "art": f"{o.get('osm_key')}={o.get('osm_value')}",
                "strasse": " ".join(t for t in (_text(o.get("street")), _text(o.get("housenumber"))) if t),
                "abstand_m": round(abstand_m(lat, lon, o_lat, o_lon))
                if o_lat is not None and o_lon is not None
                else None,
            }
        )
    return {
        "ort": [round(lat, 5), round(lon, 5)],
        "status": antwort.get("status"),
        "fehler": antwort.get("fehler"),
        "orte": kurz[:5],
        "ergebnis": ort["titel"] if ort else None,
    }


def _besuch(
    e: dict[str, Any],
    start: datetime,
    ende: datetime,
    von: datetime,
    bis: datetime,
    adressen: dict[Any, str],
    zonen: list[dict[str, Any]],
    zone_lokal: Any,
    umgebung: dict[tuple[float, float], Any],
) -> dict[str, Any]:
    n = _benennung(e, zonen)
    zone, haupt, rest = n["zone"], n["haupt"], n["rest"]
    adresse = adressen.get(e.get("visit_id"), "")
    gefunden = (
        umgebung.get(umgebung_schluessel(n["lat"], n["lon"])) if n["lat"] is not None and n["lon"] is not None else None
    )
    symbol, kategorie, vermutet = "mdi:map-marker", None, False

    # Art des Orts (Symbol und Farbe in der Liste)
    if zone is not None:
        art = "zuhause" if zone["zuhause"] else "zone"
        symbol = "mdi:home" if zone["zuhause"] else (zone.get("icon") or "mdi:map-marker-radius")
    elif n["bereich_name"]:
        art, symbol = "bereich", "mdi:map-marker-radius"
    elif n["ortsart"] == ZUHAUSE:
        art, symbol = "zuhause", "mdi:home"
    elif n["ortsart"]:
        art, symbol = "ort", "mdi:briefcase"
    elif haupt or gefunden or n["eigener"]:
        art = "ort"
    else:
        art, symbol = "unbekannt", "mdi:map-marker-question-outline"

    # Name: eigener Name in Dawarich, HA-Zone, Bereich aus Dawarich, Ortsart (Google), Name in Dawarich, Umgebung
    if n["eigener"]:
        titel = n["eigener"]
        zusatz = _ohne_titel(titel, adresse) if adresse else ("" if haupt == titel else rest)
    elif zone is not None:
        titel = zone["name"]
        dawarich_name = ", ".join(t for t in (haupt, rest) if t)
        zusatz = adresse or ("" if haupt.casefold() == titel.casefold() else dawarich_name)
    elif n["bereich_name"]:
        titel, zusatz = n["bereich_name"], adresse
    elif n["ortsart"]:
        titel, zusatz = n["ortsart"], adresse or (gefunden or {}).get("zusatz", "")
    elif haupt:
        titel = haupt
        zusatz = _ohne_titel(titel, adresse) if adresse else rest
    elif gefunden:
        titel, zusatz = gefunden["titel"], adresse or gefunden["zusatz"]
        symbol, kategorie, vermutet = gefunden["symbol"], gefunden["kategorie"], True
    else:
        titel = UNBEKANNTER_ORT
        zusatz = adresse or _text(n["ort"].get("city"))

    gesamt = _zahl(e.get("duration"))
    return {
        "art": "besuch",
        "id": e.get("visit_id"),
        "titel": titel,
        "zusatz": zusatz,
        "ort_art": art,
        "symbol": symbol,
        "kategorie": kategorie,
        "vermutet": vermutet,
        "zone": zone["entity_id"] if zone is not None else None,
        "lat": n["lat"],
        "lon": n["lon"],
        "von": start.astimezone(zone_lokal).isoformat(),
        "bis": ende.astimezone(zone_lokal).isoformat(),
        "dauer_min": _minuten(max(start, von), min(ende, bis)),
        "dauer_gesamt_min": round(gesamt) if gesamt is not None else _minuten(start, ende),
        "vorher": start < von,
        "nachher": ende > bis,
        "laeuft": False,
        "bestaetigt": e.get("status") == "confirmed",
        "unsicher": e.get("status") != "confirmed" and e.get("confidence_band") == "low",
        "punkte": e.get("point_count") if isinstance(e.get("point_count"), int) else None,
        "_ort": _ort_kennung(e, zone, n["bereich"]),
    }


def _ort_kennung(e: dict[str, Any], zone: dict[str, Any] | None, bereich: dict[str, Any]) -> Any:
    """Woran zwei Besuche als derselbe Ort zählen (für „Orte“ in der Zusammenfassung)."""
    if zone is not None:
        return zone["entity_id"]
    if e.get("place_id") is not None:
        return ("ort", e.get("place_id"))
    if bereich.get("id") is not None:
        return ("bereich", bereich.get("id"))
    return ("besuch", e.get("visit_id"))


def _fahrt(
    e: dict[str, Any], start: datetime, ende: datetime, von: datetime, bis: datetime, zone_lokal: Any
) -> dict[str, Any]:
    s0 = max(start, von)
    s1 = min(ende, bis)
    gesamt_s = (ende - start).total_seconds()
    teil_s = max(0.0, (s1 - s0).total_seconds())
    anteil = teil_s / gesamt_s if gesamt_s > 0 else 1.0
    km_gesamt = _zahl(e.get("distance")) or 0.0
    modus = e.get("dominant_mode") if e.get("dominant_mode") in MODI else "unknown"
    kmh = _zahl(e.get("avg_speed"))
    if kmh is None and gesamt_s > 0:
        kmh = km_gesamt / (gesamt_s / 3600)
    if modus in MODUS_GRENZE_KMH and kmh is not None and kmh > MODUS_GRENZE_KMH[modus]:
        modus = "driving"  # mit über 35 km/h im Schnitt fährt niemand Rad
    # Die Zeit in Bewegung gilt für die ganze Fahrt (am Folgetag teilt Dawarich sie nach seiner Zeitzone auf)
    bewegt = None if e.get("continuation_of_date") else _zahl(e.get("moving_duration"))
    if bewegt is not None and (bewegt <= 0 or km_gesamt / (bewegt / 3600) > MAX_KMH_STRASSE):
        bewegt = None
    return {
        "art": "fahrt",
        "id": e.get("track_id"),
        "modus": modus,
        "km": round(km_gesamt * anteil, 1),
        "km_gesamt": round(km_gesamt, 1),
        "von": start.astimezone(zone_lokal).isoformat(),
        "bis": ende.astimezone(zone_lokal).isoformat(),
        "dauer_min": round(teil_s / 60),
        "bewegt_min": round(bewegt * anteil / 60) if bewegt is not None else None,
        "kmh": round(kmh, 1) if kmh is not None else None,
        "vorher": start < von,
        "nachher": ende > bis,
    }


def _tage(antwort: Any) -> list[dict[str, Any]]:
    tage = antwort.get("days") if isinstance(antwort, dict) else None
    return [t for t in tage if isinstance(t, dict)] if isinstance(tage, list) else []


def erster_besuch(antwort: Any, von: datetime) -> datetime | None:
    """Beginn des frühesten Besuchs, der in den Zeitraum reicht (ab dann die Adressen bei /api/v1/visits holen)."""
    starts = []
    for tag in _tage(antwort):
        liste = tag.get("entries")
        for e in liste if isinstance(liste, list) else []:
            if isinstance(e, dict) and e.get("type") == "visit":
                start = zeit_lesen(e.get("started_at"))
                ende = zeit_lesen(e.get("ended_at"))
                if start is not None and ende is not None and ende > von:
                    starts.append(start)
    return min(starts) if starts else None


def zeitachse_aufbereiten(
    antwort: Any,
    besuche: Any,
    von: datetime,
    bis: datetime,
    jetzt: datetime,
    zonen: list[dict[str, Any]],
    position: tuple[float, float] | None = None,
    umgebung: dict[tuple[float, float], Any] | None = None,
) -> dict[str, Any]:
    """Antwort von /api/v1/timeline (dazu Adressen aus /api/v1/visits) → Liste wie die Tagesansicht bei Google.

    Dawarich teilt die Tage nach der Zeitzone des Dawarich-Kontos ein. Deshalb werden alle gelieferten Tage
    zusammengeführt, doppelte Einträge (Besuch über Mitternacht) entfernt und alles auf von–bis zugeschnitten.
    Einträge: Besuche, Fahrten und Lücken (mindestens LUECKE_MIN Minuten ohne beides, wie in Dawarich).
    """
    zone_lokal = jetzt.tzinfo
    adressen: dict[Any, str] = {}
    for b in besuche if isinstance(besuche, list) else []:
        if isinstance(b, dict) and b.get("id") is not None:
            ort = b.get("place")
            adresse = _text(ort.get("address")) if isinstance(ort, dict) else ""
            if adresse:
                adressen[b["id"]] = adresse

    roh: list[tuple[datetime, datetime, str, dict[str, Any]]] = []
    gesehen: set[tuple[str, Any]] = set()
    for tag in _tage(antwort):
        liste = tag.get("entries")
        for e in liste if isinstance(liste, list) else []:
            if not isinstance(e, dict) or e.get("type") not in ("visit", "journey"):
                continue
            kennung = (e["type"], e.get("visit_id") if e["type"] == "visit" else e.get("track_id"))
            if kennung[1] is not None:
                if kennung in gesehen:
                    continue
                gesehen.add(kennung)
            start = zeit_lesen(e.get("started_at"))
            ende = zeit_lesen(e.get("ended_at"))
            if start is None or ende is None or ende < start or ende <= von or start >= bis:
                continue
            roh.append((start, ende, e["type"], e))
    # Nach Beginn im Zeitraum; was vorher begann, steht oben
    roh.sort(key=lambda x: (max(x[0], von), x[0], x[2] == "journey"))

    vorbereitet = zonen_vorbereiten(zonen)
    eintraege: list[dict[str, Any]] = []
    abgedeckt: datetime | None = None
    for start, ende, typ, e in roh:
        s0 = max(start, von)
        if abgedeckt is not None and (s0 - abgedeckt).total_seconds() >= LUECKE_MIN * 60:
            eintraege.append(
                {
                    "art": "luecke",
                    "von": abgedeckt.astimezone(zone_lokal).isoformat(),
                    "bis": s0.astimezone(zone_lokal).isoformat(),
                    "dauer_min": _minuten(abgedeckt, s0),
                }
            )
        s1 = min(ende, bis)
        abgedeckt = s1 if abgedeckt is None else max(abgedeckt, s1)
        if typ == "visit":
            eintraege.append(_besuch(e, start, ende, von, bis, adressen, vorbereitet, zone_lokal, umgebung or {}))
        elif (_zahl(e.get("distance")) or 0.0) >= MIN_FAHRT_KM:
            eintraege.append(_fahrt(e, start, ende, von, bis, zone_lokal))
        # kürzere „Fahrten“ sind Stehen mit Zittern im Ort – sie zählen nur als „Daten da“

    # Läuft der letzte Besuch noch? (heute, gerade erst zu Ende gemeldet und das Handy ist noch dort)
    echte = [x for x in eintraege if x["art"] != "luecke"]
    letzter = max(echte, key=lambda x: zeit_lesen(x["bis"]) or von) if echte else None
    if letzter is not None and letzter["art"] == "besuch" and position is not None and von <= jetzt <= bis:
        ende = zeit_lesen(letzter["bis"])
        if ende is not None and letzter["lat"] is not None and 0 <= (jetzt - ende).total_seconds() <= LAEUFT_MIN * 60:
            zone = next((z for z in vorbereitet if z["entity_id"] == letzter["zone"]), None)
            grenze = max(LAEUFT_M, zone["radius"] if zone is not None else 0)
            if abstand_m(position[0], position[1], letzter["lat"], letzter["lon"]) <= grenze:
                letzter["laeuft"] = True
                letzter["dauer_min"] = _minuten(max(zeit_lesen(letzter["von"]) or von, von), jetzt)

    fahrten = [x for x in eintraege if x["art"] == "fahrt" and x["modus"] != "stationary"]
    modi: dict[str, float] = {}
    for x in fahrten:
        if x["modus"] != "unknown":
            modi[x["modus"]] = modi.get(x["modus"], 0.0) + x["km"]
    besuche_liste = [x for x in eintraege if x["art"] == "besuch"]
    orte = {x.pop("_ort") for x in besuche_liste}
    return {
        "eintraege": eintraege,
        "zusammenfassung": {
            "km": round(sum(x["km"] for x in fahrten), 1),
            "fahrzeit_min": sum(x["dauer_min"] for x in fahrten),
            "besuche": len(besuche_liste),
            "orte": len(orte),
            "modi": {k: round(v, 1) for k, v in sorted(modi.items(), key=lambda kv: -kv[1]) if round(v, 1) > 0},
        },
    }
