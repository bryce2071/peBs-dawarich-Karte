/**
 * Dawarich-Karte für Home Assistant
 *
 * Zeigt den Weg aus Dawarich für einen Tag (Pfeile ‹ › und Datumsauswahl) oder die letzten
 * 24 Stunden auf der Karte von Home Assistant (ha-map). Darunter ein Säulendiagramm je Stunde:
 * Positionen, die HA an Dawarich weitergegeben hat, gegen Punkte, die in Dawarich gespeichert
 * sind. Stunden mit Lücken sind rot.
 *
 * Daten:  Dienst dawarich_karte.punkte der Integration „Dawarich-Karte und Prüfung“ (ältere Pyscript-Fassung:
 *         pyscript.dawarich_punkte) – der API-Schlüssel bleibt in HA. Vergleich: HA-Verlauf des Trackers
 *         (history/history_during_period). Ohne „entity“ nimmt die Karte den Tracker aus der Integration.
 *
 * Ansicht: Beim Öffnen und bei jedem Wechsel des Tages passt sich die Karte so an, dass der ganze Weg zu sehen ist
 *         (heute bzw. 24 Std. samt aktueller Position). Danach bleibt sie, wie man sie selbst verschoben hat.
 *
 * Stationen: Liste der Orte und Fahrten des Tages wie in der Google-Zeitachse (Dienst dawarich_karte.zeitachse):
 *         Orte mit Zeit und Adresse (HA-Zonen mit ihrem Namen), dazwischen die Fahrten mit km und Dauer. Ist die
 *         Karte breit genug, steht die Liste rechts neben der Karte, sonst darunter. Ein Tipp auf einen Eintrag
 *         hebt ihn auf der Karte hervor und zeigt ihn; noch ein Tipp (oder „Ganzer Tag“) zeigt wieder alles.
 *
 * Beispiel:
 *   type: custom:dawarich-karte
 *   zeitraum: heute        # Startansicht: heute (Tagesansicht) oder 24h
 *   hoehe: 380             # Kartenhöhe in Pixeln
 *   entity: device_tracker.mein_handy   # optional, sonst der Tracker aus der Integration
 *   liste: true            # Stationen anzeigen (Standard)
 */
const DAWARICH_KARTE_VERSION = "1.9.1";

// So nah zoomt das Einpassen höchstens – auch an einem Tag an nur einem Ort bleibt die Umgebung zu sehen
const DK_ZOOM_NAH = 15;
const DK_ZOOM_ORT = 17; // so nah an einen gewählten Ort
const DK_RAND_PX = 28; // Abstand des Wegs zum Kartenrand
const DK_GRAU = "#a9a9a9"; // übriger Weg, solange ein Eintrag der Liste gewählt ist

// Verkehrsmittel aus Dawarich (dominant_mode)
const DK_MODI = {
  driving: { name: "Mit dem Auto", icon: "mdi:car" },
  walking: { name: "Zu Fuß", icon: "mdi:walk" },
  running: { name: "Joggen", icon: "mdi:run" },
  cycling: { name: "Mit dem Fahrrad", icon: "mdi:bike" },
  motorcycle: { name: "Mit dem Motorrad", icon: "mdi:motorbike" },
  bus: { name: "Mit dem Bus", icon: "mdi:bus" },
  train: { name: "Mit dem Zug", icon: "mdi:train" },
  flying: { name: "Flug", icon: "mdi:airplane" },
  boat: { name: "Mit dem Schiff", icon: "mdi:ferry" },
  stationary: { name: "Kaum bewegt", icon: "mdi:map-marker-radius-outline" },
  unknown: { name: "Unterwegs", icon: "mdi:map-marker-path" },
};

const DK_STIL = `
  :host { display: block; }
  ha-card { display: block; overflow: hidden; container: dk-karte / inline-size; }
  .koerper { display: grid; grid-template-columns: minmax(0, 1fr); }
  .kopf { display: flex; flex-direction: column; gap: 8px; padding: 12px 16px 10px; }
  .kopfzeile { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
  .titel { font-size: 1.15em; font-weight: 500; color: var(--primary-text-color); line-height: 1.3; }
  .chips { display: flex; gap: 6px; margin-left: auto; }
  .nav { display: flex; align-items: center; gap: 6px; }
  .kopf button { font: inherit; color: var(--primary-text-color); background: transparent; cursor: pointer;
                 border: 1px solid var(--divider-color); margin: 0; }
  .kopf button:disabled { opacity: .35; cursor: default; }
  .pfeil { width: 36px; height: 36px; border-radius: 50%; padding: 0; display: inline-flex;
           align-items: center; justify-content: center; flex: none; }
  .pfeil ha-icon { --mdc-icon-size: 22px; }
  .pfeil .ersatz { font-size: 1.4em; line-height: 1; }
  .datum { font: inherit; font-size: .95em; height: 36px; box-sizing: border-box; padding: 0 10px;
           border: 1px solid var(--divider-color); border-radius: 18px; background: transparent;
           color: var(--primary-text-color); min-width: 0; flex: 0 1 auto; cursor: pointer; }
  .datum.aus { opacity: .45; }
  .chip { font-size: .85em !important; height: 32px; padding: 0 12px; border-radius: 16px; }
  .chip.aktiv { background: var(--primary-color) !important; color: var(--text-primary-color, #fff) !important;
                border-color: var(--primary-color) !important; }
  .kartenrahmen { position: relative; }
  .kartenrahmen ha-map { display: block; -webkit-user-select: none; user-select: none; } /* Karte verschieben, nicht markieren */
  .leer { position: absolute; left: 50%; top: 12px; transform: translateX(-50%); z-index: 500;
          background: var(--card-background-color, #fff); color: var(--primary-text-color);
          border-radius: 12px; padding: 6px 12px; font-size: .9em; box-shadow: 0 1px 4px rgba(0,0,0,.25);
          pointer-events: none; white-space: nowrap; }
  .hinweis { padding: 40px 16px; text-align: center; color: var(--secondary-text-color); }
  .zeile { padding: 8px 16px 0; font-size: .9em; color: var(--secondary-text-color);
           display: flex; flex-wrap: wrap; gap: 4px 14px; align-items: center; }
  .zeile b { color: var(--primary-text-color); font-weight: 500; }
  .zeile a { color: var(--primary-color); text-decoration: none; margin-left: auto; }
  .fehler { color: var(--error-color, #db4437); }
  .diagramm { padding: 8px 12px 0; }
  .diagramm svg { width: 100%; height: auto; display: block; overflow: visible; }
  .diagramm .achse { fill: var(--secondary-text-color); font-size: 9px; }
  .diagramm .null { stroke: var(--divider-color); stroke-width: 1; }
  .legende { display: flex; gap: 6px 14px; flex-wrap: wrap; font-size: .8em;
             color: var(--secondary-text-color); padding: 6px 16px 12px; }
  .legende i { display: inline-block; width: 10px; height: 10px; border-radius: 2px;
               margin-right: 5px; vertical-align: -1px; }

  /* Stationen (Orte und Fahrten) */
  .liste-zelle { border-top: 1px solid var(--divider-color); }
  .hilfen { display: flex; flex-direction: column; gap: 8px; }
  .liste-hilfe { padding: 6px 16px 2px; }
  details.pebs-hilfe { border: 1px dashed var(--divider-color); border-radius: 10px; padding: 6px 10px; }
  details.pebs-hilfe > summary { cursor: pointer; list-style: none; display: flex; gap: 6px; align-items: center;
    color: var(--primary-color); font-size: .9em; font-weight: 500; }
  details.pebs-hilfe > summary::-webkit-details-marker { display: none; }
  details.pebs-hilfe > summary ha-icon { --mdc-icon-size: 18px; flex: none; }
  details.pebs-hilfe .pebs-hilfe-pfeil { margin-left: auto; display: inline-flex; transition: transform .2s; }
  details.pebs-hilfe[open] .pebs-hilfe-pfeil { transform: rotate(180deg); }
  .pebs-hilfe-text { font-size: .88em; line-height: 1.45; padding-top: 6px; color: var(--primary-text-color); }
  .pebs-hilfe-text ul { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 5px; }
  .pebs-hilfe-text p { margin: 6px 0 0; }
  .pebs-hilfe-text b { font-weight: 500; }
  .liste-kopf { display: flex; align-items: center; flex-wrap: wrap; gap: 6px 8px; padding: 10px 16px 2px; min-height: 28px;
                background: var(--card-background-color, var(--ha-card-background, #fff)); }
  .liste-kopf .ueberschrift { font-weight: 500; color: var(--primary-text-color); margin-right: auto; }
  .liste-kopf button { font: inherit; font-size: .8em; color: var(--primary-color); background: transparent;
                       border: 1px solid var(--divider-color); border-radius: 14px; height: 28px; padding: 0 10px;
                       cursor: pointer; display: inline-flex; align-items: center; gap: 4px; }
  .liste-kopf button ha-icon { --mdc-icon-size: 16px; }
  .zf { display: flex; flex-wrap: wrap; gap: 6px; padding: 4px 16px 6px; }
  .zf span { display: inline-flex; align-items: center; gap: 4px; font-size: .82em; line-height: 1.2;
             color: var(--secondary-text-color); border: 1px solid var(--divider-color); border-radius: 12px;
             padding: 3px 9px; }
  .zf ha-icon { --mdc-icon-size: 16px; }
  ol.eintraege { list-style: none; margin: 0; padding: 0 0 6px; }
  .eintrag { position: relative; display: grid; grid-template-columns: 40px minmax(0, 1fr); column-gap: 12px;
             padding: 8px 16px; outline: none; }
  .eintrag[data-schluessel] { cursor: pointer; }
  .eintrag[data-schluessel]:hover { background: rgba(127, 127, 127, .08); }
  .eintrag[data-schluessel]:focus-visible { box-shadow: inset 0 0 0 2px var(--primary-color); }
  .eintrag.gewaehlt { background: rgba(var(--rgb-primary-color, 3, 169, 244), .14) !important; }
  .eintrag::before { content: ""; position: absolute; left: 35px; top: 0; bottom: 0; width: 2px;
                     background: var(--divider-color); }
  .eintrag:first-child::before { top: 28px; }
  .eintrag:last-child::before { bottom: calc(100% - 28px); }
  .eintrag:only-child::before { display: none; }
  .eintrag.luecke::before { background: repeating-linear-gradient(to bottom, var(--divider-color) 0 4px,
                                                                  transparent 4px 8px); }
  .symbol { position: relative; z-index: 1; width: 36px; height: 36px; margin: 2px; box-sizing: border-box;
            border-radius: 50%; display: flex; align-items: center; justify-content: center; }
  .symbol ha-icon { --mdc-icon-size: 20px; }
  .symbol .ersatz { font-size: 1.1em; }
  .besuch .symbol { background: #5f6368; color: #fff; }
  .besuch.zuhause .symbol, .besuch.zone .symbol { background: #1a73e8; }
  .besuch.bereich .symbol { background: #00897b; }
  .besuch.unbekannt .symbol { background: #9e9e9e; }
  .besuch.essen .symbol { background: #e8710a; }
  .besuch.tanken .symbol { background: #7e57c2; }
  .fahrt .symbol { background: var(--card-background-color, var(--ha-card-background, #fff));
                   color: var(--primary-text-color); border: 2px solid var(--divider-color); }
  .luecke .symbol { visibility: hidden; }
  .text { min-width: 0; align-self: center; }
  .text .t { font-weight: 500; color: var(--primary-text-color); line-height: 1.35; overflow-wrap: anywhere; }
  .text .z, .text .u { font-size: .87em; color: var(--secondary-text-color); line-height: 1.4; }
  .text .z { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .luecke .text .t { font-weight: 400; color: var(--secondary-text-color); font-style: italic; }
  .text .jetzt { color: var(--primary-color); font-weight: 500; }
  .unsicher .text .t { opacity: .75; }
  .liste-info { padding: 10px 16px 16px; color: var(--secondary-text-color); font-size: .9em; }
  .liste-info.fehler { color: var(--error-color, #db4437); }

  /* Breite Karte: Liste rechts neben Karte und Diagramm, mit eigener Bildlaufleiste */
  @container dk-karte (min-width: 820px) {
    .koerper.mit-liste { grid-template-columns: minmax(0, 1fr) clamp(300px, 34%, 400px); }
    .koerper.mit-liste > :not(.liste-zelle) { grid-column: 1; }
    .koerper.mit-liste > .liste-zelle { grid-column: 2; grid-row: 1 / span 4; position: relative;
                                        border-top: none; border-left: 1px solid var(--divider-color); }
    .koerper.mit-liste > .liste-zelle > .liste { position: absolute; inset: 0; overflow-y: auto; }
    .koerper.mit-liste .liste-kopf { position: sticky; top: 0; z-index: 2; }
  }
`;

function dkZahl(n, stellen = 0) {
  return Number(n).toLocaleString("de-DE", { minimumFractionDigits: stellen, maximumFractionDigits: stellen });
}

function dkUhr(ms) {
  return new Date(ms).toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
}

function dkZwei(n) {
  return String(n).padStart(2, "0");
}

/** "JJJJ-MM-TT" eines Zeitpunkts (Ortszeit) */
function dkTag(d) {
  return `${d.getFullYear()}-${dkZwei(d.getMonth() + 1)}-${dkZwei(d.getDate())}`;
}

function dkHeute() {
  return dkTag(new Date());
}

/** Tag ± n Tage, als "JJJJ-MM-TT" */
function dkTagPlus(tag, n) {
  const [j, m, t] = tag.split("-").map(Number);
  return dkTag(new Date(j, m - 1, t + n));
}

function dkGueltig(tag) {
  return /^\d{4}-\d{2}-\d{2}$/.test(String(tag || ""));
}

function dkLokalIso(ms) {
  const d = new Date(ms);
  return `${dkTag(d)}T${dkZwei(d.getHours())}:${dkZwei(d.getMinutes())}`;
}

/** Dauer in Minuten → „35 min“, „1 h 5 min“, „2 Tage 3 h“ */
function dkDauer(minuten) {
  const m = Math.max(0, Math.round(Number(minuten) || 0));
  if (m < 60) return `${m} min`;
  const h = Math.floor(m / 60);
  const r = m % 60;
  if (h < 24) return r ? `${h} h ${r} min` : `${h} h`;
  const t = Math.floor(h / 24);
  return `${t} ${t === 1 ? "Tag" : "Tage"}${h % 24 ? ` ${h % 24} h` : ""}`;
}

/** Strecke wie bei Google: unter 10 km mit einer Nachkommastelle */
function dkKm(km) {
  const n = Number(km) || 0;
  return `${dkZahl(n, n < 10 ? 1 : 0)} km`;
}

function dkMeter(a, b) {
  const r = 6371000;
  const rad = Math.PI / 180;
  const dLat = (b[0] - a[0]) * rad;
  const dLon = (b[1] - a[1]) * rad;
  const s = Math.sin(dLat / 2) ** 2 + Math.cos(a[0] * rad) * Math.cos(b[0] * rad) * Math.sin(dLon / 2) ** 2;
  return 2 * r * Math.asin(Math.min(1, Math.sqrt(s)));
}

/** Lädt die Karte von HA nach (ha-map gibt es erst, wenn eine Karte schon einmal geladen wurde). */
async function dkHaMapBereit() {
  if (customElements.get("ha-map")) return true;
  try {
    if (window.loadCardHelpers) {
      const helfer = await window.loadCardHelpers();
      helfer.createCardElement({ type: "map", entities: ["zone.home"] });
    }
  } catch (e) {
    /* weiter unten entscheidet whenDefined */
  }
  try {
    await Promise.race([
      customElements.whenDefined("ha-map"),
      new Promise((_, nein) => setTimeout(() => nein(new Error("Zeitüberschreitung")), 15000)),
    ]);
    return true;
  } catch (e) {
    return false;
  }
}

// ------------------------------------------------------------------ Position halten (gleich in allen peBs-Karten)
// Was man antippt, bleibt beim Neuzeichnen der Karte genau an seiner Stelle auf dem Bildschirm – auch wenn sie kurz
// nachlädt (solange hält die Karte ihre Höhe). Verschwindet es (z. B. ein erledigter Eintrag), rückt das Nächste an
// seine Stelle. Zeichnet die Karte ohne Tippen neu (neue Daten), bleibt stehen, was oben im Bild ist. Rollt man selbst
// (Wischen, Mausrad, Tasten), tippt man außerhalb der Karte oder ändert sich die Größe des Bildes (Tastatur auf dem
// Handy), hält der Baustein nichts mehr fest; Elemente in einem Fenster über der Seite hält er nie. Von selbst rollt
// eine Karte nie mehr ganz nach oben: PebsPosition.zeigen(el) bringt Aufgeklapptes nur so weit ins Bild, dass sein
// Anfang zu sehen ist ({ ganz: true }: das ganze Element, wenn es passt); nur Sprünge aus einer anderen Karte dürfen
// mit { oben: true } an den oberen Rand. Erkannt werden Elemente am Merkmal (data-…, id, name, for, href; sonst Tag und
// Klassen) und ihrer Nummer darunter – so übersteht der Halt das Neuzeichnen (innerHTML).
// „Weitere zeigen“ (Attribut data-pebs-weiter am Knopf, bei Umschaltern nur im zugeklappten Zustand): gehalten wird,
// was über dem Knopf steht, nicht der Knopf oder das Nächste – neue Zeilen wachsen nach unten, die Ansicht bleibt stehen.
// Einbinden: PebsPosition.anbinden(this.shadowRoot) direkt nach attachShadow; mehrfaches Anbinden schadet nicht.
class PebsPosition {
  static anbinden(wurzel) {
    if (!wurzel || typeof MutationObserver === "undefined" || typeof wurzel.addEventListener !== "function") return null;
    let p = PebsPosition.gebunden.get(wurzel);
    if (!p) {
      try {
        p = new PebsPosition(wurzel);
      } catch (_e) {
        return null; // Tests ohne echtes DOM: ohne Halt
      }
      PebsPosition.gebunden.set(wurzel, p);
    }
    return p;
  }

  // Element ins Bild bringen, ohne zu springen: nur wenn sein Anfang nicht zu sehen ist, und nur so weit wie nötig.
  static zeigen(el, { oben = false, ganz = false, glatt = true } = {}) {
    if (!el?.isConnected || typeof el.getBoundingClientRect !== "function") return;
    for (const w of [el.shadowRoot, el.getRootNode?.()]) {
      const p = w && PebsPosition.gebunden.get(w);
      if (!p) continue;
      p.loslassen(); // die Karte will selbst dorthin – nichts mehr festhalten …
      p.frei = Date.now() + 1200; // … auch nicht beim gleich folgenden Neuzeichnen
    }
    const r = el.getBoundingClientRect();
    if (!r.height && !r.width) return;
    const kopf = PebsPosition.kopf(el);
    const hoehe = window.innerHeight || document.documentElement.clientHeight || 0;
    let dy = 0;
    if (oben || r.top < kopf) dy = r.top - kopf - 8;
    else {
      // so viel vom Anfang soll zu sehen sein: ein Drittel des Bildes – mit ganz das ganze Element, wenn es passt
      const passt = ganz && r.height <= hoehe - kopf - 16;
      const anfang = passt ? r.height : Math.min(r.height, Math.max(80, (hoehe - kopf) * 0.33));
      if (r.top + anfang > hoehe) dy = Math.min(r.top + anfang - hoehe + 8, r.top - kopf - 8);
    }
    if (Math.abs(dy) >= 1) PebsPosition.rollen(el, dy, glatt);
  }

  // Unterkante der Kopfleiste von Home Assistant (Titel und Tabs) – darunter beginnt das Sichtbare
  static kopf(start) {
    let n = start;
    for (let i = 0; i < 40 && n; i += 1) {
      const host = n.getRootNode?.()?.host;
      if (!host) break;
      if (host.localName === "hui-root") {
        const r = host.shadowRoot?.querySelector(".header")?.getBoundingClientRect();
        if (r) return r.height > 0 ? Math.max(0, r.bottom) : 0;
        break;
      }
      n = host;
    }
    try {
      const h = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--header-height"));
      return Number.isFinite(h) && h > 0 ? h : 56;
    } catch (_e) {
      return 56;
    }
  }

  // Der Bereich, in dem die Karte rollt (in Home Assistant meist die ganze Seite)
  static rollbar(start) {
    for (let n = start; n;) {
      n = n.assignedSlot || n.parentElement || n.parentNode?.host || null;
      if (!n || n === document.body || n === document.documentElement) break;
      let oy = "";
      try {
        oy = getComputedStyle(n).overflowY;
      } catch (_e) {
        oy = "";
      }
      if (["auto", "scroll", "overlay"].includes(oy) && n.scrollHeight > n.clientHeight + 1) return n;
    }
    return document.scrollingElement || document.documentElement;
  }

  // Rollen; gibt den Bereich zurück und wie weit er sich (sofort) bewegt hat
  static rollen(start, dy, glatt = false) {
    const s = PebsPosition.rollbar(start);
    const vorher = s.scrollTop;
    let ruhig = false;
    try {
      ruhig = matchMedia("(prefers-reduced-motion: reduce)").matches;
    } catch (_e) {
      ruhig = false;
    }
    try {
      s.scrollBy({ top: dy, behavior: glatt && !ruhig ? "smooth" : "instant" });
    } catch (_e) {
      s.scrollTop += dy;
    }
    return { s, bewegt: s.scrollTop - vorher };
  }

  // Merkmal eines Elements, das das Neuzeichnen übersteht (leer: keins)
  static merkmal(el) {
    if (!el || el.nodeType !== 1 || !el.attributes) return "";
    const teile = [];
    for (const a of el.attributes) {
      const stark = (a.name.startsWith("data-") && !a.name.startsWith("data-pebs")) ||
        ["id", "name", "for", "href"].includes(a.name);
      if (stark && a.value.length <= 300) teile.push(`[${a.name}="${window.CSS.escape(a.value)}"]`);
    }
    if (teile.length) return el.localName + teile.join("");
    const klassen = [...(el.classList || [])].filter((k) => !/^(auf|zu|offen|aktiv|an|aus|busy|laeuft|neu|gewaehlt|markiert)$/.test(k));
    return klassen.length ? el.localName + klassen.map((k) => `.${window.CSS.escape(k)}`).join("") : "";
  }

  static global() {
    if (PebsPosition.angemeldet) return;
    PebsPosition.angemeldet = true;
    const nutzer = () => {
      const t = Date.now();
      for (const p of PebsPosition.alle) {
        if (!p.wurzel.host?.isConnected) PebsPosition.alle.delete(p); // kommt beim nächsten Tippen wieder dazu
        p.bewegt = t;
        p.loslassen();
      }
    };
    let startY = null;
    window.addEventListener("wheel", nutzer, { passive: true, capture: true });
    window.addEventListener("touchstart", (ev) => { startY = ev.touches?.[0]?.clientY ?? null; }, { passive: true, capture: true });
    window.addEventListener("touchmove", (ev) => {
      const y = ev.touches?.[0]?.clientY;
      if (startY === null || y === undefined || Math.abs(y - startY) > 10) nutzer(); // kleines Zittern beim Tippen zählt nicht
    }, { passive: true, capture: true });
    window.addEventListener("keydown", (ev) => {
      const t = ev.composedPath?.()[0];
      if (t && (t.isContentEditable || ["input", "textarea", "select"].includes(t.localName))) return;
      if (["PageDown", "PageUp", "ArrowDown", "ArrowUp", "Home", "End", " "].includes(ev.key)) nutzer();
    }, true);
    // Ein Tipp außerhalb einer Karte (auch auf die Bildlaufleiste) beendet ihren Halt
    window.addEventListener("pointerdown", (ev) => {
      const pfad = ev.composedPath?.() || [];
      for (const p of PebsPosition.alle) if (!pfad.includes(p.wurzel)) p.loslassen();
    }, { passive: true, capture: true });
    // Tastatur auf dem Handy, Drehen, anderes Fenster: das Bild ändert sich – der Browser rollt dann selbst
    window.addEventListener("resize", nutzer, { passive: true });
    window.visualViewport?.addEventListener("resize", nutzer, { passive: true });
  }

  constructor(wurzel) {
    this.wurzel = wurzel;
    this.halt = null; // nach dem Tippen: { kette, seit, ende, max, hoehe }
    this.oben = null; // ohne Tippen: was oben im Bild ist
    this.bewegt = 0;
    this.gerollt = 0;
    this.min = null;
    this.box = null;
    this.uhr = null;
    this.bild = 0;
    this.frei = 0; // bis dahin hält der Baustein nichts fest (die Karte rollt selbst, zeigen)
    const merken = (ev) => this.tippen(ev);
    wurzel.addEventListener("pointerdown", merken, true);
    wurzel.addEventListener("click", merken, true);
    wurzel.addEventListener("change", merken, true);
    wurzel.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") merken(ev); }, true);
    PebsPosition.global();
    this.zeichnenAbfangen();
    this.beob = new MutationObserver(() => this.neu());
    this.beob.observe(wurzel, { childList: true, subtree: true });
  }

  // Zeichnet die Karte alles neu (wurzel.innerHTML = …), ist die neue ha-card einen Moment lang leer. Der Browser
  // rollte dann ganz nach oben. Deshalb vorher die Höhe festhalten; neu() gibt sie wieder frei.
  zeichnenAbfangen() {
    const art = typeof ShadowRoot === "undefined" ? null : Object.getOwnPropertyDescriptor(ShadowRoot.prototype, "innerHTML")
      || Object.getOwnPropertyDescriptor(window.Element?.prototype || {}, "innerHTML");
    if (!art?.set || !(this.wurzel instanceof ShadowRoot)) return;
    const p = this;
    Object.defineProperty(this.wurzel, "innerHTML", {
      configurable: true,
      get() { return art.get.call(this); },
      set(html) {
        const host = this.host;
        if (!p.min && host?.isConnected && host.style) {
          const h = host.getBoundingClientRect().height;
          if (h && PebsPosition.rollbar(host).scrollTop >= 1) {
            p.min = { alt: host.style.minHeight };
            host.style.minHeight = `${Math.round(h)}px`;
          }
        }
        art.set.call(this, html);
      },
    });
  }

  // Die neue ha-card, solange sie ihren Inhalt noch nicht zeigt (Lit zeichnet erst im nächsten Schritt)
  unfertig() {
    const k = this.wurzel.querySelector("ha-card");
    return k?.shadowRoot && !k.shadowRoot.querySelector("slot") ? k : null;
  }

  tippen(ev) {
    const jetzt = Date.now();
    if (ev.type !== "pointerdown" && this.halt && jetzt - this.halt.seit < 800) return; // schon gemerkt
    const host = this.wurzel.host;
    if (!host?.isConnected) return;
    const pfad = ev.composedPath?.() || [];
    const ziel = pfad.find((n) => n?.nodeType === 1 && n.getRootNode?.() === this.wurzel);
    const kette = [];
    for (let el = ziel; el && kette.length < 8; el = el.parentElement) {
      const k = this.eintrag(el);
      if (k) kette.push(k);
    }
    // Eindeutige Merkmale (data-…, id) zuerst: Klassen allein treffen nach dem Aufklappen leicht die nächste Zeile
    kette.sort((a, b) => b.sel.includes("[") - a.sel.includes("["));
    const oben = this.obenFinden();
    if (oben) kette.push(oben); // zur Not: was oben im Bild ist
    const weiter = pfad.find((n) => n?.nodeType === 1 && n.hasAttribute?.("data-pebs-weiter"));
    const fest = weiter ? this.darueber(weiter) : null;
    if (fest) kette.splice(0, kette.length, fest);
    if (!kette.length) return;
    PebsPosition.alle.add(this);
    this.anschliessen();
    this.mindestEnde();
    this.halt = { kette, seit: jetzt, ende: jetzt + PebsPosition.FENSTER, max: jetzt + PebsPosition.MAX,
      hoehe: host.getBoundingClientRect().height || 0 };
    this.wecker();
  }

  // Was über einem Knopf „Weitere zeigen“ steht (am Knopf hochsteigen, bis davor etwas mit Merkmal kommt)
  darueber(knopf) {
    for (let n = knopf; n && n.getRootNode?.() === this.wurzel; n = n.parentElement) {
      const oben = n.getBoundingClientRect().top;
      for (let v = n.previousElementSibling; v; v = v.previousElementSibling) {
        const k = v.getBoundingClientRect().bottom <= oben + 1 ? this.eintrag(v) : null;
        if (k) return { ...k, danach: null, davor: null };
      }
    }
    return null;
  }

  eintrag(el) {
    const sel = PebsPosition.merkmal(el);
    if (!sel) return null;
    const r = el.getBoundingClientRect();
    if (!r.height && !r.width) return null;
    return { sel, nr: this.nummer(el, sel), top: r.top, danach: this.nachbar(el, "nextElementSibling"),
      davor: this.nachbar(el, "previousElementSibling") };
  }

  nachbar(el, richtung) {
    let n = el[richtung];
    for (let i = 0; n && i < 6; i += 1, n = n[richtung]) {
      const sel = PebsPosition.merkmal(n);
      const r = n.getBoundingClientRect();
      if (sel && (r.height || r.width)) return { sel, nr: this.nummer(n, sel), top: r.top };
    }
    return null;
  }

  nummer(el, sel) {
    try {
      return Math.max(0, [...this.wurzel.querySelectorAll(sel)].indexOf(el));
    } catch (_e) {
      return 0;
    }
  }

  finden(sel, nr) {
    try {
      return this.wurzel.querySelectorAll(sel)[nr] || null;
    } catch (_e) {
      return null;
    }
  }

  // Nach dem Neuzeichnen (MutationObserver – noch vor dem nächsten Bild)
  neu(versuch = 0) {
    const jetzt = Date.now();
    if (this.halt && jetzt > this.halt.ende) this.loslassen(false);
    const host = this.wurzel.host;
    if (!host?.isConnected) {
      this.mindestEnde();
      return;
    }
    const karte = versuch < 5 ? this.unfertig() : null;
    if (karte) { // erst messen, wenn die ha-card fertig ist – noch vor dem nächsten Bild, notfalls im nächsten
      const weiter = () => this.neu(versuch + 1);
      if (versuch < 4) Promise.resolve(karte.updateComplete).then(weiter, weiter);
      else requestAnimationFrame(weiter);
      return;
    }
    PebsPosition.alle.add(this);
    this.anschliessen(); // ab jetzt merkt sich der Baustein beim Rollen, was oben im Bild ist
    if (jetzt < this.frei) {
      // die Karte rollt gerade selbst (zeigen) – nichts festhalten
    } else if (this.halt) {
      this.halt.ende = Math.min(this.halt.max, Math.max(this.halt.ende, jetzt + PebsPosition.NACHLAUF));
      this.mindestHalten(); // erst die Höhe halten, dann messen – sonst rollt der Browser schon nach oben
      if (this.halten(this.halt.kette, true)) this.mindestEnde();
      this.wecker();
    } else if (this.oben && jetzt - this.bewegt > 400 && jetzt - this.gerollt > 200) {
      this.halten([this.oben], false); // nicht, während die Seite noch rollt (Schwung nach dem Wischen)
    }
    if (!this.halt) this.mindestEnde();
    this.oben = this.obenFinden();
  }

  halten(kette, tipp) {
    for (const k of kette) {
      let el = this.finden(k.sel, k.nr);
      let soll = k.top;
      if (!el && k.danach) el = this.finden(k.danach.sel, k.danach.nr); // das Nächste rückt an die Stelle
      if (!el && k.davor) {
        el = this.finden(k.davor.sel, k.davor.nr);
        soll = k.davor.top;
      }
      if (!el) continue;
      const r = el.getBoundingClientRect();
      if (!r.height && !r.width) continue;
      const dy = r.top - soll;
      if (Math.abs(dy) < 1) return true;
      const { s, bewegt } = PebsPosition.rollen(this.wurzel.host, dy, false);
      if (Math.abs(bewegt) >= 1 && Math.abs(el.getBoundingClientRect().top - r.top) < 0.5) {
        // bleibt beim Rollen stehen (z. B. in einem Fenster über der Seite): zurück, das Nächste versuchen
        try {
          s.scrollBy({ top: -bewegt, behavior: "instant" });
        } catch (_e) {
          s.scrollTop -= bewegt;
        }
        continue;
      }
      return true;
    }
    return !tipp;
  }

  // Was oben im Bild ist (nur wenn die Karte oben aus dem Bild ragt)
  obenFinden() {
    const host = this.wurzel.host;
    if (!host?.isConnected || typeof this.wurzel.elementFromPoint !== "function") return null;
    const kopf = PebsPosition.kopf(host);
    const h = host.getBoundingClientRect();
    if (h.top >= kopf || h.bottom <= kopf + 20) return null;
    const x = Math.min(Math.max(h.left + h.width / 2, 1), (window.innerWidth || 1) - 1);
    let el = this.wurzel.elementFromPoint(x, kopf + 12);
    for (; el && el.getRootNode?.() === this.wurzel; el = el.parentElement) {
      const k = this.eintrag(el);
      if (k) return k;
    }
    return null;
  }

  anschliessen() {
    const s = PebsPosition.rollbar(this.wurzel.host);
    if (s === this.box) return;
    const auf = s === document.scrollingElement || s === document.documentElement ? window : s;
    if (this.box) (this.box === document.scrollingElement || this.box === document.documentElement ? window : this.box)
      .removeEventListener("scroll", this.beimRollen);
    this.beimRollen = this.beimRollen || (() => {
      this.gerollt = Date.now();
      if (this.bild) return;
      this.bild = requestAnimationFrame(() => {
        this.bild = 0;
        if (!this.halt) this.oben = this.obenFinden();
      });
    });
    auf.addEventListener("scroll", this.beimRollen, { passive: true });
    this.box = s;
  }

  mindestHalten() {
    const host = this.wurzel.host;
    if (this.min || !host?.style || !this.halt?.hoehe) return;
    this.min = { alt: host.style.minHeight };
    host.style.minHeight = `${Math.round(this.halt.hoehe)}px`;
  }

  mindestEnde() {
    const host = this.wurzel.host;
    if (!this.min) return;
    if (host?.style) host.style.minHeight = this.min.alt;
    this.min = null;
  }

  wecker() {
    clearTimeout(this.uhr);
    const h = this.halt;
    if (!h) return;
    this.uhr = setTimeout(() => {
      if (this.halt === h && Date.now() >= h.ende) this.loslassen();
      else if (this.halt === h) this.wecker();
    }, Math.max(50, h.ende - Date.now() + 20));
  }

  loslassen(freigeben = true) {
    this.halt = null;
    clearTimeout(this.uhr);
    if (freigeben) this.mindestEnde();
  }
}
PebsPosition.gebunden = new WeakMap();
PebsPosition.alle = new Set();
PebsPosition.angemeldet = false;
PebsPosition.FENSTER = 2500; // so lange nach dem Tippen hält der Baustein fest …
PebsPosition.NACHLAUF = 1500; // … und nach jedem Neuzeichnen noch so lange (die Antwort des Diensts kommt später) …
PebsPosition.MAX = 10000; // … höchstens aber so lange

// ------------------------------------------------------------------ Markieren und kopieren (gleich in allen peBs-Karten)
// Home Assistant sperrt im Dashboard das Markieren (hui-root: user-select:none). Der Baustein macht Texte und Zahlen der
// Karte wieder markierbar (am Handy lange drücken, am Rechner ziehen oder doppelklicken); Knöpfe, Reiter und Schalter
// bleiben ausgenommen. Solange etwas markiert oder ein Zettel offen ist, hält halten() das Neuzeichnen an und holt es
// danach nach. Der Klick am Ende einer Markierung löst nichts aus. In Diagrammen öffnet ein Tipp auf einen Teil mit
// data-tip (HTML) oder SVG-<title> einen Zettel mit den Werten: Er bleibt stehen, bis woanders getippt wird, lässt sich
// markieren und kopiert mit „Kopieren“ alles. zeigen(html|{text}, ereignis, element[, behaelter]) öffnet ihn auch für eigene Tooltips.
// Optionen: nurIn = nur diese Teile markierbar, tips = eigene Tooltips der Karte (bei offenem Zettel ausgeblendet),
// aktionen = weitere Teile, die selbst etwas tun (dort kein Zettel), titel = auch der Hinweistext (title) von HTML-Teilen.
class PebsMarkieren {
  constructor(wurzel, optionen = {}) {
    this.wurzel = wurzel;
    this.opt = optionen;
    this.wartet = new Map(); // aufgeschobenes Neuzeichnen, je Aufruf nur das letzte
    this.zettelEl = null;
    this.tippsBlatt = null;
    try {
      const blatt = new CSSStyleSheet();
      blatt.replaceSync(PebsMarkieren.stil(optionen));
      const neu = [blatt];
      if (optionen.tips) {
        this.tippsBlatt = new CSSStyleSheet();
        this.tippsBlatt.replaceSync(`${optionen.tips} { visibility:hidden !important; }`);
        this.tippsBlatt.disabled = true;
        neu.push(this.tippsBlatt);
      }
      wurzel.adoptedStyleSheets = [...(wurzel.adoptedStyleSheets || []), ...neu];
    } catch (e) {
      /* ältere Browser: ohne eigenen Stil */
    }
    if (!wurzel || typeof wurzel.addEventListener !== "function") return; // ohne echtes DOM (Tests)
    wurzel.addEventListener("pointerdown", (e) => this._runter(e), true);
    wurzel.addEventListener("click", (e) => this._klickVorher(e), true);
    wurzel.addEventListener("click", (e) => this._klickNachher(e));
    PebsMarkieren.global();
  }

  static stil(o) {
    return `${o.nurIn || ":host"} { -webkit-user-select:text; user-select:text; -webkit-touch-callout:default; }
    ${PebsMarkieren.NICHT_MARKIERBAR} { -webkit-user-select:none; user-select:none; }
    input, textarea, [contenteditable]:not([contenteditable="false"]) { -webkit-user-select:text; user-select:text; }
    .pebs-mk-zettel { position:absolute; z-index:30; box-sizing:border-box; min-width:130px; max-width:min(300px, calc(100% - 8px));
      padding:8px 10px 6px; border-radius:10px; border:1px solid var(--divider-color, #ddd); text-align:left; white-space:normal;
      background:var(--card-background-color, var(--ha-card-background, #fff)); color:var(--primary-text-color, #212121);
      box-shadow:0 4px 14px rgba(0,0,0,.22); font-size:.82rem; line-height:1.4; font-weight:normal; letter-spacing:normal;
      -webkit-user-select:text; user-select:text; pointer-events:auto; cursor:auto; }
    .pebs-mk-inhalt { overflow-wrap:anywhere; }
    .pebs-mk-inhalt.pebs-mk-text { white-space:pre-line; }
    .pebs-mk-leiste { display:flex; justify-content:flex-end; gap:6px; margin-top:6px; }
    .pebs-mk-zettel button { all:unset; display:inline-flex; align-items:center; box-sizing:border-box; padding:3px 10px; min-height:26px;
      border-radius:13px; border:1px solid var(--divider-color, #ddd); font:inherit; font-size:.78rem; line-height:1.2;
      color:var(--primary-color, #03a9f4); background:transparent; cursor:pointer; -webkit-user-select:none; user-select:none; }
    .pebs-mk-zettel button:focus-visible { outline:2px solid var(--primary-color, #03a9f4); outline-offset:1px; }
    .pebs-mk-zettel button.pebs-mk-zu { color:var(--secondary-text-color, #727272); }`;
  }

  // Markierter Text in dieser Karte?
  markiert() {
    let s = null;
    try {
      s = this.wurzel.getSelection ? this.wurzel.getSelection() : document.getSelection();
    } catch (e) {
      s = null;
    }
    if (!s || s.isCollapsed || !s.rangeCount || !String(s).trim()) return false;
    const drin = (n) => !!n && (n === this.wurzel.host || this.wurzel.contains(n));
    if (drin(s.anchorNode) || drin(s.focusNode)) return true;
    try {
      const r = s.getComposedRanges ? s.getComposedRanges({ shadowRoots: [this.wurzel] })[0] : null;
      return !!r && (drin(r.startContainer) || drin(r.endContainer));
    } catch (e) {
      return false;
    }
  }

  belegt() {
    if (this.zettelEl && !this.zettelEl.isConnected) this.zettelZu(false);
    return !!this.zettelEl || this.markiert();
  }

  // Am Anfang des Neuzeichnens: if (this._mk.halten(() => this._render())) return; – später kommt jeder Aufruf einmal dran
  halten(weiter) {
    if (!this.belegt()) return false;
    const k = String(weiter);
    this.wartet.delete(k);
    this.wartet.set(k, weiter);
    PebsMarkieren.wartende.add(this);
    return true;
  }

  nachholen() {
    if (PebsMarkieren.unten || this.belegt()) return;
    PebsMarkieren.wartende.delete(this);
    const alle = [...this.wartet.values()];
    this.wartet.clear();
    alle.forEach((f) => {
      try {
        f();
      } catch (e) {
        console.error(e);
      }
    });
  }

  // Knopf antippen beendet die Markierung, damit er wirkt; in Text tippen erledigt der Browser selbst
  _runter(e) {
    if (e.button || !this.markiert()) return;
    let weg = !!this.opt.nurIn;
    for (const el of e.composedPath()) {
      if (el === this.wurzel) break;
      if (!el || el.nodeType !== 1) continue;
      if (el.matches(PebsMarkieren.STEUERUNG)) {
        weg = true;
        break;
      }
      const st = getComputedStyle(el);
      const us = st.userSelect || st.webkitUserSelect;
      if (us && us !== "auto") {
        weg = us === "none";
        break;
      }
    }
    if (weg) {
      try {
        document.getSelection().removeAllRanges();
      } catch (e2) {
        /* nichts */
      }
    }
  }

  // Ende einer Markierung (ziehen, doppelt oder dreifach klicken): nicht auf- und zuklappen oder auswählen
  _klickVorher(e) {
    if (e.button || !this.markiert()) return;
    let zusammenfassung = false;
    for (const el of e.composedPath()) {
      if (el === this.wurzel) break;
      if (!el || el.nodeType !== 1) continue;
      if (el.matches(PebsMarkieren.STEUERUNG)) return;
      if (el.localName === "summary") zusammenfassung = true;
    }
    e.stopImmediatePropagation();
    e.stopPropagation();
    if (zusammenfassung) e.preventDefault();
  }

  _klickNachher(e) {
    if (e.button || this.markiert()) return;
    let quelle = null;
    for (const el of e.composedPath()) {
      if (el === this.wurzel) break;
      if (!el || el.nodeType !== 1) continue;
      if (el.classList.contains("pebs-mk-zettel") || el.matches(PebsMarkieren.AKTION)) return;
      if (this.opt.aktionen && el.matches(this.opt.aktionen)) return;
      if (!quelle) quelle = PebsMarkieren.quelle(el, this.opt.titel);
    }
    if (!quelle) return;
    // erst nach den Klick-Handlern der Karte: zeichnet sie dabei neu, war es eine Aktion – dann kein Zettel
    const pfad = e.composedPath();
    const ort = { clientX: e.clientX, clientY: e.clientY, composedPath: () => pfad };
    setTimeout(() => {
      if (quelle.el.isConnected && !this.markiert()) {
        this.zeigen(quelle.html != null ? quelle.html : { text: quelle.text }, ort, quelle.el);
      }
    }, 0);
  }

  static quelle(el, mitTitel) {
    const tip = el.getAttribute("data-tip");
    if (tip && tip.trim()) return { el, html: tip };
    if (typeof SVGElement !== "undefined" && el instanceof SVGElement) {
      const t = [...el.children].find((k) => k.localName === "title");
      const text = t ? t.textContent.trim() : "";
      if (text) return { el, text };
    }
    const titel = mitTitel ? (el.getAttribute("title") || "").trim() : "";
    return titel ? { el, text: titel } : null;
  }

  // Zettel mit den Werten (html: Text mit HTML der Karte, sonst { text }); behaelter: wohin (auch die Wurzel selbst)
  zeigen(inhaltWert, ereignis, el, behaelter) {
    this.zettelZu(false);
    const pfad = ereignis && ereignis.composedPath ? ereignis.composedPath() : [];
    // Kind ohne eigenes Schatten-DOM (dort würde der Zettel nicht gezeigt), sonst die Wurzel selbst
    const ohne = (x) => x && x.nodeType === 1 && !x.shadowRoot && !/^(style|link|script|template)$/.test(x.localName);
    behaelter = behaelter
      || pfad.find((x) => x && x.localName === "ha-card" && this.wurzel.contains(x))
      || (el && el.closest && el.closest("ha-card"))
      || this.wurzel.querySelector("ha-card")
      || [...this.wurzel.children].find(ohne)
      || this.wurzel;
    const mass = behaelter.host || behaelter; // an der Wurzel selbst: an der Karte messen
    const z = document.createElement("div");
    z.className = "pebs-mk-zettel";
    z.setAttribute("role", "dialog");
    z.setAttribute("aria-label", "Werte");
    z.innerHTML = '<div class="pebs-mk-inhalt"></div><div class="pebs-mk-leiste">'
      + '<button type="button" class="pebs-mk-kopieren">Kopieren</button>'
      + '<button type="button" class="pebs-mk-zu" title="Schließen" aria-label="Schließen">✕</button></div>';
    const inhalt = z.firstElementChild;
    if (typeof inhaltWert === "string") inhalt.innerHTML = inhaltWert;
    else {
      inhalt.textContent = (inhaltWert && inhaltWert.text) || "";
      inhalt.classList.add("pebs-mk-text");
    }
    z.querySelector(".pebs-mk-kopieren").addEventListener("click", async (ev) => {
      ev.stopPropagation();
      const k = ev.currentTarget;
      const ok = await PebsMarkieren.kopieren(inhalt.innerText.trim());
      k.textContent = ok ? "✓ Kopiert" : "✗ Nicht kopiert";
      clearTimeout(k._uhr);
      k._uhr = setTimeout(() => { k.textContent = "Kopieren"; }, 1800);
    });
    z.querySelector(".pebs-mk-zu").addEventListener("click", (ev) => {
      ev.stopPropagation();
      this.zettelZu();
    });
    if (getComputedStyle(mass).position === "static") mass.style.position = "relative";
    behaelter.appendChild(z);
    this.zettelEl = z;
    PebsMarkieren.offen.add(this);
    if (this.tippsBlatt) this.tippsBlatt.disabled = false;
    this._legen(z, mass, ereignis, el);
  }

  _legen(z, b, e, el) {
    const er = el && el.getBoundingClientRect ? el.getBoundingClientRect() : b.getBoundingClientRect();
    const x = e && e.clientX ? e.clientX : er.left + er.width / 2;
    const y = e && e.clientY ? e.clientY : er.top + er.height / 2;
    const br = b.getBoundingClientRect();
    const ox = br.left + b.clientLeft;
    const oy = br.top + b.clientTop;
    const zb = z.offsetWidth;
    const zh = z.offsetHeight;
    const bb = b.clientWidth;
    const bh = b.clientHeight;
    const links = Math.max(4, Math.min(x - ox - zb / 2, bb - zb - 4));
    let oben = y - oy + 16;
    if (oben + zh > bh - 4 && y - oy - zh - 16 >= 4) oben = y - oy - zh - 16;
    const st = getComputedStyle(b);
    const schneidet = st.overflowX !== "visible" || st.overflowY !== "visible";
    if (schneidet && (oben + zh > bh - 2 || oben < 2 || zb > bb - 8)) {
      // Karte zu klein und schneidet ab: über allem am Bildschirm festmachen
      z.style.position = "fixed";
      const fl = Math.max(4, Math.min(x - zb / 2, window.innerWidth - zb - 4));
      const fo = y + 16 + zh > window.innerHeight - 4 ? Math.max(4, y - zh - 16) : y + 16;
      z.style.left = `${fl}px`;
      z.style.top = `${fo}px`;
      const ist = z.getBoundingClientRect(); // ein Vorfahr mit transform verschiebt „fixed“ – ausgleichen
      z.style.left = `${2 * fl - ist.left}px`;
      z.style.top = `${2 * fo - ist.top}px`;
      return;
    }
    z.style.left = `${links}px`;
    z.style.top = `${oben}px`;
  }

  zettelZu(nachholen = true) {
    if (this.zettelEl) this.zettelEl.remove();
    this.zettelEl = null;
    PebsMarkieren.offen.delete(this);
    if (this.tippsBlatt) this.tippsBlatt.disabled = true;
    if (nachholen) PebsMarkieren.spaeter();
  }

  static async kopieren(text) {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch (e) {
      /* weiter mit dem alten Weg */
    }
    const feld = document.createElement("textarea");
    feld.value = text;
    feld.setAttribute("readonly", "");
    feld.style.cssText = "position:fixed;top:0;left:0;width:1px;height:1px;opacity:0;";
    document.body.appendChild(feld);
    feld.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch (e) {
      ok = false;
    }
    feld.remove();
    return ok;
  }

  static spaeter(ms = 150) {
    clearTimeout(PebsMarkieren.uhr);
    PebsMarkieren.uhr = setTimeout(() => [...PebsMarkieren.wartende].forEach((m) => m.nachholen()), ms);
  }

  static global() {
    if (PebsMarkieren.bereit || typeof document === "undefined" || typeof document.addEventListener !== "function") return;
    PebsMarkieren.bereit = true;
    document.addEventListener("selectionchange", () => PebsMarkieren.spaeter());
    window.addEventListener("pointerdown", (e) => {
      PebsMarkieren.unten = true;
      const pfad = e.composedPath();
      [...PebsMarkieren.offen].forEach((m) => {
        if (!pfad.includes(m.zettelEl)) m.zettelZu();
      });
      // Tipp außerhalb einer wartenden Karte beendet deren Markierung – wo nichts markierbar ist, hebt der Browser
      // sie sonst nicht auf und die Karte bliebe angehalten
      if (!e.button) {
        [...PebsMarkieren.wartende].forEach((m) => {
          if (!pfad.includes(m.wurzel.host) && m.markiert()) {
            try {
              document.getSelection().removeAllRanges();
            } catch (e2) {
              /* nichts */
            }
          }
        });
      }
    }, true);
    const hoch = () => {
      PebsMarkieren.unten = false;
      PebsMarkieren.spaeter(300);
    };
    window.addEventListener("pointerup", hoch, true);
    window.addEventListener("pointercancel", hoch, true);
    window.addEventListener("keydown", (e) => {
      if (e.key === "Escape") [...PebsMarkieren.offen].forEach((m) => m.zettelZu());
    }, true);
  }
}
PebsMarkieren.wartende = new Set();
PebsMarkieren.offen = new Set();
PebsMarkieren.unten = false;
PebsMarkieren.LEER = { halten: () => false, zeigen() {}, zettelZu() {}, markiert: () => false };
PebsMarkieren.STEUERUNG = "button, a[href], input, select, textarea, label, option, [role=tab], [role=link], [role=menuitem], "
  + "[role=option], [role=checkbox], [role=switch], [role=slider], [contenteditable]:not([contenteditable=false]), ha-icon-button, "
  + "ha-button, mwc-button, ha-switch, ha-checkbox, ha-radio, ha-select, ha-textfield, ha-slider, ha-formfield";
PebsMarkieren.AKTION = `${PebsMarkieren.STEUERUNG}, summary, [role=button], [data-aktion], [data-action], [data-a], [data-tab], [data-pick], [onclick]`;
PebsMarkieren.NICHT_MARKIERBAR = "button, label, select, option, [role=tab], [role=switch], [role=checkbox], [draggable=true], "
  + "ha-icon, ha-svg-icon, ha-state-icon, ha-icon-button, ha-button, mwc-button, ha-switch, ha-checkbox, ha-radio, ha-slider, ha-select";
// ------------------------------------------------------------------ Ende „Markieren und kopieren“

// ------------------------------------------------------------------ Auf- und Zuklappen (gleich in allen peBs-Karten)
// Jeder aufklappbare Bereich (<details>) zeigt rechts in seiner Überschrift einen Doppelpfeil als Markierung: nach unten =
// lässt sich aufklappen, nach oben = ist offen. Die ganze Zeile der Überschrift reagiert auf Tipp und Klick, ein Tipp auf
// eine offene Überschrift klappt den Bereich wieder zu. Ist ein Bereich offen, steht an seinem Ende die Zeile „Zuklappen“
// mit Doppelpfeil nach oben – auch sie reagiert auf ganzer Breite. Danach rollt die Überschrift wieder ins Bild, falls sie
// nach oben hinausgeschoben war. Am Aufbau der Karte ändert sich nichts: Pfeil und Zeile unten sind reine Gestaltung
// (::after), der Tipp auf die Zeile unten wird an der Wurzel abgefangen; die Karte erfährt das Zuklappen wie gewohnt über
// „toggle“. Ausnehmen: <details data-pebs-klapp="aus"> (z. B. Menüs, die nur wie ein Aufklapp-Bereich gebaut sind).
// Bereiche mit eigenem Verfahren (die Karte merkt sich selbst, was offen ist, und zeichnet neu; ab 02.01.2027): In die Zeile
// oben kommt ${PebsKlappen.kopf(offen)} – Doppelpfeil rechts, mit kopf(offen, true) steht davor „aufklappen“ bzw.
// „zuklappen“, mit kopf(offen, false, true) sitzt der Pfeil oben (der aufgeklappte Inhalt steckt in derselben Zeile). Ans
// Ende des offenen Bereichs kommt ${PebsKlappen.fuss(`data-aktion="…"`)} mit genau den data-Angaben der Zeile oben: eine
// Zeile über die ganze Breite, die dasselbe auslöst; danach rollt die Zeile oben wieder ins Bild. Ein kleiner Knopf oder Link,
// der darunter etwas aufklappt, bekommt ${PebsKlappen.kopfKlein(offen)}: kleiner Doppelpfeil hinter dem Text.
// Einbinden: PebsKlappen.anbinden(shadowRoot) – auch für Fenster mit eigener Wurzel; mehrfaches Anbinden schadet nicht.
class PebsKlappen {
  static anbinden(wurzel) {
    if (!wurzel) return null;
    let k = PebsKlappen.gebunden.get(wurzel);
    if (!k) {
      k = new PebsKlappen(wurzel);
      PebsKlappen.gebunden.set(wurzel, k);
    }
    return k;
  }

  constructor(wurzel) {
    this.wurzel = wurzel;
    try {
      const blatt = new CSSStyleSheet();
      blatt.replaceSync(PebsKlappen.stil());
      wurzel.adoptedStyleSheets = [...(wurzel.adoptedStyleSheets || []), blatt];
    } catch (e) {
      return; // ältere Browser oder Tests ohne echtes DOM: ohne Pfeil und ohne Zeile unten
    }
    if (typeof wurzel.addEventListener !== "function") return;
    wurzel.addEventListener("click", (e) => this.klick(e));
    wurzel.addEventListener("click", (e) => this.fussKlick(e), true);
    wurzel.addEventListener("keydown", (e) => {
      if (e.defaultPrevented || (e.key !== "Enter" && e.key !== " ") || !e.target?.classList?.contains("pebs-klapp-fuss")) return;
      e.preventDefault();
      e.target.click();
    });
  }

  // Angaben für die Zeile oben eines Bereichs mit eigenem Verfahren
  static kopf(auf, wort = false, innen = false) {
    return ` data-pebs-kopf="${auf ? "auf" : "zu"}"${wort ? " data-pebs-wort" : ""}${innen ? " data-pebs-innen" : ""}`;
  }

  // kleiner Doppelpfeil hinter einem Knopf oder Link, der darunter etwas aufklappt
  static kopfKlein(auf) {
    return ` data-pebs-auf="${auf ? "auf" : "zu"}"`;
  }

  // Zeile „Zuklappen“ unten; angaben = dieselben data-Angaben wie in der Zeile oben
  static fuss(angaben, text = "Zuklappen") {
    return `<div class="pebs-klapp-fuss" role="button" tabindex="0" ${angaben}>${text}</div>`;
  }

  // Tipp auf „Zuklappen“ unten: Die Karte klappt selbst zu (gleiche data-Angaben) – hier rollt nur die Zeile oben ins Bild
  fussKlick(e) {
    const f = e.target?.closest?.(".pebs-klapp-fuss");
    if (!f || typeof requestAnimationFrame !== "function") return;
    const daten = [...f.attributes].filter((a) => a.name.startsWith("data-") && !/^data-pebs-(kopf|auf|wort|innen|weiter)$/.test(a.name));
    if (!daten.length) return;
    const passt = (el) => daten.every((a) => el.getAttribute(a.name) === a.value);
    const wahl = daten.map((a) => `[${a.name}]`).join("");
    const zeigen = (rest) => {
      const kopf = [...this.wurzel.querySelectorAll(`[data-pebs-kopf]${wahl}, [data-pebs-auf]${wahl}`)].find(passt);
      if (kopf && (kopf.getAttribute("data-pebs-kopf") || kopf.getAttribute("data-pebs-auf")) === "zu") {
        if (typeof PebsPosition !== "undefined" && PebsPosition.zeigen) return PebsPosition.zeigen(kopf);
        const r = kopf.getBoundingClientRect();
        const hoehe = window.innerHeight || document.documentElement.clientHeight;
        if (r.top < 64 || r.top > hoehe - 40) kopf.scrollIntoView({ block: "center", behavior: "auto" });
      } else if (rest) setTimeout(() => zeigen(rest - 1), 120);
    };
    requestAnimationFrame(() => requestAnimationFrame(() => zeigen(5)));
  }

  // Ein Klick, der den Bereich selbst trifft (nicht seinen Inhalt), und zwar in der Zeile ganz unten
  klick(e) {
    const d = e.target;
    if (!d || d.localName !== "details" || !d.open || d.getAttribute("data-pebs-klapp") === "aus") return;
    if (!PebsKlappen.inZeileUnten(d, e.clientY)) return;
    e.preventDefault();
    d.open = false;
    const kopf = d.querySelector(":scope > summary") || d;
    const zeigen = () => {
      const r = kopf.getBoundingClientRect();
      const hoehe = window.innerHeight || document.documentElement.clientHeight;
      if (r.top < 64 || r.bottom > hoehe) kopf.scrollIntoView({ block: "center", behavior: "auto" });
    };
    if (typeof requestAnimationFrame === "function") requestAnimationFrame(zeigen);
    else zeigen();
  }

  static inZeileUnten(d, y) {
    const r = d.getBoundingClientRect();
    let hoehe = 40, rand = 0;
    try {
      const zeile = getComputedStyle(d, "::after"), eigen = getComputedStyle(d);
      const px = (v) => parseFloat(v) || 0;
      hoehe = (px(zeile.height) || 20) + px(zeile.paddingTop) + px(zeile.paddingBottom) + px(zeile.borderTopWidth);
      rand = px(eigen.paddingBottom) + px(eigen.borderBottomWidth);
    } catch (e) {
      /* dann mit den üblichen Maßen */
    }
    return y >= r.bottom - rand - hoehe - 1 && y <= r.bottom;
  }

  static pfeil(pfad) {
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#8a8a8a" d="${pfad}"/></svg>`;
    return `url("data:image/svg+xml,${encodeURIComponent(svg)}")`;
  }

  static stil() {
    const K = `details:not([data-pebs-klapp="aus"])`;
    const runter = PebsKlappen.pfeil("M16.59,5.59L18,7L12,13L6,7L7.41,5.59L12,10.17L16.59,5.59M16.59,11.59L18,13L12,19L6,13L7.41,11.59L12,16.17L16.59,11.59Z");
    const hoch = PebsKlappen.pfeil("M7.41,18.41L6,17L12,11L18,17L16.59,18.41L12,13.83L7.41,18.41M7.41,12.41L6,11L12,5L18,11L16.59,12.41L12,7.83L7.41,12.41Z");
    return `
      ${K} > summary { cursor: pointer; list-style: none; position: relative; box-sizing: border-box; padding-right: 30px;
        min-height: 28px; -webkit-tap-highlight-color: transparent; }
      ${K} > summary::-webkit-details-marker { display: none; }
      ${K} > summary::marker { content: ""; }
      ${K} > summary::after { content: ""; position: absolute; right: 4px; top: 50%; width: 22px; height: 22px;
        margin: -11px 0 0; padding: 0; border: 0; transform: none; background: ${runter} center / 22px 22px no-repeat; }
      ${K}[open] > summary::after { background-image: ${hoch}; }
      ${K}[open]::after { content: "Zuklappen"; display: block; box-sizing: content-box; height: 20px; line-height: 20px;
        margin: 8px 0 0; padding: 10px 30px 10px 4px; border-top: 1px solid var(--divider-color, rgba(127, 127, 127, 0.3));
        color: var(--secondary-text-color, #727272); font-size: 13px; font-weight: 400; text-align: left; cursor: pointer;
        background: ${hoch} right 4px center / 22px 22px no-repeat; -webkit-tap-highlight-color: transparent; }
      [data-pebs-kopf] { position: relative; box-sizing: border-box; cursor: pointer; padding-right: 34px !important;
        -webkit-tap-highlight-color: transparent; }
      [data-pebs-kopf][data-pebs-innen] { padding-right: 0 !important; }
      [data-pebs-kopf]::after { content: ""; position: absolute; right: 6px; top: 50%; width: 22px; height: 22px; margin: -11px 0 0;
        padding: 0; border: 0; transform: none; background: #8a8a8a; pointer-events: none;
        -webkit-mask: ${runter} center / 22px 22px no-repeat; mask: ${runter} center / 22px 22px no-repeat; }
      [data-pebs-kopf="auf"]::after { -webkit-mask-image: ${hoch}; mask-image: ${hoch}; }
      [data-pebs-kopf][data-pebs-innen]::after { top: 10px; margin: 0; }
      [data-pebs-kopf][data-pebs-wort] { padding-right: 112px !important; }
      [data-pebs-kopf][data-pebs-wort]::before { content: "aufklappen"; position: absolute; right: 31px; top: 50%; height: 20px;
        margin: -10px 0 0; line-height: 20px; font-size: 12px; font-weight: 600; color: var(--primary-color, #03a9f4);
        white-space: nowrap; pointer-events: none; }
      [data-pebs-kopf="auf"][data-pebs-wort]::before { content: "zuklappen"; }
      [data-pebs-kopf][data-pebs-wort]::after { background: var(--primary-color, #03a9f4); }
      [data-pebs-auf]::after { content: ""; display: inline-block; flex: none; width: 16px; height: 16px; margin: 0 -2px 0 4px; padding: 0;
        border: 0; vertical-align: -3px; background: currentColor; -webkit-mask: ${runter} center / 16px 16px no-repeat;
        mask: ${runter} center / 16px 16px no-repeat; }
      [data-pebs-auf="auf"]::after { -webkit-mask-image: ${hoch}; mask-image: ${hoch}; }
      :is(.kpi, .kachel)[data-pebs-auf] { position: relative; }
      :is(.kpi, .kachel)[data-pebs-auf]::after { position: absolute; top: 7px; right: 8px; margin: 0; background: #8a8a8a; }
      .pebs-klapp-fuss { display: block; box-sizing: border-box; width: 100%; margin: 8px 0 2px; padding: 8px 34px 8px 10px;
        min-height: 36px; line-height: 20px; border: 0; border-radius: 8px; font-size: 13px; font-weight: 600; text-align: left;
        color: var(--secondary-text-color, #727272); cursor: pointer; user-select: none; -webkit-user-select: none;
        background: ${hoch} right 6px center / 22px 22px no-repeat rgba(127, 127, 127, 0.14);
        -webkit-tap-highlight-color: transparent; }
      @media (max-width: 480px) {
        [data-pebs-kopf][data-pebs-wort] { padding-right: 34px !important; }
        [data-pebs-kopf][data-pebs-wort]::before { display: none; }
      }
    `;
  }
}
PebsKlappen.gebunden = new WeakMap();
// ------------------------------------------------------------------ Ende „Auf- und Zuklappen“

// ------------------------------------------------------------------ Fragezeichen und Zahnrad (gleich in allen peBs-Karten)
// Über der Karte steht rechts außen eine schmale Zeile mit zwei Zeichen: Fragezeichen = Erklärungen (grün umrandet),
// Zahnrad = Einstellungen (blau umrandet). Nur die Zeichen öffnen (nicht die Zeile, kein Pfeil nach unten); der Bereich
// geht direkt darunter auf und schiebt die Karte nach unten. Oben und unten hat er je eine Zeile in der Rahmenfarbe mit
// Pfeil nach oben, die auf ganzer Breite schließt. Die Erklärungen sind nach Abschnitten gegliedert (Balken über die
// ganze Breite): „Zu den Einstellungen“ (nur solange sie offen sind), „Zum Reiter …“ (nur der gerade offene), „Allgemein“.
// Muster: peBs FRITZ!Box-Infos 1.14.0 (Wünsche des Nutzers vom 30.12.2026); Stand des Bausteins: 30.12.2026.
//
// Einbinden (Karten, die alles neu zeichnen – shadowRoot.innerHTML = …):
//   direkt nach dem Zeichnen, vor dem Anbinden der Klicks:
//     PebsLeiste.zeichnen(this, { hilfe: () => [[titel, html], …], einst: () => html, geaendert: bool, neu: () => this._render() });
//   hilfe  – Abschnitte der Erklärungen; leere fallen weg. Fehlt hilfe, gibt es kein Fragezeichen.
//   einst  – eigene Einstellungen der Karte als HTML (wird in den blauen Bereich gesetzt). Fehlt einst, zeigt die Karte
//            das Zahnrad nur, wenn „peBs Menü-Zahlen“ Schalter für sie hat (es fragt dann pebsEinstellungenPlatz() ab).
//   einstHilfe – Erklärung zu den Einstellungen (HTML), steht bei offenen Einstellungen als erster Abschnitt.
//   geaendert – oranger Punkt am Zahnrad (nicht gespeicherte Änderungen).
//   schonen – true: Erklärungen und Einstellungen nur bei Änderung neu setzen, die Einstellungen nie, während darin
//            getippt wird (für Karten, die nur Teile neu zeichnen und ihre Klicks an der Wurzel abfangen).
//   neu    – zeichnet die Karte neu, wenn ein Bereich auf- oder zugeht. Fehlt neu (Karten, die ihr Gerüst nur einmal bauen),
//            zeichnet nur der Baustein seine Zeile und Bereiche neu.
//   In der Karte außerdem: pebsEinstellungenPlatz() { return PebsLeiste.platz(this); }
// Der Baustein hält seine Zeile und die beiden Bereiche in einem eigenen Knoten und setzt ihn nach jedem Zeichnen wieder
// an den Anfang – so überleben die Schalter von „peBs Menü-Zahlen“ das Neuzeichnen. Offen/zu merkt er sich selbst:
// PebsLeiste.offen(karte, "einst" | "hilfe") und PebsLeiste.oeffnen(karte, name, auf = true, zeichnen = true).
class PebsLeiste {
  static stand(karte) {
    return (karte._pl ||= { hilfe: false, einst: false, mz: 0, knoten: null, opt: {}, gebunden: false });
  }

  static offen(karte, name) { return !!PebsLeiste.stand(karte)[name === "hilfe" ? "hilfe" : "einst"]; }

  static oeffnen(karte, name, auf = true, zeichnen = true) {
    const p = PebsLeiste.stand(karte), n = name === "hilfe" ? "hilfe" : "einst";
    if (p[n] === !!auf) return;
    p[n] = !!auf;
    if (!zeichnen) return;
    if (typeof p.opt.neu === "function") p.opt.neu(); else PebsLeiste.zeichnen(karte, p.opt); // ohne „neu“ zeichnet nur der Baustein neu
  }

  // Für „peBs Menü-Zahlen“ (ab 2.14.0): Platz für seine Schalter, solange die Einstellungen offen sind
  static platz(karte) {
    const p = PebsLeiste.stand(karte), neu = !PebsLeiste.mzDa(p);
    p.mz = Date.now();
    if (neu && p.knoten) PebsLeiste.leiste(karte); // jetzt ist bekannt, dass es Schalter gibt: Zahnrad zeigen
    return p.einst && p.knoten ? p.knoten.querySelector("#pl-mz") : null;
  }

  static mzDa(p) { return Date.now() - p.mz < 20000; }

  static esc(s) { return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }

  static bauen(karte) {
    const p = PebsLeiste.stand(karte);
    if (p.knoten) return p.knoten;
    const k = p.knoten = document.createElement("div");
    k.id = "pl";
    const zu = (name, icon, text) => `<div id="pl-${name}" class="pl pl-${name}" hidden><button type="button" class="pl-zu" data-pl="${name}-zu" title="${text} schließen"><ha-icon icon="${icon}"></ha-icon><span>${text}</span><i class="pl-version"></i><b>▴</b></button><div id="pl-${name}-inhalt" class="pl-inhalt"></div>${name === "einst" ? `<div id="pl-mz" class="pl-inhalt pl-mz"></div>` : ""}<button type="button" class="pl-zu unten" data-pl="${name}-zu" data-unten="1" title="${text} schließen"><b>▴</b>${text} schließen</button></div>`;
    k.innerHTML = `<style>${PebsLeiste.stil()}</style><div id="pl-leiste"></div>${zu("hilfe", "mdi:help-circle-outline", "Erklärungen")}${zu("einst", "mdi:cog-outline", "Einstellungen")}`;
    return k;
  }

  static binden(karte) {
    const p = PebsLeiste.stand(karte), w = karte.shadowRoot;
    if (p.gebunden || !w || typeof w.addEventListener !== "function") return;
    p.gebunden = true;
    w.addEventListener("click", (ev) => {
      const el = (ev.composedPath?.() || []).find((x) => x?.dataset?.pl);
      if (!el || !p.knoten?.contains(el)) return;
      ev.stopPropagation();
      const a = el.dataset.pl;
      if (a === "hilfe") PebsLeiste.oeffnen(karte, "hilfe", !p.hilfe);
      else if (a === "einst") PebsLeiste.oeffnen(karte, "einst", !p.einst);
      else if (a === "hilfe-zu" || a === "einst-zu") {
        PebsLeiste.oeffnen(karte, a.startsWith("hilfe") ? "hilfe" : "einst", false);
        // unten geschlossen: die Zeile mit den Zeichen wieder ins Bild holen (nur so weit wie nötig)
        if (el.dataset.unten) {
          const z = p.knoten.querySelector("#pl-leiste");
          if (typeof PebsPosition !== "undefined" && PebsPosition.zeigen) PebsPosition.zeigen(z);
        }
      }
    }, true);
  }

  static leiste(karte) {
    const p = PebsLeiste.stand(karte), o = p.opt, ziel = p.knoten.querySelector("#pl-leiste");
    const mitHilfe = typeof o.hilfe === "function", mitEinst = typeof o.einst === "function" || PebsLeiste.mzDa(p);
    if (!mitEinst && p.einst) p.einst = false;
    const html = !mitHilfe && !mitEinst ? "" : `<div class="pl-leiste">${mitHilfe ? `<button type="button" class="pl-knopf pl-k-hilfe${p.hilfe ? " an" : ""}" data-pl="hilfe" aria-expanded="${p.hilfe}" aria-label="Erklärungen" title="Erklärungen zu dem, was gerade offen ist"><ha-icon icon="mdi:help-circle-outline"></ha-icon></button>` : ""}${mitEinst ? `<button type="button" class="pl-knopf pl-k-einst${p.einst ? " an" : ""}" data-pl="einst" aria-expanded="${p.einst}" aria-label="Einstellungen" title="Einstellungen${o.geaendert ? " – nicht gespeicherte Änderungen" : ""}"><ha-icon icon="mdi:cog-outline"></ha-icon>${o.geaendert ? `<span class="pl-punkt">•</span>` : ""}</button>` : ""}</div>`;
    if (p.leisteHtml !== html) { ziel.innerHTML = html; p.leisteHtml = html; }
  }

  static zeichnen(karte, opt = {}) {
    const w = karte.shadowRoot;
    if (!w || typeof document === "undefined" || typeof w.insertBefore !== "function") return; // Tests ohne echtes DOM: ohne Zeile
    const p = PebsLeiste.stand(karte);
    p.opt = opt;
    const k = PebsLeiste.bauen(karte);
    PebsLeiste.binden(karte);
    if (w.firstChild !== k) w.insertBefore(k, w.firstChild);
    // Versionsnummer der Karte rechts in der Kopfzeile beider Bereiche (opt.version), statt unten in den Erklärungen
    k.querySelectorAll(".pl-version").forEach((v) => { const nr = opt.version || karte.pebsVersion; const s = nr ? `Version ${nr}` : ""; if (v.textContent !== s) v.textContent = s; });
    PebsLeiste.leiste(karte);
    const teil = (titel, html) => (html ? `<div class="pl-teil"><div class="pl-titel">${titel}</div>${html}</div>` : "");
    const hilfe = k.querySelector("#pl-hilfe"), einst = k.querySelector("#pl-einst");
    // zuerst die Einstellungen: Ihre Erklärung („Zu den Einstellungen“) kann dabei erst entstehen
    einst.hidden = !p.einst;
    const eigen = p.einst && typeof opt.einst === "function" ? opt.einst() || "" : "";
    const ziel = k.querySelector("#pl-einst-inhalt");
    // schonen: Bereich nur bei Änderung neu setzen und nie, während darin getippt wird (Karten, die nur Teile neu zeichnen)
    const aktiv = w.activeElement, tippt = opt.schonen && aktiv && ziel.contains(aktiv) && /^(INPUT|TEXTAREA|SELECT)$/.test(aktiv.tagName);
    if (!(opt.schonen && (tippt || p.einstHtml === eigen))) { ziel.innerHTML = eigen; p.einstHtml = eigen; }
    ziel.hidden = !eigen;
    const hilfeAuf = p.hilfe && typeof opt.hilfe === "function";
    hilfe.hidden = !hilfeAuf;
    const hilfeHtml = hilfeAuf
      ? (p.einst && opt.einstHilfe ? teil("Zu den Einstellungen", typeof opt.einstHilfe === "function" ? opt.einstHilfe() : opt.einstHilfe) : "")
        + (opt.hilfe() || []).filter(Boolean).map(([t, h]) => teil(t, h)).join("")
      : "";
    // schonen: Aufgeklapptes bleibt offen, solange sich der Text nicht ändert
    if (!(opt.schonen && p.hilfeHtml === hilfeHtml)) { k.querySelector("#pl-hilfe-inhalt").innerHTML = hilfeHtml; p.hilfeHtml = hilfeHtml; }
  }

  static stil() {
    const grund = "var(--card-background-color, var(--ha-card-background, #fff))";
    return `
      #pl { display: block; color: var(--primary-text-color); font-size: 14px; }
      .pl-leiste { display: flex; justify-content: flex-end; align-items: center; gap: 2px; min-height: 32px; padding: 0 8px; }
      .pl-knopf { position: relative; flex: none; display: flex; align-items: center; justify-content: center; width: 40px; height: 32px; padding: 0; border: 0; border-radius: 8px; background: none; color: var(--secondary-text-color); cursor: pointer; --mdc-icon-size: 20px; }
      .pl-knopf:hover, .pl-knopf:focus-visible { color: var(--primary-color); background: color-mix(in srgb, var(--primary-color) 10%, transparent); outline: none; }
      .pl-knopf.pl-k-einst.an { color: #1976d2; } .pl-knopf.pl-k-hilfe.an { color: var(--success-color, #43a047); }
      .pl-punkt { position: absolute; top: -2px; right: 4px; font-size: 20px; line-height: 1; color: var(--accent-color, #ff9800); }
      .pl { --pl-farbe: #1976d2; --pl-grund: color-mix(in srgb, var(--primary-text-color) 7%, ${grund}); --pl-kopf: color-mix(in srgb, var(--primary-text-color) 28%, ${grund});
        margin: 0 8px 8px; border: 2px solid var(--pl-farbe); border-radius: 12px; overflow: hidden; background: var(--pl-grund); color: var(--primary-text-color); }
      .pl[hidden], .pl-inhalt[hidden] { display: none; }
      .pl-hilfe { --pl-farbe: var(--success-color, #43a047); --pl-grund: color-mix(in srgb, var(--success-color, #43a047) 9%, ${grund}); --pl-kopf: color-mix(in srgb, var(--success-color, #43a047) 46%, ${grund}); }
      .pl-zu { display: flex; align-items: center; gap: 8px; width: 100%; min-height: 26px; margin: 0; padding: 2px 12px; border: 0; border-radius: 0; background: var(--pl-farbe); font: inherit; font-size: 13px; font-weight: 600; color: #fff; cursor: pointer; text-align: left; --mdc-icon-size: 16px; }
      .pl-zu span { flex: 1; min-width: 0; } .pl-zu .pl-version { flex: none; font-style: normal; font-weight: 400; font-size: 12px; opacity: .9; } .pl-zu b { flex: none; font-size: 13px; padding: 0 6px; }
      .pl-zu.unten { justify-content: center; font-weight: 500; } .pl-zu.unten b { padding: 0 6px 0 0; }
      .pl-inhalt { padding: 6px 12px 8px; } .pl-mz:empty { display: none; } .pl-inhalt:not([hidden]) + .pl-mz { border-top: 1px solid var(--divider-color); }
      .pl-titel { margin: 10px -12px 4px; padding: 6px 12px; background: var(--pl-kopf); font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: .04em; color: var(--primary-text-color); }
      .pl-hilfe .pl-inhalt { padding-top: 0; } .pl-hilfe .pl-teil:first-child > .pl-titel { margin-top: 0; }
      .pl-einst #pl-einst-inhalt h3, .pl-einst #pl-einst-inhalt h4 { margin: 14px -12px 8px; padding: 6px 12px; background: var(--pl-kopf); font-size: 13.5px; font-weight: 700; display: flex; align-items: center; gap: 6px; }
      .pl-einst #pl-einst-inhalt > :first-child > h4:first-child, .pl-einst #pl-einst-inhalt > h4:first-child { margin-top: -6px; }
      /* Einstellungen, die die Karte bisher als eigenen Kasten (.einst) in sich zeigte: ohne dessen Rahmen */
      #pl .pl-einst .einst { border: 0; border-radius: 0; padding: 0; margin: 0; background: none; }
      /* Einstellungen, die die Karte bisher als Fenster (.dialog) zeigte: hier ohne Kasten, Schatten und feste Breite */
      #pl .pl-einst .dialog { position: static; width: auto; max-width: none; max-height: none; margin: 0; padding: 0; border: 0; border-radius: 0; box-shadow: none; background: none; overflow: visible; transform: none; animation: none; }
      /* … oder als Kasten in der Kopfzeile (.panel.settings mit eigener Überschrift .p-title) */
      #pl .pl-einst .panel { max-width: none; margin: 0; padding: 0; border: 0; border-radius: 0; box-shadow: none; background: none; }
      #pl .pl-einst .panel > .p-title:first-child { display: none; }
      /* Erklärungen als Zeilen – gleich, wie die Karte ihre zugeklappten Erklärungen baut (details.pebs-hilfe, .hilfe, .erkl …) */
      #pl .pl-hilfe details { margin: 0; padding: 0; border: 0; border-radius: 0; background: none; box-shadow: none; }
      #pl .pl-hilfe details + details { border-top: 1px solid color-mix(in srgb, var(--pl-farbe) 18%, transparent); }
      #pl .pl-hilfe details > summary { display: flex; align-items: center; gap: 6px; margin: 0; padding: 8px 0; font-size: 14px; font-weight: 400; color: var(--primary-text-color); cursor: pointer; list-style: none; }
      #pl .pl-hilfe details > summary::-webkit-details-marker { display: none; }
      #pl .pl-hilfe details > summary ha-icon { --mdc-icon-size: 18px; flex: none; color: var(--secondary-text-color); transform: none; }
      #pl .pl-hilfe details > summary .pebs-hilfe-pfeil, #pl .pl-hilfe details > summary .pfeil, #pl .pl-hilfe details > summary ha-icon[icon^="mdi:chevron"] { display: none; }
      #pl .pl-hilfe details > :not(summary) { font-size: 13.5px; line-height: 1.45; color: var(--primary-text-color); }
      #pl .pl-hilfe details ul { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 5px; }
      #pl .pl-hilfe details p { margin: 6px 0 0; }
      /* Aufklappbare Zeilen hinterlegt: zugeklappt grau, aufgeklappt oben und unten in der Farbe des Bereichs (hellgrün bzw. hellblau) */
      .pl { --pl-zeile: color-mix(in srgb, var(--primary-text-color) 9%, var(--pl-grund)); --pl-zeile-offen: color-mix(in srgb, var(--pl-farbe) 26%, var(--pl-grund)); }
      #pl .pl details > summary { background-color: var(--pl-zeile); }
      #pl .pl details[open] > summary, #pl .pl details[open]::after { background-color: var(--pl-zeile-offen); }
      #pl .pl details[open]::after { border-top: 0; color: var(--primary-text-color); }
      #pl .pl-hilfe details > summary { margin: 0 -12px; padding: 4px 42px 4px 12px; min-height: 0; }
      #pl .pl-hilfe details > summary::after { right: 12px; }
      #pl .pl-hilfe details[open]::after { margin: 10px -12px 0; padding: 2px 42px 2px 12px; background-position: right 12px center; }
      #pl .pl-einst details[open]::after { padding-top: 2px; padding-bottom: 2px; }
      /* Keine feinen Trennlinien zwischen den Abschnitten der Einstellungen: Die Überschriften-Balken trennen schon */
      #pl .pl-einst #pl-einst-inhalt section { border-top: 0; border-bottom: 0; margin: 0; padding: 0; }
      /* Kein Leerraum vor den Überschriften-Balken: oben direkt unter der Kopfzeile, dazwischen nur 6 px Luft zum Inhalt davor */
      #pl .pl-einst .pl-inhalt { padding-top: 0; }
      #pl .pl-einst #pl-einst-inhalt h3, #pl .pl-einst #pl-einst-inhalt h4 { margin-top: 6px; }
      #pl .pl-einst #pl-einst-inhalt > :first-child > h3:first-child, #pl .pl-einst #pl-einst-inhalt > :first-child > h4:first-child, #pl .pl-einst #pl-einst-inhalt > h3:first-child, #pl .pl-einst #pl-einst-inhalt > h4:first-child { margin-top: 0; }
      #pl .pl-einst #pl-einst-inhalt section > :last-child { margin-bottom: 0; }
      #pl .pl-einst #pl-einst-inhalt hr { display: none; }
      #pl .pl-hilfe details > :not(summary) { margin-top: 8px; }
      @media print { #pl { display: none; } }
    `;
  }
}
// ------------------------------------------------------------------ Ende „Fragezeichen und Zahnrad“

// ------------------------------------------------------------------ Felder im Karten-Editor (gleich in allen peBs-Karten)
// Macht alle Einstellungen einer Karte im Editor von Home Assistant als Felder änderbar, ohne Code. Karten geben
// PebsFelder.form([...]) in getConfigForm() zurück, Zeilen einer Entitäten-Karte PebsFelder.element([...]) in getConfigElement()
// (dort kennt Home Assistant getConfigForm nicht). Lange Listen immer ans Ende, Überschriften und Farben nach oben.
// Keine Listen in Listen: Home Assistant öffnet je Eintrag ein Fenster, ein zweites darin geht nicht zuverlässig.
class PebsFelder {
  static feld(name, label, selector, hilfe = "", mehr = {}) { return { name, label, selector, hilfe, ...mehr }; }
  static text(name, label, hilfe, mehr) { return PebsFelder.feld(name, label, { text: {} }, hilfe, mehr); }
  static langtext(name, label, hilfe) { return PebsFelder.feld(name, label, { text: { multiline: true } }, hilfe); }
  static texte(name, label, hilfe) { return PebsFelder.feld(name, label, { text: { multiple: true } }, hilfe); }
  static zahl(name, label, min, max, einheit, hilfe, step = 1) {
    return PebsFelder.feld(name, label, { number: { min, max, step, mode: "box", ...(einheit ? { unit_of_measurement: einheit } : {}) } }, hilfe);
  }
  static schalter(name, label, hilfe) { return PebsFelder.feld(name, label, { boolean: {} }, hilfe); }
  static symbol(name, label) { return PebsFelder.feld(name, label, { icon: {} }); }
  static entitaet(name, label, domain, hilfe, mehr) {
    return PebsFelder.feld(name, label, { entity: domain ? { filter: { domain } } : {} }, hilfe, mehr);
  }
  static wahl(name, label, werte, hilfe, mehr = {}) {
    return PebsFelder.feld(name, label, { select: { mode: "dropdown", options: werte.map(([value, text]) => ({ value: String(value), label: text })), ...mehr } }, hilfe);
  }
  static liste(name, label, titel, zweite, felder, hilfe) {
    const fields = Object.fromEntries(felder.map((f) => [f.name, { label: f.label, selector: f.selector, ...(f.required ? { required: true } : {}) }]));
    return PebsFelder.feld(name, label, { object: { multiple: true, label_field: titel, ...(zweite ? { description_field: zweite } : {}), fields } }, hilfe);
  }
  // Aufklappbare Gruppe; mit name liegen die Werte darin unter diesem Namen, sonst direkt in der Karte
  static gruppe(name, title, icon, schema, offen = false) {
    return { name: name || title, type: "expandable", title, icon, expanded: offen, schema, ...(name ? {} : { flatten: true }) };
  }
  static form(schema) {
    return { schema, computeLabel: (s) => s.label || s.title || s.name, computeHelper: (s) => s.hilfe || "" };
  }
  // Geleerte Felder kommen als undefined – sie sollen den Standard der Karte nicht überschreiben
  static sauber(c) { return Object.fromEntries(Object.entries(c || {}).filter(([, w]) => w !== undefined && w !== null)); }
  static element(schema) {
    if (!customElements.get("pebs-felder-editor")) customElements.define("pebs-felder-editor", class extends HTMLElement {
      set hass(h) { this._h = h; if (this._f) this._f.hass = h; }
      setConfig(c) {
        this._c = c;
        if (!this._f) {
          const f = (this._f = document.createElement("ha-form"));
          Object.assign(f, this.felder);
          f.addEventListener("value-changed", (ev) => {
            ev.stopPropagation();
            this._c = { ...this._c, ...ev.detail.value };
            for (const k of Object.keys(this._c)) if (this._c[k] === undefined) delete this._c[k];
            f.data = this._c;
            this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: this._c }, bubbles: true, composed: true }));
          });
          this.appendChild(f);
        }
        this._f.hass = this._h;
        this._f.data = c;
      }
    });
    const e = document.createElement("pebs-felder-editor");
    e.felder = PebsFelder.form(schema);
    return e;
  }
}
// ------------------------------------------------------------------ Ende „Felder im Karten-Editor“

class DawarichKarte extends HTMLElement {
  static getConfigForm() {
    const F = PebsFelder;
    return F.form([
      F.text("titel", "Überschrift"),
      F.wahl("zeitraum", "Ansicht beim Öffnen", [["heute", "Heute (Tagesansicht)"], ["24h", "Letzte 24 Stunden"]]),
      F.zahl("hoehe", "Höhe der Karte", 150, 1200, "px", "", 10),
      F.schalter("ohne_liste", "Stationen ausblenden"),
      F.schalter("ohne_diagramm", "Diagramm je Stunde ausblenden"),
      F.entitaet("entity", "Anderes Handy als in der Integration", "device_tracker", "Leer = der Tracker aus der Integration."),
      F.zahl("aktualisieren", "Neu laden alle", 60, 3600, "s", "Leer = 300 Sekunden.", 10),
      F.text("farbe", "Farbe des Wegs", "Farbwert wie #1e88e5. Leer = Blau."),
      F.text("ha_farbe", "Farbe für Punkte aus Home Assistant", "Farbwert wie #9e9e9e. Leer = Grau."),
    ]);
  }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    PebsPosition.anbinden(this.shadowRoot);
    PebsKlappen.anbinden(this.shadowRoot);
    this._mk = new PebsMarkieren(this.shadowRoot);
    this._modus = "tag"; // "tag" oder "24h"
    this._tag = dkHeute();
    this._folgtHeute = true; // Tagesansicht springt um Mitternacht auf den neuen Tag
    this._daten = null;
    this._haZeiten = null;
    this._haFehler = null;
    this._laedt = false;
    this._nochmal = false;
    this._einpassen = true;
    this._zeitachse = null; // Antwort von dawarich_karte.zeitachse (Stationen)
    this._auswahl = null; // gewählter Eintrag der Liste ("besuch:12", "fahrt:7")
    this._auswahlZeigen = false; // Karte auf den gewählten Eintrag schwenken
  }

  static getStubConfig() {
    return {};
  }

  setConfig(config) {
    if (!config) throw new Error("Keine Konfiguration");
    const cfg = Object.assign(
      {
        entity: "", // leer = Tracker aus der Integration
        dienst: "", // leer = dawarich_karte.punkte, ohne Integration pyscript.dawarich_punkte
        zeitraum: "heute",
        titel: "",
        hoehe: 380,
        farbe: "#1e88e5",
        ha_farbe: "#9e9e9e",
        diagramm: true,
        liste: true,
        aktualisieren: 300,
      },
      PebsFelder.sauber(config)
    );
    if (cfg.ohne_liste === true) cfg.liste = false;
    if (cfg.ohne_diagramm === true) cfg.diagramm = false;
    if (cfg.dienst && !String(cfg.dienst).includes(".")) throw new Error("dienst muss die Form domain.dienst haben");
    const neu = !this._config;
    this._config = cfg;
    if (neu) this._modus = cfg.zeitraum === "24h" ? "24h" : "tag";
    this._aufbauen();
    if (this._hass) this._laden();
  }

  set hass(hass) {
    const erstes = !this._hass;
    this._hass = hass;
    if (this._karte) this._karte.hass = hass;
    if (this._datumFeld) this._datumFeld.style.colorScheme = hass.themes && hass.themes.darkMode ? "dark" : "light";
    const st = hass.states[this._config ? this._entity() : ""];
    const zuletzt = st ? st.last_updated : null;
    if (!erstes && zuletzt && this._letzteMeldung && zuletzt !== this._letzteMeldung && this._live()) {
      // neue Position: kurz warten, bis Dawarich sie gespeichert hat
      clearTimeout(this._nachTimer);
      this._nachTimer = setTimeout(() => this._laden(), 45000);
    }
    this._letzteMeldung = zuletzt;
    if (erstes && this._config) this._laden();
  }

  connectedCallback() {
    if (this._intervall) return;
    const sek = Math.max(60, Number(this._config ? this._config.aktualisieren : 300) || 300);
    this._intervall = setInterval(() => {
      // nur die laufenden Ansichten (heute, 24 Std.) nachladen – vergangene Tage ändern sich nicht
      if (this._folgtHeute && this._modus === "tag" && this._tag !== dkHeute()) {
        this._tag = dkHeute();
        this._einpassen = true;
        this._navAktualisieren();
      }
      if (this._live()) this._laden();
    }, sek * 1000);
    if (this._hass && this._config && this._daten === null && !this._laedt) this._laden();
    // Wieder eingehängt (z. B. nach Umbau des Dashboards): ha-map hat sich neu aufgebaut – Weg wieder einpassen
    else if (this._karte && this._daten !== null && this._einpassen) this._zeichnen();
  }

  disconnectedCallback() {
    clearInterval(this._intervall);
    this._intervall = null;
    clearTimeout(this._nachTimer);
    // ha-map verwirft beim Aushängen ihre Karte und passt sich danach wieder auf den Tracker ein
    this._einpassen = true;
  }

  getCardSize() {
    return this._listeAktiv() ? 16 : 10;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  _live() {
    return this._modus === "24h" || this._tag === dkHeute();
  }

  /** Tracker: aus der Konfiguration, sonst der aus der Integration (kommt mit den Punkten). */
  _entity() {
    return (this._config && this._config.entity) || this._tracker || "";
  }

  /** Dienst für die Punkte: aus der Konfiguration, sonst die Integration, ohne sie die Pyscript-Fassung. */
  _dienst() {
    if (this._config && this._config.dienst) return this._config.dienst;
    const dienste = (this._hass && this._hass.services) || {};
    return dienste.dawarich_karte ? "dawarich_karte.punkte" : "pyscript.dawarich_punkte";
  }

  _kartenEntitaeten() {
    const e = this._entity();
    return this._live() && e ? [e] : [];
  }

  // ab 1.8.0: Platz für die Schalter von „peBs Menü-Zahlen“ im Einstellungsbereich hinter dem Zahnrad
  pebsEinstellungenPlatz() { return PebsLeiste.platz(this); }
  get pebsVersion() { return DAWARICH_KARTE_VERSION; } // steht rechts in der Kopfzeile des grünen und des blauen Bereichs

  // ---------------------------------------------------------------- Aufbau

  _aufbauen() {
    if (!this._gebaut) {
      this._gebaut = true;
      const icon = (name, ersatz) =>
        customElements.get("ha-icon")
          ? `<ha-icon icon="${name}"></ha-icon>`
          : `<span class="ersatz">${ersatz}</span>`;
      this.shadowRoot.innerHTML = `
        <style>${DK_STIL}</style>
        <ha-card>
          <div class="kopf">
            <div class="kopfzeile">
              <div class="titel"></div>
              <div class="chips">
                <button type="button" class="chip" data-aktion="heute">Heute</button>
                <button type="button" class="chip" data-aktion="24h">24 Std.</button>
              </div>
            </div>
            <div class="nav">
              <button type="button" class="pfeil" data-schritt="-1" title="Einen Tag zurück" aria-label="Einen Tag zurück">${icon("mdi:chevron-left", "‹")}</button>
              <input type="date" class="datum" aria-label="Tag wählen">
              <button type="button" class="pfeil" data-schritt="1" title="Einen Tag vor" aria-label="Einen Tag vor">${icon("mdi:chevron-right", "›")}</button>
            </div>
          </div>
          <div class="koerper">
            <div class="kartenrahmen"><div class="hinweis">Karte wird geladen …</div></div>
            <div class="zeile info"></div>
            <div class="diagramm"></div>
            <div class="legende"></div>
            <div class="liste-zelle" hidden><div class="liste"></div></div>
          </div>
        </ha-card>`;
      // ab 1.8.0: Erklärungen stehen hinter dem Fragezeichen über der Karte
      PebsLeiste.zeichnen(this, { hilfe: () => [["Zu dieser Karte", this._hilfeKarte() + this._hilfeStationen()], ["Allgemein", this._hilfeAllgemein()]] });
      const r = this.shadowRoot;
      r.querySelectorAll(".pfeil").forEach((knopf) =>
        knopf.addEventListener("click", () => this._schritt(Number(knopf.dataset.schritt)))
      );
      this._datumFeld = r.querySelector(".datum");
      this._datumFeld.addEventListener("change", () => this._tagWaehlen(this._datumFeld.value));
      this._datumFeld.addEventListener("click", () => {
        try {
          if (this._datumFeld.showPicker) this._datumFeld.showPicker();
        } catch (e) {
          /* manche Browser öffnen die Auswahl selbst */
        }
      });
      r.querySelector('[data-aktion="heute"]').addEventListener("click", () => this._tagWaehlen(dkHeute()));
      r.querySelector('[data-aktion="24h"]').addEventListener("click", () => {
        if (this._modus === "24h") this._tagWaehlen(dkHeute());
        else this._wechseln("24h", this._tag);
      });
      // Stationen: ein Tipp wählt einen Eintrag (noch einer oder „Ganzer Tag“ hebt die Wahl auf)
      const liste = r.querySelector(".liste");
      liste.addEventListener("click", (ev) => {
        const knopf = ev.target.closest("[data-aktion]");
        if (knopf && knopf.dataset.aktion === "ganzer-tag") {
          this._waehlen(null);
          return;
        }
        const zeile = ev.target.closest("[data-schluessel]");
        if (zeile) this._waehlen(zeile.dataset.schluessel === this._auswahl ? null : zeile.dataset.schluessel);
      });
      liste.addEventListener("keydown", (ev) => {
        const zeile = ev.target.closest("[data-schluessel]");
        if (!zeile || (ev.key !== "Enter" && ev.key !== " ")) return;
        ev.preventDefault();
        this._waehlen(zeile.dataset.schluessel === this._auswahl ? null : zeile.dataset.schluessel);
      });
      this._karteEinbauen();
    }
    if (this._karte) this._karte.style.height = `${Number(this._config.hoehe) || 380}px`;
    this._navAktualisieren();
  }

  _schritt(n) {
    const heute = dkHeute();
    if (this._modus === "24h") {
      if (n < 0) this._wechseln("tag", dkTagPlus(heute, -1));
      return;
    }
    let tag = dkTagPlus(this._tag, n);
    if (tag > heute) tag = heute;
    this._wechseln("tag", tag);
  }

  _tagWaehlen(wert) {
    if (!dkGueltig(wert)) {
      this._navAktualisieren();
      return;
    }
    const heute = dkHeute();
    this._wechseln("tag", wert > heute ? heute : wert);
  }

  _wechseln(modus, tag) {
    if (modus === this._modus && tag === this._tag) {
      this._navAktualisieren();
      return;
    }
    this._modus = modus;
    this._tag = tag;
    this._folgtHeute = modus === "tag" && tag === dkHeute();
    this._daten = null;
    this._haZeiten = null;
    this._zeitachse = null;
    this._auswahl = null;
    this._auswahlZeigen = false;
    this._einpassen = true;
    this._navAktualisieren();
    this._zeichnen();
    this._laden();
  }

  /** Eintrag der Liste wählen (null = ganzer Tag) und die Karte dorthin schwenken. */
  _waehlen(schluessel) {
    this._auswahl = schluessel;
    if (schluessel) this._auswahlZeigen = true;
    else this._einpassen = true; // wieder den ganzen Weg zeigen
    this._zeichnen();
    // Steht die Liste unter der Karte, die Karte ins Bild holen
    if (schluessel && this._karte && !this._nebeneinander()) {
      try {
        PebsPosition.zeigen(this._karte, { ganz: true });
      } catch (e) {
        /* ältere Browser */
      }
    }
  }

  /** Steht die Liste rechts neben der Karte? */
  _nebeneinander() {
    const zelle = this.shadowRoot.querySelector(".liste-zelle");
    const rahmen = this.shadowRoot.querySelector(".kartenrahmen");
    if (!zelle || !rahmen || zelle.hidden) return false;
    return zelle.getBoundingClientRect().left >= rahmen.getBoundingClientRect().right - 1;
  }

  /** Stationen anzeigen? (Option liste und Dienst dawarich_karte.zeitachse der Integration) */
  _listeAktiv() {
    if (!this._config || this._config.liste === false) return false;
    const dienste = (this._hass && this._hass.services) || {};
    return !!(dienste.dawarich_karte && dienste.dawarich_karte.zeitachse);
  }

  _titelText() {
    if (this._config.titel) return this._config.titel;
    if (this._modus === "24h") return "Letzte 24 Stunden";
    const heute = dkHeute();
    if (this._tag === heute) return "Heute";
    if (this._tag === dkTagPlus(heute, -1)) return "Gestern";
    // nur der Wochentag – das Datum steht direkt darunter in der Datumsauswahl
    const [j, m, t] = this._tag.split("-").map(Number);
    return new Date(j, m - 1, t).toLocaleDateString("de-DE", { weekday: "long" });
  }

  _navAktualisieren() {
    if (!this._gebaut) return;
    const r = this.shadowRoot;
    const heute = dkHeute();
    r.querySelector(".titel").textContent = this._titelText();
    const feld = this._datumFeld;
    feld.max = heute;
    feld.value = this._modus === "24h" ? heute : this._tag;
    feld.classList.toggle("aus", this._modus === "24h");
    r.querySelector('[data-schritt="1"]').disabled = this._modus === "24h" || this._tag >= heute;
    const chipHeute = r.querySelector('[data-aktion="heute"]');
    chipHeute.hidden = this._modus === "tag" && this._tag === heute;
    r.querySelector('[data-aktion="24h"]').classList.toggle("aktiv", this._modus === "24h");
  }

  async _karteEinbauen() {
    const ok = await dkHaMapBereit();
    const rahmen = this.shadowRoot.querySelector(".kartenrahmen");
    if (!ok) {
      rahmen.innerHTML = `<div class="hinweis">Die Karte von Home Assistant ließ sich nicht laden.</div>`;
      return;
    }
    const karte = document.createElement("ha-map");
    karte.style.height = `${Number(this._config.hoehe) || 380}px`;
    karte.entities = this._kartenEntitaeten();
    if (this._hass) karte.hass = this._hass;
    rahmen.innerHTML = "";
    rahmen.appendChild(karte);
    const leer = document.createElement("div");
    leer.className = "leer";
    leer.hidden = true;
    rahmen.appendChild(leer);
    this._karte = karte;
    this._leer = leer;
    this._zeichnen();
  }

  // ---------------------------------------------------------------- Daten

  _schluessel() {
    return this._modus === "24h" ? "24h" : `tag|${this._tag}`;
  }

  async _laden() {
    if (!this._hass || !this._config) return;
    if (this._laedt) {
      this._nochmal = true;
      return;
    }
    this._laedt = true;
    const schluessel = this._schluessel();
    const dienst = this._dienst();
    const [domain, service] = dienst.split(".");
    const service_data = this._modus === "24h" ? { zeitraum: "24h" } : { zeitraum: "tag", datum: this._tag };
    // Stationen (Besuche und Fahrten) gleichzeitig mit den Punkten holen
    const zeitachseLaden = this._listeAktiv()
      ? this._hass
          .callWS({
            type: "call_service",
            domain: "dawarich_karte",
            service: "zeitachse",
            service_data,
            return_response: true,
          })
          .then(
            (a) => (a && a.response) || { ok: false, fehler: "Keine Antwort vom Dienst", eintraege: [] },
            (err) => ({ ok: false, fehler: `Stationen: ${(err && err.message) || err}`, eintraege: [] })
          )
      : Promise.resolve(null);
    let daten;
    try {
      const antwort = await this._hass.callWS({
        type: "call_service",
        domain,
        service,
        service_data,
        return_response: true,
      });
      daten = (antwort && antwort.response) || { ok: false, fehler: "Keine Antwort vom Dienst", punkte: [] };
    } catch (err) {
      daten = { ok: false, fehler: `Dienst ${dienst}: ${(err && err.message) || err}`, punkte: [] };
    }
    if (schluessel !== this._schluessel()) {
      await zeitachseLaden;
      this._laedt = false;
      this._laden();
      return;
    }

    if (daten && daten.tracker) this._tracker = daten.tracker;

    // HA-Verlauf des Trackers im selben Zeitraum (zum Vergleich)
    let haZeiten = null;
    let haFehler = null;
    const entity = this._entity();
    if (this._config.diagramm !== false && daten.von && entity) {
      try {
        const ende = Math.min(Date.now(), new Date(daten.bis || Date.now()).getTime());
        const verlauf = await this._hass.callWS({
          type: "history/history_during_period",
          start_time: new Date(daten.von).toISOString(),
          end_time: new Date(ende).toISOString(),
          entity_ids: [entity],
          minimal_response: false,
          no_attributes: false,
          significant_changes_only: false,
        });
        const reihen = (verlauf && verlauf[entity]) || [];
        const ab = new Date(daten.von).getTime();
        haZeiten = [];
        for (const r of reihen) {
          const t = Number(r.lu) * 1000;
          if (!(t >= ab && t <= ende)) continue;
          if (r.a && typeof r.a.latitude !== "number") continue;
          haZeiten.push(t);
        }
      } catch (err) {
        haFehler = (err && err.message) || String(err);
      }
    }
    const zeitachse = await zeitachseLaden;
    this._laedt = false;
    if (schluessel === this._schluessel()) {
      this._daten = daten;
      this._haZeiten = haZeiten;
      this._haFehler = haFehler;
      this._zeitachse = zeitachse;
      if (this._karte) this._karte.entities = this._kartenEntitaeten();
      this._zeichnen();
    }
    if (this._nochmal || schluessel !== this._schluessel()) {
      this._nochmal = false;
      this._laden();
    }
  }

  // ---------------------------------------------------------------- Zeichnen

  _ausduennen(punkte) {
    // Stehen bleiben erzeugt viele Punkte an fast derselben Stelle – für die Karte reicht einer je x m,
    // bei sehr vielen Punkten wird x größer, damit die Karte flüssig bleibt.
    if (punkte.length <= 2) return punkte.slice();
    let aus = punkte;
    for (const meter of [12, 25, 50, 100, 200]) {
      aus = [punkte[0]];
      for (let i = 1; i < punkte.length - 1; i++) {
        if (dkMeter(aus[aus.length - 1], punkte[i]) >= meter) aus.push(punkte[i]);
      }
      aus.push(punkte[punkte.length - 1]);
      if (aus.length <= 800) break;
    }
    return aus;
  }

  _strecke(punkte) {
    let m = 0;
    for (let i = 1; i < punkte.length; i++) {
      const d = dkMeter(punkte[i - 1], punkte[i]);
      const sek = Math.max(1, punkte[i][2] - punkte[i - 1][2]);
      if (d / sek > 85) continue; // über ~300 km/h: Ausreißer
      m += d;
    }
    return m;
  }

  _quellenName(name, d) {
    if (name === (d.ha_quelle || "Dawarich")) return "HA";
    if (/^google/i.test(name)) return "Google-Import";
    return name;
  }

  _zeichnen() {
    if (!this._gebaut) return;
    if (this._mk.halten(() => this._zeichnen())) return;
    const d = this._daten;
    const punkte = d && Array.isArray(d.punkte) ? d.punkte : [];
    const info = this.shadowRoot.querySelector(".info");
    const live = this._live();

    // Karte
    if (this._karte) {
      const gezeigt = this._ausduennen(punkte);
      const gewaehlt = this._gewaehlterEintrag();
      const pfade = [];
      if (gezeigt.length) pfade.push(this._pfad(gezeigt, gewaehlt ? DK_GRAU : this._config.farbe, "Dawarich", 0.65));
      // Gewählter Eintrag der Liste: seine Punkte obendrauf in der Farbe des Wegs
      let auswahlPunkte = [];
      if (gewaehlt) {
        auswahlPunkte = this._punkteVon(gewaehlt, punkte);
        const duenn = this._ausduennen(auswahlPunkte);
        if (duenn.length) pfade.push(this._pfad(duenn, this._config.farbe, this._eintragName(gewaehlt), 0));
      }
      this._karte.paths = pfade;
      if (this._leer) {
        if (d === null) {
          this._leer.textContent = "Lade Punkte aus Dawarich …";
          this._leer.hidden = false;
        } else if (!punkte.length && d.ok !== false) {
          this._leer.textContent =
            this._modus === "24h"
              ? "Keine Punkte in den letzten 24 Stunden"
              : this._tag === dkHeute()
              ? "Heute noch keine Punkte"
              : "Keine Punkte an diesem Tag";
          this._leer.hidden = false;
        } else {
          this._leer.hidden = true;
        }
      }
      if (gewaehlt && this._auswahlZeigen) {
        this._auswahlZeigen = false;
        this._einpassen = false;
        this._karteAufEintrag(gewaehlt, auswahlPunkte);
      } else if (d !== null && this._einpassen) {
        this._einpassen = false;
        this._karteEinpassen(gezeigt, live);
      }
    }

    // Infozeile
    if (d === null) {
      info.innerHTML = "";
    } else if (d.ok === false) {
      info.innerHTML = `<span class="fehler">${this._text(d.fehler || "Abfrage fehlgeschlagen")}</span>`;
    } else {
      const teile = [`<span><b>${dkZahl(punkte.length)}</b> Punkte</span>`];
      const listeKm = this._zeitachse && this._zeitachse.ok !== false && this._listeAktiv();
      if (punkte.length > 1) {
        const km = this._strecke(punkte) / 1000;
        if (!listeKm) teile.push(`<span>≈ <b>${dkZahl(km, km < 10 ? 1 : 0)}</b> km</span>`);
        teile.push(`<span>${dkUhr(punkte[0][2] * 1000)}–${dkUhr(punkte[punkte.length - 1][2] * 1000)} Uhr</span>`);
      } else if (punkte.length === 1) {
        teile.push(`<span>um ${dkUhr(punkte[0][2] * 1000)} Uhr</span>`);
      }
      const quellen = d.quellen ? Object.keys(d.quellen) : [];
      const haQuelle = d.ha_quelle || "Dawarich";
      if (quellen.length > 1) {
        // Mehrere Quellen: heute/24 Std. mit HA dabei = doppelt (rot), an früheren Tagen nur zur Info
        const doppelt = live && quellen.includes(haQuelle);
        teile.push(
          `<span${doppelt ? ' class="fehler"' : ""}>${quellen.length} Quellen: ${quellen
            .map((q) => `${this._text(this._quellenName(q, d))} ${dkZahl(d.quellen[q])}`)
            .join(", ")}</span>`
        );
      } else if (quellen.length === 1 && quellen[0] !== haQuelle) {
        teile.push(`<span>Quelle: ${this._text(this._quellenName(quellen[0], d))}</span>`);
      }
      if (d.dawarich_url && d.von) {
        let url;
        if (this._modus === "24h") {
          url = `${d.dawarich_url}/map?start_at=${dkLokalIso(new Date(d.von).getTime())}&end_at=${dkLokalIso(Date.now())}`;
        } else {
          const tag = d.datum || this._tag;
          url = `${d.dawarich_url}/map?start_at=${tag}T00:00&end_at=${tag}T23:59`;
        }
        teile.push(`<a href="${this._text(url)}" target="_blank" rel="noopener">In Dawarich öffnen ↗</a>`);
      }
      info.innerHTML = teile.join("");
    }

    this._diagramm(punkte);
    this._listeZeichnen();
  }

  /** Weg für ha-map (timestamp für aktuelle HA-Versionen, tooltip für ältere) */
  _pfad(punkte, farbe, name, verlauf) {
    const mitWochentag = this._modus === "24h";
    const pfad = {
      points: punkte.map((p) => {
        const t = new Date(p[2] * 1000);
        const zeit = mitWochentag
          ? t.toLocaleString("de-DE", { weekday: "short", hour: "2-digit", minute: "2-digit" })
          : dkUhr(t.getTime());
        return { point: [p[0], p[1]], timestamp: t, tooltip: `${this._text(name)}<br>${zeit} Uhr` };
      }),
      color: farbe,
      name,
      fullDatetime: mitWochentag,
    };
    if (verlauf && punkte.length >= 3) pfad.gradualOpacity = verlauf;
    return pfad;
  }

  // ---------------------------------------------------------------- Stationen

  _schluesselVon(e, i) {
    if (!e || e.art === "luecke") return null;
    return `${e.art}:${e.id !== null && e.id !== undefined ? e.id : `nr${i}`}`;
  }

  _gewaehlterEintrag() {
    const z = this._zeitachse;
    if (!this._auswahl || !z || !Array.isArray(z.eintraege)) return null;
    const i = z.eintraege.findIndex((e, nr) => this._schluesselVon(e, nr) === this._auswahl);
    if (i < 0) {
      this._auswahl = null; // nach dem Nachladen nicht mehr da
      return null;
    }
    return z.eintraege[i];
  }

  _eintragName(e) {
    if (e.art === "fahrt") return (DK_MODI[e.modus] || DK_MODI.unknown).name;
    return e.titel || "Ort";
  }

  /** Punkte eines Eintrags: Besuch genau in seiner Zeit, Fahrt mit einer Minute Rand (Anschluss an die Orte) */
  _punkteVon(e, punkte) {
    const rand = e.art === "fahrt" ? 60 : 0;
    const von = new Date(e.von).getTime() / 1000 - rand;
    const bis = (e.laeuft ? Date.now() : new Date(e.bis).getTime()) / 1000 + rand;
    return punkte.filter((p) => p[2] >= von && p[2] <= bis);
  }

  /* Zugeklappte Erklärung; ob offen oder zu, bleibt beim Neuzeichnen erhalten. Leere Punkte (false, "") fallen weg. */
  _hilfe(key, titel, punkte, nachsatz = "") {
    if (!this._hilfeOffen) {
      this._hilfeOffen = new Set();
      const wurzel = this.shadowRoot || this;
      // Der Klick merkt den neuen Zustand sofort (falls gleich neu gezeichnet wird), „toggle“ gleicht danach ab.
      wurzel.addEventListener("click", (ev) => {
        const d = ev.target.closest ? ev.target.closest("summary")?.parentElement : null;
        if (d?.dataset?.hilfe) { if (d.open) this._hilfeOffen.delete(d.dataset.hilfe); else this._hilfeOffen.add(d.dataset.hilfe); }
      }, true);
      wurzel.addEventListener("toggle", (ev) => {
        const d = ev.target;
        if (d?.dataset?.hilfe) { if (d.open) this._hilfeOffen.add(d.dataset.hilfe); else this._hilfeOffen.delete(d.dataset.hilfe); }
      }, true);
    }
    return `<details class="pebs-hilfe" data-hilfe="${key}"${this._hilfeOffen.has(key) ? " open" : ""}><summary>${this._icon("mdi:help-circle-outline", "?")}<span>${titel}</span><span class="pebs-hilfe-pfeil">${this._icon("mdi:chevron-down", "▾")}</span></summary><div class="pebs-hilfe-text"><ul>${punkte.filter(Boolean).map((p) => `<li>${p}</li>`).join("")}</ul>${nachsatz ? `<p>${nachsatz}</p>` : ""}</div></details>`;
  }

  _hilfeAllgemein() {
    return this._hilfe("allgemein", "Wichtig zu wissen", [
      "<b>Einstellungen in Feldern (neu in 1.9):</b> Höhe, Startansicht, Stationen, Diagramm und Farben änderst du so: Dashboard bearbeiten (Stift oben rechts), dann bei der Karte „Bearbeiten“. Alles steht dort in Feldern, ohne Code.",
      "<b>Fragezeichen und Zahnrad (neu in 1.8):</b> Alle Erklärungen stehen jetzt hinter dem <b>Fragezeichen</b> rechts über der Karte – immer nur die zu dem, was gerade offen ist, und darunter „Allgemein“. Das <b>Zahnrad</b> daneben öffnet die Einstellungen; bei dieser Karte sind das die Schalter „Im Menü mitzählen“. Nur die beiden Zeichen öffnen. Der Bereich geht direkt darunter auf (Erklärungen grün, Einstellungen blau umrandet) und lässt sich oben und unten über die Zeile mit dem Pfeil schließen.",
      "<b>Auf- und Zuklappen (neu in 1.8):</b> Jede aufklappbare Zeile zeigt rechts einen Doppelpfeil und reagiert auf ganzer Breite. Ist sie offen, steht an ihrem Ende die Zeile „Zuklappen“; ein Tipp auf die offene Überschrift schließt sie ebenfalls. Neu in 1.8.1: Aufklappbare Zeilen sind hinterlegt (zugeklappt grau, offen hellgrün bzw. in den Einstellungen hellblau) und schmaler, in den Einstellungen gibt es keine Trennlinien und Leerräume mehr vor den Überschriften, und die Versionsnummer steht rechts in der Kopfzeile neben dem Pfeil.",
      "Die Karte zeigt den Weg, den <b>Dawarich</b> gespeichert hat. Die Positionen kommen vom Handy über Home Assistant: Die Dawarich-Integration schickt jede neue Position weiter.",
      "Das Tracking in der Dawarich-App bleibt aus – sonst kommt jede Position doppelt an. Die Zeile unter der Karte zeigt dann rot mehrere Quellen, und die Prüfung meldet es.",
      "Alle 5 Minuten prüft die Integration den ganzen Weg: kommt das Handy bei Home Assistant an (letzte Position höchstens 45 Minuten alt), ist GPS genau genug (bis 100 m), klappt die Übertragung, ist Dawarich erreichbar und sind die Punkte dort gespeichert. Das Ergebnis steht im Sensor „Dawarich Prüfung“ und je Prüfung in einem Problem-Sensor.",
      "Adresse und API-Schlüssel von Dawarich liest die Integration aus der Dawarich-Integration – sie werden nirgends gespeichert oder angezeigt.",
      "<b>Markieren und kopieren:</b> Texte und Zahlen lange antippen (Handy, Tablet) oder mit der Maus ziehen bzw. doppelt klicken – dann wie gewohnt kopieren. Solange etwas markiert ist, aktualisiert sich die Karte nicht, damit die Markierung bleibt; danach holt sie es nach. In Diagrammen zeigt ein Tipp auf einen Balken, Punkt oder ein Stück die Werte in einem Zettel: Er bleibt stehen, bis du daneben tippst, lässt sich markieren und hat „Kopieren“ für alles.",
      "<b>Ansicht bleibt stehen (neu in 1.7):</b> Was du antippst, bleibt an seiner Stelle auf dem Bildschirm – auch wenn die Karte neu zeichnet oder kurz lädt. Verschwindet es (etwa weil es erledigt ist), rückt das Nächste an seinen Platz. Aufgeklapptes rollt nur so weit ins Bild, dass sein Anfang zu sehen ist – nie mehr von selbst ganz nach oben. Sobald du selbst rollst, hält die Karte nichts mehr fest.",
      "<b>Volle Breite:</b> Die Karte nutzt immer die ganze Breite des Fensters – am Handy, am Tablet und am Rechner.",
    ]);
  }

  _hilfeKarte() {
    return this._hilfe("karte", "Karte und Weg – so funktioniert's", [
      "Mit ‹ › oder dem Datum blätterst du durch die Tage, „Heute“ springt zurück, „24 Std.“ zeigt die letzten 24 Stunden samt aktueller Position.",
      "Die Zeile unter der Karte nennt Punkte, Strecke und Uhrzeiten; „In Dawarich öffnen“ zeigt denselben Zeitraum in Dawarich.",
      "Das Säulendiagramm vergleicht je Stunde, was Home Assistant weitergegeben hat, mit dem, was in Dawarich angekommen ist. Rote Stunden haben Lücken – dort fehlen Positionen. Den Verlauf von Home Assistant gibt es nur für die letzten Tage.",
    ]);
  }

  _hilfeStationen() {
    return this._hilfe("stationen", "Stationen – so funktioniert's", [
      "Orte und Fahrten des Tages wie in der Google-Zeitachse. Dawarich erkennt sie selbst, einige Minuten nach jedem Halt.",
      "Orte heißen wie die Zone in Home Assistant (die Heimzone als „Zuhause“), sonst wie in Dawarich. Ohne Namen sucht die Integration ein Ziel in höchstens 75 m oder die Adresse – das steht dann als „Ort vermutet“ da. „unsicher“: Dawarich ist sich bei dem Halt nicht sicher.",
      "Fahrten mit Verkehrsmittel, Strecke und Dauer. Ein „Fußweg“ über 10 km/h oder eine „Radfahrt“ über 35 km/h zählt als Autofahrt, Fahrten unter 100 m fallen weg. „Keine Daten“ ist eine Lücke ab 45 Minuten.",
      "Antippen hebt einen Eintrag auf der Karte hervor; noch einmal antippen oder „Ganzer Tag“ zeigt wieder alles.",
      "Ist ein Ort falsch oder fehlt eine Fahrt, korrigierst du das in Dawarich in der Zeitleiste auf der Karte.",
    ]);
  }

  _icon(name, ersatz) {
    return customElements.get("ha-icon")
      ? `<ha-icon icon="${this._text(name)}"></ha-icon>`
      : `<span class="ersatz">${ersatz}</span>`;
  }

  /** Uhrzeit, an einem anderen Tag mit „gestern“, Wochentag oder Datum davor */
  _zeitText(iso, bezugTag) {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return "–";
    const uhr = dkUhr(d.getTime());
    const tag = dkTag(d);
    if (!bezugTag || tag === bezugTag) return uhr;
    const [j, m, t] = bezugTag.split("-").map(Number);
    const abstand = Math.round((new Date(d.getFullYear(), d.getMonth(), d.getDate()) - new Date(j, m - 1, t)) / 86400000);
    if (abstand === -1 && bezugTag === dkHeute()) return `gestern ${uhr}`;
    if (Math.abs(abstand) < 7) return `${d.toLocaleDateString("de-DE", { weekday: "short" })} ${uhr}`;
    return `${d.toLocaleDateString("de-DE", { day: "numeric", month: "numeric" })} ${uhr}`;
  }

  _besuchZeit(e, bezug) {
    const von = this._zeitText(e.von, bezug);
    const bis = this._zeitText(e.bis, bezug);
    if (e.laeuft) {
      const minuten = (Date.now() - new Date(e.von).getTime()) / 60000;
      return `seit ${von} · ${dkDauer(minuten)} · <span class="jetzt">jetzt hier</span>`;
    }
    if (e.vorher && e.nachher) return `den ganzen Tag (${von} – ${bis})`;
    if (e.vorher) return `bis ${bis} · seit ${von}`;
    if (e.nachher) return `ab ${von} · bis ${bis}`;
    const zusatz = [e.unsicher ? "unsicher" : "", e.vermutet ? "Ort vermutet" : ""].filter(Boolean);
    return `${von} – ${bis} · ${dkDauer(e.dauer_min)}${zusatz.length ? ` · ${zusatz.join(" · ")}` : ""}`;
  }

  _eintragHtml(e, i) {
    const schluessel = this._schluesselVon(e, i);
    const bezug = this._modus === "24h" ? dkHeute() : this._tag;
    const gewaehlt = !!schluessel && schluessel === this._auswahl;
    const attr = schluessel
      ? ` data-schluessel="${this._text(schluessel)}" tabindex="0" role="button" aria-pressed="${gewaehlt}"`
      : "";
    const spanne = `${this._zeitText(e.von, bezug)} – ${this._zeitText(e.bis, bezug)}`;
    if (e.art === "luecke") {
      return `<li class="eintrag luecke"><div class="symbol"></div><div class="text">
        <div class="t">Keine Daten · ${dkDauer(e.dauer_min)}</div><div class="u">${spanne}</div></div></li>`;
    }
    if (e.art === "fahrt") {
      const modus = DK_MODI[e.modus] || DK_MODI.unknown;
      const teile = [];
      if (Number(e.km) > 0) teile.push(dkKm(e.km));
      let dauer = dkDauer(e.dauer_min);
      if (Number(e.bewegt_min) > 0 && e.bewegt_min < 0.8 * e.dauer_min) dauer += `, davon ${dkDauer(e.bewegt_min)} in Bewegung`;
      teile.push(dauer, spanne);
      return `<li class="eintrag fahrt${gewaehlt ? " gewaehlt" : ""}"${attr}>
        <div class="symbol">${this._icon(modus.icon, "•")}</div>
        <div class="text"><div class="t">${modus.name}</div><div class="u">${teile.join(" · ")}</div></div></li>`;
    }
    const klassen = ["eintrag", "besuch", ["zuhause", "zone", "bereich", "ort", "unbekannt"].includes(e.ort_art) ? e.ort_art : "ort"];
    if (["essen", "tanken"].includes(e.kategorie)) klassen.push(e.kategorie);
    if (e.unsicher) klassen.push("unsicher");
    if (gewaehlt) klassen.push("gewaehlt");
    const zusatz = e.zusatz ? `<div class="z" title="${this._text(e.zusatz)}">${this._text(e.zusatz)}</div>` : "";
    return `<li class="${klassen.join(" ")}"${attr}>
      <div class="symbol">${this._icon(e.symbol || "mdi:map-marker", "●")}</div>
      <div class="text"><div class="t">${this._text(e.titel || "Unbekannter Ort")}</div>${zusatz}
        <div class="u">${this._besuchZeit(e, bezug)}</div></div></li>`;
  }

  /** Kopfzeile wie bei Google: Strecke und Fahrzeit (mit Verkehrsmittel), Zahl der Besuche */
  _zusammenfassungHtml(z) {
    const teile = [];
    const modi = Object.entries(z.modi || {});
    const km = Number(z.km) || 0;
    if (km > 0 || Number(z.fahrzeit_min) > 0) {
      // Ein Verkehrsmittel (der Rest ohne erkanntes Verkehrsmittel): dessen Symbol vorne, sonst je Verkehrsmittel
      const einModus = modi.length === 1 && modi[0][1] >= 0.8 * km;
      const icon = einModus ? (DK_MODI[modi[0][0]] || DK_MODI.unknown).icon : "mdi:map-marker-distance";
      teile.push(`<span>${this._icon(icon, "")}${dkKm(km)} · ${dkDauer(z.fahrzeit_min)}</span>`);
      if (modi.length > 1) {
        for (const [m, wert] of modi.slice(0, 3)) {
          const modus = DK_MODI[m] || DK_MODI.unknown;
          teile.push(`<span title="${modus.name}">${this._icon(modus.icon, "")}${dkKm(wert)}</span>`);
        }
      }
    }
    const n = Number(z.besuche) || 0;
    if (n) teile.push(`<span>${this._icon("mdi:map-marker", "")}${n} ${n === 1 ? "Besuch" : "Besuche"}</span>`);
    return teile.join("");
  }

  _listeZeichnen() {
    const r = this.shadowRoot;
    const zelle = r.querySelector(".liste-zelle");
    const liste = r.querySelector(".liste");
    const aktiv = this._listeAktiv();
    zelle.hidden = !aktiv;
    r.querySelector(".koerper").classList.toggle("mit-liste", aktiv);
    if (!aktiv) {
      liste.innerHTML = "";
      return;
    }
    const z = this._zeitachse;
    const kopf = [`<span class="ueberschrift">Stationen</span>`];
    if (this._auswahl) {
      kopf.push(`<button type="button" data-aktion="ganzer-tag">${this._icon("mdi:arrow-expand-all", "")}${this._modus === "24h" ? "Alles zeigen" : "Ganzer Tag"}</button>`);
    }
    const teile = [`<div class="liste-kopf">${kopf.join("")}</div>`];
    if (z === null) {
      teile.push(`<div class="liste-info">Lade Stationen …</div>`);
    } else if (z.ok === false) {
      teile.push(`<div class="liste-info fehler">${this._text(z.fehler || "Stationen nicht abrufbar")}</div>`);
    } else {
      const eintraege = Array.isArray(z.eintraege) ? z.eintraege : [];
      const zf = this._zusammenfassungHtml(z.zusammenfassung || {});
      if (zf) teile.push(`<div class="zf">${zf}</div>`);
      if (eintraege.length) {
        teile.push(`<ol class="eintraege">${eintraege.map((e, i) => this._eintragHtml(e, i)).join("")}</ol>`);
      } else {
        const mitPunkten = this._daten && Array.isArray(this._daten.punkte) && this._daten.punkte.length > 0;
        teile.push(
          `<div class="liste-info">${
            mitPunkten
              ? `Dawarich hat hier noch keine Orte und Fahrten erkannt${this._live() ? " – das dauert nach jedem Halt ein paar Minuten." : "."}`
              : "Keine Stationen."
          }</div>`
        );
      }
      if (z.hinweis) teile.push(`<div class="liste-info">${this._text(z.hinweis)}</div>`);
    }
    liste.innerHTML = teile.join("");
  }

  /**
   * Karte so einpassen, dass der ganze Weg zu sehen ist (heute/24 Std. samt aktueller Position).
   *
   * Ab HA 2026.11 zeichnet ha-map mit MapLibre (Leaflet nur noch als Ersatz) und hat kein „leafletMap“ mehr,
   * dafür eigene fitBounds/setView: Sie warten selbst, bis die Karte geladen ist und eine Größe hat, und ein
   * vorher bestelltes Einpassen ersetzt das eigene der ha-map (auf den Tracker bzw. das Zuhause). Ältere
   * HA-Versionen: direkt über die Leaflet-Karte.
   */
  _karteEinpassen(punkte, mitAktuell) {
    const liste = punkte.map((p) => [p[0], p[1]]);
    const st = this._hass && this._hass.states[this._entity()];
    if (mitAktuell && st && typeof st.attributes.latitude === "number" && typeof st.attributes.longitude === "number") {
      liste.push([st.attributes.latitude, st.attributes.longitude]);
    }
    this._karteZeigen(liste, DK_ZOOM_NAH, false);
  }

  /** Karte auf einen gewählten Eintrag der Liste: Fahrt mit ihrem Weg, Ort mit seinen Punkten (oder seiner Lage). */
  _karteAufEintrag(e, punkte) {
    const liste = punkte.map((p) => [p[0], p[1]]);
    if (e.art === "besuch" && typeof e.lat === "number" && typeof e.lon === "number") liste.push([e.lat, e.lon]);
    this._karteZeigen(liste, e.art === "besuch" ? DK_ZOOM_ORT : DK_ZOOM_NAH + 1, true);
  }

  /** Karte auf die Orte einpassen (höchstens bis zoomNah); fliegen = mit Schwenk zum Ziel */
  _karteZeigen(liste, zoomNah, fliegen) {
    const karte = this._karte;
    if (!karte || !liste.length) return;
    let s = [90, 180];
    let n = [-90, -180];
    for (const [la, lo] of liste) {
      s = [Math.min(s[0], la), Math.min(s[1], lo)];
      n = [Math.max(n[0], la), Math.max(n[1], lo)];
    }
    const mitte = [(s[0] + n[0]) / 2, (s[1] + n[1]) / 2];
    const nurEinOrt = dkMeter(s, n) < 150;

    if (typeof karte.fitBounds === "function" && typeof karte.getView === "function") {
      const einpassen = () => {
        try {
          if (nurEinOrt) karte.setView(mitte, zoomNah);
          else
            karte.fitBounds([s, n], {
              zoom: zoomNah,
              pad: 0.1,
              padding: { top: DK_RAND_PX, right: DK_RAND_PX, bottom: DK_RAND_PX, left: DK_RAND_PX },
              fly: fliegen,
            });
        } catch (e) {
          /* Karte nicht bereit – dann eben ohne Einpassen */
        }
      };
      // Erst nach einer laufenden Aktualisierung der ha-map, damit ihr eigenes Einpassen nach dem Laden nicht danach kommt
      const fertig = karte.updateComplete;
      if (fertig && typeof fertig.then === "function") fertig.then(einpassen, einpassen);
      else einpassen();
      return;
    }

    // HA vor 2026.11: Leaflet-Karte der ha-map
    let versuche = 0;
    const los = () => {
      const lm = karte.leafletMap;
      if (!lm) {
        if (versuche++ < 100) setTimeout(los, 100);
        return;
      }
      // kurz warten, falls ha-map nach dem Laden selbst noch einpasst
      setTimeout(() => {
        try {
          if (nurEinOrt) lm.setView(mitte, zoomNah, { animate: fliegen });
          else if (fliegen && lm.flyToBounds) lm.flyToBounds([s, n], { padding: [DK_RAND_PX, DK_RAND_PX], maxZoom: zoomNah });
          else lm.fitBounds([s, n], { padding: [DK_RAND_PX, DK_RAND_PX], maxZoom: zoomNah });
        } catch (e) {
          /* Karte noch nicht bereit – dann eben ohne Einpassen */
        }
      }, fliegen ? 0 : 350);
    };
    los();
  }

  _diagramm(punkte) {
    const ziel = this.shadowRoot.querySelector(".diagramm");
    const legende = this.shadowRoot.querySelector(".legende");
    const d = this._daten;
    if (this._config.diagramm === false || !d || d.ok === false || !d.von) {
      ziel.innerHTML = "";
      legende.innerHTML = "";
      return;
    }
    const stunde = 3600000;
    const von = new Date(d.von).getTime();
    let start;
    let anzahl;
    if (this._modus === "24h") {
      start = Math.floor(von / stunde) * stunde;
      anzahl = Math.max(1, Math.ceil((Date.now() - start) / stunde));
    } else {
      // ganzer Kalendertag (23, 24 oder 25 Stunden bei der Zeitumstellung)
      start = von;
      const bis = d.bis ? new Date(d.bis).getTime() : von + 24 * stunde;
      anzahl = Math.max(1, Math.round((bis - von) / stunde));
    }

    // Welche Quelle sind die Punkte aus HA? (4. Wert = Nummer in quellen_namen)
    const namen = Array.isArray(d.quellen_namen) ? d.quellen_namen : [];
    const haNr = namen.indexOf(d.ha_quelle || "Dawarich");
    const ausHa = (p) => (p.length > 3 ? p[3] === haNr : true);
    const haAktiv = punkte.some(ausHa); // hat HA an diesem Tag überhaupt an Dawarich geschickt?

    const stunden = [];
    for (let i = 0; i < anzahl; i++) stunden.push({ ab: start + i * stunde, dw: 0, dwHa: 0, ha: 0 });
    for (const p of punkte) {
      const i = Math.floor((p[2] * 1000 - start) / stunde);
      if (i < 0 || i >= anzahl) continue;
      stunden[i].dw++;
      if (ausHa(p)) stunden[i].dwHa++;
    }
    const haZeiten = Array.isArray(this._haZeiten) ? this._haZeiten : null;
    const haDa = haZeiten !== null && (haZeiten.length > 0 || this._live());
    if (haDa) {
      for (const t of haZeiten) {
        const i = Math.floor((t - start) / stunde);
        if (i >= 0 && i < anzahl) stunden[i].ha++;
      }
    }
    // Lücken nur prüfen, wenn HA an dem Tag auch wirklich an Dawarich geschickt hat
    const vergleichen = haDa && (haAktiv || this._live());

    const max = Math.max(1, ...stunden.map((s) => Math.max(s.dw, haDa ? s.ha : 0)));
    const breite = 24;
    const hoehe = 64;
    const w = anzahl * breite;
    const rot = "var(--error-color, #db4437)";
    let luecken = 0;
    let fehlenGesamt = 0;
    const teile = [];
    stunden.forEach((s, i) => {
      const x = i * breite;
      const fehlen = vergleichen ? s.ha - s.dwHa : 0;
      const luecke = fehlen >= 2;
      if (luecke) {
        luecken++;
        fehlenGesamt += fehlen;
        teile.push(`<rect x="${x}" y="0" width="${breite}" height="${hoehe}" fill="${rot}" opacity="0.13"></rect>`);
      }
      const hHa = (s.ha / max) * (hoehe - 4);
      const hDw = (s.dw / max) * (hoehe - 4);
      const h = new Date(s.ab).getHours();
      const bisH = new Date(s.ab + stunde).getHours();
      const titel = `${h}–${bisH} Uhr: ${haDa ? `HA ${s.ha} · ` : ""}Dawarich ${s.dw}${luecke ? ` · ${fehlen} fehlen` : ""}`;
      teile.push(`<g><title>${titel}</title>`);
      teile.push(`<rect x="${x}" y="0" width="${breite}" height="${hoehe}" fill="transparent"></rect>`);
      if (haDa && s.ha) teile.push(`<rect x="${x + 3}" y="${hoehe - hHa}" width="8" height="${hHa}" rx="1.5" fill="${this._config.ha_farbe}"></rect>`);
      if (s.dw) teile.push(`<rect x="${x + 12}" y="${hoehe - hDw}" width="8" height="${hDw}" rx="1.5" fill="${luecke ? rot : this._config.farbe}"></rect>`);
      teile.push(`</g>`);
      if (h % 3 === 0) {
        teile.push(`<text class="achse" x="${x + breite / 2}" y="${hoehe + 12}" text-anchor="middle">${h}</text>`);
      }
    });
    teile.push(`<line class="null" x1="0" y1="${hoehe + 0.5}" x2="${w}" y2="${hoehe + 0.5}"></line>`);
    ziel.innerHTML = `<svg viewBox="0 0 ${w} ${hoehe + 16}" role="img" aria-label="Positionen pro Stunde">${teile.join("")}</svg>`;

    const leg = [];
    if (haDa) leg.push(`<span><i style="background:${this._config.ha_farbe}"></i>HA hat weitergegeben</span>`);
    leg.push(`<span><i style="background:${this._config.farbe}"></i>In Dawarich gespeichert</span>`);
    if (vergleichen) {
      leg.push(
        luecken
          ? `<span class="fehler"><i style="background:${rot}"></i>${luecken} ${luecken === 1 ? "Stunde" : "Stunden"} mit Lücken (${dkZahl(fehlenGesamt)} fehlen)</span>`
          : `<span>keine Lücken</span>`
      );
    } else if (this._haFehler) {
      leg.push(`<span class="fehler">HA-Verlauf nicht lesbar</span>`);
    } else if (!haDa) {
      leg.push(`<span>Kein HA-Verlauf mehr für diesen Tag (HA hebt ihn nur einige Tage auf)</span>`);
    } else {
      leg.push(`<span>An diesem Tag hat HA noch nichts an Dawarich geschickt</span>`);
    }
    legende.innerHTML = leg.join("");
  }

  _text(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  }
}

if (!customElements.get("dawarich-karte")) {
  customElements.define("dawarich-karte", DawarichKarte);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "dawarich-karte",
    name: "peBs Dawarich-Karte",
    description:
      "Weg aus Dawarich je Tag (mit Tageswechsel und Datumsauswahl) oder 24 Stunden, mit Vergleich HA → Dawarich je Stunde und den Stationen des Tages (Orte und Fahrten)",
    preview: false,
  });
  console.info(`%c DAWARICH-KARTE %c ${DAWARICH_KARTE_VERSION} `, "background:#1e88e5;color:#fff", "");
}
