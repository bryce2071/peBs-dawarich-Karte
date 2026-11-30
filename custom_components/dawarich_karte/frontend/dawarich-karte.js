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
 * Beispiel:
 *   type: custom:dawarich-karte
 *   zeitraum: heute        # Startansicht: heute (Tagesansicht) oder 24h
 *   hoehe: 380             # Kartenhöhe in Pixeln
 *   entity: device_tracker.mein_handy   # optional, sonst der Tracker aus der Integration
 */
const DAWARICH_KARTE_VERSION = "1.2.2";

// So nah zoomt das Einpassen höchstens – auch an einem Tag an nur einem Ort bleibt die Umgebung zu sehen
const DK_ZOOM_NAH = 15;
const DK_RAND_PX = 28; // Abstand des Wegs zum Kartenrand

const DK_STIL = `
  :host { display: block; }
  ha-card { overflow: hidden; }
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
  .kartenrahmen ha-map { display: block; }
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

class DawarichKarte extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._modus = "tag"; // "tag" oder "24h"
    this._tag = dkHeute();
    this._folgtHeute = true; // Tagesansicht springt um Mitternacht auf den neuen Tag
    this._daten = null;
    this._haZeiten = null;
    this._haFehler = null;
    this._laedt = false;
    this._nochmal = false;
    this._einpassen = true;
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
        aktualisieren: 300,
      },
      config
    );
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
    return 10;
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
          <div class="kartenrahmen"><div class="hinweis">Karte wird geladen …</div></div>
          <div class="zeile info"></div>
          <div class="diagramm"></div>
          <div class="legende"></div>
        </ha-card>`;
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
    this._einpassen = true;
    this._navAktualisieren();
    this._zeichnen();
    this._laden();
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
    this._laedt = false;
    if (schluessel === this._schluessel()) {
      this._daten = daten;
      this._haZeiten = haZeiten;
      this._haFehler = haFehler;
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
    const d = this._daten;
    const punkte = d && Array.isArray(d.punkte) ? d.punkte : [];
    const info = this.shadowRoot.querySelector(".info");
    const live = this._live();

    // Karte
    if (this._karte) {
      const gezeigt = this._ausduennen(punkte);
      const mitWochentag = this._modus === "24h";
      const pfad = {
        // timestamp für aktuelle HA-Versionen, tooltip für ältere ha-map
        points: gezeigt.map((p) => {
          const t = new Date(p[2] * 1000);
          const zeit = mitWochentag
            ? t.toLocaleString("de-DE", { weekday: "short", hour: "2-digit", minute: "2-digit" })
            : dkUhr(t.getTime());
          return { point: [p[0], p[1]], timestamp: t, tooltip: `Dawarich<br>${zeit} Uhr` };
        }),
        color: this._config.farbe,
        name: "Dawarich",
        fullDatetime: mitWochentag,
      };
      if (gezeigt.length >= 3) pfad.gradualOpacity = 0.65;
      this._karte.paths = gezeigt.length ? [pfad] : [];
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
      if (d !== null && this._einpassen) {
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
      if (punkte.length > 1) {
        const km = this._strecke(punkte) / 1000;
        teile.push(`<span>≈ <b>${dkZahl(km, km < 10 ? 1 : 0)}</b> km</span>`);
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
    const karte = this._karte;
    const liste = punkte.map((p) => [p[0], p[1]]);
    const st = this._hass && this._hass.states[this._entity()];
    if (mitAktuell && st && typeof st.attributes.latitude === "number" && typeof st.attributes.longitude === "number") {
      liste.push([st.attributes.latitude, st.attributes.longitude]);
    }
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
          if (nurEinOrt) karte.setView(mitte, DK_ZOOM_NAH);
          else
            karte.fitBounds([s, n], {
              zoom: DK_ZOOM_NAH,
              pad: 0.1,
              padding: { top: DK_RAND_PX, right: DK_RAND_PX, bottom: DK_RAND_PX, left: DK_RAND_PX },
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
          if (nurEinOrt) lm.setView(mitte, DK_ZOOM_NAH);
          else lm.fitBounds([s, n], { padding: [DK_RAND_PX, DK_RAND_PX], maxZoom: DK_ZOOM_NAH });
        } catch (e) {
          /* Karte noch nicht bereit – dann eben ohne Einpassen */
        }
      }, 350);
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
    name: "Dawarich-Karte",
    description: "Weg aus Dawarich je Tag (mit Tageswechsel und Datumsauswahl) oder 24 Stunden, mit Vergleich HA → Dawarich je Stunde",
    preview: false,
  });
  console.info(`%c DAWARICH-KARTE %c ${DAWARICH_KARTE_VERSION} `, "background:#1e88e5;color:#fff", "");
}
