# Joulney web app – design notes

Written while applying the `frontend-design` and `web-design-guidelines` skills (December 2026).

## Brief

- **Subject:** planning a car trip – EV or combustion car – with costs, charging stops, weather and fee traps.
- **Audience:** drivers in Poland/Central Europe, often EV-curious, planning a specific trip (winter, a hotel night).
- **Primary job:** answer “which car is cheaper for *this* trip, by how much, and how do I charge it” in one glance,
  then give a step-by-step plan to follow on the road.

## Direction: road signage

The vocabulary of the road is the design language: motorway-sign blue, road-marking amber, the red of a warning
sign, asphalt grey, and a typeface drawn from highway lettering. The single bold element is the **verdict sign** –
the answer set like a blue motorway direction sign (white lettering, inner white border). Everything else stays
quiet: one white sheet for the form, plain tables and lists for results, no decorative cards or gradients.

## Tokens

| Token | Light | Dark | Use |
|---|---|---|---|
| `--asphalt` | `#22262b` | `#e9edf0` | text |
| `--verge` | `#eef1f3` | `#1b1e22` | page background |
| `--sheet` | `#ffffff` | `#24282d` | form sheet, inputs |
| `--sign` | `#1f4fa3` | `#6f9ae6` | primary, EV, the verdict sign |
| `--marking` | `#a35f00` (text) / `#e0a100` (fill) | `#f0b23c` | combustion car |
| `--warning` | `#c0281f` | `#ff8a7a` | idle-fee traps, errors |

**Type:** Overpass (variable, OFL; self-hosted, latin + latin-ext) – an open typeface derived from Highway
Gothic road-sign lettering. One family; weights 400 / 600 / 800. Scale (perfect fourth): 0.875 / 1 / 1.333 /
1.777 / 2.369 rem. Numbers use tabular figures. Sentence case everywhere; no all-caps labels.

**Layout:** two columns on desktop (form sheet left ~420 px, results right), one column on phones. Left-aligned
text, line length under 80 characters.

```
Joulney                                   PL | EN
┌───────────── sheet ─────────┐  ┌══════ verdict sign ═══════┐
│ Trip  from / to / dates     │  ║ Tesla … saves 197 zł …    ║
│ Vehicles  (EV ▍ / ICE ▍)     │  └═══════════════════════════┘
│ Stay  parking / charger     │  comparison table (plain)
│ [ Plan the trip ]           │  map
└─────────────────────────────┘  plans: disclosure list
```

## Principles

1. Spend boldness once – the verdict sign. No other filled panels.
2. EV vs combustion is encoded by colour **and** an icon + text, never colour alone.
3. Motion only answers the user (progress while planning); honour `prefers-reduced-motion`.
4. Copy says what happens and what to do next; errors explain the fix.

## Rejected defaults (self-review)

- Teal accent on rounded white cards with soft shadows (the “SaaS card kit”) → replaced by one sheet + plain
  results.
- `system-ui` stack → a typeface with a reason to be here (road lettering).
- Uppercase section labels, middle-dot meta strings (`A · B · C`), emoji as icons → sentence case, real
  structure, inline SVG icons.

## The trip wizard (December 2026)

The long form became a guided flow, one question per step: **route → dates → cars → at the destination →
summary**. The steps are a real sequence, so they are numbered – and the progress is drawn as the road itself: a
strip of asphalt (`--road`), the stretch already driven gets the amber centre line, and the current step is a
small direction sign with the same white inner border as the verdict sign (an echo, not a second bold element).

- Each step opens with the question set large (`--t-xl`, 800) and one line saying why it matters.
- Address fields are an ARIA 1.2 combobox over Photon (OpenStreetMap search made for typing); a picked place
  shows a check and its region, carries lat/lon to the engine and sets the currency from the origin's country.
  Not picked → one plain line saying what we will look up instead.
- Dates: quick picks with the real date under the label; a sentence restates the trip (“7 nights at the
  destination…”). Cars: add by kind, the model list grouped by kind, rarely needed settings folded away.
- Sentry is only asked when a Tesla is in the comparison.
- Back / next sit in a sticky bar at the bottom of the sheet; Enter moves on; on a problem the step says what to
  fix and focuses the field. A returning visit or a shared link opens at the summary, with “Change” per row.
- The route step has a small map under the fields: it mirrors them (A white, stops amber and numbered, B in sign
  blue, a dotted line between) and nudges them – a click sets the first empty end, a marker can be dragged. The
  fields stay the primary way in (keyboard, screen readers).
- Saved trips sit above the road as one folded line (“Saved trips (2)”), a plain list when opened – name, then cars,
  one way or back and the departure weekday in grey – with “Delete” as a link and an undo in the status line.
- Motion answers the user only: the new step slides in from the side it came from, the centre line extends;
  both are off with `prefers-reduced-motion`.

Rejected: a generic stepper of circles and a percentage bar (the default onboarding look); a modal wizard over
the page (the results column has to stay visible on desktop).

## Send to car (December 2026)

Every stop and the destination in the export list is a quiet text button, "Send to car: …", after the Google,
Apple and Waze links. It opens the phone's share sheet with the place's name, coordinates and a Google Maps link,
which the car makers' apps accept. On a computer it copies them instead (or opens the place in Google Maps when
the clipboard is refused). The hint under the list says to send the first charger first, because navigating to a
charger is what makes the car warm its battery. No account, no car API: the browser stays the only place the trip
lives. A direct send of the whole plan goes through Home Assistant, which already holds the car's credentials.
