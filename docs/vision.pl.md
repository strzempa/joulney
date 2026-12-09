# Założenia produktu: Inteligentny Kalkulator i Analizator Tras (EV vs ICE / Multi-Vehicle)

> Dokument źródłowy wizji produktu Joulney. Stan implementacji opisuje `docs/roadmap.md`.

## 1. Wizja i cel produktu

Narzędzie typu Decision-Support & Route Cost/Logistics Planner, które pozwala kierowcy przed wyjazdem w trasę
(szczególnie w warunkach wymagających, np. zimą lub na długich odcinkach autostradowych) porównać opłacalność
finansową, czasową i logistyczną podróży różnymi pojazdami (np. elektrycznym vs spalinowym) oraz zaplanować
optymalną strategię ładowania/tankowania w miejscu docelowym.

Produkt rozwiązuje realny problem, z którym nie radzą sobie zwykłe nawigacje samochodowe: łączy nawigację,
taryfy energetyczne/paliwowe, opłaty drogowe, pogodę oraz logistykę noclegu w jeden przejrzysty bilans decyzji.

## 2. Kluczowe wejścia użytkownika (Inputy)

### A. Parametry podróży i harmonogram

- Punkt startowy (np. dom z określonym kosztem energii/paliwa na start) oraz stan początkowy (np. 100% baterii / pełny bak).
- Punkt docelowy (np. konkretny hotel/adres, czas trwania postoju na miejscu, dostępność garażu podziemnego vs parkowanie pod chmurką).
- Charakter podróży: w jedną stronę vs tam i z powrotem (round-trip), z uwzględnieniem dni tygodnia i konkretnych
  godzin (kluczowe dla taryf szczytowych/nocnych oraz opłat postojowych).
- Warianty tras: wybór między trasą najszybszą, najtańszą (omijanie płatnych odcinków autostrad, np. wybór
  bezpłatnej S5/A4 zamiast płatnej A2) lub najwygodniejszą pod kątem infrastruktury.

### B. Profile pojazdów do porównania (Multi-Vehicle Comparison)

Użytkownik może dodać kilka swoich lub rozważanych pojazdów (np. auto elektryczne i spalinowe) i zestawić je obok siebie:

- **Pojazd elektryczny (EV):**
  - Pojemność baterii (netto) i krzywa ładowania (optymalne okno SoC, np. 10–80%, spadek mocy powyżej 80%).
  - Realne zużycie energii dla danej prędkości i pory roku (np. autostradowe 25 kWh/100 km zimą).
  - Limity ładowania AC i moc ładowarki pokładowej (np. 11 kW).
  - Koszt ładowania w bazie (domowy wallbox / taryfa strefowa / PV).
- **Pojazd spalinowy (ICE) / Hybrydowy:**
  - Rodzaj paliwa (Pb95, Pb98, ON, LPG) i pojemność zbiornika.
  - Realne spalanie na danym typie drogi (np. 8,0–8,5 l/100 km na autostradzie).

### C. Warunki zewnętrzne i pogoda

- Prognoza temperatury i pogody na trasie oraz w miejscu docelowym (szczególnie mróz w nocy).
- Wpływ mrozu na EV:
  - Wyższe zużycie w trakcie jazdy i straty na podgrzewanie baterii (preconditioning przed szybkim ładowaniem vs
    straty przy wolnym ładowaniu AC na zimnej baterii).
  - Nocny ubytek energii na postoju („vampire drain”, efekt „zamrożonej” pojemności baterii).
  - Uwzględnienie systemów dodatkowych (np. Tryb Wartownika / Sentry Mode zużywający dodatkowe % baterii przez noc).

### D. Infrastruktura i cenniki na trasie oraz u celu

- Stacje ładowania na trasie (DC / Superchargery): lokalizacje, moce, ceny zależne od pory dnia i dnia tygodnia
  (taryfy peak vs off-peak, np. tańsza niedziela rano).
- Ładowarki w miejscu docelowym (AC / słupki miejskie / hotelowe):
  - Stawki za kWh (dzienne, nocne, weekendowe).
  - Pułapki taryfowe i opłaty postojowe (blocking / idle fees): precyzyjne zasady naliczania opłat za czas
    podpięcia (np. opłata liczona od startu sesji po 60 min vs po zakończeniu ładowania, okna nocne bez opłat,
    kary minutowe na szybkich ładowarkach).
- Ceny paliw na trasie oraz opłaty drogowe / winiety / bramki autostradowe.

## 3. Silnik analityczny i rekomendacje (Core Logic)

Produkt nie tylko liczy koszty, ale symuluje scenariusze i ostrzega przed pułapkami:

1. **Symulacja bilansu energii i kosztu całkowitego (TCO podróży):**
   - Rozbicie na: koszt startowy z domu + ładowanie/tankowanie w trasie + ładowanie u celu + opłaty autostradowe.
   - Porównanie „1 do 1” wybranych aut (np. oszczędność kwotowa w EV vs oszczędność czasu w ICE).
2. **Analiza opłacalności ładowania u celu (AC vs DC):**
   - Automatyczne sprawdzenie, czy podłączenie auta na noc na słupku miejskim ma sens finansowy względem szybkiej
     ładowarki rano przed wyjazdem.
   - Wykrywanie ukrytych kosztów postoju (np. sytuacja, w której zostawienie auta na słupku od 17:00 do 09:00
     generuje wysoką opłatę za blokowanie gniazda mimo darmowego okna nocnego, a zdławienie mocy ładowania w aucie
     nie omija tej opłaty).
3. **Zarządzanie ryzykiem i buforem bezpieczeństwa (Range & Cold Weather Buffer):**
   - Obliczenie, z jakim procentem baterii auto dotrze do hotelu i ile procent zostanie rano po nocy na mrozie
     (z rozbiciem na włączony/wyłączony Sentry Mode).
   - Rekomendacja optymalnego progu naładowania na ostatniej stacji przed celem (np. doładowanie do 20–25% bufora
     na przyjazd zamiast bezcelowego ładowania do 100% na szybkiej ładowarce, gdzie spada moc i rosną koszty).
4. **Taktyka wyjazdu i powrotu:**
   - Wskazanie konkretnych stacji po drodze i w mieście docelowym (np. stacja bliżej hotelu w centrum vs stacja o
     większej mocy przy trasie wylotowej).
   - Wskazówki operacyjne (kiedy włączyć przygotowanie baterii, czy wyłączyć systemy podtrzymania na parkingu
     podziemnym, o której godzinie odpiąć auto, aby uniknąć kar).

## 4. Przykładowy wynik dla użytkownika (Output)

- **Werdykt główny:** „Wybór Auta A (EV) oszczędzi Ci X zł względem Auta B (ICE), ale wydłuży podróż łącznie o Y minut”.
- **Tabela porównawcza pojazdów:** Koszt energii/paliwa + opłaty drogowe + łączny czas przejazdu i postojów.
- **Rekomendowana strategia ładowania (krok po kroku):** Gdzie, kiedy, od jakiego do jakiego procenta ładować oraz
  czego unikać (np. ostrzeżenie o opłatach postojowych na konkretnym słupku w godzinach 18:00–22:00 i 07:00–09:00).
- **Checklista na wyjazd:** Krótkie, konkretne podsumowanie działań przed startem, na noclegu i przed powrotem.
