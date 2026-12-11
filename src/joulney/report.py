"""Human-readable verdict, comparison table, step-by-step strategy and checklist (pl/en), plus JSON."""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .engine.breaks import Break
from .engine.legs import PLAN_B_MAX_KM, LegResult, Stop
from .engine.physics import cold_start_kwh
from .engine.queues import QueueRisk
from .engine.speed import SpeedAdvice
from .engine.stay import StayOption, StayResult
from .engine.wind_time import WindTime
from .models import EVProfile, ICEProfile, PHEVProfile
from .planner import ChargingAlternative, PlanResult, VehiclePlan

MSG: dict[str, dict[str, str]] = {
    "pl": {
        "title": "Joulney – plan podróży {o} → {d}",
        "round": "tam i z powrotem",
        "oneway": "w jedną stronę",
        "verdict_tradeoff": "Wybór {cheap} oszczędzi Ci {saving} względem {fast}, ale wydłuży podróż łącznie o {extra}.",
        "verdict_dominant": "{best} wygrywa w obu kategoriach: najtańszy ({cost}) i najszybszy ({time}).",
        "verdict_single": "{best}: koszt {cost}, czas {time}.",
        "verdict_route": "Trasa „{r}”: {cheap} taniej o {saving} niż {other}, {time}.",
        "verdict_head_slower": "Na tej samej trasie („{r}”) {cheap} wychodzi taniej o {saving} niż {other}, ale jedzie dłużej o {extra}.",
        "verdict_head_dominant": "Na tej samej trasie („{r}”) {cheap} wygrywa: taniej o {saving} niż {other} i nie wolniej.",
        "be_ev_cheaper": "{ev} jest tańszy od {ice}, dopóki średnia cena na ładowarkach w trasie nie przekroczy {x}/kWh (teraz {y}/kWh za {kwh} kWh, przy tych samych postojach).",
        "be_ice_cheaper": "{ev} byłby tańszy od {ice}, gdyby średnia cena na ładowarkach w trasie spadła poniżej {x}/kWh (teraz {y}/kWh za {kwh} kWh, przy tych samych postojach).",
        "be_never": "{ev} nie wygra z {ice} nawet przy darmowych ładowarkach w trasie – różnicę robią pozostałe koszty.",
        "verdict_strategies": "Różne trasy, różne auta: najtańsza opcja to {cheap} ({c1}, {t1}), najszybsza – {fast} ({c2}, {t2}).",
        "slower_by": "wolniej o {d}", "faster_by": "szybciej o {d}", "same_time": "w podobnym czasie",
        "table": "Porównanie",
        "col_vehicle": "Pojazd [trasa]", "col_energy": "Energia/paliwo", "col_tolls": "Opłaty drog.",
        "col_total": "Razem", "col_drive": "Jazda", "col_stops": "Postoje", "col_time": "Czas łącznie",
        "breakdown": "  dom {home} · trasa {route} · u celu {dest} · drogi {tolls}",
        "strategy": "Strategia – {v}",
        "start_ev": "{t} start z {soc:.0f}% baterii ({temp} po drodze, śr. zużycie {cons} kWh/100 km).",
        "start_ice": "{t} start z {lvl:.0f}% baku (śr. spalanie {cons} l/100 km).",
        "kw_assumed": "moc nieznana, przyjęto {kw:.0f} kW",
        "stop_charge": "{t} {name} ({kw}, km {km:.0f}): ładuj {a:.0f}% → {b:.0f}% (~{m:.0f} min, ~{cost}, {price}/kWh{conf}).",
        "stop_refuel_at": "{t} tankowanie: {name} ({cc}, km {km:.0f}, {where}): {l:.0f} l × {price} = {cost}.",
        "st_on_road": "przy trasie",
        "st_off": "{d} km od trasy, ~{m:.0f} min zjazdu",
        "st_e10": "   ↳ cena za E10 – większość aut benzynowych po 2011 r. je przyjmuje (sprawdź klapkę wlewu).",
        "st_alts": "   ↳ inne w pobliżu: {items}.",
        "st_alt": "{name} (km {km:.0f}, {where}) {price}/l, {diff} za to tankowanie",
        "st_today": "Ceny konkretnych stacji to ostatnie zgłoszone ({src}) – w dniu wyjazdu mogą być trochę inne.",
        "w_fuel_stations_failed": "Serwis z cenami stacji ({cc}) nie odpowiedział – tam liczę średnią krajową.",
        "w_fuel_stations_no_key": "{cc}: ceny konkretnych stacji wymagają Twojego darmowego klucza Tankerkönig (creativecommons.tankerkoenig.de) – bez niego liczę średnią krajową.",
        "pn_fill_before_here": "   ↳ do pełna: dalej przy trasie litr kosztuje {price}.",
        "pn_only_to_station": "   ↳ tylko tyle, by dojechać do tańszej stacji: {where} ({price}/l).",
        "stop_refuel": "{t} tankowanie ({cc}, km {km:.0f}): {l:.0f} l × {price} = {cost}{conf}.",
        "last_stop": "   ↳ ostatni postój przed celem: ładuj tylko do {b:.0f}% – wystarczy na dojazd z ~{arr:.0f}% buforem; powyżej 80% moc spada, a koszt rośnie.",
        "cheaper_here": "   ↳ doładowanie tutaj do {b:.0f}% wychodzi taniej niż dokupienie tej energii u celu lub w drodze powrotnej.",
        "arrive": "{t} przyjazd do celu z ~{soc:.0f}%.",
        "arrive_at": "{t} przyjazd: {place}, z ~{soc:.0f}%.",
        "arrive_at_ice": "{t} przyjazd: {place}, z {lvl:.0f}% baku.",
        "depart_from": "{t} wyjazd: {place}, z ~{soc:.0f}% ({temp} po drodze, śr. zużycie {cons} kWh/100 km).",
        "depart_from_ice": "{t} wyjazd: {place}, z {lvl:.0f}% baku.",
        "night_dest": "Noc u celu", "night_at": "Postój – {place}",
        "ck_no_charge_stop": "{place}: nie ładuj na postoju – przy wyjeździe ~{soc:.0f}%, wystarczy na dalszą trasę.",
        "arrive_ice": "{t} przyjazd do celu z {lvl:.0f}% baku.",
        "night": "{where} ({h:.0f} h, min. {tmin}, {parking}): ubytek ~{d}% bez Sentry / ~{ds}% z Sentry; mróz chwilowo „zamrozi” jeszcze ~{cold:.0f}% (wróci po rozgrzaniu).",
        "garage": "garaż", "outdoor": "pod chmurką",
        "stay_none": "Nie ładuj u celu: rano będzie ~{soc:.0f}%. Najtańsza opcja w bilansie całej podróży.",
        "stay_ac": "Ładuj na „{name}”: podłącz o {plug}, ładowanie skończy się ok. {done}, odłącz o {unplug} (do {target:.0f}%, energia {energy}, opłata postojowa {idle}). Rano ~{soc:.0f}%.",
        "trap": "⚠ Pułapka: „{name}” podłączone od {plug} do {unplug} = {fee} opłat postojowych za {windows}. {why}",
        "why_session": "Opłata liczy się od startu sesji – ograniczenie mocy ładowania w aucie jej NIE omija.",
        "why_complete": "Opłata liczy się po zakończeniu ładowania.",
        "depart_back": "{t} wyjazd w drogę powrotną z ~{soc:.0f}%.",
        "home": "{t} powrót do domu z ~{lvl:.0f}%; dobicie do {start:.0f}% w domu: {cost}.",
        "checklist": "Checklista – {v}",
        "ck_before": "Przed startem",
        "ck_route": "W trasie",
        "ck_night": "Na noclegu",
        "ck_return": "Przed powrotem",
        "ck_charge_home": "Naładuj do {soc:.0f}% w najtańszym oknie taryfy domowej ({win}, {price}/kWh).",
        "ck_charge_home_flat": "Naładuj do {soc:.0f}% w domu ({price}/kWh).",
        "ck_charge_home_dyn": "Naładuj do {soc:.0f}% w domu w najtańszych godzinach: {runs} – średnio {price}/kWh (cena giełdowa + opłaty).",
        "ck_charge_home_dyn_typ": "Naładuj do {soc:.0f}% w domu w najtańszych godzinach; na typowy dzień z ostatniego tygodnia to {runs}, średnio {price}/kWh. Ceny na kolejny dzień giełda podaje ok. 13:00 – wtedy sprawdź godziny.",
        "w_market_prices_missing": "Nie udało się pobrać cen giełdowych prądu dla strefy {zone} – ładowanie w domu liczę po typowej cenie, wpisz stałą cenę, jeśli ją znasz.",
        "w_market_zone_unknown": "Dla kraju {cc} nie znam strefy cenowej giełdy prądu – ładowanie w domu liczę po typowej cenie; wpisz stałą cenę albo podaj strefę (zone).",
        "ck_precond_home": "Rozgrzej kabinę i baterię na kablu 20–30 min przed wyjazdem (na zewnątrz {temp}).",
        "ck_nav_charger": "Ustaw ładowarkę jako cel w nawigacji auta – bateria sama się przygotuje do szybkiego ładowania.",
        "ck_stop": "Postój: {name} – do {b:.0f}%.",
        "ck_queue": "{name} wypada w szczycie ({why}) – licz się z kolejką ~{a}–{b} min{alt}.",
        "ck_queue_alt": " albo jedź do {name}",
        "phev_leg": "   ↳ bateria {a:.0f}% → {b:.0f}%: ~{km:.0f} km na prądzie ({kwh} kWh), reszta jako hybryda ({l} l).",
        "phev_leg_empty": "   ↳ bateria pusta – cały odcinek jako hybryda ({l} l).",
        "phev_mode_first": "   ↳ tryb EV od startu{until}, potem hybryda.",
        "phev_mode_until": " aż do wyczerpania baterii (ok. km {km:.0f})",
        "phev_mode_all": "   ↳ tryb EV przez cały odcinek – baterii wystarczy.",
        "phev_modes": "   ↳ EV na: {ev}; poza tym tryb Hold (bateria na później){end}.",
        "phev_modes_end": ", bateria skończy się ok. km {km:.0f}",
        "phev_home": "{t} powrót do domu z ~{lvl:.0f}% baku i {soc:.0f}% baterii; w domu paliwo do {start:.0f}% i ładowanie: {cost}.",
        "phev_title": "Hybryda plug-in – {v}",
        "phev_sum": "Na prądzie ~{ev:.0f} z {km:.0f} km ({pct:.0f}%), z baterii {kwh} kWh; paliwo {l} l (śr. {cons} l/100 km).",
        "phev_charged": "Ładowanie: {how}.",
        "phev_how_home": "w domu ({kwh} kWh po powrocie)", "phev_how_stays": "na postoju z noclegiem {kwh} kWh",
        "phev_how_route": "DC w trasie {kwh} kWh", "phev_how_none": "żadne – jedziesz jako zwykła hybryda",
        "phev_found": "Ładowarka przy celu znaleziona automatycznie: {name}, {walk} m pieszo.",
        "phev_nw_dest": "Ładowanie u celu się tu nie opłaca – prąd kosztowałby więcej niż paliwo, które by zastąpił (litr ~{fuel}).",
        "phev_nw_route_dc": "Postój DC w trasie się nie opłaca – przy małej baterii czas i cena prądu przeważają nad paliwem.",
        "phev_gain": "Tryby z planu (EV tam, gdzie prąd daje najwięcej, Hold gdzie indziej) oszczędzają ~{l} l ({money}) względem jazdy na prądzie od startu.",
        "phev_opts": "Sposoby ładowania (koszt całej podróży, czas, km na prądzie):",
        "phev_opt": "{name}: {cost} ({d}), {time}, na prądzie ~{km:.0f} km{mark}",
        "phev_opt_plan": " ← plan",
        "phev_c_none": "bez ładowania", "phev_c_home": "dom", "phev_c_dest_ac": "AC u celu", "phev_c_dest_dc": "DC u celu",
        "phev_c_route_dc": "DC w trasie",
        "phev_note": "Tryb Hold (zachowanie baterii) i tryb EV włączysz przyciskiem lub w menu jazdy; na prądzie auto jedzie do ~{v:.0f} km/h. Ładowanie DC w trasie rzadko się opłaca przy małej baterii – paliwo tankujesz w 10 minut.",
        "ck_phev_home": "Naładuj baterię do {soc:.0f}% w domu (taryfa {price}/kWh).",
        "ck_phev_hold": "Na trasie włączaj tryby według planu (EV / Hold).",
        "tou_cheap": "   ↳ tańsze godziny {win}{days}: {cheap}/kWh zamiast {usual} – oszczędzasz ~{save}.",
        "tou_wait": "   ↳ od {at} tańsze godziny {win}{days}: {cheap}/kWh zamiast {now} – podłączenie wtedy (+{m:.0f} min) oszczędzi ~{save}{worth}.",
        "tou_worth": ", opłaca się", "tou_break": " – warto, jeśli i tak robisz dłuższą przerwę",
        "tou_days_mon-fri": " (pn–pt)", "tou_days_sat-sun": " (sob–nd)", "tou_days": " ({d})",
        "queue": "   ↳ szczyt – {why}: {where}{stalls}; licz się z kolejką ~{a}–{b} min.",
        "queue_motorway": "stacja przy autostradzie", "queue_off": "stacja poza autostradą",
        "queue_quieter": "   ↳ spokojniej: {name} ({where}{stalls}, {kw}, {price}/kWh) – kolejka ~{q} min; w sumie ok. {m} min krócej{cost}.",
        "queue_ahead": "{d} km dalej", "queue_behind": "{d} km wcześniej", "queue_off_route": ", {d} od trasy",
        "q_before_long": "dzień przed długim weekendem", "q_start_long": "początek długiego weekendu",
        "q_end_long": "powroty z długiego weekendu", "q_long": "długi weekend", "q_xmas": "przed świętami",
        "q_summer_weekend": "wakacyjny weekend", "q_summer": "wakacje", "q_school": "ferie szkolne",
        "q_summer_start": "początek wakacji", "q_summer_end": "powroty z wakacji",
        "q_school_start": "początek ferii", "q_school_end": "powroty z ferii",
        "q_friday": "piątkowe popołudnie",
        "ck_stop_b": "Postój: {name} – do {b:.0f}%. Gdyby nie działała: {backup}.",
        "break": "{t} przerwa {m:.0f} min (ok. km {km:.0f}) – po {h} jazdy.",
        "rest_stretch": "   ↳ zostań {m:.0f} min dłużej – to i tak Twoja przerwa.",
        "lunch": "   ↳ wypada w porze obiadu – dobry moment na posiłek.",
        "pn_fill_before": "   ↳ do pełna: dalej ({cc}) litr kosztuje {price}.",
        "pn_only_to": "   ↳ tylko tyle, by dojechać tam, gdzie taniej ({cc}, {price}/l).",
        "pn_only_home": "   ↳ tylko tyle, by dojechać do domu – tam zatankujesz taniej ({price}/l).",
        "pn_charge_before": "   ↳ naładuj tu więcej: dalej ({cc}) ładowanie kosztuje zwykle ~{price}/kWh.",
        "pn_charge_less": "   ↳ tylko tyle, by dojechać do następnej ładowarki – tam ({cc}) taniej, ~{price}/kWh.",
        "prices": "Ceny w krajach na trasie",
        "prices_route": "Trasa „{r}”:",
        "prices_row": "{cc}: {items}",
        "prices_dc": "ładowanie DC ~{price}/kWh",
        "prices_saving": "{v}: tankowanie z myślą o tych cenach – {x} taniej niż tankowanie do pełna, gdy kończy się paliwo.",
        "prices_note": "Paliwo: średnie krajowe (Weekly Oil Bulletin). Ładowanie: typowa cena ładowarek na tej trasie (dane społecznościowe, szacunek).",
        "breaks_note": "Czas obejmuje przerwy, które i tak byś zrobił: {m} min co {h} jazdy (postój na ładowanie lub tankowanie liczy się jako przerwa).",
        "plan_b": "   ↳ plan B, gdyby nie działała: {name} ({where}, {kw}, {price}/kWh) – dojedziesz z ~{lvl:.0f}%.",
        "plan_b_ahead": "{d} km dalej", "plan_b_behind": "{d} km wstecz", "plan_b_near": "w pobliżu, {d} km",
        "plan_b_none": "   ↳ ⚠ brak planu B: gdyby ta ładowarka nie działała, z ~{lvl:.0f}% nie dojedziesz do innej w promieniu {r} km. Zaplanuj wcześniejszy postój albo większy zapas.",
        "speed_tip": "   ↳ przy {temp} jedź maks. {cap} km/h zamiast {top}: zużycie {c1} zamiast {c0} kWh/100 km{stops}, {saving} taniej, {extra}. Zużycie przy limicie: {table}.",
        "speed_stops": ", postojów {n1} zamiast {n0}",
        "warmup": "   ↳ rozgrzanie wychłodzonej kabiny i baterii na starcie: ~{kwh} kWh (~{pct:.0f}% baterii){where}.",
        "warmup_garage": " – auto stoi w garażu ({temp})",
        "warmup_outside": " – auto stoi na zewnątrz; z garażu byłoby ~{g} kWh",
        "alts": "Inne sposoby ładowania – {v}",
        "alt_recommended": "Polecany (plan wyżej)",
        "stress": "Czy na pewno dojadę? – {v}",
        "stress_how": "Plan przeliczony w gorszych warunkach niż prognoza: o {c:.0f}°C zimniej, zużycie +{w:.0f}% (wiatr w twarz, mokra droga), ładowarki o {q:.0f}% wolniejsze i {min:.0f} min kolejki na każdym postoju.",
        "stress_ok": "Tak, plan się trzyma: najniżej {low}% {where}.",
        "stress_tight": "Na styk: najniżej {low}% {where}. {fix}",
        "stress_fails": "Nie: prądu zabraknie {where} (wychodzi {low}%). {fix}",
        "stress_where_stop": "na dojeździe do {name}", "stress_where_dest": "na dojeździe do celu",
        "stress_where_home": "na dojeździe do domu",
        "stress_fix": "Spokojniej będzie, jeśli na postoju {name} naładujesz do {to:.0f}% zamiast {now:.0f}%.",
        "stress_fix_start": "Spokojniej będzie, jeśli przed wyjazdem naładujesz do {to:.0f}% zamiast {now:.0f}%.",
        "stress_fix_more": "Nawet 100% na postoju {name} nie wystarczy – zaplanuj dodatkowy postój albo jedź wolniej.",
        "stress_fix_more_start": "Nawet 100% na starcie nie wystarczy – zaplanuj dodatkowy postój albo jedź wolniej.",
        "stress_time": "Podróż wydłuży się wtedy o ok. {d}.",
        "stress_no_b": "Postoje bez planu B: {n} – tam awaria ładowarki oznacza szukanie innej poza zasięgiem.",
        "leg_out": "Tam", "leg_back": "Powrót",
        "night_title": "Nocleg po drodze?",
        "night_route": "Trasa „{r}”:",
        "night_leg": "Odcinek {a} → {b}",
        "night_why_long": "{leg}: z postojami i przerwami {t} – dłużej niż {h} w jeden dzień.",
        "night_why_late": "{leg}: przyjazd {at} – późnym wieczorem.",
        "night_why_both": "{leg}: z postojami i przerwami {t}, przyjazd {at}.",
        "night_hotel": "Nocleg: {name}{city} – km {km:.0f} odcinka, {d} od trasy{charger}. Wyjazd {dep}.",
        "night_charger": "; ładowarka {kw} {m:.0f} m od hotelu",
        "night_no_charger": "; bez ładowarki przy hotelu",
        "night_no_hotel": "Nocleg w okolicy km {km:.0f} odcinka (OpenStreetMap nie zna tam hotelu przy trasie). Wyjazd {dep}.",
        "night_others": "Inne hotele z ładowarką w okolicy: {names}.",
        "night_plan": "{v}: z noclegiem {cost} ({delta} wobec jazdy bez noclegu), postojów w trasie {n2} zamiast {n1}.",
        "night_days": "   ↳ {leg}: {a} do hotelu + {b} następnego dnia{soc}.",
        "night_soc": "; z hotelu wyjeżdżasz z {soc:.0f}%{cost}",
        "night_soc_cost": " (ładowanie w hotelu {cost})",
        "night_days_n": "   ↳ {leg}: {days}{soc}.",
        "night_day": "dzień {d}: {t}",
        "night_socs": "; z hoteli wyjeżdżasz z {socs}",
        "dest_title": "Ładowanie u celu",
        "dest_base": "Bez ładowania u celu (plan wyżej): {v} – {cost}, {time}; z celu wyjeżdżasz z {soc:.0f}%.",
        "dest_opt": "{name} – {kw}{op}, {walk} od celu, {price}/kWh",
        "dest_plan": "{v}: {cost} ({dcost}), {time} ({dtime}), postojów w trasie {n2} zamiast {n1}; {when}, wyjeżdżasz z {soc:.0f}%.",
        "dest_when": "podłącz {a}, odłącz {b}", "dest_no_charge": "ładowanie tu się nie przyda",
        "dest_worse": "{v}: nie opłaca się ({dcost}, {dtime}).",
        "dest_same": "{v}: bez zmian – i tak lepiej ładować po drodze.",
        "dest_needed": "{v}: bez niej plan się nie domyka – z nią {cost}, {time}; {when}, wyjeżdżasz z {soc:.0f}%.",
        "dest_best_needed": "Najlepiej: {name} – {v} dopiero z nią dojedzie.",
        "dest_best": "Najlepiej: {name} – {v}: {save} taniej i {time} krócej.",
        "dest_best_cost": "Najlepiej: {name} – {v}: {save} taniej.",
        "dest_best_time": "Najlepiej: {name} – {v}: {time} krócej.",
        "dest_hint": "Plan wyżej zakłada, że u celu nie ładujesz. Żeby uwzględniał ładowarkę, wpisz ją jako ładowarkę u celu (w aplikacji przycisk „Użyj”). Ładowarki z OpenStreetMap/EIPA w promieniu {r} m, ceny z danych społecznościowych – sprawdź dostępność na miejscu.",
        "load_title": "Ładunek",
        "load_roof_box": "Box dachowy", "load_roof_bikes": "Rowery na dachu", "load_rear_bikes": "Rowery na haku",
        "load_trailer": "Przyczepa", "load_caravan": "Przyczepa kempingowa",
        "load_what": "{what} ({kg} kg): własny opór powietrza i masa – {items}.",
        "load_item": "{v} {pct} zużycia ({amt})",
        "load_roof": "Z ładunkiem na dachu liczę najwyżej {v} km/h – tyle zwykle dopuszczają producenci boxów i bagażników.",
        "load_limits": "Limity z przyczepą na trasie (autostrada / poza miastem): {items}.",
        "load_limit": "{cc} {m}/{r} km/h",
        "load_unhitch": "Przy każdym ładowaniu doliczam {m} min na odpięcie i podpięcie przyczepy – do większości ładowarek wjeżdża się przodem, w zatoczkę.",
        "load_note": "Limity dla zestawu do 3,5 t z mapy TCS (maj 2026).",
        "load_note_de": " W Niemczech 100 km/h na autostradzie tylko z homologacją Tempo 100.",
        "w_tow_toll_class": "Z przyczepą na płatnych odcinkach ({cc}) obowiązuje wyższa kategoria niż dla osobówki – opłaty w planie są dla samego auta.",
        "w_tow_vignette": "Przyczepa potrzebuje osobnej winiety ({cc}) – nie ma jej w kosztach.",
        "ck_tow": "Sprawdź w dowodzie rejestracyjnym dopuszczalną masę przyczepy z hamulcem (pole O.1) – ta ma {kg} kg z bagażem.",
        "ck_roof": "Sprawdź dopuszczalne obciążenie dachu w instrukcji auta i dokręć mocowania po pierwszych kilkudziesięciu km.",
        "wind_title": "Wiatr na trasie",
        "wind_route": "Trasa {r}:",
        "wind_leg": "{leg}: średnio ~{w} km/h {dir} – {items}.",
        "wind_calm": "{leg}: wiatr słaby albo boczny – zużycie prawie bez zmian.",
        "wind_head": "w twarz", "wind_tail": "w plecy",
        "wind_item": "{v} {pct} zużycia ({amt})",
        "wind_time": "   ↳ mniej wiatru: wyjazd {when} zamiast {at} – średnio {w1} zamiast {w0}; {items}{arrive}.",
        "wind_time_item": "{v} {amt} (~{val})", "wind_time_later": ", na miejscu ok. {h} później",
        "wind_time_earlier": ", na miejscu ok. {h} wcześniej", "wind_kmh_head": "{w} km/h w twarz",
        "wind_kmh_tail": "{w} km/h w plecy", "ck_wind": "Rozważ wyjazd {when} zamiast {at} – mniej wiatru w twarz, {val} taniej ({v}).",
        "wind_note": "Wiatr z prognozy Open-Meteo (10 m nad ziemią) względem kierunku jazdy na każdym odcinku; przy aucie jest słabszy, co już uwzględniono w zużyciu, postojach i kosztach.",
        "wind_proxy": "Wiatr nieuwzględniony – wyjazd jest poza 16-dniowym horyzontem prognozy, a wiatr sprzed roku to przypadek. Zostanie wliczony, gdy prognoza będzie dostępna.",
        "sh_title": "Noclegi z ładowarką na miejscu",
        "sh_place": "{p} (w promieniu {r:.0f} km):",
        "sh_hotel": "{name}{city} – {d} od celu; ładowarka {kw}{op} {m:.0f} m od hotelu.",
        "sh_none": "{p}: w promieniu {r:.0f} km OpenStreetMap nie zna hotelu z ładowarką obok.",
        "sh_hint": "Plan zakłada, że na miejscu nie ładujesz. Jeśli wybierzesz taki hotel, dodaj jego ładowarkę jako ładowarkę u celu – plan policzy ładowanie przez noc.",
        "sh_note": "Ładowarka obok hotelu nie musi należeć do hotelu ani być wolna dla gości – zapytaj przy rezerwacji. Ceny pokoi to zgrubny szacunek według gwiazdek i kraju; prawdziwą cenę na Twoje daty pokaże link do Bookingu. Dane z OpenStreetMap.",
        "night_note": "Cena noclegu (szacunek wyżej) nie jest wliczona w koszt jazdy – prawdziwą na Twoje daty pokaże link do Bookingu. Hotele i ładowarki z OpenStreetMap – sprawdź je przed rezerwacją.",
        "hotel_price": "~{lo}–{hi} za noc", "hotel_price_n": "~{lo}–{hi} za noc, {n} {nights} ~{tlo}–{thi}",
        "hotel_est": " (szacunek{stars})", "hotel_stars": " dla {s}★",
        "hotel_site": "Strona hotelu", "hotel_booking": "Booking {d}", "hotel_map": "Mapa",
        "subs": "Abonament na ten wyjazd? – {v}",
        "subs_yes": "{name} ({fee}/mies.): z nim ta podróż kosztowałaby {with_} zamiast {now} (z opłatą) – {saving} taniej{time}. Ładowałbyś: {stops}. Po wyjeździe możesz zrezygnować.",
        "subs_no": "{name} ({fee}/mies.) się nie opłaca: nawet ładując w tej sieci ({kwh} kWh) zapłacisz z opłatą {with_}, o {loss} więcej.{be}",
        "subs_be": " Zwraca się od ~{kwh:.0f} kWh ładowania w tej sieci w miesiącu.",
        "subs_cheaper_elsewhere": " Na tej trasie inne sieci wychodzą taniej nawet bez abonamentu.",
        "subs_time_more": ", {d} dłużej", "subs_time_less": ", {d} krócej",
        "subs_note": "Ceny abonamentów z danych społecznościowych – przed zakupem sprawdź je w aplikacji operatora.",
        "subs_app": "{name} (bez opłaty miesięcznej, wystarczy aplikacja lub karta): ta podróż kosztowałaby {with_} zamiast {now} – {saving} taniej{time}. Płaciłbyś nią na: {stops}.",
        "subs_term": " Umowa na min. {m} mies. – w kwocie jest {total} opłat.",
        "paid_with": " z {name}",
        "w_subs_unknown": "Nie znam abonamentu „{name}” – plan liczy tam ceny bez niego. Sprawdź nazwę na liście abonamentów (w CLI: joulney subscriptions).",
        "alt_cheapest": "Najtańszy", "alt_fastest": "Najszybszy",
        "alt_fewest_stops": "Najmniej postojów", "alt_network": "Tylko {n}", "alts_hidden": "Inne sposoby ładowania schowane – ładowanie w trasie ograniczone do: {n} (Twoje ustawienie).",
        "alt_fallback": " (sieć ma luki – część postojów u innych)",
        "alt_line": "{label}: {cost}, {time}, postojów {n}{delta}",
        "alt_delta": " ({dc} / {dt} wobec polecanego)",
        "alt_no_stops": "bez ładowania w trasie",
        "speed_extra": "{d} dłużej", "speed_same": "w podobnym czasie",
        "speed_eco": "   ↳ najekonomiczniej: {cap} km/h – {saving} taniej niż przy {top} km/h, {extra} ({c} kWh/100 km).",
        "ck_speed": "Tempomat maks. {cap} km/h{where} – powyżej zużycie przy {temp} rośnie szybciej niż zyskujesz czasu.",
        "ck_sentry_off": "Wyłącz Sentry Mode na noc – zaoszczędzisz ~{pct}% baterii ({why}).",
        "ck_sentry_garage": "parking w garażu", "ck_sentry_cold": "mróz i długi postój",
        "ck_plug": "Podłącz „{name}” o {plug}, odłącz o {unplug}.",
        "ck_avoid": "Unikaj podłączenia w godzinach: {windows}.",
        "ck_no_charge": "Nie ładuj u celu – rano ~{soc:.0f}%, wystarczy do pierwszej ładowarki w drodze powrotnej.",
        "ck_precond_back": "Rano włącz klimatyzację/ogrzewanie z wyprzedzeniem; nawiguj do pierwszej ładowarki ({name}).",
        "ck_refuel": "Tankuj: {where} ({price}/l).",
        "ck_tolls": "Opłaty drogowe: {items}.",
        "warnings": "Uwagi",
        "w_weather_proxy": "Data poza zasięgiem 16-dniowej prognozy – pogoda z tego samego okresu rok wcześniej.",
        "w_chargers_assumed": "Brak danych o ładowarkach dla trasy „{v}” – przyjęto ładowarkę DC co ~60 km.",
        "w_toll_unknown": "Płatny odcinek bez danych cenowych w {cc} (~{km} km) – pomoż uzupełnić data/tolls.json.",
        "w_unreachable": "{v}: przy tych ustawieniach nie dojedziesz – brakuje ładowarek w zasięgu.",
        "w_arrival_below_target": "{v}: dojazd poniżej zakładanego bufora.",
        "w_full_charge_insufficient": "{v}: nawet 100% może nie wystarczyć na odcinek bez ładowarek.",
        "w_networks_fallback": "{v}: same wybrane sieci (np. Superchargery) nie wystarczą na tej trasie – plan korzysta też z innych ładowarek.",
        "w_return_before_arrival": "{v}: godzina powrotu jest wcześniejsza niż przewidywany przyjazd.",
        "w_price_estimate": "Ceny ładowarek w trasie są szacunkowe (brak otwartego API cen) – zweryfikuj w aplikacji operatora.",
        "sources": "Źródła danych",
        "nav_title": "Nawigacja (Google Maps, postoje jako punkty pośrednie)",
        "nav_hint": "GPX, kalendarz i harmonogram do wysłania: joulney plan … --export KATALOG albo przyciski w aplikacji.",
        "est": " · szacunek",
        "est_eipa": " · cennik z EIPA",
    },
    "en": {
        "title": "Joulney – trip plan {o} → {d}",
        "round": "round trip",
        "oneway": "one way",
        "verdict_tradeoff": "Choosing {cheap} saves you {saving} compared with {fast}, but adds {extra} to the trip.",
        "verdict_dominant": "{best} wins on both: cheapest ({cost}) and fastest ({time}).",
        "verdict_single": "{best}: cost {cost}, time {time}.",
        "verdict_route": "Route “{r}”: {cheap} is {saving} cheaper than {other}, {time}.",
        "verdict_head_slower": "On the same route (“{r}”) {cheap} is {saving} cheaper than {other}, but takes {extra} longer.",
        "verdict_head_dominant": "On the same route (“{r}”) {cheap} wins: {saving} cheaper than {other} and no slower.",
        "be_ev_cheaper": "{ev} is cheaper than {ice} as long as the average price at chargers on the way stays below {x}/kWh (now {y}/kWh for {kwh} kWh, with the same stops).",
        "be_ice_cheaper": "{ev} would be cheaper than {ice} if the average price at chargers on the way fell below {x}/kWh (now {y}/kWh for {kwh} kWh, with the same stops).",
        "be_never": "{ev} does not beat {ice} even with free chargers on the way – the other costs make the difference.",
        "verdict_strategies": "Across routes and cars: the cheapest option is {cheap} ({c1}, {t1}), the fastest is {fast} ({c2}, {t2}).",
        "slower_by": "{d} slower", "faster_by": "{d} faster", "same_time": "in about the same time",
        "table": "Comparison",
        "col_vehicle": "Vehicle [route]", "col_energy": "Energy/fuel", "col_tolls": "Tolls",
        "col_total": "Total", "col_drive": "Driving", "col_stops": "Stops", "col_time": "Total time",
        "breakdown": "  home {home} · en route {route} · destination {dest} · tolls {tolls}",
        "strategy": "Strategy – {v}",
        "start_ev": "{t} depart with {soc:.0f}% ({temp} on the way, avg {cons} kWh/100 km).",
        "start_ice": "{t} depart with {lvl:.0f}% fuel (avg {cons} l/100 km).",
        "kw_assumed": "power unknown, assuming {kw:.0f} kW",
        "stop_charge": "{t} {name} ({kw}, km {km:.0f}): charge {a:.0f}% → {b:.0f}% (~{m:.0f} min, ~{cost}, {price}/kWh{conf}).",
        "stop_refuel_at": "{t} refuel: {name} ({cc}, km {km:.0f}, {where}): {l:.0f} l × {price} = {cost}.",
        "st_on_road": "on the route",
        "st_off": "{d} km off the route, ~{m:.0f} min detour",
        "st_e10": "   ↳ the price is for E10 – most petrol cars from 2011 on take it (check the filler flap).",
        "st_alts": "   ↳ others nearby: {items}.",
        "st_alt": "{name} (km {km:.0f}, {where}) {price}/l, {diff} for this fill",
        "st_today": "Prices at each station are the latest reported ({src}) – on the day of the trip they may differ a little.",
        "w_fuel_stations_failed": "The station price service ({cc}) did not answer – the national average is used there.",
        "w_fuel_stations_no_key": "{cc}: prices at each station need your own free Tankerkönig key (creativecommons.tankerkoenig.de) – without it the national average is used.",
        "pn_fill_before_here": "   ↳ fill up: further along the route a litre costs {price}.",
        "pn_only_to_station": "   ↳ only enough to reach a cheaper station: {where} ({price}/l).",
        "stop_refuel": "{t} refuel ({cc}, km {km:.0f}): {l:.0f} l × {price} = {cost}{conf}.",
        "last_stop": "   ↳ last stop before the destination: charge only to {b:.0f}% – enough to arrive with a ~{arr:.0f}% buffer; above 80% power drops and cost rises.",
        "cheaper_here": "   ↳ topping up to {b:.0f}% here is cheaper than buying that energy at the destination or on the way back.",
        "arrive": "{t} arrive with ~{soc:.0f}%.",
        "arrive_at": "{t} arrive in {place} with ~{soc:.0f}%.",
        "arrive_at_ice": "{t} arrive in {place} with {lvl:.0f}% fuel.",
        "depart_from": "{t} leave {place} with ~{soc:.0f}% ({temp} on the way, avg {cons} kWh/100 km).",
        "depart_from_ice": "{t} leave {place} with {lvl:.0f}% fuel.",
        "night_dest": "Night at destination", "night_at": "Stay in {place}",
        "ck_no_charge_stop": "{place}: no charging there – ~{soc:.0f}% when leaving is enough for the next leg.",
        "arrive_ice": "{t} arrive with {lvl:.0f}% fuel.",
        "night": "{where} ({h:.0f} h, min {tmin}, {parking}): drain ~{d}% without Sentry / ~{ds}% with Sentry; cold will also hide ~{cold:.0f}% temporarily.",
        "garage": "garage", "outdoor": "outdoors",
        "stay_none": "Do not charge at the destination: ~{soc:.0f}% in the morning. Cheapest over the whole trip.",
        "stay_ac": "Charge at “{name}”: plug in at {plug}, done around {done}, unplug at {unplug} (to {target:.0f}%, energy {energy}, idle fee {idle}). ~{soc:.0f}% in the morning.",
        "trap": "⚠ Trap: “{name}” plugged in {plug}–{unplug} = {fee} idle fees for {windows}. {why}",
        "why_session": "Billed from session start – throttling the car's charging power does NOT avoid it.",
        "why_complete": "Billed after charging completes.",
        "depart_back": "{t} head back with ~{soc:.0f}%.",
        "home": "{t} home with ~{lvl:.0f}%; topping up to {start:.0f}% at home: {cost}.",
        "checklist": "Checklist – {v}",
        "ck_before": "Before departure", "ck_route": "On the road", "ck_night": "Overnight", "ck_return": "Before returning",
        "ck_charge_home": "Charge to {soc:.0f}% in the cheapest home window ({win}, {price}/kWh).",
        "ck_charge_home_flat": "Charge to {soc:.0f}% at home ({price}/kWh).",
        "ck_charge_home_dyn": "Charge to {soc:.0f}% at home in the cheapest hours: {runs} – {price}/kWh on average (market price + fees).",
        "ck_charge_home_dyn_typ": "Charge to {soc:.0f}% at home in the cheapest hours; on a typical day of the last week that is {runs}, {price}/kWh on average. The market publishes the next day's prices around 13:00 – check the hours then.",
        "w_market_prices_missing": "Could not get day-ahead electricity prices for zone {zone} – home charging uses a typical price; enter a fixed price if you know it.",
        "w_market_zone_unknown": "No day-ahead price zone known for {cc} – home charging uses a typical price; enter a fixed price or set the zone.",
        "ck_precond_home": "Pre-heat cabin and battery while plugged in 20–30 min before leaving ({temp} outside).",
        "ck_nav_charger": "Navigate to the charger in the car so the battery preconditions for fast charging.",
        "ck_stop": "Stop: {name} – to {b:.0f}%.",
        "ck_queue": "{name} falls in a peak ({why}) – expect a queue of ~{a}–{b} min{alt}.",
        "ck_queue_alt": " or go to {name}",
        "phev_leg": "   ↳ battery {a:.0f}% → {b:.0f}%: ~{km:.0f} km on electricity ({kwh} kWh), the rest as a hybrid ({l} l).",
        "phev_leg_empty": "   ↳ battery empty – the whole leg as a hybrid ({l} l).",
        "phev_mode_first": "   ↳ EV mode from the start{until}, then hybrid.",
        "phev_mode_until": " until the battery is empty (around km {km:.0f})",
        "phev_mode_all": "   ↳ EV mode all the way – the battery lasts.",
        "phev_modes": "   ↳ EV on: {ev}; elsewhere Hold mode (battery saved for later){end}.",
        "phev_modes_end": ", the battery runs out around km {km:.0f}",
        "phev_home": "{t} home with ~{lvl:.0f}% fuel and {soc:.0f}% battery; at home fuel to {start:.0f}% and charging: {cost}.",
        "phev_title": "Plug-in hybrid – {v}",
        "phev_sum": "~{ev:.0f} of {km:.0f} km on electricity ({pct:.0f}%), {kwh} kWh from the battery; fuel {l} l (avg {cons} l/100 km).",
        "phev_charged": "Charging: {how}.",
        "phev_how_home": "at home ({kwh} kWh after the trip)", "phev_how_stays": "during a stay {kwh} kWh",
        "phev_how_route": "DC on the way {kwh} kWh", "phev_how_none": "none – you drive it as a plain hybrid",
        "phev_found": "Charger near the destination found for you: {name}, {walk} m walk.",
        "phev_nw_dest": "Charging at the destination does not pay here – the electricity would cost more than the fuel it replaces (~{fuel} a litre).",
        "phev_nw_route_dc": "A DC stop on the way does not pay – with a small battery the time and the price of electricity outweigh the fuel.",
        "phev_gain": "The plan's modes (EV where electricity saves the most, Hold elsewhere) save ~{l} l ({money}) against driving on electricity from the start.",
        "phev_opts": "Ways to charge (cost of the whole trip, time, km on electricity):",
        "phev_opt": "{name}: {cost} ({d}), {time}, ~{km:.0f} km on electricity{mark}",
        "phev_opt_plan": " ← plan",
        "phev_c_none": "no charging", "phev_c_home": "home", "phev_c_dest_ac": "AC at the destination",
        "phev_c_dest_dc": "DC at the destination", "phev_c_route_dc": "DC on the way",
        "phev_note": "Hold (battery save) and EV modes are a button or a drive-menu setting; on electricity the car goes up to ~{v:.0f} km/h. DC on the way rarely pays with a small battery – refuelling takes 10 minutes.",
        "ck_phev_home": "Charge the battery to {soc:.0f}% at home ({price}/kWh).",
        "ck_phev_hold": "On the way, switch modes as planned (EV / Hold).",
        "tou_cheap": "   ↳ cheaper hours {win}{days}: {cheap}/kWh instead of {usual} – saves ~{save}.",
        "tou_wait": "   ↳ cheaper hours {win}{days} from {at}: {cheap}/kWh instead of {now} – plugging in then (+{m:.0f} min) saves ~{save}{worth}.",
        "tou_worth": ", worth it", "tou_break": " – worth it if you take a longer break anyway",
        "tou_days_mon-fri": " (Mon–Fri)", "tou_days_sat-sun": " (Sat–Sun)", "tou_days": " ({d})",
        "queue": "   ↳ peak – {why}: {where}{stalls}; expect a queue of ~{a}–{b} min.",
        "queue_motorway": "a motorway site", "queue_off": "a site off the motorway",
        "queue_quieter": "   ↳ quieter: {name} ({where}{stalls}, {kw}, {price}/kWh) – queue ~{q} min; about {m} min less in all{cost}.",
        "queue_ahead": "{d} km further", "queue_behind": "{d} km earlier", "queue_off_route": ", {d} off the route",
        "q_before_long": "the day before a long weekend", "q_start_long": "start of a long weekend",
        "q_end_long": "end of a long weekend", "q_long": "long weekend", "q_xmas": "before Christmas",
        "q_summer_weekend": "summer weekend", "q_summer": "summer holidays", "q_school": "school holidays",
        "q_summer_start": "start of the summer holidays", "q_summer_end": "end of the summer holidays",
        "q_school_start": "start of school holidays", "q_school_end": "end of school holidays",
        "q_friday": "Friday afternoon",
        "ck_stop_b": "Stop: {name} – to {b:.0f}%. If it is down: {backup}.",
        "break": "{t} break {m:.0f} min (around km {km:.0f}) – after {h} of driving.",
        "rest_stretch": "   ↳ stay {m:.0f} min longer – it is your break anyway.",
        "lunch": "   ↳ around lunchtime – a good moment for a meal.",
        "pn_fill_before": "   ↳ fill up: further on ({cc}) a litre costs {price}.",
        "pn_only_to": "   ↳ only enough to reach where it is cheaper ({cc}, {price}/l).",
        "pn_only_home": "   ↳ only enough to get home – fuel is cheaper there ({price}/l).",
        "pn_charge_before": "   ↳ charge more here: further on ({cc}) charging typically costs ~{price}/kWh.",
        "pn_charge_less": "   ↳ only enough for the next charger – it is cheaper there ({cc}, ~{price}/kWh).",
        "prices": "Prices in the countries on the way",
        "prices_route": "Route \"{r}\":",
        "prices_row": "{cc}: {items}",
        "prices_dc": "DC charging ~{price}/kWh",
        "prices_saving": "{v}: refuelling with these prices in mind – {x} cheaper than filling up whenever the tank runs low.",
        "prices_note": "Fuel: national averages (Weekly Oil Bulletin). Charging: typical price of the chargers on this route (community data, estimate).",
        "breaks_note": "Times include the breaks you would take anyway: {m} min every {h} of driving (a charging or fuel stop counts as one).",
        "plan_b": "   ↳ plan B if it is down: {name} ({where}, {kw}, {price}/kWh) – you get there with ~{lvl:.0f}%.",
        "plan_b_ahead": "{d} km further", "plan_b_behind": "{d} km back", "plan_b_near": "nearby, {d} km",
        "plan_b_none": "   ↳ ⚠ no plan B: if this charger is down, ~{lvl:.0f}% will not get you to another one within {r} km. Plan an earlier stop or a bigger buffer.",
        "speed_tip": "   ↳ at {temp} keep to {cap} km/h instead of {top}: {c1} instead of {c0} kWh/100 km{stops}, {saving} cheaper, {extra}. Consumption by limit: {table}.",
        "speed_stops": ", {n1} stops instead of {n0}",
        "warmup": "   ↳ warming up a cold-soaked cabin and pack at the start: ~{kwh} kWh (~{pct:.0f}% of the battery){where}.",
        "warmup_garage": " – the car is in a garage ({temp})",
        "warmup_outside": " – the car is parked outside; from a garage it would be ~{g} kWh",
        "alts": "Other ways to charge – {v}",
        "alt_recommended": "Recommended (plan above)",
        "stress": "Will I make it? – {v}",
        "stress_how": "The plan in worse conditions than forecast: {c:.0f}°C colder, consumption +{w:.0f}% (headwind, wet road), chargers {q:.0f}% slower and a {min:.0f} min queue at every stop.",
        "stress_ok": "Yes, the plan holds: lowest {low}% {where}.",
        "stress_tight": "Tight: lowest {low}% {where}. {fix}",
        "stress_fails": "No: the battery runs out {where} (comes to {low}%). {fix}",
        "stress_where_stop": "on the way to {name}", "stress_where_dest": "on the way to the destination",
        "stress_where_home": "on the way home",
        "stress_fix": "To be safe, charge to {to:.0f}% instead of {now:.0f}% at {name}.",
        "stress_fix_start": "To be safe, leave with {to:.0f}% instead of {now:.0f}%.",
        "stress_fix_more": "Even 100% at {name} is not enough – plan an extra stop or drive slower.",
        "stress_fix_more_start": "Even 100% at the start is not enough – plan an extra stop or drive slower.",
        "stress_time": "The trip would take about {d} longer.",
        "stress_no_b": "Stops without a plan B: {n} – a broken charger there means looking for one out of range.",
        "leg_out": "There", "leg_back": "Back",
        "night_title": "A night on the way?",
        "night_route": "Route \"{r}\":",
        "night_leg": "Leg {a} → {b}",
        "night_why_long": "{leg}: {t} with stops and breaks – longer than {h} in one day.",
        "night_why_late": "{leg}: arriving {at} – late in the evening.",
        "night_why_both": "{leg}: {t} with stops and breaks, arriving {at}.",
        "night_hotel": "Night at: {name}{city} – km {km:.0f} of the leg, {d} off the route{charger}. Leave {dep}.",
        "night_charger": "; charger {kw} {m:.0f} m from the hotel",
        "night_no_charger": "; no charger at the hotel",
        "night_no_hotel": "Night around km {km:.0f} of the leg (OpenStreetMap knows no hotel by the route there). Leave {dep}.",
        "night_others": "Other hotels with a charger around there: {names}.",
        "night_plan": "{v}: with the night {cost} ({delta} against driving through), {n2} stops on the way instead of {n1}.",
        "night_days": "   ↳ {leg}: {a} to the hotel + {b} the next day{soc}.",
        "night_soc": "; you leave the hotel with {soc:.0f}%{cost}",
        "night_soc_cost": " (charging at the hotel {cost})",
        "night_days_n": "   ↳ {leg}: {days}{soc}.",
        "night_day": "day {d}: {t}",
        "night_socs": "; you leave the hotels with {socs}",
        "dest_title": "Charging at the destination",
        "dest_base": "Without charging there (the plan above): {v} – {cost}, {time}; you leave with {soc:.0f}%.",
        "dest_opt": "{name} – {kw}{op}, {walk} from the destination, {price}/kWh",
        "dest_plan": "{v}: {cost} ({dcost}), {time} ({dtime}), {n2} stops on the way instead of {n1}; {when}, you leave with {soc:.0f}%.",
        "dest_when": "plug in {a}, unplug {b}", "dest_no_charge": "charging here would not help",
        "dest_worse": "{v}: not worth it ({dcost}, {dtime}).",
        "dest_same": "{v}: no change – charging on the way is still better.",
        "dest_needed": "{v}: the plan does not work without it – with it {cost}, {time}; {when}, you leave with {soc:.0f}%.",
        "dest_best_needed": "Best: {name} – only with it does {v} make it.",
        "dest_best": "Best: {name} – {v}: {save} cheaper and {time} quicker.",
        "dest_best_cost": "Best: {name} – {v}: {save} cheaper.",
        "dest_best_time": "Best: {name} – {v}: {time} quicker.",
        "dest_hint": "The plan above assumes no charging at the destination. To include a charger, enter it as the destination charger (the “Use” button in the web app). Chargers from OpenStreetMap/EIPA within {r} m, prices from community data – check availability there.",
        "load_title": "Load",
        "load_roof_box": "Roof box", "load_roof_bikes": "Bikes on the roof", "load_rear_bikes": "Bikes on a tow-bar carrier",
        "load_trailer": "Trailer", "load_caravan": "Caravan",
        "load_what": "{what} ({kg} kg): its own air drag and mass – {items}.",
        "load_item": "{v} {pct} consumption ({amt})",
        "load_roof": "With a load on the roof the plan drives at most {v} km/h – what box and carrier makers usually allow.",
        "load_limits": "Limits with a trailer on the route (motorway / outside towns): {items}.",
        "load_limit": "{cc} {m}/{r} km/h",
        "load_unhitch": "Every charging stop gets {m} min to unhitch and hitch up the trailer – most chargers are nose-in bays.",
        "load_note": "Limits for a combination up to 3.5 t from the TCS map (May 2026).",
        "load_note_de": " In Germany 100 km/h on motorways only with a Tempo 100 permit.",
        "w_tow_toll_class": "With a trailer, tolled roads ({cc}) charge a higher class than a car – the tolls in the plan are for the car alone.",
        "w_tow_vignette": "The trailer needs its own vignette ({cc}) – not included in the costs.",
        "ck_tow": "Check the braked trailer mass in the registration certificate (field O.1) – this one is {kg} kg with luggage.",
        "ck_roof": "Check the car's roof load limit in the manual and re-tighten the carrier after the first few dozen km.",
        "wind_title": "Wind on the way",
        "wind_route": "Route {r}:",
        "wind_leg": "{leg}: ~{w} km/h {dir} on average – {items}.",
        "wind_calm": "{leg}: light or crosswind – consumption hardly changes.",
        "wind_head": "headwind", "wind_tail": "tailwind",
        "wind_item": "{v} {pct} consumption ({amt})",
        "wind_time": "   ↳ less wind: leave {when} instead of {at} – {w1} instead of {w0} on average; {items}{arrive}.",
        "wind_time_item": "{v} {amt} (~{val})", "wind_time_later": ", arriving about {h} later",
        "wind_time_earlier": ", arriving about {h} earlier", "wind_kmh_head": "{w} km/h headwind",
        "wind_kmh_tail": "{w} km/h tailwind", "ck_wind": "Consider leaving {when} instead of {at} – less headwind, {val} cheaper ({v}).",
        "wind_note": "Wind from the Open-Meteo forecast (10 m above ground) against the direction of travel on every stretch; near the car it is weaker, which is already counted in consumption, stops and costs.",
        "wind_proxy": "Wind not counted – the trip is beyond the 16-day forecast and last year's wind is chance. It will be counted once the forecast covers the trip.",
        "sh_title": "Hotels with a charger where you stay",
        "sh_place": "{p} (within {r:.0f} km):",
        "sh_hotel": "{name}{city} – {d} from the destination; charger {kw}{op} {m:.0f} m from the hotel.",
        "sh_none": "{p}: OpenStreetMap knows no hotel with a charger next to it within {r:.0f} km.",
        "sh_hint": "The plan assumes no charging there. If you pick such a hotel, add its charger as the destination charger – the plan will count charging overnight.",
        "sh_note": "A charger next to a hotel need not belong to it or be free for guests – ask when booking. Room prices are a rough estimate by stars and country; the Booking link shows the real price for your dates. Data from OpenStreetMap.",
        "night_note": "The night (estimate above) is not included in the driving cost – the Booking link shows the real price for your dates. Hotels and chargers from OpenStreetMap – check them before booking.",
        "hotel_price": "~{lo}–{hi} a night", "hotel_price_n": "~{lo}–{hi} a night, {n} {nights} ~{tlo}–{thi}",
        "hotel_est": " (estimate{stars})", "hotel_stars": " for {s}★",
        "hotel_site": "Hotel website", "hotel_booking": "Booking {d}", "hotel_map": "Map",
        "subs": "A subscription for this trip? – {v}",
        "subs_yes": "{name} ({fee}/month): with it this trip would cost {with_} instead of {now} (fee included) – {saving} less{time}. You would charge at: {stops}. You can cancel after the trip.",
        "subs_no": "{name} ({fee}/month) does not pay off: even charging at this network ({kwh} kWh) you pay {with_} with the fee, {loss} more.{be}",
        "subs_be": " It pays off from ~{kwh:.0f} kWh a month at this network.",
        "subs_cheaper_elsewhere": " Other networks on this route are cheaper even without a subscription.",
        "subs_time_more": ", {d} longer", "subs_time_less": ", {d} shorter",
        "subs_note": "Subscription prices are community data – check them in the operator's app before buying.",
        "subs_app": "{name} (no monthly fee, just the app or card): this trip would cost {with_} instead of {now} – {saving} less{time}. You would pay with it at: {stops}.",
        "subs_term": " Minimum term {m} months – {total} of fees included.",
        "paid_with": " with {name}",
        "w_subs_unknown": "Unknown subscription “{name}” – the plan uses prices without it there. Check the name against the list of plans (CLI: joulney subscriptions).",
        "alt_cheapest": "Cheapest", "alt_fastest": "Fastest",
        "alt_fewest_stops": "Fewest stops", "alt_network": "{n} only", "alts_hidden": "Other ways to charge are hidden – charging en route is limited to: {n} (your setting).",
        "alt_fallback": " (gaps in the network – some stops elsewhere)",
        "alt_line": "{label}: {cost}, {time}, {n} stops{delta}",
        "alt_delta": " ({dc} / {dt} vs recommended)",
        "alt_no_stops": "no charging en route",
        "speed_extra": "{d} longer", "speed_same": "about the same time",
        "speed_eco": "   ↳ most economical: {cap} km/h – {saving} cheaper than at {top} km/h, {extra} ({c} kWh/100 km).",
        "ck_speed": "Cruise control at most {cap} km/h{where} – above that, at {temp}, energy use grows faster than the time you gain.",
        "ck_sentry_off": "Turn Sentry Mode off overnight – saves ~{pct}% ({why}).",
        "ck_sentry_garage": "garage parking", "ck_sentry_cold": "frost and a long stop",
        "ck_plug": "Plug in “{name}” at {plug}, unplug at {unplug}.",
        "ck_avoid": "Avoid being plugged in during: {windows}.",
        "ck_no_charge": "No charging at the destination – ~{soc:.0f}% in the morning is enough to reach the first charger.",
        "ck_precond_back": "Pre-heat in the morning; navigate to the first charger ({name}).",
        "ck_refuel": "Refuel: {where} ({price}/l).",
        "ck_tolls": "Road charges: {items}.",
        "warnings": "Notes",
        "w_weather_proxy": "Date beyond the 16-day forecast – using weather from the same dates last year.",
        "w_chargers_assumed": "No charger data for route “{v}” – assuming a DC charger every ~60 km.",
        "w_toll_unknown": "Tolled road without price data in {cc} (~{km} km) – please contribute to data/tolls.json.",
        "w_unreachable": "{v}: not reachable with these settings – no charger in range.",
        "w_arrival_below_target": "{v}: arrival below the requested buffer.",
        "w_full_charge_insufficient": "{v}: even 100% may not cover a stretch without chargers.",
        "w_networks_fallback": "{v}: the chosen networks alone (e.g. Superchargers) can't cover this route – the plan also uses other chargers.",
        "w_return_before_arrival": "{v}: return time is before the expected arrival.",
        "w_price_estimate": "Charging prices en route are estimates (no open price API) – check the operator's app.",
        "sources": "Data sources",
        "nav_title": "Navigation (Google Maps, stops as waypoints)",
        "nav_hint": "GPX, calendar and a schedule to send: joulney plan … --export DIR or the buttons in the web app.",
        "est": " · estimate",
        "est_eipa": " · EIPA price list",
    },
}


ROUTE_NAMES = {
    "pl": {"fastest": "najszybsza", "no_tolls": "bez bramek", "shortest": "najkrótsza"},
    "en": {"fastest": "fastest", "no_tolls": "no tolls", "shortest": "shortest"},
}


class Fmt:
    def __init__(self, lang: str, currency: str) -> None:
        self.lang = lang if lang in MSG else "en"
        self.cur = currency

    def m(self, key: str, **kw: Any) -> str:
        return MSG[self.lang][key].format(**kw)

    def money(self, x: float) -> str:
        if self.lang == "pl":
            s = f"{x:,.2f}".replace(",", " ").replace(".", ",")
            return f"{s} zł" if self.cur == "PLN" else f"{s} {self.cur}"
        return f"{x:,.2f} {self.cur}"

    def n(self, x: float, d: int = 1) -> str:
        s = f"{x:.{d}f}"
        return s.replace(".", ",") if self.lang == "pl" else s

    def temp(self, x: float) -> str:
        return f"{int(round(x)) + 0:+d}°C"

    def hours(self, minutes: float) -> str:
        """Like dur(), but whole hours without the minutes: "2 h"."""
        return f"{round(minutes) // 60} h" if round(minutes) % 60 == 0 and minutes >= 60 else self.dur(minutes)

    def dur(self, minutes: float) -> str:
        minutes = round(minutes)
        h, mm = divmod(abs(minutes), 60)
        return f"{h} h {mm:02d} min" if h else f"{mm} min"

    def route(self, variant: str) -> str:
        return ROUTE_NAMES[self.lang].get(variant, variant)

    def label(self, p: Any) -> str:
        return f"{p.vehicle.name} [{self.route(p.variant)}]"

    def t(self, dt: datetime) -> str:
        return dt.strftime("%a %H:%M") if self.lang == "en" else _pl_day(dt) + dt.strftime(" %H:%M")


def _pl_day(dt: datetime) -> str:
    return ["pon", "wt", "śr", "czw", "pt", "sob", "nd"][dt.weekday()]


def _same_route_pair(res: PlanResult, variant: str) -> tuple[Any, Any] | None:
    """Cheapest plan on a route and the cheapest plan of a *different vehicle* on the same route."""
    ps = sorted((p for p in res.plans if p.variant == variant), key=lambda p: p.total_cost)
    if not ps:
        return None
    other = next((p for p in ps[1:] if p.vehicle.name != ps[0].vehicle.name), None)
    return (ps[0], other) if other else None


def verdict(res: PlanResult, f: Fmt) -> str:
    """Headline. With several vehicles it compares them on the same route – never a car on a toll-free
    detour against another car on the motorway; that cross-strategy view is a separate line."""
    cheap, fast = res.cheapest, res.fastest
    if len(res.plans) == 1:
        return f.m("verdict_single", best=f.label(cheap), cost=f.money(cheap.total_cost), time=f.dur(cheap.total_min))
    pair = _same_route_pair(res, cheap.variant)
    if pair:
        a, b = pair
        key = "verdict_head_dominant" if a.total_min <= b.total_min + 1 else "verdict_head_slower"
        return f.m(key, r=f.route(a.variant), cheap=a.vehicle.name, other=b.vehicle.name,
                   saving=f.money(b.total_cost - a.total_cost), extra=f.dur(a.total_min - b.total_min))
    if cheap is fast or (cheap.total_min <= fast.total_min + 1):
        return f.m("verdict_dominant", best=f.label(cheap), cost=f.money(cheap.total_cost), time=f.dur(cheap.total_min))
    return f.m(
        "verdict_tradeoff",
        cheap=f.label(cheap),
        fast=f.label(fast),
        saving=f.money(fast.total_cost - cheap.total_cost),
        extra=f.dur(cheap.total_min - fast.total_min),
    )


def route_verdicts(res: PlanResult, f: Fmt) -> list[str]:
    out = []
    head_route = res.cheapest.variant if len(res.plans) > 1 and _same_route_pair(res, res.cheapest.variant) else None
    for variant in res.routes:
        pair = _same_route_pair(res, variant)
        if not pair or variant == head_route:
            continue
        a, b = pair
        diff = round(a.total_min - b.total_min)
        time = (f.m("same_time") if abs(diff) <= 1
                else f.m("slower_by" if diff > 0 else "faster_by", d=f.dur(abs(diff))))
        out.append(f.m("verdict_route", r=f.route(variant), cheap=a.vehicle.name, other=b.vehicle.name,
                       saving=f.money(b.total_cost - a.total_cost), time=time))
    cheap, fast = res.cheapest, res.fastest
    if head_route and cheap.variant != fast.variant and cheap.vehicle.name != fast.vehicle.name:
        out.append(f.m("verdict_strategies", cheap=f.label(cheap), fast=f.label(fast),
                       c1=f.money(cheap.total_cost), t1=f.dur(cheap.total_min),
                       c2=f.money(fast.total_cost), t2=f.dur(fast.total_min)))
    return out


def _table(res: PlanResult, f: Fmt) -> list[str]:
    head = [f.m("col_vehicle"), f.m("col_energy"), f.m("col_tolls"), f.m("col_total"), f.m("col_drive"),
            f.m("col_stops"), f.m("col_time")]
    rows = []
    for p in sorted(res.plans, key=lambda p: p.total_cost):
        rows.append([
            f.label(p) + ("" if p.feasible else " ✗"),
            f.money(p.cost_home + p.cost_en_route + p.cost_destination),
            f.money(p.cost_tolls),
            f.money(p.total_cost),
            f.dur(p.drive_min),
            f.dur(p.stop_min + p.break_min),
            f.dur(p.total_min),
        ])
    widths = [max(len(str(r[i])) for r in [head, *rows]) for i in range(len(head))]
    line = lambda r: "  ".join(str(c).ljust(widths[i]) if i == 0 else str(c).rjust(widths[i])  # noqa: E731
                                for i, c in enumerate(r))
    out = [line(head), "  ".join("-" * w for w in widths)]
    for p, r in zip(sorted(res.plans, key=lambda p: p.total_cost), rows, strict=True):
        out.append(line(r))
        out.append(f.m("breakdown", home=f.money(p.cost_home), route=f.money(p.cost_en_route),
                       dest=f.money(p.cost_destination), tolls=f.money(p.cost_tolls)))
    return out


def _leg_lines(leg: LegResult, p: VehiclePlan, f: Fmt) -> list[str]:
    out: list[str] = []
    v = p.vehicle
    items: list[Any] = sorted([*leg.stops, *leg.breaks], key=lambda x: x.arrive if isinstance(x, Stop) else x.at)
    for s in items:
        if isinstance(s, Break):
            out.append(f.m("break", t=f.t(s.at), m=s.minutes, km=s.route_km, h=f.hours(s.after_min)))
            if _lunch(s.at):
                out.append(f.m("lunch"))
            continue
        conf = (f.m("est") if s.price_confidence in ("estimate", "")
                else f.m("est_eipa") if s.price_confidence == "eipa"
                else f.m("paid_with", name=s.paid_with) if s.paid_with else "")
        if s.kind == "charge":
            kw = f.m("kw_assumed", kw=s.power_kw or 0) if s.power_assumed else f"{s.power_kw or 0:.0f}\u00a0kW"
            out.append(f.m("stop_charge", t=f.t(s.arrive), name=s.name, kw=kw, km=s.route_km,
                           a=s.level_in_pct, b=s.level_out_pct, m=s.minutes, cost=f.money(s.cost),
                           price=f.money(s.unit_price), conf=conf))
            if s.rest_min >= 1:
                out.append(f.m("rest_stretch", m=s.rest_min))
            if s.minutes + s.rest_min >= LUNCH_MIN_STOP and _lunch(s.arrive):
                out.append(f.m("lunch"))
            out += _plan_b_lines(s, f)
            out += _queue_lines(s, f)
            out += _tou_lines(s, f)
            out += _price_note_lines(s, f)
            if s.last_before_destination and isinstance(v, EVProfile) and s.level_out_pct < 99:
                if leg.end_level_pct <= v.arrival_soc_pct + 5 or leg.direction == "return":
                    out.append(f.m("last_stop", b=s.level_out_pct, arr=leg.end_level_pct))
                else:
                    out.append(f.m("cheaper_here", b=s.level_out_pct))
        elif s.station is not None:
            out.append(f.m("stop_refuel_at", t=f.t(s.arrive), name=s.name, cc=s.country or "?", km=s.route_km,
                           where=_station_where(s.station, f), l=s.amount, price=f.money(s.unit_price),
                           cost=f.money(s.cost)))
            if s.station.station.e10 and getattr(v, "fuel", "") == "pb95":
                out.append(f.m("st_e10"))
            if s.alternatives:
                out.append(f.m("st_alts", items="; ".join(
                    f.m("st_alt", name=c.station.label, km=c.station.route_km, where=_station_where(c, f),
                        price=f.money(c.price), diff=_signed(f, d, f.money)) for c, d in s.alternatives)))
            if s.rest_min >= 1:
                out.append(f.m("rest_stretch", m=s.rest_min))
            if _lunch(s.arrive):
                out.append(f.m("lunch"))
            out += _price_note_lines(s, f)
        else:
            out.append(f.m("stop_refuel", t=f.t(s.arrive), cc=s.country or "?", km=s.route_km, l=s.amount,
                           price=f.money(s.unit_price), cost=f.money(s.cost), conf=conf))
            if s.rest_min >= 1:
                out.append(f.m("rest_stretch", m=s.rest_min))
            if _lunch(s.arrive):
                out.append(f.m("lunch"))
            out += _price_note_lines(s, f)
    return out


COUNTRY_NAMES = {
    "pl": {"AT": "Austria", "BE": "Belgia", "BG": "Bułgaria", "CH": "Szwajcaria", "CZ": "Czechy", "DE": "Niemcy",
           "DK": "Dania", "EE": "Estonia", "ES": "Hiszpania", "FI": "Finlandia", "FR": "Francja",
           "GB": "Wielka Brytania", "GR": "Grecja", "HR": "Chorwacja", "HU": "Węgry", "IE": "Irlandia",
           "IT": "Włochy", "LT": "Litwa", "LU": "Luksemburg", "LV": "Łotwa", "NL": "Holandia", "NO": "Norwegia",
           "PL": "Polska", "PT": "Portugalia", "RO": "Rumunia", "SE": "Szwecja", "SI": "Słowenia",
           "SK": "Słowacja", "UA": "Ukraina", "LI": "Liechtenstein", "BA": "Bośnia i Hercegowina",
           "RS": "Serbia", "ME": "Czarnogóra", "MK": "Macedonia Płn.", "AL": "Albania", "TR": "Turcja"},
    "en": {"AT": "Austria", "BE": "Belgium", "BG": "Bulgaria", "CH": "Switzerland", "CZ": "Czechia",
           "DE": "Germany", "DK": "Denmark", "EE": "Estonia", "ES": "Spain", "FI": "Finland", "FR": "France",
           "GB": "United Kingdom", "GR": "Greece", "HR": "Croatia", "HU": "Hungary", "IE": "Ireland",
           "IT": "Italy", "LT": "Lithuania", "LU": "Luxembourg", "LV": "Latvia", "NL": "Netherlands",
           "NO": "Norway", "PL": "Poland", "PT": "Portugal", "RO": "Romania", "SE": "Sweden", "SI": "Slovenia",
           "SK": "Slovakia", "UA": "Ukraine", "LI": "Liechtenstein", "BA": "Bosnia and Herzegovina",
           "RS": "Serbia", "ME": "Montenegro", "MK": "North Macedonia", "AL": "Albania", "TR": "Turkey"},
}
FUEL_NAMES = {
    "pl": {"pb95": "benzyna 95", "pb98": "benzyna 98", "diesel": "olej napędowy", "lpg": "LPG"},
    "en": {"pb95": "petrol 95", "pb98": "petrol 98", "diesel": "diesel", "lpg": "LPG"},
}


def _country(cc: str | None, f: Fmt) -> str:
    return COUNTRY_NAMES[f.lang].get(cc or "", cc or "?")


def _stalls(n: int | None, f: Fmt) -> str:
    if not n:
        return ""
    if f.lang == "pl":
        word = "stanowisko" if n == 1 else "stanowiska" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) \
            else "stanowisk"
        return f", {n} {word}"
    return f", {n} point{'s' if n != 1 else ''}"


def _tou_lines(s: Stop, f: Fmt) -> list[str]:
    n = s.tariff_note
    if n is None:
        return []
    win = n.window.replace("-", "–")
    key = f"tou_days_{n.days}"
    days = (f.m(key) if key in MSG[f.lang] else f.m("tou_days", d=n.days)) if n.days else ""
    if n.kind == "cheap_now":
        return [f.m("tou_cheap", win=win, days=days, cheap=f.money(n.cheaper), usual=f.money(n.price),
                    save=f.money(n.saving))]
    return [f.m("tou_wait", at=f.t(n.at), win=win, days=days, cheap=f.money(n.cheaper), now=f.money(n.price),
                m=n.wait_min, save=f.money(n.saving), worth=f.m("tou_worth") if n.worth else f.m("tou_break"))]


def _why(q: QueueRisk, f: Fmt) -> str:
    """Why a stop is at a peak, with the country whose holidays they are when that is not obvious."""
    return f.m(f"q_{q.reason}") + (f", {_country(q.country, f)}" if q.country else "")


def _queue_lines(s: Stop, f: Fmt) -> list[str]:
    q = s.queue
    if q is None:
        return []
    out = [f.m("queue", why=_why(q, f), where=f.m("queue_motorway" if q.motorway else "queue_off"),
               stalls=_stalls(q.stalls, f), a=q.low, b=q.high)]
    b = q.quieter
    if b is not None:
        d = b.route_km - s.route_km
        where = f.m("queue_ahead" if d >= 0 else "queue_behind", d=f"{abs(d):.0f}")
        if b.detour_km >= 0.5:
            where += f.m("queue_off_route", d=f"{f.n(b.detour_km)}\u00a0km")
        cost = f", {_signed(f, b.cost_delta, f.money)}" if abs(b.cost_delta) >= 1 else ""
        out.append(f.m("queue_quieter", name=b.name, where=where, stalls=_stalls(b.stalls, f),
                       kw=f"{b.power_kw:.0f}\u00a0kW", price=f.money(b.unit_price), q=f"{b.queue_min:.0f}",
                       m=f"{b.saves_min:.0f}", cost=cost))
    return out


def _price_note_lines(s: Stop, f: Fmt) -> list[str]:
    n = s.price_note
    if n is None:
        return []
    if n.kind == "only_to" and n.where:
        return [f.m("pn_only_to_station", where=n.where, price=f.money(n.unit_price))]
    if n.kind == "fill_before" and n.country is None:
        return [f.m("pn_fill_before_here", price=f.money(n.unit_price))]
    return [f.m(f"pn_{n.kind}", cc=_country(n.country, f), price=f.money(n.unit_price))]


def _station_where(c: Any, f: Fmt) -> str:
    if c.extra_min < 0.5:
        return f.m("st_on_road")
    return f.m("st_off", d=f"{c.station.off_km:.1f}".replace(".", "," if f.lang == "pl" else "."), m=c.extra_min)


def _money0(f: Fmt, x: float) -> str:
    s = f.money(round(x))
    return s.replace(",00", "") if f.lang == "pl" else s.replace(".00", "")


def _num0(f: Fmt, x: float) -> str:
    return f"{round(x):,}".replace(",", "\u00a0" if f.lang == "pl" else ",")


def _nights_word(n: int, f: Fmt) -> str:
    if f.lang != "pl":
        return "night" if n == 1 else "nights"
    return "noc" if n == 1 else "noce" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else "nocy"


def hotel_extras(h: Any, f: Fmt) -> str:
    """'~250–380 zł za noc (szacunek dla 3★) · Strona hotelu: … · Booking 12–13.12: … · Mapa: …'"""
    parts = []
    if h.price:
        lo, hi = h.price
        n = h.nights
        stars = f.m("hotel_stars", s=h.stars_n) if h.stars_n else ""
        txt = (f.m("hotel_price_n", lo=_num0(f, lo), hi=_money0(f, hi), n=n, nights=_nights_word(n, f),
                   tlo=_num0(f, lo * n), thi=_money0(f, hi * n)) if n > 1
               else f.m("hotel_price", lo=_num0(f, lo), hi=_money0(f, hi)))
        parts.append(txt + f.m("hotel_est", stars=stars))
    if h.website:
        parts.append(f"{f.m('hotel_site')}: {h.website}")
    d = ""
    if h.checkin and h.checkout:
        a, b = h.checkin, h.checkout
        d = (f"{a.day}–{b.day}.{b.month:02d}" if a.month == b.month else f"{a.day}.{a.month:02d}–{b.day}.{b.month:02d}")
    parts.append(f"{f.m('hotel_booking', d=d).strip()}: {h.booking_url}")
    parts.append(f"{f.m('hotel_map')}: {h.osm_url}")
    return " · ".join(parts)


def _night_leg_name(res: PlanResult, leg: int, f: Fmt) -> str:
    pts = res.trip.points
    if res.trip.stops:
        return f.m("night_leg", a=place(pts[leg]), b=place(pts[leg + 1]))
    return f.m("leg_back" if res.trip.round_trip and leg == len(pts) - 2 and leg > 0 else "leg_out")


def night_lines(res: PlanResult, f: Fmt) -> list[str]:
    """A night on the way: why, where (hotel with a charger) and what it changes for each vehicle."""
    out: list[str] = []
    for opt in res.nights:
        if len(res.routes) > 1:
            out.append(f.m("night_route", r=f.route(opt.variant)))
        seen: set[int] = set()
        for n in opt.stops:
            leg = _night_leg_name(res, n.leg, f)
            args = {"leg": leg, "t": f.dur(n.leg_min), "h": f.hours(res.trip.night_after_h * 60), "at": f.t(n.arrive)}
            if n.leg not in seen:  # several nights on one leg: why once
                out.append(f.m(f"night_why_{n.reason}", **args))
                seen.add(n.leg)
            h = n.hotel
            if h is None:
                out.append(f.m("night_no_hotel", km=n.route_km, dep=f.t(n.depart)))
                continue
            if h.charger is not None:
                kw = (f.m("kw_assumed", kw=h.charger.power_kw) if h.charger.power_assumed
                      else f"{h.charger.power_kw:.0f}\u00a0kW")
                charger = f.m("night_charger", kw=kw, m=h.charger_m or 0.0)
            else:
                charger = f.m("night_no_charger")
            out.append(f.m("night_hotel", name=h.name, city=f" ({h.city})" if h.city else "", km=n.route_km,
                           d=f"{f.n(h.detour_km)}\u00a0km", charger=charger, dep=f.t(n.depart)))
            out.append("   ↳ " + hotel_extras(h, f))
            if n.others:
                out.append(f.m("night_others", names=", ".join(f"{o.name} (km {o.route_km:.0f})" for o in n.others)))
        count = Counter(n.leg for n in opt.stops)
        for np_ in opt.plans:
            out.append(f.m("night_plan", v=np_.base.vehicle.name, cost=f.money(np_.night.total_cost),
                           delta=_signed(f, np_.cost_delta, f.money), n1=np_.stops_base, n2=np_.stops_night))
            idx = 0  # index of the leg's first piece in the night plan
            for i in range(len(res.routes[opt.variant].legs)):
                m = count.get(i, 0)
                if not m:
                    idx += 1
                    continue
                parts = np_.night.legs[idx:idx + m + 1]
                stays = [np_.night.stays[j] if j < len(np_.night.stays) else None for j in range(idx, idx + m)]
                ev = isinstance(np_.night.vehicle, EVProfile)
                if m == 1:
                    st = stays[0]
                    soc = ""
                    if ev and st is not None:
                        cost = f.m("night_soc_cost", cost=f.money(st.best.cost)) if st.best.cost >= 0.5 else ""
                        soc = f.m("night_soc", soc=st.best.soc_departure_pct, cost=cost)
                    out.append(f.m("night_days", leg=_night_leg_name(res, i, f), a=f.dur(parts[0].total_min),
                                   b=f.dur(parts[1].total_min), soc=soc))
                else:
                    socs = [f"{st.best.soc_departure_pct:.0f}%" for st in stays if st is not None]
                    soc = f.m("night_socs", socs=", ".join(socs)) if ev and socs else ""
                    days = ", ".join(f.m("night_day", d=d, t=f.dur(x.total_min)) for d, x in enumerate(parts, 1))
                    out.append(f.m("night_days_n", leg=_night_leg_name(res, i, f), days=days, soc=soc))
                idx += m + 1
    return out


WIND_SHOW_PCT = 2.0
DEST_BETTER_COST = 1.0  # a destination charger is shown as worth it from this saving…
DEST_BETTER_MIN = 5.0  # …or this many minutes


def _signed_dur(f: Fmt, minutes: float) -> str:
    return ("+" if minutes >= 0 else "−") + f.dur(abs(minutes))


def _n_stops(p: Any) -> int:
    return sum(len(leg.stops) for leg in p.legs)


def _dest_stay(res: PlanResult, p: Any) -> Any:
    k = len(res.trip.stops)
    return p.stays[k] if k < len(p.stays) else None


def _better(base: Any, alt: Any) -> bool:
    if not base.feasible:
        return alt.feasible
    return alt.feasible and (alt.total_cost <= base.total_cost - DEST_BETTER_COST
                             or alt.total_min <= base.total_min - DEST_BETTER_MIN) \
        and alt.total_cost <= base.total_cost + DEST_BETTER_COST and alt.total_min <= base.total_min + DEST_BETTER_MIN


def dest_charging(res: PlanResult, f: Fmt) -> dict[str, Any]:
    """Chargers near the destination compared with the plan that does not charge there."""
    if not res.dest_charging:
        return {"base": [], "options": [], "best": None}
    multi = len({b.variant for o in res.dest_charging for b, _ in o.plans}) > 1
    name = (lambda p: f.label(p)) if multi else (lambda p: p.vehicle.name)  # noqa: E731
    base_lines = []
    for p, _ in res.dest_charging[0].plans:
        st = _dest_stay(res, p)
        soc = st.best.soc_departure_pct if st else p.legs[-1].start_level_pct
        base_lines.append(f.m("dest_base", v=name(p), cost=f.money(p.total_cost), time=f.dur(p.total_min), soc=soc))
    options, best = [], None
    for o in res.dest_charging:
        c = o.charger
        kw = f.m("kw_assumed", kw=c.power_kw) if c.power_assumed else f"{c.power_kw:.0f}\u00a0kW {c.kind}"
        op = f" ({c.operator})" if c.operator and c.operator.lower() not in c.name.lower() else ""
        price = f.money(c.tariff.price) if c.tariff.currency == f.cur else f"{c.tariff.price:.2f} {c.tariff.currency}"
        head = f.m("dest_opt", name=c.name, kw=kw, op=op, walk=f"{round(o.walk_m / 10) * 10:.0f}\u00a0m", price=price)
        rows = []
        for base, alt in o.plans:
            dcost, dtime = alt.total_cost - base.total_cost, alt.total_min - base.total_min
            if abs(dcost) < 0.5 and abs(dtime) < 1:
                rows.append(f.m("dest_same", v=name(base)))
                continue
            if not _better(base, alt):
                rows.append(f.m("dest_worse", v=name(base), dcost=_signed(f, dcost, f.money), dtime=_signed_dur(f, dtime)))
                continue
            st = _dest_stay(res, alt)
            opt = st.best if st else None
            when = (f.m("dest_when", a=f.t(opt.plug_in), b=f.t(opt.unplug))
                    if opt and opt.charger is not None and opt.plug_in and opt.unplug else f.m("dest_no_charge"))
            if not base.feasible:
                rows.append(f.m("dest_needed", v=name(base), cost=f.money(alt.total_cost), time=f.dur(alt.total_min),
                                when=when, soc=opt.soc_departure_pct if opt else 0.0))
                if best is None or best[0] < 1e9:
                    best = (1e9, c.name, name(base), None, None)
                continue
            rows.append(f.m("dest_plan", v=name(base), cost=f.money(alt.total_cost), dcost=_signed(f, dcost, f.money),
                            time=f.dur(alt.total_min), dtime=_signed_dur(f, dtime), n1=_n_stops(base),
                            n2=_n_stops(alt), when=when, soc=opt.soc_departure_pct if opt else 0.0))
            score = -dcost - dtime * 0.5
            if best is None or score > best[0]:
                best = (score, c.name, name(base), -dcost, -dtime)
        options.append({"charger": c, "walk_m": o.walk_m, "head": head, "lines": rows})
    best_line = None
    if best is not None:
        _, cname, v, save, quick = best
        if save is None:
            best_line = f.m("dest_best_needed", name=cname, v=v)
        elif save >= DEST_BETTER_COST and quick >= DEST_BETTER_MIN:
            best_line = f.m("dest_best", name=cname, v=v, save=f.money(save), time=f.dur(quick))
        elif save >= DEST_BETTER_COST:
            best_line = f.m("dest_best_cost", name=cname, v=v, save=f.money(save))
        else:
            best_line = f.m("dest_best_time", name=cname, v=v, time=f.dur(quick))
    return {"base": base_lines, "options": options, "best": best_line}


def wind_lines(res: PlanResult, f: Fmt) -> list[str]:
    """Per leg: the average head- or tailwind and what it does to each vehicle's consumption."""
    if "weather_proxy" in res.warnings:
        return [f.m("wind_proxy")]
    out: list[str] = []
    variants = list(dict.fromkeys(p.variant for p in res.plans))
    any_wind = False
    for k in variants:
        mine = [p for p in res.plans if p.variant == k]
        rows: list[str] = []
        for i in range(max((len(p.legs) for p in mine), default=0)):
            legs = [(p, p.legs[i]) for p in mine if i < len(p.legs)]
            name = _night_leg_name(res, i, f)
            items, show = [], False
            for p, leg in legs:
                base = leg.energy_used - leg.wind_energy
                pct = 100 * leg.wind_energy / base if base > 0 else 0.0
                show = show or abs(pct) >= WIND_SHOW_PCT
                unit = "kWh" if isinstance(p.vehicle, EVProfile) else "l"
                items.append(f.m("wind_item", v=f.label(p) if len(variants) > 1 else p.vehicle.name,
                                 pct=f"{'+' if pct >= 0 else '−'}{abs(pct):.0f}%",
                                 amt=_signed(f, leg.wind_energy, lambda x, u=unit: f"{f.n(x)}\u00a0{u}")))
            wt = next((x for x in res.wind_times if x.variant == k and x.leg == i), None)
            if not show:
                rows.append(f.m("wind_calm", leg=name))
            else:
                head = legs[0][1].headwind_kmh
                rows.append(f.m("wind_leg", leg=name, w=f"{abs(head):.0f}",
                                dir=f.m("wind_head" if head >= 0 else "wind_tail"), items="; ".join(items)))
            if wt is not None:
                rows.append(_wind_time_line(wt, f))
            any_wind = any_wind or show or wt is not None
        if len(variants) > 1:
            out.append(f.m("wind_route", r=f.route(k)))
        out += rows
    return out if any_wind else []


def _wind_kmh(w: float, f: Fmt) -> str:
    return f.m("wind_kmh_head" if w >= 0 else "wind_kmh_tail", w=f"{abs(w):.0f}")


def _wind_time_line(wt: WindTime, f: Fmt) -> str:
    items = "; ".join(f.m("wind_time_item", v=i.vehicle, amt=_signed(f, -i.saved, lambda x, u=i.unit: f"{f.n(x)}\u00a0{u}"),
                          val=f.money(i.value)) for i in wt.items if i.value > 0)
    h = f.dur(abs(wt.shift_h) * 60)
    arrive = f.m("wind_time_later" if wt.shift_h > 0 else "wind_time_earlier", h=h)
    same = (wt.better_head_kmh >= 0) == (wt.head_kmh >= 0)
    at = f"{wt.depart:%H:%M}" if wt.depart.date() == wt.better.date() else f.t(wt.depart)
    return f.m("wind_time", when=f.t(wt.better), at=at, w1=f"{abs(wt.better_head_kmh):.0f}" if same else
               _wind_kmh(wt.better_head_kmh, f), w0=_wind_kmh(wt.head_kmh, f), items=items, arrive=arrive)


def load_lines(res: PlanResult, f: Fmt) -> list[str]:
    """What the roof box, bikes or trailer do: extra consumption per car, the speed it allows, the trailer at
    chargers."""
    from .engine.context import ROOF_LOAD_MAX_KMH, UNHITCH_MIN, towing_limits

    load = res.trip.load
    if load is None:
        return []
    variants = list(dict.fromkeys(p.variant for p in res.plans))
    items = []
    for p in res.plans:
        extra = sum(leg.load_energy for leg in p.legs)
        base = sum(leg.energy_used for leg in p.legs) - extra
        if base <= 0:
            continue
        unit = "kWh" if isinstance(p.vehicle, EVProfile) else "l"
        items.append(f.m("load_item", v=f.label(p) if len(variants) > 1 else p.vehicle.name,
                         pct=f"+{100 * extra / base:.0f}%", amt=f"+{f.n(extra)}\u00a0{unit}"))
    out = [f.m("load_what", what=f.m(f"load_{load.kind}"), kg=f"{load.kg:.0f}", items="; ".join(items))]
    if not load.towing:
        if res.trip.max_speed_kmh > ROOF_LOAD_MAX_KMH:
            out.append(f.m("load_roof", v=f"{ROOF_LOAD_MAX_KMH:.0f}"))
        return out
    d = towing_limits()
    seen = dict.fromkeys(s.country for info in res.routes.values() for r in info.legs for s in r.segments
                         if s.country)
    lim = []
    for cc in seen:
        v = d["countries"].get(cc, d["default"])
        top = res.trip.max_speed_kmh
        lim.append(f.m("load_limit", cc=_country(cc, f), m=f"{min(top, v['motorway']):.0f}",
                       r=f"{min(top, v['rural']):.0f}"))
    if lim:
        out.append(f.m("load_limits", items=", ".join(lim)))
    if any(s.kind == "charge" for p in res.plans for leg in p.legs for s in leg.stops):
        out.append(f.m("load_unhitch", m=f"{UNHITCH_MIN:.0f}"))
    return out


def load_note(res: PlanResult, f: Fmt) -> str | None:
    if res.trip.load is None or not res.trip.load.towing:
        return None
    de = any(s.country == "DE" for info in res.routes.values() for r in info.legs for s in r.segments)
    return f.m("load_note") + (f.m("load_note_de") if de else "")


def stay_hotel_lines(res: PlanResult, f: Fmt) -> list[str]:
    """Hotels with a charger next to them around the places the trip stays overnight."""
    from .providers.hotels import STAY_RADIUS_KM

    out: list[str] = []
    for sh in res.stay_hotels:
        p = place(sh.place)
        if not sh.hotels:
            out.append(f.m("sh_none", p=p, r=STAY_RADIUS_KM))
            continue
        out.append(f.m("sh_place", p=p, r=STAY_RADIUS_KM))
        for h in sh.hotels:
            c = h.charger
            if c is None:
                continue
            kw = (f.m("kw_assumed", kw=c.power_kw) if c.power_assumed
                  else f"{c.power_kw:.0f}\u00a0kW {'DC' if c.dc else 'AC'}")
            op = f" ({c.operator})" if c.operator else ""
            out.append("   ↳ " + f.m("sh_hotel", name=h.name, city=f" ({h.city})" if h.city else "",
                                         d=f"{f.n(h.detour_km)}\u00a0km", kw=kw, op=op, m=h.charger_m or 0.0)
                       + " " + hotel_extras(h, f))
    return out


def stay_hotel_note(res: PlanResult, f: Fmt) -> str | None:
    if not any(sh.hotels for sh in res.stay_hotels):
        return None
    dest = len(res.trip.stops) + 1
    hint = any(sh.point == dest for sh in res.stay_hotels if sh.hotels) and not res.trip.stay.chargers
    return (f.m("sh_hint") + " " if hint else "") + f.m("sh_note")


def country_price_lines(res: PlanResult, f: Fmt) -> list[str]:
    """Fuel and charging prices per country, for trips that cross a border, and what planning for them saved."""
    out: list[str] = []
    fuels = list(dict.fromkeys(v.fuel for v in res.trip.vehicles if isinstance(v, ICEProfile)))
    has_ev = any(isinstance(v, EVProfile) for v in res.trip.vehicles)
    shown = [(k, i) for k, i in res.routes.items() if len(i.countries) > 1]
    for k, info in shown:
        if len(shown) > 1:
            out.append(f.m("prices_route", r=f.route(k)))
        for cc in info.countries:
            items = [f"{FUEL_NAMES[f.lang][x]} {f.money(res.fuel_prices[cc][x])}/l"
                     for x in fuels if x in res.fuel_prices.get(cc, {})]
            if has_ev and cc in info.dc_prices:
                items.append(f.m("prices_dc", price=f.money(info.dc_prices[cc])))
            if items:
                out.append(f.m("prices_row", cc=_country(cc, f), items=" · ".join(items)))
    if len(out) <= (1 if len(shown) > 1 else 0):
        return []
    for p in res.plans:
        if p.price_saving >= 0.5:
            out.append(f.m("prices_saving", v=f.label(p), x=f.money(p.price_saving)))
    return out


LUNCH_FROM, LUNCH_TO = (11, 45), (14, 0)
LUNCH_MIN_STOP = 15.0


def _lunch(t: datetime) -> bool:
    return LUNCH_FROM <= (t.hour, t.minute) <= LUNCH_TO


def _plan_b_lines(s: Stop, f: Fmt) -> list[str]:
    if not s.backup_checked:
        return []
    b = s.backup
    if b is None:
        return [f.m("plan_b_none", lvl=s.level_in_pct, r=f"{PLAN_B_MAX_KM:.0f}")]
    d = abs(b.route_km - s.route_km)
    if d < 2:
        where = f.m("plan_b_near", d=f.n(b.distance_km))
    else:
        where = f.m("plan_b_behind" if b.behind else "plan_b_ahead", d=f"{d:.0f}")
    kw = f.m("kw_assumed", kw=b.power_kw) if b.power_assumed else f"{b.power_kw:.0f}\u00a0kW"
    return [f.m("plan_b", name=b.name, where=where, kw=kw, price=f.money(b.unit_price), lvl=b.level_pct)]


WARMUP_SHOW_KWH = 0.3


def _warmup_line(leg: LegResult, ev: EVProfile, f: Fmt, home: bool) -> str:
    if leg.parked_temp_c is not None:
        where = f.m("warmup_garage", temp=f.temp(leg.parked_temp_c))
    else:
        g = cold_start_kwh(ev, ev.garage_temp_c)
        where = f.m("warmup_outside", g=f.n(g)) if home and leg.warmup_kwh - g >= WARMUP_SHOW_KWH else ""
    return f.m("warmup", kwh=f.n(leg.warmup_kwh), pct=ev.pct(leg.warmup_kwh), where=where)


ECO_SHOW_SAVING = 1.0


def _speed_lines(a: SpeedAdvice | None, f: Fmt) -> list[str]:
    if a is None:
        return []
    out = _speed_tip(a, f) if a.suggest else []
    e = a.cheapest
    if e is not None and e.cap_kmh < a.best.cap_kmh and a.economy_saving >= ECO_SHOW_SAVING:
        extra = (f.m("speed_extra", d=f.dur(a.economy_extra_min)) if a.economy_extra_min > 1
                 else f.m("speed_same"))
        out.append(f.m("speed_eco", cap=f"{e.cap_kmh:.0f}", top=f"{a.baseline.cap_kmh:.0f}",
                       saving=f.money(a.economy_saving), extra=extra, c=f.n(e.consumption_per_100)))
    return out


def _speed_tip(a: SpeedAdvice, f: Fmt) -> list[str]:
    b, o = a.best, a.baseline
    stops = f.m("speed_stops", n1=b.stops, n0=o.stops) if b.stops != o.stops else ""
    extra = f.m("speed_extra", d=f.dur(a.extra_min)) if a.extra_min > 1 else f.m("speed_same")
    table = " · ".join(f"{x.cap_kmh:.0f}: {f.n(x.consumption_per_100)}" for x in a.options)
    return [f.m("speed_tip", temp=f.temp(a.avg_temp_c), cap=f"{b.cap_kmh:.0f}", top=f"{o.cap_kmh:.0f}",
                c1=f.n(b.consumption_per_100), c0=f.n(o.consumption_per_100), stops=stops,
                saving=f.money(a.saving), extra=extra, table=table)]


def _windows_text(intervals: list[tuple[datetime, datetime]]) -> str:
    return ", ".join(f"{a:%H:%M}–{b:%H:%M}" for a, b in intervals)


NETWORK_NAMES = {"tesla": "Tesla Supercharger", "ionity": "Ionity", "greenway": "GreenWay", "orlen": "Orlen Charge",
                 "powerdot": "Powerdot", "eleport": "Eleport", "fastned": "Fastned", "allego": "Allego", "enbw": "EnBW"}


def _nets(networks: list[str]) -> str:
    return ", ".join(NETWORK_NAMES.get(n, n) for n in networks)


def alt_label(a: ChargingAlternative, f: Fmt) -> str:
    parts = []
    for k in a.keys:
        if k.startswith("network:"):
            n = k.split(":", 1)[1]
            parts.append(f.m("alt_network", n=NETWORK_NAMES.get(n, n)))
        else:
            parts.append(f.m("alt_" + k))
    return " = ".join(parts) + (f.m("alt_fallback") if a.fallback else "")


def _signed(f: Fmt, x: float, fmt: Any) -> str:
    return ("+" if x >= 0 else "−") + fmt(abs(x))


def stress_lines(p: VehiclePlan, f: Fmt) -> list[str]:
    st = p.stress
    if st is None:
        return []
    out = [f.m("stress_how", c=st.colder_c, w=(st.more_consumption - 1) * 100, q=(1 - st.charge_speed) * 100,
               min=st.queue_min)]
    many = len(st.legs) > 1
    for leg, sl in zip(p.legs, st.legs, strict=True):
        if sl.lowest_before:
            where = f.m("stress_where_stop", name=sl.lowest_before)
        else:
            where = f.m("stress_where_home" if leg.direction == "return" else "stress_where_dest")
        low = f.n(max(sl.lowest_pct, 0.0), 0) if sl.lowest_pct >= 0 else f.n(sl.lowest_pct, 0)
        fix = ""
        if sl.fix_to_pct is not None:
            to = math.ceil(sl.fix_to_pct)
            if to > 100:
                fix = f.m("stress_fix_more", name=sl.fix_at) if sl.fix_at else f.m("stress_fix_more_start")
            elif sl.fix_at:
                fix = f.m("stress_fix", name=sl.fix_at, to=to, now=sl.fix_from_pct)
            else:
                fix = f.m("stress_fix_start", to=to, now=sl.fix_from_pct)
        key = "stress_fails" if sl.lowest_pct < 0 else "stress_tight" if sl.fix_to_pct is not None else "stress_ok"
        line = f.m(key, low=low, where=where, fix=fix).strip()
        if many:
            line = f.m("leg_back" if leg.direction == "return" else "leg_out") + ": " + line[0].lower() + line[1:]
        out.append(line)
    if st.extra_min >= 5:
        out.append(f.m("stress_time", d=f.dur(st.extra_min)))
    if st.stops_without_backup:
        out.append(f.m("stress_no_b", n=st.stops_without_backup))
    return out


def subscription_lines(p: VehiclePlan, f: Fmt) -> list[str]:
    out = []
    for o in p.subscriptions:
        if o.saving >= 0:
            t = ""
            if abs(o.minutes_delta) >= 3:
                t = f.m("subs_time_more" if o.minutes_delta > 0 else "subs_time_less", d=f.dur(abs(o.minutes_delta)))
            stops = ", ".join(dict.fromkeys(o.stop_names))
            if o.no_fee:
                out.append(f.m("subs_app", name=o.name, with_=f.money(o.cost_with), now=f.money(o.cost_without),
                               saving=f.money(o.saving), time=t, stops=stops))
                continue
            term = f.m("subs_term", m=o.months, total=f.money(o.monthly_fee * o.months)) if o.months > 1 else ""
            out.append(f.m("subs_yes", name=o.name, fee=f.money(o.monthly_fee), with_=f.money(o.cost_with),
                           now=f.money(o.cost_without), saving=f.money(o.saving), time=t, stops=stops) + term)
        elif not o.no_fee:
            # too little charging there to cover the fee – or enough, but other networks are simply cheaper
            be = (f.m("subs_be", kwh=o.breakeven_kwh) if o.breakeven_kwh and o.kwh < o.breakeven_kwh
                  else f.m("subs_cheaper_elsewhere"))
            out.append(f.m("subs_no", name=o.name, fee=f.money(o.monthly_fee), kwh=f.n(o.kwh, 0),
                           with_=f.money(o.cost_with), loss=f.money(-o.saving), be=be))
    return out


def alternative_lines(p: VehiclePlan, f: Fmt) -> list[str]:
    if len(p.alternatives) < 2:
        return []
    base = p.alternatives[0].plan
    out = []
    for i, a in enumerate(p.alternatives):
        q = a.plan
        stops = [s for leg in q.legs for s in leg.stops]
        delta = "" if i == 0 else f.m("alt_delta", dc=_signed(f, q.total_cost - base.total_cost, f.money),
                                     dt=_signed(f, q.total_min - base.total_min, f.dur))
        out.append(f.m("alt_line", label=alt_label(a, f), cost=f.money(q.total_cost), time=f.dur(q.total_min),
                       n=len(stops), delta=delta))
        out.append("   ↳ " + (" · ".join(f"{s.name} {s.level_in_pct:.0f}→{s.level_out_pct:.0f}%" for s in stops)
                              or f.m("alt_no_stops")))
    return out


def place(loc: Any) -> str:
    """Short place name: what the user typed, else the geocoder's first component."""
    return str(loc.query or loc.name or "?").split(",")[0].strip()


def _stay_lines(st: StayResult, ev: EVProfile, f: Fmt, where: str | None = None) -> list[str]:
    d = st.drain
    out = [f.m("night", where=f.m("night_at", place=where) if where else f.m("night_dest"), h=d.hours, tmin=f.temp(d.min_temp_c), parking=f.m(st.parking),
               d=f.n(d.total_no_sentry), ds=f.n(d.total_with_sentry), cold=d.cold_capacity_pct)]
    b = st.best
    out.append(_stay_option_text(b, f))
    for name, naive in st.naive_by_charger.items():
        if naive.idle_fee > 0.5 and (b.charger is None or b.charger.name != name or naive.idle_fee > b.idle_fee + 0.5):
            why = ""
            if naive.charger and naive.charger.idle_fees:
                why = f.m("why_session") if any(r.trigger == "session_start" for r in naive.charger.idle_fees) \
                    else f.m("why_complete")
            out.append(f.m("trap", name=name, plug=f.t(naive.plug_in), unplug=f.t(naive.unplug),  # type: ignore[arg-type]
                           fee=f.money(naive.idle_fee), windows=_windows_text(naive.idle_intervals), why=why))
    return out


def _stay_option_text(o: StayOption, f: Fmt) -> str:
    if o.charger is None:
        return f.m("stay_none", soc=o.soc_departure_pct)
    return f.m("stay_ac", name=o.charger.name, plug=f.t(o.plug_in), done=f.t(o.charge_done),  # type: ignore[arg-type]
               unplug=f.t(o.unplug), target=o.soc_target_pct, energy=f.money(o.energy_cost),  # type: ignore[arg-type]
               idle=f.money(o.idle_fee), soc=o.soc_departure_pct)


def _kwh(f: Fmt, x: float) -> str:
    return f.n(x)


def _phev_leg_lines(leg: LegResult, f: Fmt) -> list[str]:
    x = leg.phev
    if x is None:
        return []
    if x.kwh < 0.1:
        return [f.m("phev_leg_empty", l=f.n(round(x.litres, 1)))]
    out = [f.m("phev_leg", a=x.soc_start_pct, b=x.soc_end_pct, km=x.ev_km, kwh=_kwh(f, x.kwh),
               l=f.n(round(x.litres, 1)))]
    ev = [m for m in x.modes if m.ev]
    if len(ev) == 1 and ev[0].km0 < 1:
        if x.empty_km is not None:
            out.append(f.m("phev_mode_first", until=f.m("phev_mode_until", km=x.empty_km)))
        elif len(x.modes) == 1:
            out.append(f.m("phev_mode_all"))
        else:
            out.append(f.m("phev_mode_first", until=""))
    elif ev:
        where = ", ".join(f"km {m.km0:.0f}–{m.km1:.0f}" + (f" ({m.place})" if m.place else "") for m in ev)
        end = f.m("phev_modes_end", km=x.empty_km) if x.empty_km is not None else ""
        out.append(f.m("phev_modes", ev=where, end=end))
    return out


def _phev_name(how: list[str], f: Fmt) -> str:
    return " + ".join(f.m(f"phev_c_{c}") for c in how) if how else f.m("phev_c_none")


def phev_lines(p: VehiclePlan, f: Fmt) -> list[str]:
    """The battery over the whole trip, how it charges, the modes and the other ways to charge."""
    ph = p.phev
    if ph is None:
        return []
    out = [f.m("phev_sum", ev=ph.ev_km, km=ph.km, pct=100 * ph.ev_km / max(ph.km, 1), kwh=_kwh(f, ph.battery_kwh),
               l=f.n(round(ph.litres, 1)), cons=f.n(100 * ph.litres / max(ph.km, 1)))]
    how = []
    if "home" in ph.charging and ph.kwh_home > 0.05:
        how.append(f.m("phev_how_home", kwh=_kwh(f, ph.kwh_home)))
    if ph.kwh_stays > 0.05:
        how.append(f.m("phev_how_stays", kwh=_kwh(f, ph.kwh_stays)))
    if ph.kwh_route > 0.05:
        how.append(f.m("phev_how_route", kwh=_kwh(f, ph.kwh_route)))
    out.append(f.m("phev_charged", how=", ".join(how) or f.m("phev_how_none")))
    for name, walk in ph.dest_found:
        out.append(f.m("phev_found", name=name, walk=f"{round(walk / 10) * 10:.0f}"))
    for what in ph.not_worth:
        out.append(f.m(f"phev_nw_{what}", fuel=f.money(ph.fuel_price)))
    if ph.naive_litres * ph.fuel_price >= 1.0:
        out.append(f.m("phev_gain", l=f.n(round(ph.naive_litres, 1)), money=f.money(ph.naive_cost)))
    if len(ph.options) > 1:
        out.append(f.m("phev_opts"))
        base = ph.options[0][1]
        groups: list[tuple[list[str], Any, bool]] = []  # names, plan, holds the plan's own way
        for how_, q in sorted(ph.options, key=lambda o: (o[1].total_cost, o[1].total_min, len(o[0]))):
            g = next((x for x in groups if abs(x[1].total_cost - q.total_cost) < 0.5
                      and abs(x[1].total_min - q.total_min) < 1), None)
            if g is None:
                groups.append(([_phev_name(how_, f)], q, q is base))
            else:
                g[0].append(_phev_name(how_, f))
                if q is base:
                    groups[groups.index(g)] = (g[0], g[1], True)
        for names, q, mine in groups:
            out.append("   ↳ " + f.m("phev_opt", name=" / ".join(names), cost=f.money(q.total_cost),
                                     d=_signed(f, q.total_cost - base.total_cost, f.money), time=f.dur(q.total_min),
                                     km=q.phev.ev_km if q.phev else 0.0, mark=f.m("phev_opt_plan") if mine else ""))
    assert isinstance(p.vehicle, PHEVProfile)
    out.append(f.m("phev_note", v=p.vehicle.ev_max_kmh))
    return out


def strategy(p: VehiclePlan, res: PlanResult, f: Fmt) -> list[str]:
    v = p.vehicle
    ev = isinstance(v, EVProfile)
    pts = res.trip.points
    multi = bool(res.trip.stops)
    out: list[str] = []
    for i, leg in enumerate(p.legs):
        home_leg = p.round_trip and i == len(p.legs) - 1 and i > 0
        if i == 0:
            out.append(f.m("start_ev", t=f.t(leg.depart), soc=leg.start_level_pct, temp=f.temp(leg.avg_temp_c),
                           cons=f.n(leg.consumption_per_100)) if ev
                       else f.m("start_ice", t=f.t(leg.depart), lvl=leg.start_level_pct,
                                cons=f.n(leg.consumption_per_100)))
        elif home_leg:
            out.append(f.m("depart_back", t=f.t(leg.depart), soc=leg.start_level_pct))
        else:
            out.append(f.m("depart_from", t=f.t(leg.depart), place=place(pts[i]), soc=leg.start_level_pct,
                           temp=f.temp(leg.avg_temp_c), cons=f.n(leg.consumption_per_100)) if ev
                       else f.m("depart_from_ice", t=f.t(leg.depart), place=place(pts[i]), lvl=leg.start_level_pct))
        if ev and leg.warmup_kwh >= WARMUP_SHOW_KWH:
            out.append(_warmup_line(leg, v, f, i == 0))  # type: ignore[arg-type]
        out += _phev_leg_lines(leg, f)
        out += _speed_lines(p.speed_advice[i] if i < len(p.speed_advice) else None, f)
        out += _leg_lines(leg, p, f)
        if home_leg:
            break
        if multi:
            out.append(f.m("arrive_at", t=f.t(leg.arrive), place=place(pts[i + 1]), soc=leg.end_level_pct) if ev
                       else f.m("arrive_at_ice", t=f.t(leg.arrive), place=place(pts[i + 1]), lvl=leg.end_level_pct))
        else:
            out.append(f.m("arrive", t=f.t(leg.arrive), soc=leg.end_level_pct) if ev
                       else f.m("arrive_ice", t=f.t(leg.arrive), lvl=leg.end_level_pct))
        st = p.stays[i] if i < len(p.stays) else None
        if st is not None and ev:
            out += _stay_lines(st, v, f, place(pts[i + 1]) if multi and i < len(p.legs) - 1 else None)
        elif st is not None and st.best.charger is not None:  # a plug-in hybrid charging during the stay
            out.append(_stay_option_text(st.best, f))
    last = p.return_leg or (None if p.stays[-1] is not None else p.legs[-1])
    if last is not None and p.phev is not None:
        assert isinstance(v, PHEVProfile)
        out.append(f.m("phev_home", t=f.t(last.arrive), lvl=last.end_level_pct, soc=p.phev.soc_end_pct,
                       start=v.start_fuel_pct, cost=f.money(p.cost_home)))
    elif last is not None:
        start = v.start_soc_pct if isinstance(v, EVProfile) else v.start_fuel_pct
        out.append(f.m("home", t=f.t(last.arrive), lvl=last.end_level_pct, start=start, cost=f.money(p.cost_home)))
    return out


def checklist(p: VehiclePlan, res: PlanResult, f: Fmt) -> dict[str, list[str]]:
    v = p.vehicle
    ck: dict[str, list[str]] = {"ck_before": [], "ck_route": [], "ck_night": [], "ck_return": []}
    info = res.routes[p.variant]
    pts = res.trip.points
    multi = bool(res.trip.stops)
    away = [leg for leg in p.legs if leg is not p.return_leg]
    wt = next((x for x in res.wind_times if x.variant == p.variant and x.leg == 0), None)
    mine = next((i for i in wt.items if i.vehicle == v.name and i.value > 0), None) if wt else None
    if wt is not None and mine is not None:
        ck["ck_before"].append(f.m("ck_wind", when=f.t(wt.better), at=f.t(wt.depart), val=f.money(mine.value),
                                   v=f"{f.n(mine.saved)}\u00a0{mine.unit}"))
    if isinstance(v, EVProfile):
        tariff = v.home_tariff
        wins = getattr(tariff, "windows", [])
        hp, hc = res.home.get(v.name, (None, None))
        if hc is not None and hp is not None:
            ck["ck_before"].append(f.m("ck_charge_home_dyn" if hc.live else "ck_charge_home_dyn_typ",
                                       soc=v.start_soc_pct, runs=_runs_text(hc, f), price=f.money(hp)))
        elif wins:
            cheapest = min(wins, key=lambda w: w[1])
            ck["ck_before"].append(f.m("ck_charge_home", soc=v.start_soc_pct, win=str(cheapest[0]),
                                       price=f.money(cheapest[1])))
        else:
            ck["ck_before"].append(f.m("ck_charge_home_flat", soc=v.start_soc_pct,
                                       price=f.money(hp if hp is not None else tariff.cheapest_price())))
        if p.outbound.min_temp_c < 8:
            ck["ck_before"].append(f.m("ck_precond_home", temp=f.temp(p.outbound.min_temp_c)))
        if any(leg.stops for leg in away) and p.outbound.avg_temp_c < 15:
            ck["ck_route"].append(f.m("ck_nav_charger"))
        for i, a in enumerate(p.speed_advice):
            if a is not None and a.suggest:
                where = f" ({place(pts[i])} → {place(pts[i + 1])})" if len(p.legs) > 1 else ""
                ck["ck_route"].append(f.m("ck_speed", cap=f"{a.best.cap_kmh:.0f}", where=where,
                                          temp=f.temp(a.avg_temp_c)))
        for leg in away:
            for s in leg.stops:
                ck["ck_route"].append(f.m("ck_stop_b", name=s.name, b=s.level_out_pct, backup=s.backup.name)
                                      if s.backup else f.m("ck_stop", name=s.name, b=s.level_out_pct))
                if s.queue is not None:
                    alt = f.m("ck_queue_alt", name=s.queue.quieter.name) if s.queue.quieter else ""
                    ck["ck_route"].append(f.m("ck_queue", name=s.name, why=_why(s.queue, f),
                                              a=s.queue.low, b=s.queue.high, alt=alt))
        for i, st in enumerate(p.stays):
            if st is None:
                continue
            at = f"{place(pts[i + 1])}: " if multi else ""
            d = st.drain
            if st.sentry and (st.parking == "garage" or d.min_temp_c < 0):
                why = f.m("ck_sentry_garage") if st.parking == "garage" else f.m("ck_sentry_cold")
                ck["ck_night"].append(at + f.m("ck_sentry_off", pct=f.n(d.sentry_pct), why=why))
            b = st.best
            if b.charger is not None:
                ck["ck_night"].append(at + f.m("ck_plug", name=b.charger.name, plug=f.t(b.plug_in),  # type: ignore[arg-type]
                                               unplug=f.t(b.unplug)))  # type: ignore[arg-type]
                naive = st.naive_by_charger.get(b.charger.name)
                if naive and naive.idle_intervals and naive.idle_fee > b.idle_fee + 0.5:
                    ck["ck_night"].append(at + f.m("ck_avoid", windows=_windows_text(naive.idle_intervals)))
            elif i + 1 < len(p.legs) and p.legs[i + 1] is p.return_leg and not multi:
                ck["ck_night"].append(f.m("ck_no_charge", soc=b.soc_departure_pct))
            elif i + 1 < len(p.legs):
                ck["ck_night"].append(f.m("ck_no_charge_stop", place=place(pts[i + 1]), soc=b.soc_departure_pct))
        if p.return_leg and p.return_leg.stops:
            ck["ck_return"].append(f.m("ck_precond_back", name=p.return_leg.stops[0].name))
    else:
        assert isinstance(v, ICEProfile)
        if isinstance(v, PHEVProfile) and p.phev is not None:
            if "home" in p.phev.charging:
                hp, hc = res.home.get(v.name, (v.home_tariff.cheapest_price(), None))
                if hc is not None:
                    ck["ck_before"].append(f.m("ck_charge_home_dyn" if hc.live else "ck_charge_home_dyn_typ",
                                               soc=v.start_soc_pct, runs=_runs_text(hc, f), price=f.money(hp)))
                else:
                    ck["ck_before"].append(f.m("ck_phev_home", soc=v.start_soc_pct, price=f.money(hp)))
            if any(len([m for m in leg.phev.modes if m.ev]) > 1 or (leg.phev.modes and not leg.phev.modes[0].ev
                                                                     and any(m.ev for m in leg.phev.modes))
                   for leg in p.legs if leg.phev is not None):
                ck["ck_route"].append(f.m("ck_phev_hold"))
        for leg in p.legs:
            for s in leg.stops:
                if s.kind != "refuel":
                    continue
                ck["ck_route"].append(f.m("ck_refuel", where=s.name if s.station else
                                          f"{s.country or '?'} km {s.route_km:.0f}", price=f.money(s.unit_price)))
    load = res.trip.load
    if load is not None:
        ck["ck_before"].append(f.m("ck_tow", kg=f"{load.kg:.0f}") if load.towing else
                               f.m("ck_roof") if load.kind in ("roof_box", "roof_bikes") else "")
        ck["ck_before"] = [x for x in ck["ck_before"] if x]
    if info.tolls.items:
        items = ", ".join(f"{i.label}{' ×' + str(i.passes) if i.passes > 1 else ''} ({i.amount:.2f} {i.currency})"
                          for i in info.tolls.items)
        ck["ck_before"].append(f.m("ck_tolls", items=items))
    return {k: x for k, x in ck.items() if x}


def _warnings(res: PlanResult, f: Fmt) -> list[str]:
    out = []
    for w in res.warnings:
        if w == "weather_proxy":
            out.append(f.m("w_weather_proxy"))
        elif w.startswith("chargers_assumed:"):
            out.append(f.m("w_chargers_assumed", v=w.split(":", 1)[1]))
        elif w.startswith("fuel_stations_failed:"):
            out.append(f.m("w_fuel_stations_failed", cc=_country(w.split(":", 1)[1], f)))
        elif w.startswith("fuel_stations_no_key:"):
            out.append(f.m("w_fuel_stations_no_key", cc=_country(w.split(":", 1)[1], f)))
        elif w.startswith(("tow_toll_class:", "tow_vignette:")):
            key, ccs = w.split(":", 1)
            out.append(f.m(f"w_{key}", cc=", ".join(_country(c, f) for c in ccs.split(","))))
        elif w.startswith("subs_unknown:"):
            out.append(f.m("w_subs_unknown", name=w.split(":", 1)[1]))
        elif w.startswith("market_prices_missing:"):
            out.append(f.m("w_market_prices_missing", zone=w.split(":", 1)[1]))
        elif w.startswith("market_zone_unknown:"):
            out.append(f.m("w_market_zone_unknown", cc=_country(w.split(":", 1)[1], f)))
        elif w.startswith("toll_unknown:"):
            _, cc, km = w.split(":")
            out.append(f.m("w_toll_unknown", cc=cc, km=km))
    for p in res.plans:
        for w in dict.fromkeys(p.warnings):
            key = f"w_{w}"
            if key in MSG[f.lang]:
                out.append(f.m(key, v=f.label(p)))
    if any(s.price_confidence == "estimate" for p in res.plans for leg in p.legs
           for s in leg.stops if s.kind == "charge"):
        out.append(f.m("w_price_estimate"))
    if any(s.station is not None for p in res.plans for leg in p.legs for s in leg.stops):
        out.append(f.m("st_today", src=res.sources.get("fuel_stations", "")))
    return out


@dataclass
class BreakEven:
    ev: VehiclePlan
    ice: VehiclePlan
    kwh: float  # charged on the way
    price_now: float  # average energy price there (session fees aside)
    price_max: float  # the average price at which the EV costs as much as the ICE car


def break_evens(res: PlanResult) -> list[BreakEven]:
    """For each EV (its cheapest plan): the average charging price on the way at which it costs as much as the
    cheapest combustion car on the same route – with the same stops, everything else unchanged."""
    ices = [p for p in res.plans if p.vehicle.kind == "ice"]
    if not ices:
        return []
    out, seen = [], set()
    for ev in sorted((p for p in res.plans if p.vehicle.kind == "ev"), key=lambda p: p.total_cost):
        if ev.vehicle.name in seen:
            continue
        seen.add(ev.vehicle.name)
        stops = [s for leg in ev.legs for s in leg.stops if s.kind == "charge" and s.amount > 0]
        kwh = sum(s.amount for s in stops)
        if kwh < 1:
            continue
        ice = min([p for p in ices if p.variant == ev.variant] or ices, key=lambda p: p.total_cost)
        now = sum(s.amount * s.unit_price for s in stops) / kwh
        out.append(BreakEven(ev, ice, kwh, now, now + (ice.total_cost - ev.total_cost) / kwh))
    return out


def break_even_lines(res: PlanResult, f: Fmt) -> list[str]:
    out = []
    for b in break_evens(res):
        args = {"ev": b.ev.vehicle.name, "ice": b.ice.vehicle.name, "x": f.money(b.price_max),
                "y": f.money(b.price_now), "kwh": f.n(b.kwh, 0)}
        if b.price_max <= 0:
            out.append(f.m("be_never", **args))
        else:
            out.append(f.m("be_ev_cheaper" if b.price_max >= b.price_now else "be_ice_cheaper", **args))
    return out


def render_text(res: PlanResult) -> str:
    trip = res.trip
    f = Fmt(trip.lang, trip.currency)
    o = " → ".join([trip.origin.name or trip.origin.query or "", *(place(s.location) for s in trip.stops)])
    d = trip.destination.name or trip.destination.query or ""
    lines = [f.m("title", o=o, d=d) + f" ({f.m('round') if trip.round_trip else f.m('oneway')})", ""]
    lines += ["» " + verdict(res, f), *["  " + x for x in route_verdicts(res, f)],
              *["  " + x for x in break_even_lines(res, f)], "", f.m("table"),
              *_table(res, f)]
    if any(p.break_min for p in res.plans):
        lines.append(f.m("breaks_note", m=f"{trip.break_min:.0f}", h=f.hours(trip.break_every_h * 60)))
    lines.append("")
    nights = night_lines(res, f)
    if nights:
        lines += [f.m("night_title"), *["  " + x if x.startswith("   ↳") else "  • " + x for x in nights],
                  "  " + f.m("night_note"), ""]
    dc = dest_charging(res, f)
    if dc["options"]:
        from .planner import DEST_RADIUS_M

        lines.append(f.m("dest_title"))
        lines += ["  • " + x for x in dc["base"]]
        for o in dc["options"]:
            lines += ["  • " + o["head"] + ":", *["     ↳ " + x for x in o["lines"]]]
        if dc["best"]:
            lines.append("  » " + dc["best"])
        lines += ["  " + f.m("dest_hint", r=DEST_RADIUS_M), ""]
    wind = wind_lines(res, f)
    if wind:
        note = [] if "weather_proxy" in res.warnings else ["  " + f.m("wind_note")]
        lines += [f.m("wind_title"), *["  • " + x if not x.endswith(":") or len(x) > 60 else "  " + x for x in wind],
                  *note, ""]
    load = load_lines(res, f)
    if load:
        note = [x for x in [load_note(res, f)] if x]
        lines += [f.m("load_title"), *["  • " + x for x in load], *["  " + x for x in note], ""]
    stay_h = stay_hotel_lines(res, f)
    if stay_h:
        note = stay_hotel_note(res, f)
        lines += [f.m("sh_title"), *["  " + x if x.startswith("   ↳") else "  • " + x for x in stay_h],
                  *(["  " + note] if note else []), ""]
    prices = country_price_lines(res, f)
    if prices:
        lines += [f.m("prices"), *["  • " + x for x in prices], "  " + f.m("prices_note"), ""]
    for p in sorted(res.plans, key=lambda p: p.total_cost):
        lines.append(f.m("strategy", v=f.label(p)))
        lines += ["  • " + s if not s.startswith("   ↳") else "  " + s for s in strategy(p, res, f)]
        lines.append("")
        ph = phev_lines(p, f)
        if ph:
            lines.append(f.m("phev_title", v=f.label(p)))
            lines += ["  • " + x if not x.startswith("   ↳") else "  " + x for x in ph]
            lines.append("")
        alts = alternative_lines(p, f)
        nets = getattr(p.vehicle, "charging_networks", None)
        if nets:
            lines.append(f.m("alts_hidden", n=_nets(nets)))
            lines.append("")
        elif alts:
            lines.append(f.m("alts", v=f.label(p)))
            lines += ["  • " + s if not s.startswith("   ↳") else "  " + s for s in alts]
            lines.append("")
        stress = stress_lines(p, f)
        if stress:
            lines.append(f.m("stress", v=f.label(p)))
            lines += ["  " + stress[0]] + ["  • " + x for x in stress[1:]] + [""]
        subs = subscription_lines(p, f)
        if subs:
            lines.append(f.m("subs", v=f.label(p)))
            lines += ["  • " + s for s in subs] + ["  " + f.m("subs_note"), ""]
        ck = checklist(p, res, f)
        if ck:
            lines.append(f.m("checklist", v=f.label(p)))
            for section, items in ck.items():
                lines.append(f"  {f.m(section)}:")
                lines += [f"    ☐ {i}" for i in items]
            lines.append("")
    nav = navigation_lines(res, f)
    if nav:
        lines += [f.m("nav_title"), *nav, "  " + f.m("nav_hint"), ""]
    warns = _warnings(res, f)
    if warns:
        lines.append(f.m("warnings") + ":")
        lines += [f"  - {w}" for w in warns]
        lines.append("")
    lines.append(f.m("sources") + ": " + "; ".join(f"{k}: {v}" for k, v in res.sources.items()))
    return "\n".join(lines)


# ---------------------------------------------------------------------- JSON
def _phev_dict(p: VehiclePlan, f: Fmt) -> dict[str, Any] | None:
    ph = p.phev
    if ph is None:
        return None
    return {
        "charging": ph.charging, "soc_start_pct": round(ph.soc_start_pct), "soc_end_pct": round(ph.soc_end_pct),
        "battery_kwh": round(ph.battery_kwh, 1), "ev_km": round(ph.ev_km), "km": round(ph.km),
        "litres": round(ph.litres, 1), "kwh_home": round(ph.kwh_home, 1), "kwh_stays": round(ph.kwh_stays, 1),
        "kwh_route": round(ph.kwh_route, 1), "modes_saving_litres": round(ph.naive_litres, 2),
        "modes_saving": round(ph.naive_cost, 2), "dest_found": [{"name": n, "walk_m": round(w)} for n, w in ph.dest_found],
        "not_worth": ph.not_worth, "lines": phev_lines(p, f),
        "options": [{"charging": how, "cost_total": round(q.total_cost, 2), "time_min": round(q.total_min),
                     "ev_km": round(q.phev.ev_km) if q.phev else 0, "litres": round(q.phev.litres, 1) if q.phev else 0,
                     "plan": q is p} for how, q in ph.options],
    }


def _leg_dict(leg: LegResult | None, frm: str | None = None, to: str | None = None) -> dict[str, Any] | None:
    if leg is None:
        return None
    return {
        "phev": None if leg.phev is None else {
            "soc_start_pct": round(leg.phev.soc_start_pct), "soc_end_pct": round(leg.phev.soc_end_pct),
            "kwh": round(leg.phev.kwh, 1), "ev_km": round(leg.phev.ev_km), "litres": round(leg.phev.litres, 1),
            "empty_km": None if leg.phev.empty_km is None else round(leg.phev.empty_km),
            "modes": [{"km0": round(m.km0, 1), "km1": round(m.km1, 1), "mode": "ev" if m.ev else "hold",
                       "place": m.place} for m in leg.phev.modes]},
        **({"from": frm, "to": to} if frm is not None else {}),
        "depart": leg.depart.isoformat(),
        "arrive": leg.arrive.isoformat(),
        "distance_km": round(leg.distance_km, 1),
        "drive_min": round(leg.drive_min),
        "stop_min": round(leg.stop_min),
        "break_min": round(leg.break_min),
        "breaks": [{"route_km": round(b.route_km, 1), "at": b.at.isoformat(), "minutes": round(b.minutes)}
                   for b in leg.breaks],
        "start_level_pct": round(leg.start_level_pct, 1),
        "end_level_pct": round(leg.end_level_pct, 1),
        "min_level_pct": round(leg.min_level_pct, 1),
        "consumption_per_100km": round(leg.consumption_per_100, 2),
        "warmup_kwh": round(getattr(leg, "warmup_kwh", 0.0), 2),
        "parked_temp_c": getattr(leg, "parked_temp_c", None),
        "avg_temp_c": round(leg.avg_temp_c, 1),
        "wind_energy": round(leg.wind_energy, 2),
        "load_energy": round(leg.load_energy, 2),
        "headwind_kmh": round(leg.headwind_kmh, 1),
        "feasible": leg.feasible,
        "stop_cost": round(leg.stop_cost, 2),
        "stops": [
            {
                "kind": s.kind, "name": s.name, "operator": s.operator, "route_km": round(s.route_km, 1),
                "lat": s.lat, "lon": s.lon, "arrive": s.arrive.isoformat(), "depart": s.depart.isoformat(),
                "level_in_pct": round(s.level_in_pct, 1), "level_out_pct": round(s.level_out_pct, 1),
                "amount": round(s.amount, 2), "cost": round(s.cost, 2), "unit_price": round(s.unit_price, 3),
                "power_kw": s.power_kw, "power_assumed": s.power_assumed, "price_confidence": s.price_confidence,
                "paid_with": s.paid_with,
                "last_before_destination": s.last_before_destination,
                "backup_checked": s.backup_checked,
                "tariff_note": None if s.tariff_note is None else {
                    "kind": s.tariff_note.kind, "price": round(s.tariff_note.price, 3),
                    "cheaper": round(s.tariff_note.cheaper, 3), "window": s.tariff_note.window,
                    "days": s.tariff_note.days, "saving": round(s.tariff_note.saving, 2),
                    "at": s.tariff_note.at.isoformat() if s.tariff_note.at else None,
                    "wait_min": round(s.tariff_note.wait_min), "worth": s.tariff_note.worth},
                "queue": None if s.queue is None else {
                    "level": s.queue.level, "reason": s.queue.reason, "country": s.queue.country,
                    "minutes": round(s.queue.minutes),
                    "range_min": [s.queue.low, s.queue.high], "stalls": s.queue.stalls, "motorway": s.queue.motorway,
                    "quieter": None if s.queue.quieter is None else {
                        "name": s.queue.quieter.name, "operator": s.queue.quieter.operator,
                        "route_km": round(s.queue.quieter.route_km, 1), "lat": s.queue.quieter.lat,
                        "lon": s.queue.quieter.lon, "power_kw": s.queue.quieter.power_kw,
                        "stalls": s.queue.quieter.stalls, "queue_min": round(s.queue.quieter.queue_min),
                        "saves_min": round(s.queue.quieter.saves_min),
                        "cost_delta": round(s.queue.quieter.cost_delta, 2),
                        "unit_price": round(s.queue.quieter.unit_price, 3)}},
                "price_note": None if s.price_note is None else {
                    "kind": s.price_note.kind, "country": s.price_note.country,
                    "unit_price": round(s.price_note.unit_price, 3), "where": s.price_note.where},
                "station": None if s.station is None else _station_dict(s.station),
                "alternatives": [{**_station_dict(c), "cost_delta": round(d, 2)} for c, d in s.alternatives],
                "backup": None if s.backup is None else {
                    "name": s.backup.name, "operator": s.backup.operator, "route_km": round(s.backup.route_km, 1),
                    "lat": s.backup.lat, "lon": s.backup.lon, "power_kw": s.backup.power_kw,
                    "level_pct": round(s.backup.level_pct, 1), "unit_price": round(s.backup.unit_price, 3),
                    "behind": s.backup.behind,
                },
            }
            for s in leg.stops
        ],
    }


def _geometry(route: Any, step_km: float = 1.0) -> list[list[float]]:
    from .geo import resample

    return [[round(a, 5), round(b, 5)] for a, b in resample(route.shape, route.shape_km, step_km)]


def _stay_dict(st: StayResult | None, f: Fmt, where: str = "") -> dict[str, Any] | None:
    if st is None:
        return None
    return {
        **({"place": where} if where else {}),
        "arrive": st.arrive.isoformat(), "depart": st.depart.isoformat(), "parking": st.parking,
        "soc_arrival_pct": round(st.soc_arrival_pct, 1),
        "drain_pct_no_sentry": round(st.drain.total_no_sentry, 2),
        "drain_pct_sentry": round(st.drain.total_with_sentry, 2),
        "cold_capacity_pct": round(st.drain.cold_capacity_pct, 1),
        "min_temp_c": round(st.drain.min_temp_c, 1),
        "best": _stay_option_text(st.best, f),
        "soc_departure_pct": round(st.best.soc_departure_pct, 1),
        "destination_cost": round(st.best.cost, 2),
        "idle_fee": round(st.best.idle_fee, 2),
    }


def _hotel_dict(h: Any) -> dict[str, Any] | None:
    if h is None:
        return None
    c = h.charger
    return {"name": h.name, "city": h.city, "lat": h.lat, "lon": h.lon, "route_km": round(h.route_km, 1),
            "detour_km": round(h.detour_km, 1), "osm_id": h.osm_id, "stars": h.stars_n, "website": h.website,
            "booking_url": h.booking_url, "osm_url": h.osm_url,
            "checkin": h.checkin.isoformat() if h.checkin else None,
            "checkout": h.checkout.isoformat() if h.checkout else None, "nights": h.nights,
            "price_per_night": list(h.price) if h.price else None, "price_is_estimate": True,
            "charger": None if c is None else {"name": c.name, "operator": c.operator, "power_kw": c.power_kw,
                                               "power_assumed": c.power_assumed, "dc": c.dc,
                                               "distance_m": round(h.charger_m or 0.0)}}


def _dest_dict(res: PlanResult, f: Fmt) -> dict[str, Any] | None:
    from .planner import DEST_RADIUS_M

    dc = dest_charging(res, f)
    if not dc["options"]:
        return None
    return {
        "base_lines": dc["base"], "best": dc["best"], "note": f.m("dest_hint", r=DEST_RADIUS_M),
        "options": [{
            "name": o["charger"].name, "operator": o["charger"].operator, "kind": o["charger"].kind,
            "power_kw": o["charger"].power_kw, "power_assumed": o["charger"].power_assumed,
            "price_per_kwh": o["charger"].tariff.price, "currency": o["charger"].tariff.currency,
            "lat": o["charger"].lat, "lon": o["charger"].lon, "walk_m": round(o["walk_m"]),
            "head": o["head"], "lines": o["lines"],
            "plans": [{"vehicle": b.vehicle.name, "route": b.variant, "cost_total": round(a.total_cost, 2),
                       "cost_delta": round(a.total_cost - b.total_cost, 2), "time_min": round(a.total_min),
                       "time_delta_min": round(a.total_min - b.total_min), "stops": _n_stops(a),
                       "stops_base": _n_stops(b)} for b, a in next(x for x in res.dest_charging
                                                                   if x.charger is o["charger"]).plans],
        } for o in dc["options"]],
    }


def _runs_text(hc: Any, f: Fmt) -> str:
    """The cheapest slots as "pt 01:00–05:00, 14:00–15:30" (the day only where it changes)."""
    out, day = [], None
    for a, b in hc.runs:
        d = f.t(a).split(" ")[0] if " " in f.t(a) else ""
        out.append((f"{d} " if d != day else "") + f"{a:%H:%M}–{b:%H:%M}")
        day = d
    return ", ".join(out)


def _night_dict(o: Any) -> dict[str, Any]:
    return {
        "variant": o.variant,
        "stops": [{"leg": n.leg, "reason": n.reason, "leg_min": round(n.leg_min), "arrive": n.arrive.isoformat(),
                   "route_km": round(n.route_km, 1), "depart": n.depart.isoformat(), "hotel": _hotel_dict(n.hotel),
                   "others": [_hotel_dict(h) for h in n.others]} for n in o.stops],
        "plans": [{"vehicle": p.base.vehicle.name, "kind": p.base.vehicle.kind, "feasible": p.night.feasible,
                   "cost_total": round(p.night.total_cost, 2), "cost_delta": round(p.cost_delta, 2),
                   "time_min": round(p.night.total_min), "stops": p.stops_night, "stops_base": p.stops_base,
                   "legs_min": [round(leg.total_min) for leg in p.night.legs]} for p in o.plans],
    }


def navigation_lines(res: PlanResult, f: Fmt) -> list[str]:
    from .export import google_links, plan_legs

    out: list[str] = []
    for p in res.plans:
        legs = plan_legs(res, p)
        if not legs:
            continue
        out.append(f"  {f.label(p)}:")
        for e in legs:
            links = google_links(e)
            for i, u in enumerate(links):
                part = f" ({i + 1}/{len(links)})" if len(links) > 1 else ""
                out.append(f"    {place(e.origin)} → {place(e.destination)}{part}: {u}")
    return out


def to_dict(res: PlanResult, geometry: bool = False) -> dict[str, Any]:
    f = Fmt(res.trip.lang, res.trip.currency)
    names = [place(x) for x in res.trip.points]
    plans = []
    for p in res.plans:
        st = p.stay
        from .export import nav_links, plan_legs

        plans.append({
            "navigation": nav_links(plan_legs(res, p)),
            "vehicle": p.vehicle.name,
            "kind": p.vehicle.kind,
            "route": p.variant,
            "label": f.label(p),
            "route_label": f.route(p.variant),
            "stops": sum(len(leg.stops) for leg in p.legs),
            "feasible": p.feasible,
            "cost": {
                "home": round(p.cost_home, 2), "en_route": round(p.cost_en_route, 2),
                "destination": round(p.cost_destination, 2), "tolls": round(p.cost_tolls, 2),
                "total": round(p.total_cost, 2),
            },
            "time_min": {"drive": round(p.drive_min), "stops": round(p.stop_min + p.break_min),
                         "breaks": round(p.break_min), "total": round(p.total_min)},
            "arrival_target_pct": p.arrival_target_pct,
            "outbound": _leg_dict(p.outbound),
            "return": _leg_dict(p.return_leg),
            "stay": _stay_dict(st, f),
            "legs": [_leg_dict(leg, names[i], names[i + 1]) for i, leg in enumerate(p.legs)],
            "stays": [_stay_dict(x, f, names[i + 1]) for i, x in enumerate(p.stays)],
            "speed_advice": [None if a is None else {
                "avg_temp_c": round(a.avg_temp_c, 1), "suggested_kmh": a.best.cap_kmh, "limit_kmh": a.baseline.cap_kmh,
                "economy_kmh": a.cheapest.cap_kmh if a.cheapest else None,
                "economy_saving": round(a.economy_saving, 2), "economy_extra_min": round(a.economy_extra_min),
                "saving": round(a.saving, 2), "extra_min": round(a.extra_min),
                "time_value_per_h": round(a.value_per_min * 60, 2),
                "options": [{"kmh": o.cap_kmh, "consumption_per_100km": round(o.consumption_per_100, 1),
                             "total_min": round(o.total_min), "drive_min": round(o.drive_min),
                             "stop_min": round(o.stop_min), "stops": o.stops, "cost": round(o.cost, 2),
                             "feasible": o.feasible} for o in a.options],
            } for a in p.speed_advice],
            "alternatives_hidden": bool(getattr(p.vehicle, "charging_networks", None)),
            "alternatives": [{
                "keys": a.keys, "label": alt_label(a, f), "fallback": a.fallback,
                "cost_total": round(a.plan.total_cost, 2), "cost_en_route": round(a.plan.cost_en_route, 2),
                "time_min": round(a.plan.total_min), "stop_min": round(a.plan.stop_min),
                "feasible": a.plan.feasible,
                "stops": [{"leg": i, "name": s.name, "operator": s.operator, "route_km": round(s.route_km, 1),
                           "lat": s.lat, "lon": s.lon, "power_kw": s.power_kw,
                           "level_in_pct": round(s.level_in_pct), "level_out_pct": round(s.level_out_pct),
                           "cost": round(s.cost, 2), "unit_price": round(s.unit_price, 3)}
                          for i, leg in enumerate(a.plan.legs) for s in leg.stops],
            } for a in p.alternatives],
            "stress": None if p.stress is None else {
                "status": p.stress.status, "colder_c": p.stress.colder_c,
                "more_consumption": p.stress.more_consumption, "charge_speed": p.stress.charge_speed,
                "queue_min": p.stress.queue_min, "extra_min": round(p.stress.extra_min),
                "stops_without_backup": p.stress.stops_without_backup,
                "legs": [{"lowest_pct": round(x.lowest_pct, 1), "lowest_before": x.lowest_before,
                          "arrival_pct": round(x.arrival_pct, 1), "planned_arrival_pct": round(x.planned_arrival_pct, 1),
                          "fix_at": x.fix_at, "fix_from_pct": round(x.fix_from_pct),
                          "fix_to_pct": None if x.fix_to_pct is None else math.ceil(x.fix_to_pct)}
                         for x in p.stress.legs],
            },
            "stress_lines": stress_lines(p, f),
            "subscriptions": [{
                "name": o.name, "network": o.network, "monthly_fee": round(o.monthly_fee, 2), "stops": o.stops,
                "kwh": round(o.kwh, 1), "cost_without": round(o.cost_without, 2), "cost_with": round(o.cost_with, 2),
                "minutes_delta": round(o.minutes_delta), "stop_names": o.stop_names,
                "saving": round(o.saving, 2),
                "breakeven_kwh": None if o.breakeven_kwh is None else round(o.breakeven_kwh),
            } for o in p.subscriptions],
            "subscription_lines": subscription_lines(p, f),
            "subscription_note": f.m("subs_note") if p.subscriptions else None,
            "price_saving": round(p.price_saving, 2),
            "strategy": strategy(p, res, f),
            "phev": _phev_dict(p, f),
            "checklist": {f.m(k): x for k, x in checklist(p, res, f).items()},
        })
    cheap, fast = res.cheapest, res.fastest
    return {
        "verdict": verdict(res, f),
        "places": names,
        "round_trip": res.trip.round_trip,
        "route_verdicts": route_verdicts(res, f),
        "break_even": [{"ev": b.ev.vehicle.name, "ice": b.ice.vehicle.name, "variant": b.ev.variant,
                        "kwh": round(b.kwh, 1), "price_now": round(b.price_now, 2),
                        "price_max": round(b.price_max, 2)} for b in break_evens(res)],
        "break_even_lines": break_even_lines(res, f),
        "breaks_note": (f.m("breaks_note", m=f"{res.trip.break_min:.0f}", h=f.hours(res.trip.break_every_h * 60))
                        if any(p.break_min for p in res.plans) else None),
        "nights": [_night_dict(o) for o in res.nights],
        "night_lines": night_lines(res, f),
        "night_note": f.m("night_note") if res.nights else None,
        "dest_charging": _dest_dict(res, f),
        "wind_lines": wind_lines(res, f),
        "wind_times": [{"route": x.variant, "leg": x.leg, "depart": x.depart.isoformat(), "better": x.better.isoformat(),
                        "headwind_kmh": round(x.head_kmh, 1), "better_headwind_kmh": round(x.better_head_kmh, 1),
                        "savings": [{"vehicle": i.vehicle, "saved": round(i.saved, 2), "unit": i.unit,
                                     "value": round(i.value, 2)} for i in x.items]} for x in res.wind_times],
        "load": None if res.trip.load is None else {
            "kind": res.trip.load.kind, "mass_kg": res.trip.load.kg, "cda_m2": res.trip.load.cda,
            "towing": res.trip.load.towing},
        "load_lines": load_lines(res, f),
        "load_note": load_note(res, f),
        "wind_note": f.m("wind_note") if wind_lines(res, f) and "weather_proxy" not in res.warnings else None,
        "stay_hotels": [{"point": sh.point, "place": place(sh.place),
                         "hotels": [_hotel_dict(h) for h in sh.hotels]} for sh in res.stay_hotels],
        "stay_hotel_lines": stay_hotel_lines(res, f),
        "stay_hotel_note": stay_hotel_note(res, f),
        "country_price_lines": country_price_lines(res, f),
        "country_price_note": f.m("prices_note") if country_price_lines(res, f) else None,
        "currency": res.trip.currency,
        "cheapest": f.label(cheap),
        "fastest": f.label(fast),
        "savings": round(fast.total_cost - cheap.total_cost, 2),
        "extra_minutes": round(cheap.total_min - fast.total_min),
        "routes": {
            k: {
                "distance_km": round(i.outbound.distance_km, 1),
                "duration_min": round(i.outbound.duration_s / 60),
                "total_distance_km": round(i.distance_km, 1),
                "countries": i.countries,
                "dc_prices": {cc: round(x, 3) for cc, x in i.dc_prices.items()},
                "tolls": [{"label": t.label, "amount": t.amount, "currency": t.currency, "kind": t.kind,
                           "source": t.source} for t in i.tolls.items],
                "toll_cost": round(i.toll_cost, 2),
                "chargers_found": len(i.chargers_out),
                **({"geometry": _geometry(i.outbound),
                    "geometry_back": _geometry(i.back) if i.back else None,
                    "geometries": [_geometry(r) for r in i.legs]} if geometry else {}),
            }
            for k, i in res.routes.items()
        },
        "plans": plans,
        "warnings": _warnings(res, f),
        "sources": res.sources,
        "generated": res.generated.isoformat(),
    }


def _station_dict(c: Any) -> dict[str, Any]:
    st = c.station
    return {"id": st.id, "name": st.label, "lat": st.lat, "lon": st.lon, "route_km": round(st.route_km, 1),
            "off_km": round(st.off_km, 2), "detour_min": round(c.extra_min, 1), "unit_price": round(c.price, 3),
            "e10": st.e10, "on_motorway": st.on_motorway, "source": st.source}
