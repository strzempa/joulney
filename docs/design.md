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
