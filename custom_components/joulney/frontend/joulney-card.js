// Joulney dashboard card: one trip's comparison (EV vs combustion) from its "Recommendation" sensor.
// Served by the integration itself (no separate resource to add). Plain custom elements, no build step.

const STRINGS = {
  pl: {
    oneway: "w jedną stronę", round: "tam i z powrotem", cheapest: "najtaniej", fastest: "najszybciej",
    noRange: "nie dojedzie", stops: (n) => (n === 1 ? "1 postój" : n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14) ? `${n} postoje` : `${n} postojów`),
    updated: "Policzone", missing: (e) => `Nie ma encji ${e}.`, empty: "Wybierz sensor „Rekomendacja” podróży z Joulney.", waiting: "Czekam na pierwszy plan…",
    entity: "Sensor rekomendacji podróży", title: "Tytuł (zamiast trasy)", verdict: "Pokaż werdykt",
    name: "Joulney – podróż", description: "Porównanie kosztu i czasu podróży autem elektrycznym i spalinowym.",
    breakdown: (h, r, d, t) => `dom ${h} · trasa ${r} · u celu ${d} · drogi ${t}`,
  },
  en: {
    oneway: "one way", round: "round trip", cheapest: "cheapest", fastest: "fastest",
    noRange: "can't make it", stops: (n) => (n === 1 ? "1 stop" : `${n} stops`),
    updated: "Planned", missing: (e) => `Entity ${e} not found.`, empty: "Pick a Joulney trip's Recommendation sensor.", waiting: "Waiting for the first plan…",
    entity: "Trip recommendation sensor", title: "Title (instead of the route)", verdict: "Show the verdict",
    name: "Joulney trip", description: "Cost and time of a trip by electric and combustion car, side by side.",
    breakdown: (h, r, d, t) => `home ${h} · on the way ${r} · there ${d} · tolls ${t}`,
  },
};

const ICONS = { ev: "mdi:ev-station", ice: "mdi:gas-station", phev: "mdi:car-electric" };

const strings = (hass) => STRINGS[(hass?.locale?.language || hass?.language || "en").startsWith("pl") ? "pl" : "en"];

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

function duration(min) {
  const m = Math.round(min || 0);
  const h = Math.floor(m / 60);
  return h ? `${h} h ${String(m % 60).padStart(2, "0")} min` : `${m} min`;
}

function isRecommendation(st) {
  return st && Array.isArray(st.attributes?.plans) && "verdict" in st.attributes;
}

class JoulneyCard extends HTMLElement {
  static getConfigElement() {
    return document.createElement("joulney-card-editor");
  }

  static getStubConfig(hass) {
    const id = Object.keys(hass.states).find((e) => e.startsWith("sensor.") && isRecommendation(hass.states[e]));
    return { entity: id || "" };
  }

  setConfig(config) {
    if (!config) throw new Error("Invalid configuration");
    this._config = { show_verdict: true, ...config };
    this._key = null;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    const st = this._config?.entity ? hass.states[this._config.entity] : undefined;
    const key = `${st?.last_updated}|${hass.locale?.language || hass.language}|${hass.themes?.darkMode}`;
    if (key !== this._key) {
      this._key = key;
      this._render();
    }
  }

  getCardSize() {
    const n = this._hass?.states[this._config?.entity]?.attributes?.plans?.length || 2;
    return 2 + n + (this._config?.show_verdict ? 1 : 0);
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  _render() {
    if (!this._config) return;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    const hass = this._hass;
    const t = strings(hass);
    const st = hass && this._config.entity ? hass.states[this._config.entity] : undefined;
    let body;
    if (!this._config.entity || (st && !isRecommendation(st) && st.state !== "unavailable")) {
      body = `<p class="note">${esc(t.empty)}</p>`;
    } else if (!st) {
      body = `<p class="note">${esc(t.missing(this._config.entity))}</p>`;
    } else if (!isRecommendation(st)) {
      body = `<p class="note">${esc(t.waiting)}</p>`;
    } else {
      body = this._trip(st.attributes, st, t);
    }
    this.shadowRoot.innerHTML = `<style>${CSS}</style><ha-card>${body}</ha-card>`;
    const card = this.shadowRoot.querySelector("ha-card");
    card.addEventListener("click", () => this._moreInfo());
  }

  _trip(a, st, t) {
    const lang = this._hass.locale?.language || this._hass.language || "en";
    const money = (x) => new Intl.NumberFormat(lang, { style: "currency", currency: a.currency || "EUR", maximumFractionDigits: 0 }).format(x);
    const plans = a.plans || [];
    const feasible = plans.filter((p) => p.feasible);
    const cheapest = feasible.length ? feasible.reduce((x, y) => (y.cost.total < x.cost.total ? y : x)) : null;
    const fastest = feasible.length ? feasible.reduce((x, y) => (y.time_min.total < x.time_min.total ? y : x)) : null;
    const max = Math.max(...feasible.map((p) => p.cost.total), 1);
    const routes = new Set(plans.map((p) => p.route)).size;
    const places = a.places || [];
    const route = places.length ? (a.round_trip ? places.slice(0, -1) : places).join(" → ") : st.attributes.friendly_name;
    const when = st.attributes.generated ? new Date(st.attributes.generated) : null;
    const lanes = plans.map((p) => {
      const tags = [p === cheapest && t.cheapest, p === fastest && t.fastest].filter(Boolean);
      const c = p.cost;
      const tip = t.breakdown(money(c.home), money(c.en_route), money(c.destination), money(c.tolls));
      return `<li class="lane ${p.kind} ${p.feasible ? "" : "out"} ${p === cheapest ? "win" : ""}" title="${esc(tip)}">
        <div class="who"><ha-icon icon="${ICONS[p.kind] || "mdi:car"}"></ha-icon>
          <span class="name">${esc(p.vehicle)}</span>${routes > 1 ? `<span class="via">${esc(p.route_label || p.route)}</span>` : ""}
          ${tags.map((x) => `<span class="tag">${esc(x)}</span>`).join("")}</div>
        <div class="road" aria-hidden="true"><span style="--w:${p.feasible ? Math.max(4, (100 * c.total) / max).toFixed(1) : 0}%"></span></div>
        <div class="nums"><strong>${p.feasible ? esc(money(c.total)) : esc(t.noRange)}</strong>
          <span>${esc(duration(p.time_min.total))}${p.stops != null ? ` · ${esc(t.stops(p.stops))}` : ""}</span></div>
      </li>`;
    }).join("");
    return `<header>
        <h2>${esc(this._config.title || route)}</h2>
        <p>${esc(a.round_trip ? t.round : t.oneway)}${when ? ` · ${esc(t.updated)} ${esc(when.toLocaleString(lang, { weekday: "short", hour: "2-digit", minute: "2-digit" }))}` : ""}</p>
      </header>
      ${this._config.show_verdict && a.verdict ? `<p class="verdict">${esc(a.verdict)}</p>` : ""}
      <ul class="lanes">${lanes}</ul>`;
  }

  _moreInfo() {
    if (!this._config?.entity) return;
    this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: this._config.entity }, bubbles: true, composed: true }));
  }
}

const CSS = `
  ha-card { padding: 16px 16px 12px; cursor: pointer; }
  header h2 { margin: 0; font-size: 1.15rem; font-weight: 600; line-height: 1.3; color: var(--primary-text-color); }
  header p, .note { margin: 2px 0 0; font-size: .85rem; color: var(--secondary-text-color); }
  .verdict { margin: 12px 0 0; font-size: .95rem; line-height: 1.45; color: var(--primary-text-color);
    display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
  .lanes { list-style: none; margin: 14px 0 0; padding: 0; display: grid; gap: 12px; }
  .lane { display: grid; grid-template-columns: minmax(0, 1fr) auto; grid-template-areas: "who nums" "road nums"; column-gap: 12px; row-gap: 6px; align-items: center; }
  .who { grid-area: who; display: flex; align-items: center; gap: 6px; flex-wrap: wrap; min-width: 0; font-size: .95rem; color: var(--primary-text-color); }
  .who ha-icon { --mdc-icon-size: 18px; color: var(--lane); }
  .name { font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 100%; }
  .via { font-size: .8rem; color: var(--secondary-text-color); }
  .tag { font-size: .72rem; padding: 1px 7px; border-radius: 9px; background: color-mix(in srgb, var(--lane) 18%, transparent); color: var(--primary-text-color); }
  /* each car is a lane: the longer the stretch of road, the more the trip costs */
  .road { grid-area: road; position: relative; height: 10px; border-radius: 5px; background: var(--secondary-background-color, #e5e5e5); overflow: hidden; }
  .road span { position: absolute; inset: 0 auto 0 0; width: var(--w); border-radius: 5px; background: var(--lane);
    background-image: repeating-linear-gradient(90deg, transparent 0 10px, rgba(255,255,255,.55) 10px 18px);
    background-size: 100% 2px; background-repeat: no-repeat; background-position: 0 50%; background-color: var(--lane); }
  .nums { grid-area: nums; text-align: right; display: grid; gap: 2px; }
  .nums strong { font-size: 1.05rem; font-variant-numeric: tabular-nums; color: var(--primary-text-color); }
  .nums span { font-size: .8rem; color: var(--secondary-text-color); white-space: nowrap; }
  .lane.ev { --lane: var(--green-color, #43a047); }
  .lane.ice { --lane: var(--orange-color, #ef6c00); }
  .lane.phev { --lane: var(--teal-color, #009688); }
  .lane.out { opacity: .55; }
  .lane.out .road span { background: var(--disabled-text-color, #999); }
  @media (prefers-reduced-motion: no-preference) { .road span { transition: width .4s ease; } }
`;

class JoulneyCardEditor extends HTMLElement {
  setConfig(config) {
    this._config = { show_verdict: true, ...config };
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    if (this._form) this._form.hass = hass;
    else this._render();
  }

  _render() {
    if (!this._hass || !this._config) return;
    const t = strings(this._hass);
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.computeLabel = (s) => t[s.name === "show_verdict" ? "verdict" : s.name];
      this._form.addEventListener("value-changed", (e) => {
        this._config = e.detail.value;
        this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: this._config }, bubbles: true, composed: true }));
      });
      this.appendChild(this._form);
    }
    this._form.hass = this._hass;
    this._form.schema = [
      { name: "entity", required: true, selector: { entity: { integration: "joulney", domain: "sensor" } } },
      { name: "title", selector: { text: {} } },
      { name: "show_verdict", selector: { boolean: {} } },
    ];
    this._form.data = this._config;
  }
}

if (!customElements.get("joulney-card")) customElements.define("joulney-card", JoulneyCard);
if (!customElements.get("joulney-card-editor")) customElements.define("joulney-card-editor", JoulneyCardEditor);
window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "joulney-card")) {
  const t = STRINGS[(navigator.language || "en").startsWith("pl") ? "pl" : "en"];
  window.customCards.push({ type: "joulney-card", name: t.name, description: t.description, preview: true,
    documentationURL: "https://github.com/strzempa/joulney#home-assistant" });
}
