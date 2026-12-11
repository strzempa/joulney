// Joulney web app: the Python engine runs in the browser (Pyodide); every data source is fetched directly
// from the user's browser, so there is no backend and nothing about the trip leaves the device except the
// requests to the public data services themselves.

const PYODIDE_VERSION = "314.0.8";
const PYODIDE_URL = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;
const STORAGE_KEY = "joulney.form.v1";
const CACHE_NAME = "joulney-data-v1";

const T = {
  pl: {
    addEv: "Elektryk",
    addIce: "Spalinowe",
    addPhev: "Hybryda plug-in", load: "Wieziesz coś na zewnątrz auta?", loadNone: "Nic", load_roof_box: "Box dachowy", load_roof_bikes: "Rowery na dachu",
    load_rear_bikes: "Rowery na haku", load_trailer: "Przyczepa", load_caravan: "Przyczepa kempingowa",
    loadHint: "Box, rowery i przyczepa podnoszą zużycie – elektrykowi najbardziej, bo krótszy zasięg to więcej postojów. Z przyczepą liczę też niższe limity prędkości w każdym kraju i czas na odpięcie jej przy ładowarce.",
    loadMass: "Masa przyczepy z bagażem (kg)",
    loadMassHint: "Bagażowa to zwykle ok. 500 kg, kempingowa 1100–1500 kg. Ile Twoje auto może ciągnąć, znajdziesz w dowodzie rejestracyjnym (pole O.1).",
    loadSum: "do tego {what}", loadTitle: "Ładunek",
    tkKey: "Klucz Tankerkönig (ceny stacji w Niemczech)",
    tkKeyHint: "Darmowy klucz z <a href=\"https://creativecommons.tankerkoenig.de\" target=\"_blank\" rel=\"noopener\">creativecommons.tankerkoenig.de</a>. Zostaje tylko w tej przeglądarce – nie trafia do linku do podróży. Bez niego w Niemczech liczę średnią krajową.",
    groupEv: "Elektryczne",
    groupPhev: "Hybrydy plug-in",
    groupIce: "Spalinowe",
    levelEv: "Bateria przy wyjeździe (%)",
    levelIce: "Bak przy wyjeździe (%)",
    hintEv: "Prąd na start liczymy po cenie z domu – tyle zapłacisz, ładując auto po powrocie. Cenę weź z rachunku, razem z opłatami za dystrybucję (w Polsce zwykle ok. 1,10 zł).",
    hintIce: "Paliwo z baku liczymy po cenie w Twojej okolicy – tyle zapłacisz, tankując po powrocie.",
    hintPhev: "Paliwo i prąd z domu liczymy po cenach w Twojej okolicy – tyle zapłacisz, tankując i ładując po powrocie.",
    moreCar: "Więcej ustawień tego auta",
    nameHint: "Tak auto będzie się nazywać w wynikach, np. „moja Tesla”.",
    fuelPriceHint: "Puste = średnia krajowa z cotygodniowego biuletynu paliwowego UE.",
    sentryHint: "Kamery pilnują auta, ale przez to bateria traci prąd całą noc.",
    chargerHint: "Jeśli nie – Joulney sam poszuka ładowarek do 1 km od celu i powie, czy warto się podłączyć.",
    idleMore: "Opłata za blokowanie ładowarki",
    stepsLabel: "Kroki planowania",
    stepRoute: "Trasa",
    stepWhen: "Termin",
    stepCars: "Auta",
    stepStay: "Na miejscu",
    stepGo: "Policz",
    nextLast: "Dalej: podsumowanie",
    back: "Wstecz",
    next: "Dalej",
    change: "Zmień",
    qRoute: "Skąd i dokąd jedziesz?",
    qRouteLead: "Wpisz miasto, adres albo nazwę miejsca i wybierz je z podpowiedzi – wtedy wiemy dokładnie, gdzie zaczynasz i kończysz.",
    myLocation: "Użyj mojej lokalizacji",
    locating: "Ustalam lokalizację…",
    locateFail: "Nie udało się ustalić lokalizacji. Wpisz adres.",
    acNone: "Nic nie znaleziono. Wpisz samą miejscowość albo dodaj ulicę.",
    acCount: "Podpowiedzi: {n}. Wybierz strzałkami i Enterem.",
    acError: "Wyszukiwarka adresów nie odpowiada. Wpisz adres – sprawdzimy go przy liczeniu.",
    pickedNot: "Nie wybrano z podpowiedzi – przy liczeniu poszukamy „{q}”.",
    crow: "W linii prostej {km} km, drogą zwykle {lo}–{hi} km.",
    qWhen: "Kiedy jedziesz?",
    qWhenLead: "Od dnia i godziny zależą pogoda, temperatura baterii i ceny prądu. Wybierz propozycję albo wpisz własny termin.",
    returnHint: "Puste = jedziesz w jedną stronę.",
    qTomorrow: "Jutro rano",
    qFriday: "W piątek po pracy",
    qSaturday: "W sobotę rano",
    qOneWay: "W jedną stronę",
    qSameDay: "Tego samego dnia",
    qNextDay: "Następnego dnia",
    qSunday: "W niedzielę",
    qWeek: "Po tygodniu",
    whenOneWay: "W jedną stronę, wyjazd {d}.",
    whenSameDay: "Tam i z powrotem jednego dnia: {d} – {r}.",
    whenNights: "{n} na miejscu: wyjazd {d}, powrót {r}.",
    whenBad: "Powrót musi być po wyjeździe.",
    night1: "1 noc",
    night2: "{n} noce",
    night5: "{n} nocy",
    qCars: "Czym chcesz pojechać?",
    qCarsLead: "Dodaj auta, które masz albo rozważasz. Porównamy, ile każde z nich kosztuje na tej trasie i ile dłużej jedzie.",
    qStay: "Gdzie auto postoi u celu?",
    qStayLead: "Nocny mróz zabiera trochę baterii, a tanie ładowanie na miejscu potrafi zmienić wynik. Nie wiesz – zostaw jak jest.",
    qGo: "Sprawdź i policz",
    qGoLead: "Liczenie trwa zwykle od pół minuty do minuty: trasę, pogodę, ceny i ładowarki pobieramy na żywo.",
    tripSettings: "Ustawienia trasy: warianty, prędkość, przerwy, waluta",
    currencyHint: "W tej walucie pokażemy wszystkie koszty. Ceny z innych krajów przeliczamy po kursie NBP.",
    stayOutdoor: "auto na zewnątrz",
    stayGarage: "auto w garażu",
    stayCharger: "ładowarka: {n}",
    stayFind: "ładowarki przy celu znajdziemy sami",
    staySentry: "Wartownik przez noc",
    tagline: "Kalkulator podróży: auto elektryczne czy spalinowe",
    skip: "Przejdź do wyników", resultsTitle: "Wyniki",
    trip: "Podróż", origin: "Skąd wyjeżdżasz", originPh: "np. Wrocław, Legnicka 50", destination: "Dokąd jedziesz",
    destinationPh: "np. Gdańsk albo hotel Mercure Stare Miasto", depart: "Wyjazd", returnDepart: "Wyjazd w drogę powrotną",
    routes: "Warianty trasy", fastest: "Najszybsza", noTolls: "Bez płatnych odcinków", maxSpeed: "Maks. prędkość (km/h)",
    minKw: "Ładowarki w trasie od (kW)",
    prices: "Ceny w krajach na trasie", night: "Nocleg po drodze?", stayHotels: "Noclegi z ładowarką na miejscu", wind: "Wiatr na trasie",
    dest: "Ładowanie u celu", useCharger: "Użyj tej ładowarki", phev: "Hybryda plug-in", phevSoc: "Bateria na starcie (%)", phevCharging: "Gdzie ładujesz", phevChHome: "W domu przed wyjazdem", phevChDestAc: "AC na postoju z noclegiem (u celu, w hotelu)", phevChDestDc: "DC u celu (szybko przed wyjazdem)", phevChRouteDc: "DC w trasie, jeśli się opłaci", phevHint: "Joulney porówna też inne sposoby ładowania i jazdę bez ładowania.", kindPhev: "hybryda plug-in", export: "Nawigacja i udostępnianie", exportPlan: "Plan:", exShare: "Wyślij plan pasażerom", exGpx: "Pobierz GPX",
    exIcs: "Dodaj do kalendarza (.ics)", exShared: "Skopiowano – wklej w czacie", withNight: "z noclegiem",
    exportHint: "Postoje jako punkty pośrednie. Google Maps otworzy cały odcinek naraz; Apple Mapy i Waze nie przyjmują punktów pośrednich w linku, więc mają link do każdego kolejnego postoju. GPX wgrasz do OsmAnd, Organic Maps, Garmina albo nawigacji w aucie.",
    apple: "Apple Mapy", waze: "Waze", google: "Google Maps",
    toCar: "Wyślij do auta", toCarLabel: "Wyślij do auta: {name}", toCarCopied: "Skopiowano adres i link",
    toCarHint: "„Wyślij do auta” otwiera udostępnianie w telefonie: wybierz aplikację auta (Tesla, BMW, Mercedes, VW, Hyundai…) albo mapy. Najpierw wyślij pierwszą ładowarkę – z nawigacją do ładowarki auto samo podgrzeje baterię. Na komputerze przycisk kopiuje adres i link. Z Home Assistant cały plan wyślesz akcją joulney.send_to_car.",
    nights: "Proponuj nocleg po drodze", nightsHint: "Gdy jeden dzień jazdy trwa ponad 9 h albo kończy się po 22:00. Joulney podzieli odcinek na tyle dni, ile trzeba, znajdzie hotele (z ładowarką, gdy jedzie elektryk; inaczej tańsze) i przeliczy podróż z noclegami obok zwykłego planu.",
    breaks: "Przerwy co 2 h jazdy (15 min)", breaksHint: "Tyle i tak zatrzymasz się na kawę czy toaletę. Postój na ładowanie lub tankowanie liczy się jako przerwa, więc porównanie czasu jest uczciwe.",
    minKwHint: "Wolniejsze planer wybierze tylko wtedy, gdy wyraźnie się opłaca. Wpisz 0, żeby traktować wszystkie tak samo.",
    addStop: "+ Dodaj przystanek po drodze", stop: "Przystanek", stopPlace: "Przystanek po drodze",
    stopPh: "np. Toruń albo hotel po drodze", stopDepart: "Start z przystanku", stopCharger: "Jest tam ładowarka AC (11 kW)",
    stopPrice: "Cena za kWh", removeStop: "Usuń przystanek", needStop: "Przystanek potrzebuje miejsca i godziny wyjazdu.",
    stopOrder: "Godziny wyjazdu muszą iść po kolei: start, kolejne przystanki, powrót.", stopCharger_name: "Ładowarka – {p}",
    outbound: "Tam", returnLeg: "Powrót", legStops: "postoje i przerwy {m}", legCost: "płacisz w trasie {c}", legSpeed: "tempomat maks. {v} km/h zamiast {top} (−{c}, +{m})", legEco: "najtaniej przy {v} km/h (−{c}, +{m})",
    spTitle: "Jak szybko jechać", spLeg: "Jak szybko jechać: {leg}", spPlan: "w planie", spBest: "zalecane", spCheap: "najtaniej",
    spSpeed: "Tempomat maks.", spTime: "Czas z postojami", spCost: "Koszt", spUse: "kWh/100 km", spStops1: "1 postój", spStops2: "{n} postoje", spStops5: "{n} postojów", spStops0: "bez postojów",
    spNo: "nie dojedzie", spSet: "Policz plan przy maks. {v} km/h",
    spWhy: "Plan jest liczony przy Twoim limicie {top} km/h. Wolniej opór powietrza jest mniejszy, więc zużycie spada, czasem odpada postój, ale jedziesz dłużej. Zalecana prędkość ma najlepszy bilans: każdą godzinę dłużej liczymy jak {vot}. Koszt to ładowanie w trasie i różnica w baterii na końcu po cenie domowej.",
    spHint: "Kliknij prędkość, żeby przeliczyć cały plan z takim limitem (zmienia „Maks. prędkość” w ustawieniach trasy).",
    maxSpeedHint: "Tyle jedziesz autostradą i ekspresówką, jeśli przepisy pozwalają. Dla elektryka podpowiemy, czy przy danej temperaturze warto zwolnić.", noPay: "nic nie płacisz w trasie", noStops: "bez postojów",
    currency: "Waluta", vehicles: "Pojazdy", addVehicle: "Dodaj auto", stay: "Nocleg u celu",
    vehicle: "Pojazd", model: "Model", removeVehicle: "Usuń pojazd", namePh: "np. moja Tesla…",
    parking: "Gdzie auto stoi w nocy", outdoor: "Na zewnątrz", garage: "W garażu podziemnym", sentry: "Tryb Wartownika w Tesli przez noc",
    hasCharger: "Znam ładowarkę przy celu (w hotelu albo obok)", chargerName: "Nazwa", chargerNamePh: "np. słupek przy hotelu…",
    power: "Moc (kW)", pricePerKwh: "Cena za kWh", chargerCurrency: "Waluta ładowarki",
    idleHint: "Opłata postojowa za blokowanie gniazda, jeśli ładowarka ją nalicza:",
    idleTrigger: "Liczona od", idleNone: "brak opłaty", sessionStart: "startu sesji", chargeComplete: "końca ładowania",
    idleGrace: "Darmowe minuty", idlePrice: "Opłata za minutę", idleFree: "Godziny bez opłaty",
    plan: "Policz podróż", planning: "Liczę…", share: "Kopiuj link do tej podróży", shared: "Link skopiowany",
    pickMapLabel: "Mapa: start, przystanki i cel",
    pickMapEmpty: "Możesz też kliknąć na mapie: pierwsze kliknięcie ustawi start, drugie cel.",
    pickMapDest: "Kliknij na mapie, żeby ustawić cel.", pickMapDrag: "Znacznik możesz przeciągnąć, żeby poprawić miejsce.",
    pickMapLooking: "Szukam adresu…", pickMapPoint: "Punkt na mapie",
    saveTrip: "Zapisz podróż", saveName: "Nazwa podróży", saveOk: "Zapisz", saveCancel: "Anuluj",
    saveHint: "Zostaje tylko w tej przeglądarce. Ta sama nazwa nadpisze wcześniejszy zapis.",
    savedOne: "Zapisana podróż", savedMany: "Zapisane podróże ({n})", savedDone: "Zapisano „{name}”.",
    savedReplaced: "Zapisano „{name}” w miejsce wcześniejszej wersji.", savedOpen: "Otwórz {name}",
    savedDelete: "Usuń", savedDeleteLabel: "Usuń zapisaną podróż {name}", savedDeleted: "Usunięto „{name}”.",
    savedUndo: "Cofnij", savedOpened: "Otwarto „{name}”. Sprawdź i policz – ceny i pogoda będą dzisiejsze.",
    savedCars: "{n} aut", savedCars1: "1 auto", savedCars2: "{n} auta", savedRound: "tam i z powrotem",
    savedOneWay: "w jedną stronę", savedFull: "Przeglądarka nie ma miejsca na zapis – usuń starszą podróż.",
    shiftNote: "Data z zapisu minęła: wyjazd przesunięty o {w} na {d}, ten sam dzień tygodnia i godzina. Inną datę ustawisz w kroku Termin.",
    weeks1: "tydzień", weeks2: "{n} tygodnie", weeks5: "{n} tygodni",
    privacy: "Wszystko liczy się w Twojej przeglądarce. Dane pobieramy z publicznych serwisów: OpenStreetMap (adresy przez Photon), Valhalla, Open-Meteo, NBP, PSE, Energy-Charts (ceny giełdowe prądu) i biuletynu paliwowego UE.",
    emptyTitle: "Które auto bardziej się opłaca na tej trasie?",
    emptyText: "Odpowiedz na kilka pytań: skąd, dokąd, kiedy i czym. Joulney porówna koszt, czas, postoje na ładowanie i pułapki opłat.",
    f1: "Koszt całkowity: prąd lub paliwo w domu, w trasie i u celu, do tego opłaty drogowe",
    f2: "Pogoda i mróz: zużycie, ładowanie zimnej baterii, ubytek w nocy z Sentry i bez",
    f3: "Gdzie i do ilu procent ładować, żeby nie przepłacać",
    f4: "Wykrywanie opłat postojowych i najlepsze godziny podłączenia",
    comparison: "Porównanie", mapHint: "Mapa pokazuje plan zaznaczony w tabeli. Wybierz inny wiersz, żeby zobaczyć jego trasę i postoje.",
    sources: "Źródła danych", copyText: "Kopiuj jako tekst", downloadJson: "Pobierz JSON", copied: "Skopiowano",
    footer: "Joulney jest darmowy i otwartoźródłowy.",
    name: "Nazwa", startLevel: "Start (%)", homePrice: "Prąd w domu za kWh", arrivalBuffer: "Zapas na przyjazd (%)",
    arrivalHint: "Z iloma procentami baterii najpóźniej dojedziesz do celu i do przystanków po drodze. Więcej = spokojniej, ale dłużej na ładowarkach. Do domu planer dowozi z co najmniej 10% – tam i tak naładujesz.",
    homeTariff: "Ładowanie w domu (Twoja taryfa za prąd)",
    cheapPrice: "Tańsza strefa za kWh", cheapHours: "Godziny tańszej strefy",
    tariffHint: "Dotyczy prądu w domu: z taryfą dwustrefową (np. G12) wpisz tańszą cenę i jej godziny, np. 22:00-06:00 albo 13:00-15:00, 22:00-06:00. Planer naładuje auto przed wyjazdem w tych godzinach i po powrocie doliczy dobicie baterii po tej cenie. Puste = cały czas zwykła cena. Ładujesz z fotowoltaiki? Wpisz w „Zwykła cena” to, ile realnie kosztuje Cię kWh z PV (np. utracona sprzedaż do sieci).",
    scaleHint: "Korekta, gdy Twoje auto zużywa więcej lub mniej niż typowy egzemplarz: 1,10 = o 10% więcej (duże felgi, box dachowy, przyczepka, ciężki bagaż), 0,95 = o 5% mniej. Nie wiesz – zostaw 1,00.", pse: "Mam taryfę dynamiczną (cena z giełdy co godzinę)",
    dynAdder: "Opłaty i marża za kWh, netto, w walucie planu",
    mySubs: "Masz już abonament albo kartę do ładowania?",
    mySubsHint: "Zaznaczone płacą za ładowanie w planie wszędzie, gdzie wychodzą taniej niż płatność na miejscu, a przy postoju zobaczysz, czym płacić. Pozostałe planer porówna i powie, czy któryś opłaca się wykupić na tę podróż.", dynAdderPh: "np. 0,45 zł / 0,15 €",
    dynHint: "Z rachunku: dystrybucja, opłaty i marża sprzedawcy, bez VAT – VAT kraju dolicza planer. Nie wiesz – zostaw puste: w Polsce przyjmę 0,45 zł, gdzie indziej ok. 0,15 €. Planer naładuje auto w najtańszych godzinach doby przed wyjazdem i poda je w liście „przed wyjazdem”.",
    onlySc: "Ładuj w trasie tylko na Superchargerach",
    garageStart: "Wyjeżdżam z garażu (cieplejsza bateria i kabina na starcie)",
    fuelType: "Paliwo", fuel_pb95: "Benzyna Pb95", fuel_pb98: "Benzyna Pb98", fuel_diesel: "Diesel (ON)", fuel_lpg: "LPG",
    tank: "Bak (l)", avgCons: "Średnie spalanie w trasie (l/100 km)",
    avgConsHint: "Tyle, ile auto pali w trasie przy ok. 110 km/h. Szybsza jazda, mróz i deszcz podniosą je w obliczeniach.",
    iceName_pb95: "Auto benzynowe", iceName_pb98: "Auto benzynowe (Pb98)", iceName_diesel: "Auto z dieslem", iceName_lpg: "Auto na LPG",
    fuelPrice: "Cena paliwa w domu za litr", fuelPricePh: "puste = średnia krajowa", consumptionScale: "Korekta zużycia (mnożnik)",
    engineLoading: "Ładuję silnik…", engineReady: "Gotowe", engineError: "Silnik się nie załadował",
    stages: { engine: "Ładuję silnik obliczeń (za pierwszym razem ok. 10 MB)…", geocoding: "Szukam adresów…",
      routing: "Wyznaczam trasy…", countries: "Sprawdzam kraje na trasie…",
      weather: "Pobieram pogodę, kursy walut i ceny paliw…", fuel_stations: "Pobieram ceny na stacjach przy trasie (Austria, Francja, Włochy, Niemcy)…",
      chargers: "Szukam ładowarek przy trasie – OpenStreetMap bywa wolne, to może potrwać do 2 minut…",
      simulation: "Symuluję jazdę, ładowanie i noc…", night: "Szukam noclegu z ładowarką po drodze…", stay_hotels: "Szukam hoteli z ładowarką na miejscu…", dest_chargers: "Liczę ładowanie przy celu…" },
    colVehicle: "Pojazd i trasa", colCost: "Koszt", colTolls: "W tym drogi", colTime: "Czas", colStops: "Postoje i przerwy",
    planB: "Plan B", stress: "Czy na pewno dojadę?", subs: "Abonament na ten wyjazd?", alts: "Inne sposoby ładowania", altsHidden: "Schowane, bo zaznaczone jest „Ładuj w trasie tylko na Superchargerach”. Odznacz, żeby porównać inne sieci i warianty.",
    altsHint: "Kliknij wiersz, żeby zobaczyć jego postoje na mapie.",
    colAlt: "Wariant", colAltStops: "Postoje", altNoStops: "bez ładowania w trasie",
    strategy: "Strategia", checklist: "Checklista", infeasible: "nie dojedzie", best: "najtańszy",
    kindEv: "elektryczny", kindIce: "spalinowy",
    routeNames: { fastest: "najszybsza", no_tolls: "bez bramek" },
    needOrigin: "Wpisz, skąd wyjeżdżasz.", needDestination: "Wpisz, dokąd jedziesz.", needDepart: "Podaj datę i godzinę wyjazdu.",
    needVehicle: "Dodaj co najmniej jeden pojazd, żeby było co porównać.", needRoute: "Zaznacz co najmniej jeden wariant trasy.",
    errorPrefix: "Nie udało się policzyć podróży.",
    errorHint: "Sprawdź adresy i spróbuj ponownie za chwilę – publiczne serwery z danymi bywają przeciążone.",
    errorEngine: "Silnik obliczeń się nie załadował. Odśwież stronę; jeśli to nie pomoże, sprawdź połączenie z internetem.",
  },
  en: {
    addEv: "Electric",
    addIce: "Combustion",
    addPhev: "Plug-in hybrid", load: "Carrying anything outside the car?", loadNone: "Nothing", load_roof_box: "Roof box", load_roof_bikes: "Bikes on the roof",
    load_rear_bikes: "Bikes on a tow bar", load_trailer: "Trailer", load_caravan: "Caravan",
    loadHint: "A box, bikes or a trailer raise consumption – most for an EV, where less range means more stops. With a trailer the plan also uses each country's lower speed limits and time to unhitch at chargers.",
    loadMass: "Trailer weight with luggage (kg)",
    loadMassHint: "A luggage trailer is usually about 500 kg, a caravan 1100–1500 kg. What your car may tow is in the registration certificate (field O.1).",
    loadSum: "plus {what}", loadTitle: "Load",
    tkKey: "Tankerkönig key (station prices in Germany)",
    tkKeyHint: "A free key from <a href=\"https://creativecommons.tankerkoenig.de\" target=\"_blank\" rel=\"noopener\">creativecommons.tankerkoenig.de</a>. It stays in this browser only – never in the trip link. Without it Germany uses the national average.",
    groupEv: "Electric",
    groupPhev: "Plug-in hybrids",
    groupIce: "Combustion",
    levelEv: "Battery when leaving (%)",
    levelIce: "Tank when leaving (%)",
    hintEv: "The charge you leave with is costed at your home price – what you pay to charge the car back after the trip. Take the price from your bill, network fees included.",
    hintIce: "Fuel from the tank is costed at your local price – what you pay to fill up after the trip.",
    hintPhev: "Fuel and home electricity are costed at your local prices – what you pay to fill up and charge after the trip.",
    moreCar: "More settings for this car",
    nameHint: "The car's name in the results, e.g. “my Tesla”.",
    fuelPriceHint: "Empty = the national average from the EU weekly oil bulletin.",
    sentryHint: "The cameras watch the car, but the battery drains all night.",
    chargerHint: "If not, Joulney looks for chargers within 1 km of the destination and tells you whether plugging in pays.",
    idleMore: "Fee for blocking the charger",
    stepsLabel: "Planning steps",
    stepRoute: "Route",
    stepWhen: "Dates",
    stepCars: "Cars",
    stepStay: "At the destination",
    stepGo: "Plan",
    nextLast: "Next: summary",
    back: "Back",
    next: "Next",
    change: "Change",
    qRoute: "Where are you going?",
    qRouteLead: "Type a town, an address or a place name and pick it from the suggestions – then we know exactly where you start and finish.",
    myLocation: "Use my location",
    locating: "Finding your location…",
    locateFail: "Couldn't find your location. Type the address.",
    acNone: "Nothing found. Try just the town, or add the street.",
    acCount: "{n} suggestions. Use the arrow keys and Enter.",
    acError: "The address search isn't answering. Type the address – we'll look it up when planning.",
    pickedNot: "Not picked from the suggestions – we'll look up “{q}” when planning.",
    crow: "{km} km as the crow flies, usually {lo}–{hi} km by road.",
    qWhen: "When are you going?",
    qWhenLead: "Weather, battery temperature and electricity prices depend on the day and hour. Pick a suggestion or enter your own.",
    returnHint: "Empty = one way.",
    qTomorrow: "Tomorrow morning",
    qFriday: "Friday after work",
    qSaturday: "Saturday morning",
    qOneWay: "One way",
    qSameDay: "Same day",
    qNextDay: "Next day",
    qSunday: "On Sunday",
    qWeek: "After a week",
    whenOneWay: "One way, leaving {d}.",
    whenSameDay: "There and back in a day: {d} – {r}.",
    whenNights: "{n} at the destination: leaving {d}, back {r}.",
    whenBad: "The return has to be after you leave.",
    night1: "1 night",
    night2: "{n} nights",
    night5: "{n} nights",
    qCars: "What will you drive?",
    qCarsLead: "Add the cars you have or are considering. We compare what each costs on this trip and how much longer it takes.",
    qStay: "Where does the car stay?",
    qStayLead: "A frosty night takes some battery, and cheap charging at the destination can change the answer. Not sure – leave it as it is.",
    qGo: "Check and plan",
    qGoLead: "Planning usually takes half a minute to a minute: the route, weather, prices and chargers are fetched live.",
    tripSettings: "Route settings: variants, speed, breaks, currency",
    currencyHint: "All costs are shown in this currency; prices abroad are converted at the NBP rate.",
    stayOutdoor: "car outdoors",
    stayGarage: "car in a garage",
    stayCharger: "charger: {n}",
    stayFind: "we'll find chargers at the destination",
    staySentry: "Sentry overnight",
    tagline: "Trip calculator: electric or combustion car",
    skip: "Skip to results", resultsTitle: "Results",
    trip: "Trip", origin: "Where from", originPh: "e.g. Wrocław, Legnicka 50", destination: "Where to",
    destinationPh: "e.g. Gdańsk or a hotel name", depart: "Leaving", returnDepart: "Heading back",
    routes: "Route variants", fastest: "Fastest", noTolls: "Avoid toll roads", maxSpeed: "Max speed (km/h)",
    minKw: "En-route chargers from (kW)",
    prices: "Prices in the countries on the way", night: "A night on the way?", stayHotels: "Hotels with a charger where you stay", wind: "Wind on the way",
    dest: "Charging at the destination", useCharger: "Use this charger", phev: "Plug-in hybrid", phevSoc: "Battery at the start (%)", phevCharging: "Where you charge", phevChHome: "At home before leaving", phevChDestAc: "AC during a stay (destination, hotel)", phevChDestDc: "DC at the destination (quick, before leaving)", phevChRouteDc: "DC on the way, if it pays", phevHint: "Joulney also compares other ways to charge, and not charging at all.", kindPhev: "plug-in hybrid", export: "Navigation and sharing", exportPlan: "Plan:", exShare: "Send the plan to passengers", exGpx: "Download GPX",
    exIcs: "Add to calendar (.ics)", exShared: "Copied – paste it into a chat", withNight: "with a night",
    exportHint: "Stops as waypoints. Google Maps opens a whole leg at once; Apple Maps and Waze take no waypoints in a link, so they get a link to each next stop. Load the GPX into OsmAnd, Organic Maps, a Garmin or the car's navigation.",
    apple: "Apple Maps", waze: "Waze", google: "Google Maps",
    toCar: "Send to car", toCarLabel: "Send to car: {name}", toCarCopied: "Address and link copied",
    toCarHint: "“Send to car” opens your phone's share sheet: pick the car's app (Tesla, BMW, Mercedes, VW, Hyundai…) or a maps app. Send the first charger first – navigating to a charger, the car warms its battery by itself. On a computer the button copies the address and link. From Home Assistant the joulney.send_to_car action sends the whole plan.",
    nights: "Suggest a night on the way", nightsHint: "When a day's driving takes over 9 h or ends after 22:00. Joulney cuts the leg into as many days as it takes, finds hotels (with a charger when an EV comes along, otherwise cheaper ones) and plans the trip with the nights next to the usual plan.",
    breaks: "A break every 2 h of driving (15 min)", breaksHint: "You would stop for coffee or the toilet anyway. A charging or fuel stop counts as a break, so the time comparison is fair.",
    minKwHint: "Slower ones are used only when they clearly pay off. Enter 0 to treat all chargers alike.",
    addStop: "+ Add a stop on the way", stop: "Stop", stopPlace: "Stop on the way",
    stopPh: "e.g. Toruń or a hotel on the way", stopDepart: "Leave the stop", stopCharger: "There is an AC charger (11 kW)",
    stopPrice: "Price per kWh", removeStop: "Remove stop", needStop: "A stop needs a place and a departure time.",
    stopOrder: "Departure times must be in order: start, each stop, return.", stopCharger_name: "Charger – {p}",
    outbound: "Outbound", returnLeg: "Return", legStops: "stops and breaks {m}", legCost: "paid en route {c}", legSpeed: "cruise at most {v} km/h instead of {top} (−{c}, +{m})", legEco: "cheapest at {v} km/h (−{c}, +{m})",
    spTitle: "How fast to drive", spLeg: "How fast to drive: {leg}", spPlan: "in the plan", spBest: "suggested", spCheap: "cheapest",
    spSpeed: "Cruise at most", spTime: "Time with stops", spCost: "Cost", spUse: "kWh/100 km", spStops1: "1 stop", spStops2: "{n} stops", spStops5: "{n} stops", spStops0: "no stops",
    spNo: "won't make it", spSet: "Plan at most {v} km/h",
    spWhy: "The plan uses your limit of {top} km/h. Slower means less air drag, so lower consumption and sometimes one stop fewer, but a longer drive. The suggested speed has the best balance: every hour longer counts as {vot}. Cost is charging on the way plus the battery difference at the end at the home price.",
    spHint: "Click a speed to plan the whole trip with that limit (it changes “Max speed” in the trip settings).",
    maxSpeedHint: "Your cruising speed on motorways and expressways where the law allows. For an EV we suggest whether slowing down pays off at the day's temperature.", noPay: "nothing to pay en route", noStops: "no stops",
    currency: "Currency", vehicles: "Vehicles", addVehicle: "Add a car", stay: "Stay at destination",
    vehicle: "Vehicle", model: "Model", removeVehicle: "Remove vehicle", namePh: "e.g. my Tesla…",
    parking: "Where the car stays overnight", outdoor: "Outdoors", garage: "Underground garage", sentry: "Tesla Sentry mode overnight",
    hasCharger: "I know a charger at the destination (at the hotel or nearby)", chargerName: "Name", chargerNamePh: "e.g. the post by the hotel…",
    power: "Power (kW)", pricePerKwh: "Price per kWh", chargerCurrency: "Charger currency",
    idleHint: "Idle fee for blocking the charger, if it bills one:",
    idleTrigger: "Billed from", idleNone: "no fee", sessionStart: "session start", chargeComplete: "charging complete",
    idleGrace: "Free minutes", idlePrice: "Fee per minute", idleFree: "Hours without fee",
    plan: "Plan the trip", planning: "Planning…", share: "Copy link to this trip", shared: "Link copied",
    pickMapLabel: "Map: start, stops and destination",
    pickMapEmpty: "You can also click the map: the first click sets the start, the second the destination.",
    pickMapDest: "Click the map to set the destination.", pickMapDrag: "Drag a marker to move a place.",
    pickMapLooking: "Looking up the address…", pickMapPoint: "Point on the map",
    saveTrip: "Save trip", saveName: "Trip name", saveOk: "Save", saveCancel: "Cancel",
    saveHint: "Kept only in this browser. The same name replaces the earlier copy.",
    savedOne: "Saved trip", savedMany: "Saved trips ({n})", savedDone: "Saved “{name}”.",
    savedReplaced: "Saved “{name}” over the earlier version.", savedOpen: "Open {name}",
    savedDelete: "Delete", savedDeleteLabel: "Delete saved trip {name}", savedDeleted: "Deleted “{name}”.",
    savedUndo: "Undo", savedOpened: "Opened “{name}”. Check it and plan – prices and weather will be today's.",
    savedCars: "{n} cars", savedCars1: "1 car", savedCars2: "{n} cars", savedRound: "there and back",
    savedOneWay: "one way", savedFull: "The browser has no room to save – delete an older trip.",
    shiftNote: "The saved date has passed: departure moved {w} later to {d}, same weekday and time. Pick another date in the When step.",
    weeks1: "a week", weeks2: "{n} weeks", weeks5: "{n} weeks",
    privacy: "Everything is calculated in your browser. Data comes from public services: OpenStreetMap (addresses via Photon), Valhalla, Open-Meteo, NBP, PSE, Energy-Charts (day-ahead electricity prices) and the EU oil bulletin.",
    emptyTitle: "Which car is the better deal for this trip?",
    emptyText: "Answer a few questions – where from, where to, when and in what – and Joulney compares the cost, the time, charging stops and fee traps.",
    f1: "Total cost: energy or fuel at home, en route and at the destination, plus tolls",
    f2: "Weather and frost: consumption, cold-battery charging, overnight drain with and without Sentry",
    f3: "Where and to what percentage to charge so you don't overpay",
    f4: "Idle-fee trap detection and the best plug-in times",
    comparison: "Comparison", mapHint: "The map shows the plan selected in the table. Pick another row to see its route and stops.",
    sources: "Data sources", copyText: "Copy as text", downloadJson: "Download JSON", copied: "Copied",
    footer: "Joulney is free and open source.",
    name: "Name", startLevel: "Start (%)", homePrice: "Electricity at home per kWh", arrivalBuffer: "Arrival buffer (%)",
    arrivalHint: "The lowest battery level you want when reaching the destination and stops on the way. Higher = calmer, but longer at chargers. Home is reached with at least 10% – you charge there anyway.",
    homeTariff: "Charging at home (your electricity tariff)",
    cheapPrice: "Off-peak price per kWh", cheapHours: "Off-peak hours",
    tariffHint: "This is your home electricity: with a two-rate tariff enter the off-peak price and its hours, e.g. 22:00-06:00 or 13:00-15:00, 22:00-06:00. The planner charges the car before you leave in those hours and prices the top-up after you return at that rate. Empty = standard price all day. Charging from solar? Put what a solar kWh really costs you (e.g. the export price you give up) as the standard price.",
    scaleHint: "A correction when your car uses more or less than a typical one: 1.10 = 10% more (big wheels, roof box, trailer, heavy luggage), 0.95 = 5% less. Not sure – leave 1.00.", pse: "I have a dynamic tariff (market price every hour)",
    dynAdder: "Fees and margin per kWh, before VAT, in the plan's currency",
    mySubs: "Already have a charging subscription or card?",
    mySubsHint: "Ticked ones pay for charging in the plan wherever they are cheaper than paying on the spot, and each stop says what to pay with. The planner compares the others and says whether one is worth buying for this trip.", dynAdderPh: "e.g. 0.15 €",
    dynHint: "From your bill: grid fees, levies and the supplier's margin, without VAT – the planner adds the country's VAT. Not sure – leave it empty: 0.45 zł in Poland, about 0.15 € elsewhere. The planner charges the car in the cheapest hours of the day before you leave and lists them under “before you leave”.",
    onlySc: "Charge en route at Superchargers only",
    garageStart: "Leaving from a garage (warmer battery and cabin at the start)",
    fuelType: "Fuel", fuel_pb95: "Petrol 95", fuel_pb98: "Petrol 98", fuel_diesel: "Diesel", fuel_lpg: "LPG",
    tank: "Tank (l)", avgCons: "Average consumption on trips (l/100 km)",
    avgConsHint: "What the car burns on a trip at about 110 km/h. Faster driving, frost and rain add to it in the calculation.",
    iceName_pb95: "Petrol car", iceName_pb98: "Petrol car (98)", iceName_diesel: "Diesel car", iceName_lpg: "LPG car",
    fuelPrice: "Home fuel price per litre", fuelPricePh: "empty = national average", consumptionScale: "Consumption correction (multiplier)",
    engineLoading: "Loading engine…", engineReady: "Ready", engineError: "Engine failed to load",
    stages: { engine: "Loading the planning engine (about 10 MB the first time)…", geocoding: "Finding addresses…",
      routing: "Routing…", countries: "Checking countries on the route…",
      weather: "Fetching weather, exchange rates and fuel prices…", fuel_stations: "Fetching prices at stations along the route (Austria, France, Italy, Germany)…",
      chargers: "Finding chargers along the route – OpenStreetMap can be slow, this may take up to 2 minutes…",
      simulation: "Simulating driving, charging and the night…", night: "Looking for a hotel with a charger on the way…", stay_hotels: "Looking for hotels with a charger where you stay…", dest_chargers: "Trying chargers near the destination…" },
    colVehicle: "Vehicle and route", colCost: "Cost", colTolls: "Incl. tolls", colTime: "Time", colStops: "Stops and breaks",
    planB: "Plan B", stress: "Will I make it?", subs: "A subscription for this trip?", alts: "Other ways to charge", altsHidden: "Hidden because “Charge en route at Superchargers only” is ticked. Untick it to compare other networks and options.",
    altsHint: "Click a row to see its stops on the map.",
    colAlt: "Option", colAltStops: "Stops", altNoStops: "no charging en route",
    strategy: "Strategy", checklist: "Checklist", infeasible: "can't make it", best: "cheapest",
    kindEv: "electric", kindIce: "combustion",
    routeNames: { fastest: "fastest", no_tolls: "no tolls" },
    needOrigin: "Enter where you start.", needDestination: "Enter where you're going.", needDepart: "Enter the departure date and time.",
    needVehicle: "Add at least one vehicle to compare.", needRoute: "Select at least one route variant.",
    errorPrefix: "The trip couldn't be planned.",
    errorHint: "Check the addresses and try again in a moment – the public data servers are sometimes overloaded.",
    errorEngine: "The planning engine didn't load. Reload the page; if that doesn't help, check your internet connection.",
  },
};

let lang = (localStorage.getItem("joulney.lang") || (navigator.language || "pl").slice(0, 2)) === "pl" ? "pl" : "en";
let presets = {};
let subsList = [];  // charging subscriptions and cards the planner knows (build.json)
let enginePromise = null;
const buildInfo = fetch("py/build.json", { cache: "no-cache" }).then((r) => r.json());
let lastResult = null;
let lastForm = null;  // the form the last plan was made from (for the plan link)
let lastExport = null;
let map = null;
let mapLayers = null;
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
// A key missing from the loaded translations (e.g. an older cached app.js with a newer page) shows nothing
// rather than its name; empty hints are hidden by CSS.
const t = (k) => T[lang][k] ?? T.pl[k] ?? T.en[k] ?? "";

// ---------------------------------------------------------------- bridge for Python (joulney.web.BrowserHttp)
globalThis.joulneyFetch = async (method, url, body, contentType, timeoutMs = 45000) => {
  // Every request has a deadline (Overpass mirrors get longer) so a hung server can't stall the plan.
  const opts = { method, referrerPolicy: "strict-origin-when-cross-origin", signal: AbortSignal.timeout(timeoutMs) };
  if (body !== null && body !== undefined) {
    opts.body = body;
    opts.headers = { "Content-Type": contentType };
  }
  const res = await fetch(url, opts);
  return { status: res.status, bytes: new Uint8Array(await res.arrayBuffer()) };
};
globalThis.joulneyCache = {
  async get(key, ttlSeconds) {
    if (!("caches" in globalThis)) return null;
    const cache = await caches.open(CACHE_NAME);
    const hit = await cache.match(`./__data/${key}`);
    if (!hit) return null;
    if (Date.now() - Number(hit.headers.get("x-stored")) > ttlSeconds * 1000) return null;
    return new Uint8Array(await hit.arrayBuffer());
  },
  async put(key, bytes) {
    if (!("caches" in globalThis)) return;
    const cache = await caches.open(CACHE_NAME);
    await cache.put(`./__data/${key}`, new Response(bytes, { headers: { "x-stored": String(Date.now()) } }));
  },
};

// ---------------------------------------------------------------- engine
async function loadEngine() {
  const { loadPyodide } = await import(`${PYODIDE_URL}pyodide.mjs`);
  const pyodide = await loadPyodide({ indexURL: PYODIDE_URL });
  await pyodide.loadPackage(["micropip", "tzdata"]);
  const build = await buildInfo;
  const micropip = pyodide.pyimport("micropip");
  // Fetch the wheel ourselves with revalidation, so a new deploy is never shadowed by a cached old wheel.
  const wheel = new Uint8Array(await (await fetch(`py/${build.wheel}`, { cache: "no-cache" })).arrayBuffer());
  pyodide.FS.writeFile(`/tmp/${build.wheel}`, wheel);
  await micropip.install.callKwargs(`emfs:/tmp/${build.wheel}`, { deps: false });
  const web = pyodide.pyimport("joulney.web");
  return { pyodide, web, build };
}

function setEngine(state) {
  const el = $("#engine");
  el.dataset.state = state;
  el.textContent = t({ loading: "engineLoading", ready: "engineReady", error: "engineError" }[state]);
}

// ---------------------------------------------------------------- i18n
function applyLang() {
  document.documentElement.lang = lang;
  $$("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  $$("[data-i18n-placeholder]").forEach((el) => { el.placeholder = t(el.dataset.i18nPlaceholder); });
  $$("[data-i18n-label]").forEach((el) => el.setAttribute("aria-label", t(el.dataset.i18nLabel)));
  $$("[data-i18n-html]").forEach((el) => { el.innerHTML = t(el.dataset.i18nHtml); });  // own strings only
  if ($("#savedList")) renderSaved();
  pickHint();
  $$(".lang button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === lang)));
  setEngine($("#engine").dataset.state);
  if (lastResult) renderResult(lastResult);
}

// ---------------------------------------------------------------- vehicles UI
const FUEL_PRESET = { pb95: "generic-petrol", pb98: "generic-petrol", diesel: "generic-diesel", lpg: "generic-lpg" };

/** Linear interpolation in a speed → consumption table (as the engine does). */
function interpTable(table, x) {
  const ks = Object.keys(table).map(Number).sort((a, b) => a - b);
  if (x <= ks[0]) return table[ks[0]];
  for (let i = 1; i < ks.length; i++) {
    if (x <= ks[i]) return table[ks[i - 1]] + (table[ks[i]] - table[ks[i - 1]]) * (x - ks[i - 1]) / (ks[i] - ks[i - 1]);
  }
  return table[ks[ks.length - 1]];
}

function presetOptions(select, value) {
  select.innerHTML = "";
  for (const [type, label] of [["ev", "groupEv"], ["phev", "groupPhev"], ["ice", "groupIce"]]) {
    const g = document.createElement("optgroup");
    g.label = t(label);
    for (const [key, p] of Object.entries(presets)) {
      if (p.type !== type) continue;
      const o = document.createElement("option");
      o.value = key;
      const size = `${p.battery_kwh} kWh`;
      o.textContent = p.type === "ice" ? t(`iceName_${p.fuel}`) : p.type === "phev" ? `${p.name}, ${size}`
        : /\d\s*kWh/i.test(p.name) ? p.name : `${p.name}, ${size}`;
      g.append(o);
    }
    if (g.children.length) select.append(g);
  }
  select.value = value in presets ? value : Object.keys(presets)[0];
}

function syncVehicleKind(card) {
  const p = presets[$(".preset", card).value];
  const ev = p?.type === "ev";
  const phev = p?.type === "phev";
  card.dataset.kind = ev ? "ev" : phev ? "phev" : "ice";
  $(".kind-icon use", card).setAttribute("href", ev || phev ? "#i-ev" : "#i-ice");
  $(".sc-only", card).hidden = p?.brand !== "tesla";
  // only the plans this car can use (brand plans, Tesla membership not for Teslas)
  $$(".v-subs .chip", card).forEach((l) => {
    const b = p?.brand || "";
    const ok = (!l.dataset.brands || l.dataset.brands.split(" ").includes(b)) && !l.dataset.notFor.split(" ").includes(b);
    l.hidden = !ok;
    if (!ok) l.firstChild.checked = false;
  });
  $$(".dc-only", card).forEach((el) => { el.hidden = !(phev && p.dc_max_kw > 0); });
  $(".level-label", card).textContent = t(ev ? "levelEv" : "levelIce");
  $(".level-hint", card).textContent = t(ev ? "hintEv" : phev ? "hintPhev" : "hintIce");
  if (!ev && p) {
    const fuel = $(".v-fueltype", card);
    if (!phev && FUEL_PRESET[fuel.value] !== $(".preset", card).value) fuel.value = p.fuel;
    $(".v-avg", card).placeholder = interpTable(p.consumption, 110).toFixed(1);
    $(".v-tank", card).placeholder = p.tank_l;
  }
}

function addVehicle(v = {}) {
  const card = $("#vehicleTpl").content.firstElementChild.cloneNode(true);
  $$("[data-i18n]", card).forEach((el) => { el.textContent = t(el.dataset.i18n); });
  $$("[data-i18n-placeholder]", card).forEach((el) => { el.placeholder = t(el.dataset.i18nPlaceholder); });
  $$("[data-i18n-label]", card).forEach((el) => el.setAttribute("aria-label", t(el.dataset.i18nLabel)));
  const sel = $(".preset", card);
  presetOptions(sel, v.preset || "tesla-model-y-lr");
  $(".v-name", card).value = v.name || "";
  $(".v-level", card).value = v.level ?? 100;
  $(".v-home", card).value = v.home ?? 1.1;
  $(".v-arrival", card).value = v.arrival ?? 15;
  $(".v-cheap", card).value = v.cheap ?? "";
  $(".v-cheap-hours", card).value = v.cheapHours ?? "";
  const subsBox = $(".v-subs", card);
  for (const s of subsList) {
    const l = document.createElement("label");
    l.className = "chip";
    l.dataset.brands = s.brands.join(" ");
    l.dataset.notFor = s.not_for_brands.join(" ");
    l.innerHTML = `<input type="checkbox" value="${esc(s.id)}"><span>${esc(s.name)}</span>`;
    l.firstChild.checked = (v.subs || []).includes(s.id);
    subsBox.append(l);
  }
  $(".v-pse", card).checked = Boolean(v.pse);
  $(".v-adder", card).value = v.adder ?? "";
  const syncDyn = () => { $(".v-dyn", card).hidden = !$(".v-pse", card).checked; };
  $(".v-pse", card).addEventListener("change", syncDyn);
  syncDyn();
  $(".v-sc", card).checked = Boolean(v.sc);
  $(".v-garage", card).checked = Boolean(v.garage);
  $(".v-fuel", card).value = v.fuel ?? "";
  $(".v-fueltype", card).value = v.fuelType || presets[sel.value]?.fuel || "pb95";
  $(".v-avg", card).value = v.avg ?? "";
  $(".v-tank", card).value = v.tank ?? "";
  $(".v-fueltype", card).addEventListener("change", (e) => {
    sel.value = FUEL_PRESET[e.target.value];
    syncVehicleKind(card);
    save();
  });
  $(".v-scale", card).value = v.scale ?? 1;
  $(".v-soc", card).value = v.soc ?? 100;
  $(".v-phome", card).value = v.phome ?? 1.1;
  if (v.charging) $$(".v-ch", card).forEach((c) => { c.checked = v.charging.includes(c.value); });
  sel.addEventListener("change", () => { syncVehicleKind(card); syncSentry(); save(); });
  $(".remove", card).addEventListener("click", () => {
    const next = card.nextElementSibling || card.previousElementSibling;
    card.remove();
    syncSentry();
    save();
    ($(".preset", next || document) || $("#addEv")).focus();
  });
  card.addEventListener("input", save);
  syncVehicleKind(card);
  $("#vehicles").append(card);
  syncSentry();
  return card;
}

/** Sentry mode is a Tesla feature: the question shows only when a Tesla is in the comparison. */
// The user's own Tankerkönig key: kept apart from the form, so it never reaches a shared link or the saved trip.
const TK_KEY = "joulney.tankerkoenig";

// Trailers: the weight matters and differs a lot; for a box or bikes the typical one is used.
const LOAD_KG = { trailer: 500, caravan: 1300 };

function syncLoad(changed = false) {
  const f = $("#form");
  const kind = f.load.value;
  $("#loadMassWrap").hidden = !LOAD_KG[kind];
  if (LOAD_KG[kind] && (changed || !f.load_mass.value)) f.load_mass.value = LOAD_KG[kind];
}

function syncSentry() {
  const tesla = $$("#vehicles .preset").some((s) => presets[s.value]?.brand === "tesla");
  $("#sentryWrap").hidden = !tesla;
  if (!tesla) $("#form").sentry.checked = false;
}

function addStop(st = {}) {
  const card = $("#stopTpl").content.firstElementChild.cloneNode(true);
  $$("[data-i18n]", card).forEach((el) => { el.textContent = t(el.dataset.i18n); });
  $$("[data-i18n-placeholder]", card).forEach((el) => { el.placeholder = t(el.dataset.i18nPlaceholder); });
  $$("[data-i18n-label]", card).forEach((el) => el.setAttribute("aria-label", t(el.dataset.i18nLabel)));
  const place = $(".s-place", card);
  place.id = `stop-${++stopSeq}`;
  $(".s-place-label", card).htmlFor = place.id;
  place.value = st.place || "";
  for (const k of PLACE_KEYS) if (st[k] !== undefined && st[k] !== null && st[k] !== "") card.dataset[k] = st[k];
  const picked = () => (card.dataset.lat ? { sub: card.dataset.sub, label: place.value } : null);
  attachPlace(place, {
    near: () => coordsOf("origin") || coordsOf("destination"),
    onType: () => { for (const k of PLACE_KEYS) delete card.dataset[k]; showPicked(card, place, null, false); },
    onPick: (pl) => applyStopPlace(card, pl),
  });
  place.addEventListener("change", () => showPicked(card, place, picked()));
  if (place.value) showPicked(card, place, picked());
  $(".s-depart", card).value = st.depart || nextStopDepart();
  $(".s-charger", card).checked = Boolean(st.charger);
  $(".s-price", card).value = st.price ?? "";
  const sync = () => { $(".s-price-wrap", card).hidden = !$(".s-charger", card).checked; };
  $(".s-charger", card).addEventListener("change", sync);
  $(".remove", card).addEventListener("click", () => { card.remove(); save(); $("#addStop").focus(); });
  card.addEventListener("input", save);
  sync();
  $("#stops").append(card);
  return card;
}

/** A day after the previous departure, at 10:00 – a sensible start for an overnight stop. */
function nextStopDepart() {
  const prev = $$("#stops .s-depart").map((el) => el.value).filter(Boolean).pop() || $("#form").depart.value;
  if (!prev) return "";
  const d = new Date(prev);
  d.setDate(d.getDate() + 1);
  d.setHours(10, 0, 0, 0);
  return localIso(d);
}

function readStops() {
  return $$("#stops .stop").map((c) => ({
    place: $(".s-place", c).value.trim(), depart: $(".s-depart", c).value, charger: $(".s-charger", c).checked,
    price: num($(".s-price", c).value),
    lat: num(c.dataset.lat), lon: num(c.dataset.lon), cc: c.dataset.cc || "", sub: c.dataset.sub || "",
  }));
}

function readVehicles() {
  return $$("#vehicles .vehicle").map((c) => ({
    preset: $(".preset", c).value, name: $(".v-name", c).value.trim(), level: num($(".v-level", c).value),
    home: num($(".v-home", c).value), arrival: num($(".v-arrival", c).value), cheap: num($(".v-cheap", c).value),
    cheapHours: $(".v-cheap-hours", c).value.trim(), subs: $$(".v-subs input:checked", c).map((x) => x.value), pse: $(".v-pse", c).checked, adder: num($(".v-adder", c).value), sc: $(".v-sc", c).checked, garage: $(".v-garage", c).checked, fuel: num($(".v-fuel", c).value),
    fuelType: $(".v-fueltype", c).value, avg: num($(".v-avg", c).value), tank: num($(".v-tank", c).value),
    scale: num($(".v-scale", c).value),
    soc: num($(".v-soc", c).value), phome: num($(".v-phome", c).value),
    charging: $$(".v-ch", c).filter((x) => x.checked && !x.closest("[hidden]")).map((x) => x.value),
  }));
}

const num = (s) => (s === "" || s === null || s === undefined || Number.isNaN(Number(s)) ? null : Number(s));

// ---------------------------------------------------------------- form state
function readForm() {
  const f = $("#form");
  const d = Object.fromEntries(new FormData(f).entries());
  d.route_fastest = f.route_fastest.checked;
  d.route_no_tolls = f.route_no_tolls.checked;
  d.sentry = f.sentry.checked;
  d.breaks = f.breaks.checked;
  d.nights = f.nights.checked;
  d.has_charger = f.has_charger.checked;
  d.vehicles = readVehicles();
  d.stops = readStops();
  return d;
}

function writeForm(d) {
  const f = $("#form");
  for (const [k, v] of Object.entries(d)) {
    const el = f.elements[k];
    if (!el || k === "vehicles" || k === "stops") continue;
    if (el.type === "checkbox") el.checked = Boolean(v);
    else el.value = v;
  }
  $("#chargerFields").hidden = !f.has_charger.checked;
  $("#stops").innerHTML = "";
  (d.stops || []).forEach(addStop);
  $("#vehicles").innerHTML = "";
  (d.vehicles?.length ? d.vehicles : defaultVehicles()).forEach(addVehicle);
  for (const name of ["origin", "destination"]) {
    const ok = coordsOf(name);
    showPicked($(`.place[data-place="${name}"]`), f.elements[name], ok ? { sub: f.elements[`${name}_sub`].value, label: f.elements[name].value } : null);
  }
  updateCrow();
  renderQuick();
  syncLoad();
  renderPickMap();
}

function defaultVehicles() {
  return [{ preset: "tesla-model-y-lr", cheap: 0.65, cheapHours: "22:00-06:00" }, { preset: "generic-petrol" }];
}

function defaultForm() {
  const d = departChoices().find(([k]) => k === "qSaturday")[1];  // a weekend away: Saturday morning to Sunday afternoon
  const r = new Date(d);
  r.setDate(r.getDate() + 1);
  r.setHours(16, 0, 0, 0);
  return { origin: "", destination: "", depart: localIso(d), return_depart: localIso(r), route_fastest: true,
    route_no_tolls: true, max_speed: 130, min_kw: 100, currency: lang === "pl" ? "PLN" : "EUR", parking: "outdoor", load: "",
    sentry: false, has_charger: false, vehicles: defaultVehicles() };
}

function localIso(d) {
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}

function save() { localStorage.setItem(STORAGE_KEY, JSON.stringify(readForm())); renderPickMap(); }

function load() {
  const hash = new URLSearchParams(location.hash.slice(1)).get("trip");
  if (hash) {
    try { return JSON.parse(decodeURIComponent(escape(atob(hash)))); } catch { /* ignore broken link */ }
  }
  try { return JSON.parse(localStorage.getItem(STORAGE_KEY)) || defaultForm(); } catch { return defaultForm(); }
}

// ---------------------------------------------------------------- address search
// Photon (komoot) searches OpenStreetMap as you type – Nominatim's rules forbid autocomplete. A picked place
// carries its coordinates to the engine, so it is never looked up again (and never mistaken for another one).
const PHOTON = "https://photon.komoot.io";
const PLACE_KEYS = ["lat", "lon", "cc", "sub"];
const placeCache = new Map();
let acSeq = 0;
let stopSeq = 0;
// Before anything is picked, results lean towards the user's own country (guessed from the time zone).
const TZ_NEAR = { "Europe/Warsaw": [52.1, 19.4], "Europe/Berlin": [51.1, 10.4], "Europe/Prague": [49.8, 15.5],
  "Europe/Vienna": [47.6, 14.1], "Europe/Bratislava": [48.7, 19.7], "Europe/Budapest": [47.2, 19.5],
  "Europe/London": [53.5, -1.8], "Europe/Paris": [46.6, 2.4], "Europe/Amsterdam": [52.2, 5.5],
  "Europe/Copenhagen": [55.9, 10.0], "Europe/Stockholm": [59.3, 16.0], "Europe/Oslo": [60.5, 9.5],
  "Europe/Zurich": [46.8, 8.2], "Europe/Rome": [42.8, 12.5], "Europe/Madrid": [40.3, -3.7], "Europe/Vilnius": [55.2, 23.9] };
const CURRENCY_OF = { PL: "PLN", CZ: "CZK", GB: "GBP", CH: "CHF", SE: "SEK", NO: "NOK", DK: "DKK", HU: "HUF" };
const EURO = new Set("AT BE BG HR CY EE FI FR DE GR IE IT LV LT LU MT NL PT SK SI ES".split(" "));

function placeFrom(f) {
  const p = f.properties;
  const street = p.street ? `${p.street}${p.housenumber ? ` ${p.housenumber}` : ""}` : "";
  const town = p.city || p.town || p.village || p.locality || p.district || p.county || "";
  let main = p.name || street || town || p.state || p.country || "";
  if (p.type === "house" && !p.name) main = street;
  if (p.type === "street" && p.name && p.housenumber) main = `${p.name} ${p.housenumber}`;
  const sub = [p.name && street && p.name !== p.street ? street : "", town !== main ? town : "",
    p.state && p.state !== main ? p.state : "", p.country !== main ? p.country : ""].filter(Boolean);
  return { main, label: town && town !== main ? `${main}, ${town}` : main, sub: [...new Set(sub)].join(", "),
    lat: f.geometry.coordinates[1], lon: f.geometry.coordinates[0], cc: (p.countrycode || "").toUpperCase() };
}

async function searchPlaces(q, near, signal) {
  const u = new URL(`${PHOTON}/api/`);
  u.searchParams.set("q", q);
  u.searchParams.set("limit", "8");
  u.searchParams.set("lang", lang === "en" ? "en" : "default");
  if (near) {
    u.searchParams.set("lat", near[0].toFixed(2));
    u.searchParams.set("lon", near[1].toFixed(2));
    u.searchParams.set("zoom", "7");
  }
  if (placeCache.has(u.href)) return placeCache.get(u.href);
  const res = await fetch(u, { signal });
  if (!res.ok) throw new Error(`Photon ${res.status}`);
  const seen = new Set();
  const out = (await res.json()).features.map(placeFrom).filter((pl) => {
    const k = `${pl.main}|${pl.sub}`;
    if (!pl.main || seen.has(k)) return false;
    seen.add(k);
    return true;
  }).slice(0, 6);
  placeCache.set(u.href, out);
  return out;
}

/** An accessible combobox (ARIA 1.2 pattern) over the address search. */
function attachPlace(input, { onPick, onType, near }) {
  const id = `ac${++acSeq}`;
  const list = Object.assign(document.createElement("ul"), { className: "ac-list", id: `${id}-list`, hidden: true });
  list.setAttribute("role", "listbox");
  const status = Object.assign(document.createElement("span"), { className: "visually-hidden" });
  status.setAttribute("aria-live", "polite");
  input.after(list, status);
  Object.assign(input, { autocomplete: "off", spellcheck: false });
  for (const [k, v] of [["role", "combobox"], ["aria-autocomplete", "list"], ["aria-expanded", "false"], ["aria-controls", list.id]]) {
    input.setAttribute(k, v);
  }
  let items = [];
  let active = -1;
  let timer = 0;
  let ctrl = null;
  const close = () => {
    list.hidden = true;
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
    active = -1;
  };
  const mark = (i) => {
    active = i;
    [...list.children].forEach((li, k) => li.setAttribute("aria-selected", String(k === i)));
    input.setAttribute("aria-activedescendant", `${id}-${i}`);
    list.children[i]?.scrollIntoView({ block: "nearest" });
  };
  const pick = (i) => {
    const pl = items[i];
    if (!pl) return;
    input.value = pl.label;
    close();
    onPick(pl);
  };
  const render = (msg) => {
    list.innerHTML = items.length
      ? items.map((pl, i) => `<li id="${id}-${i}" role="option" aria-selected="false"><svg aria-hidden="true"><use href="#i-pin"></use></svg>
          <span><strong>${esc(pl.main)}</strong>${pl.sub ? `<small>${esc(pl.sub)}</small>` : ""}</span></li>`).join("")
      : `<li class="ac-empty" role="presentation">${esc(msg)}</li>`;
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
    status.textContent = items.length ? t("acCount").replace("{n}", items.length) : msg;
  };
  input.addEventListener("input", () => {
    onType();
    clearTimeout(timer);
    ctrl?.abort();
    const q = input.value.trim();
    if (q.length < 3) { items = []; close(); return; }
    timer = setTimeout(async () => {
      ctrl = new AbortController();
      try {
        const found = await searchPlaces(q, near(), ctrl.signal);
        if (input.value.trim() !== q || document.activeElement !== input) return;
        items = found;
        render(t("acNone"));
      } catch (err) {
        if (err.name === "AbortError") return;
        items = [];
        render(t("acError"));
      }
    }, 250);
  });
  input.addEventListener("keydown", (e) => {
    if (list.hidden) return;
    if (e.key === "Escape") { e.preventDefault(); close(); return; }
    if (!items.length) return;
    if (e.key === "ArrowDown") { e.preventDefault(); mark((active + 1) % items.length); }
    else if (e.key === "ArrowUp") { e.preventDefault(); mark((active - 1 + items.length) % items.length); }
    else if (e.key === "Enter") { e.preventDefault(); pick(Math.max(active, 0)); }  // Enter takes the top suggestion
  });
  list.addEventListener("pointerdown", (e) => {
    const li = e.target.closest("li[role=option]");
    if (!li) return;
    e.preventDefault();
    pick(Number(li.id.split("-").pop()));
  });
  input.addEventListener("blur", () => setTimeout(close, 150));
}

function showPicked(box, input, pl, explain = true) {
  const el = $(".picked", box);
  const q = input.value.trim();
  if (pl) {
    el.dataset.ok = "";
    el.innerHTML = `<svg aria-hidden="true"><use href="#i-check"></use></svg><span>${esc(pl.sub || pl.label)}</span>`;
  } else {
    delete el.dataset.ok;
    el.textContent = explain && q ? t("pickedNot").replace("{q}", q) : "";
  }
}

function coordsOf(name) {
  const f = $("#form");
  const lat = num(f.elements[`${name}_lat`].value);
  const lon = num(f.elements[`${name}_lon`].value);
  return lat !== null && lon !== null ? [lat, lon] : null;
}

const placeConfig = (q, lat, lon, cc) => (num(lat) !== null && num(lon) !== null
  ? { query: q, name: q, lat: num(lat), lon: num(lon), ...(cc ? { country: cc } : {}) } : q);

/** A place picked for the origin or destination (from the suggestions, the map or the device's location). */
function applyPlace(name, pl) {
  const f = $("#form");
  f.elements[name].value = pl.label;
  for (const k of PLACE_KEYS) f.elements[`${name}_${k}`].value = String(pl[k] ?? "");
  showPicked($(`.place[data-place="${name}"]`), f.elements[name], pl);
  const cur = CURRENCY_OF[pl.cc] || (EURO.has(pl.cc) ? "EUR" : null);
  if (cur && name === "origin") f.currency.value = cur;  // costs in the money you pay with at home
  if (cur && name === "destination" && !f.has_charger.checked) f.ch_currency.value = cur;
  updateCrow();
  save();
}

function applyStopPlace(card, pl) {
  $(".s-place", card).value = pl.label;
  for (const k of PLACE_KEYS) card.dataset[k] = pl[k] ?? "";
  showPicked(card, $(".s-place", card), pl);
  save();
}

const SETTLEMENTS = ["city", "town", "village", "hamlet", "suburb"].map((x) => `place:${x}`);
const NAMED_ROADS = new Set(["residential", "living_street", "unclassified", "tertiary", "secondary", "primary", "trunk", "pedestrian"]);

/** A label for a point: the street address when one is right there, else the nearest town or village. */
async function reversePlace(lat, lon) {
  const ask = async (radius, tags = []) => {
    const u = new URL(`${PHOTON}/reverse`);
    u.searchParams.set("lat", lat.toFixed(5));
    u.searchParams.set("lon", lon.toFixed(5));
    u.searchParams.set("lang", lang === "en" ? "en" : "default");
    u.searchParams.set("radius", String(radius));  // km
    u.searchParams.set("limit", "1");
    for (const tag of tags) u.searchParams.append("osm_tag", tag);
    const res = await fetch(u);
    return res.ok ? (await res.json()).features?.[0] || null : null;
  };
  try {
    const [addr, town] = await Promise.all([ask(0.15), ask(15, SETTLEMENTS)]);
    const pp = addr?.properties;
    const real = pp && (pp.type === "house" ? Boolean(pp.street || pp.name) : pp.type === "street" && NAMED_ROADS.has(pp.osm_value));
    const feat = real ? addr : town || addr;
    if (feat) {
      const pl = { ...placeFrom(feat), lat, lon };
      if (pl.main) return pl;
    }
  } catch { /* offline: keep the bare point */ }
  const label = `${lat.toFixed(4)}, ${lon.toFixed(4)}`;
  return { main: label, label, sub: t("pickMapPoint"), lat, lon, cc: "" };
}

// ---------------------------------------------------------------- map of the route step
// Shows what has been picked; a click sets the first empty end, a marker can be dragged. The fields stay the
// way to enter places (keyboard, screen readers); the map only mirrors and nudges them.
let pickMap = null;
let pickLayer = null;
let pickSig = "";

function pickPoints() {
  const pts = [];
  const o = coordsOf("origin");
  if (o) pts.push({ target: "origin", at: o, label: "A", kind: "start" });
  $$("#stops .stop").forEach((c, i) => {
    if (c.dataset.lat) pts.push({ target: c, at: [Number(c.dataset.lat), Number(c.dataset.lon)], label: String(i + 1), kind: "stop" });
  });
  const d = coordsOf("destination");
  if (d) pts.push({ target: "destination", at: d, label: "B", kind: "end" });
  return pts;
}

function pinIcon(p) {
  return L.divIcon({ className: `pin pin-${p.kind}`, html: `<span>${p.label}</span>`, iconSize: [30, 30], iconAnchor: [15, 15] });
}

function pickHint() {
  const el = $("#pickMapHint");
  if (!el) return;
  el.textContent = !coordsOf("origin") ? t("pickMapEmpty") : !coordsOf("destination") ? t("pickMapDest") : t("pickMapDrag");
}

async function setFromMap(target, lat, lon) {
  const hint = $("#pickMapHint");
  hint.textContent = t("pickMapLooking");
  const pl = await reversePlace(lat, lon);
  if (typeof target === "string") applyPlace(target, pl); else if (target.isConnected) applyStopPlace(target, pl);
  pickHint();
}

function renderPickMap(force = false) {
  if (!pickMap) return;
  const pts = pickPoints();
  const sig = JSON.stringify(pts.map((p) => [p.label, p.at]));
  if (sig === pickSig && !force) return;
  pickSig = sig;
  pickLayer.clearLayers();
  if (pts.length > 1) {
    L.polyline(pts.map((p) => p.at), { color: "#59616b", weight: 3, opacity: 0.7, dashArray: "2 8", lineCap: "round", interactive: false }).addTo(pickLayer);
  }
  for (const p of pts) {
    const name = typeof p.target === "string" ? $("#form").elements[p.target].value : $(".s-place", p.target).value;
    L.marker(p.at, { icon: pinIcon(p), draggable: true, keyboard: true, title: name, alt: name, riseOnHover: true })
      .on("dragend", (e) => { const ll = e.target.getLatLng(); setFromMap(p.target, ll.lat, ll.lng); })
      .addTo(pickLayer);
  }
  if (pts.length > 1) pickMap.fitBounds(L.latLngBounds(pts.map((p) => p.at)), { padding: [28, 28], maxZoom: 11 });
  else if (pts.length === 1 && !pickMap.getBounds().contains(pts[0].at)) pickMap.setView(pts[0].at, 8);  // a map click keeps the view
  else pickMap.setView(TZ_NEAR[Intl.DateTimeFormat().resolvedOptions().timeZone] || [50.5, 12], 5);
  pickHint();
}

function showPickMap() {
  if (!globalThis.L) { $("#pickMapWrap").hidden = true; return; }
  if (!pickMap) {
    pickMap = L.map("pickMap", { scrollWheelZoom: false, zoomControl: true, attributionControl: true });
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18, attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(pickMap);
    pickLayer = L.layerGroup().addTo(pickMap);
    pickMap.on("click", (e) => {
      const target = !coordsOf("origin") ? "origin" : !coordsOf("destination") ? "destination" : null;
      if (target) setFromMap(target, e.latlng.lat, e.latlng.lng);
    });
  }
  setTimeout(() => { pickMap.invalidateSize(); renderPickMap(true); }, 30);
}

function placeField(name) {
  const f = $("#form");
  const box = $(`.place[data-place="${name}"]`);
  const input = f.elements[name];
  const set = (pl) => { for (const k of PLACE_KEYS) f.elements[`${name}_${k}`].value = pl ? String(pl[k] ?? "") : ""; };
  const other = name === "origin" ? "destination" : "origin";
  attachPlace(input, {
    near: () => coordsOf(other) || TZ_NEAR[Intl.DateTimeFormat().resolvedOptions().timeZone] || null,
    onType: () => { set(null); showPicked(box, input, null, false); updateCrow(); },
    onPick: (pl) => applyPlace(name, pl),
  });
  input.addEventListener("change", () => showPicked(box, input, coordsOf(name) ? { sub: f.elements[`${name}_sub`].value, label: input.value } : null));
}

function updateCrow() {
  renderPickMap();
  const a = coordsOf("origin");
  const b = coordsOf("destination");
  const el = $("#crow");
  el.hidden = !(a && b);
  if (!a || !b) return;
  const rad = Math.PI / 180;
  const h = Math.sin((b[0] - a[0]) * rad / 2) ** 2 + Math.cos(a[0] * rad) * Math.cos(b[0] * rad) * Math.sin((b[1] - a[1]) * rad / 2) ** 2;
  const km = 2 * 6371 * Math.asin(Math.sqrt(h));
  const n = (x) => new Intl.NumberFormat(lang === "pl" ? "pl-PL" : "en-GB").format(Math.round(x / 10) * 10 || Math.round(x));
  el.textContent = t("crow").replace("{km}", n(km)).replace("{lo}", n(km * 1.15)).replace("{hi}", n(km * 1.35));
}

async function locate(e) {
  const btn = e.currentTarget;
  const label = $("span", btn);
  const box = $('.place[data-place="origin"]');
  label.textContent = t("locating");
  try {
    const pos = await new Promise((ok, fail) => navigator.geolocation.getCurrentPosition(ok, fail, { timeout: 15000, maximumAge: 600000 }));
    applyPlace("origin", await reversePlace(pos.coords.latitude, pos.coords.longitude));
  } catch {
    $(".picked", box).textContent = t("locateFail");
  } finally {
    label.textContent = t("myLocation");
  }
}

// ---------------------------------------------------------------- quick dates
const dateFmt = () => new Intl.DateTimeFormat(lang === "pl" ? "pl-PL" : "en-GB",
  { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

function departChoices(now = new Date()) {
  const at = (d, h) => { const x = new Date(d); x.setHours(h, 0, 0, 0); return x; };
  const nextDow = (dow, h) => {
    const x = at(now, h);
    while (x.getDay() !== dow || x <= now) x.setDate(x.getDate() + 1);
    return x;
  };
  const tomorrow = at(now, 8);
  tomorrow.setDate(tomorrow.getDate() + 1);
  return [["qTomorrow", tomorrow], ["qFriday", nextDow(5, 16)], ["qSaturday", nextDow(6, 8)]];
}

function returnChoices(dep) {
  const day = (n, h) => { const x = new Date(dep); x.setDate(x.getDate() + n); x.setHours(h, 0, 0, 0); return x; };
  const out = [["qOneWay", null]];
  if (dep.getHours() <= 13) out.push(["qSameDay", day(0, 18)]);
  out.push(["qNextDay", day(1, 16)]);
  if ([4, 5, 6].includes(dep.getDay())) out.push(["qSunday", day(7 - dep.getDay(), 16)]);
  out.push(["qWeek", day(7, 16)]);
  return out;
}

function quickButtons(box, choices, input) {
  const seen = new Set();
  const fmt = dateFmt();
  box.innerHTML = choices.filter(([, d]) => {
    const v = d ? localIso(d) : "";
    if (seen.has(v)) return false;
    seen.add(v);
    return true;
  }).map(([k, d]) => {
    const v = d ? localIso(d) : "";
    return `<button type="button" class="qchip" data-v="${v}" aria-pressed="${input.value === v}">${esc(t(k))}${d ? `<small>${esc(fmt.format(d))}</small>` : ""}</button>`;
  }).join("");
}

function renderQuick() {
  const f = $("#form");
  quickButtons($("#departQuick"), departChoices(), f.depart);
  const dep = f.depart.value ? new Date(f.depart.value) : null;
  $("#returnQuick").hidden = !dep;
  if (dep) quickButtons($("#returnQuick"), returnChoices(dep), f.return_depart);
  $("#whenSummary").textContent = whenText(f.depart.value, f.return_depart.value);
}

function nightsText(n) {
  const k = n === 1 ? "night1" : lang === "pl" && [2, 3, 4].includes(n % 10) && ![12, 13, 14].includes(n % 100) ? "night2" : "night5";
  return t(k).replace("{n}", n);
}

function whenText(depart, back) {
  if (!depart) return "";
  const fmt = dateFmt();
  const d = new Date(depart);
  if (!back) return t("whenOneWay").replace("{d}", fmt.format(d));
  const r = new Date(back);
  if (r <= d) return t("whenBad");
  const nights = Math.round((new Date(r).setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 864e5);
  if (!nights) return t("whenSameDay").replace("{d}", fmt.format(d)).replace("{r}", fmt.format(r));
  const s = t("whenNights").replace("{n}", nightsText(nights)).replace("{d}", fmt.format(d)).replace("{r}", fmt.format(r));
  return s.charAt(0).toUpperCase() + s.slice(1);
}

// ---------------------------------------------------------------- wizard
const STEP_KEYS = ["stepRoute", "stepWhen", "stepCars", "stepStay", "stepGo"];
let step = 0;
const steps = () => $$("#form .step");

function goStep(i, focus = true) {
  const all = steps();
  i = Math.max(0, Math.min(all.length - 1, i));
  const forward = i > step;
  all.forEach((st, k) => { st.hidden = k !== i; });
  all[i].dataset.dir = forward ? "fwd" : "back";
  step = i;
  $$(".road li").forEach((li, k) => {
    li.dataset.state = k < i ? "done" : k === i ? "current" : "todo";
    const b = $("button", li);
    if (k === i) b.setAttribute("aria-current", "step"); else b.removeAttribute("aria-current");
  });
  $(".road").style.setProperty("--progress", i / (all.length - 1));
  const last = i === all.length - 1;
  $("#backBtn").hidden = i === 0;
  $("#nextBtn").hidden = last;
  $(".wizard-nav").classList.toggle("only-back", last);
  if (!last) $("#nextBtn").textContent = i === all.length - 2 ? t("nextLast") : `${t("next")}: ${t(STEP_KEYS[i + 1]).toLowerCase()}`;
  if (i === 0) showPickMap();
  if (i === 1) renderQuick();
  if (last) renderSummary();
  if (focus) {
    const h = $(".question", all[i]);
    h.focus({ preventScroll: true });
    if ($("#form").getBoundingClientRect().top < 0) $("#form").scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }
}

function showStepError(i, problems) {
  const el = $(".step-error", steps()[i]);
  if (!el) return;
  el.hidden = !problems.length;
  el.textContent = problems.map((x) => x[1]).join(" ");
}

function nextStep() {
  const box = steps()[step];
  const problems = collectProblems(toConfig(readForm())).filter(([el]) => box.contains(el));
  showStepError(step, problems);
  if (problems.length) { problems[0][0].focus(); return; }
  goStep(step + 1);
}

function renderSummary() {
  const d = readForm();
  const f = $("#form");
  const route = [d.origin, ...d.stops.map((x) => x.place).filter(Boolean), d.destination].filter(Boolean).join(" → ");
  const cars = $$("#vehicles .vehicle").map((c) => $(".v-name", c).value.trim() || $(".preset", c).selectedOptions[0]?.textContent || "");
  const stay = [t(d.parking === "garage" ? "stayGarage" : "stayOutdoor"),
    d.has_charger ? t("stayCharger").replace("{n}", d.ch_name || `${d.ch_power} kW`) : t("stayFind"),
    d.sentry && !$("#sentryWrap").hidden ? t("staySentry") : ""].filter(Boolean).join(", ");
  const cap = (x) => x.charAt(0).toUpperCase() + x.slice(1);
  if (d.load) cars.push(t("loadSum").replace("{what}", t(`load_${d.load}`).toLowerCase() + (LOAD_KG[d.load] ? ` (${d.load_mass || LOAD_KG[d.load]} kg)` : "")));
  const rows = [[0, route], [1, whenText(f.depart.value, f.return_depart.value)], [2, cars.join("\n")], [3, cap(stay)]];
  $("#summary").innerHTML = rows.map(([i, v]) => `<div><dt>${esc(t(STEP_KEYS[i]))}</dt><dd>${esc(v || "–")}</dd>
    <dd class="edit"><button type="button" class="link" data-go="${i}" aria-label="${esc(`${t("change")}: ${t(STEP_KEYS[i])}`)}">${esc(t("change"))}</button></dd></div>`).join("");
}

// ---------------------------------------------------------------- config for the engine
function toConfig(d) {
  const routes = [d.route_fastest && "fastest", d.route_no_tolls && "no_tolls"].filter(Boolean);
  const cfg = {
    lang, currency: d.currency, timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
    trip: { origin: placeConfig(d.origin, d.origin_lat, d.origin_lon, d.origin_cc),
      destination: placeConfig(d.destination, d.destination_lat, d.destination_lon, d.destination_cc), depart: d.depart, routes,
      max_speed_kmh: Number(d.max_speed) || 130,
      break_every_h: d.breaks === false ? 0 : 2,
      ...(d.nights === false ? { night_after_h: 0, night_if_arrive_after: "" } : {}),
      min_charger_kw: d.min_kw === "" || d.min_kw == null || Number.isNaN(Number(d.min_kw)) ? 100 : Number(d.min_kw),
      ...(d.load ? { load: { kind: d.load, ...(LOAD_KG[d.load] && Number(d.load_mass) > 0 ? { mass_kg: Number(d.load_mass) } : {}) } } : {}) },
    stay: { parking: d.parking, sentry: d.sentry },
    vehicles: d.vehicles.map((v) => {
      const p = presets[v.preset];
      const out = { preset: v.preset };
      if (v.name) out.name = v.name;
      if (p?.type === "ev" && v.scale && v.scale !== 1) out.consumption_scale = v.scale;
      if (p?.type === "ev") {
        out.start_soc_pct = v.level ?? 100;
        out.arrival_soc_pct = v.arrival ?? 15;
        if (v.sc && p.brand === "tesla") out.charging_networks = ["tesla"];
        if (v.garage) out.start_in_garage = true;
        if (v.subs?.length) out.subscriptions = v.subs;
        if (v.pse) {
          // day-ahead price of the origin's bidding zone (Poland: PSE RCE) + the user's fees, VAT of the country
          out.home_tariff = { source: "market", currency: d.currency };
          if (v.adder !== null && v.adder !== undefined) out.home_tariff.adder = v.adder;
        }
        else if (v.cheap !== null && v.cheapHours) {
          out.home_tariff = { price_per_kwh: v.home ?? 1, currency: d.currency,
            windows: v.cheapHours.split(",").map((h) => ({ hours: h.trim(), price: v.cheap })) };
        } else out.home_tariff = { price_per_kwh: v.home ?? 1, currency: d.currency };
      } else if (p?.type === "phev") {
        out.start_fuel_pct = v.level ?? 100;
        out.start_soc_pct = v.soc ?? 100;
        out.home_tariff = { price_per_kwh: v.phome ?? 1.1, currency: d.currency };
        out.charging = v.charging ?? ["home", "dest_ac"];
        if (v.avg) out.avg_consumption_l_100km = v.avg;
        if (v.tank) out.tank_l = v.tank;
        if (v.fuel !== null) out.home_fuel_price = v.fuel;
      } else {
        out.start_fuel_pct = v.level ?? 100;
        out.fuel = v.fuelType || p?.fuel || "pb95";
        if (!v.name) out.name = t(`iceName_${out.fuel}`);
        if (v.avg) out.avg_consumption_l_100km = v.avg;
        if (v.tank) out.tank_l = v.tank;
        if (v.fuel !== null) out.home_fuel_price = v.fuel;
      }
      return out;
    }),
  };
  if (d.return_depart) cfg.trip.return_depart = d.return_depart;
  const stops = (d.stops || []).filter((s) => s.place || s.charger);
  if (stops.length) {
    cfg.trip.stops = stops.map((s) => ({
      location: placeConfig(s.place, s.lat, s.lon, s.cc), depart: s.depart,
      chargers: s.charger ? [{ name: t("stopCharger_name").replace("{p}", s.place), kind: "AC", power_kw: 11,
        price_per_kwh: s.price ?? 0, currency: d.currency }] : [],
    }));
  }
  if (d.has_charger) {
    const ch = { name: d.ch_name || (lang === "pl" ? "Ładowarka u celu" : "Destination charger"), kind: "AC",
      power_kw: Number(d.ch_power) || 11, price_per_kwh: Number(d.ch_price) || 0, currency: (d.ch_currency || d.currency).toUpperCase() };
    if (d.idle_trigger && Number(d.idle_price) > 0) {
      ch.idle_fees = [{ trigger: d.idle_trigger, grace_minutes: Number(d.idle_grace) || 0,
        price_per_minute: Number(d.idle_price), free_windows: (d.idle_free || "").split(",").map((s) => s.trim()).filter(Boolean) }];
    }
    cfg.stay.chargers = [ch];
  }
  return cfg;
}

// "Booking 12–13.12: https://…" in the report's lines → a link labelled "Booking 12–13.12" (input already escaped)
function linkify(html) {
  return html.replace(/(^|· |\. )([^·:↳]+?): (https?:\/\/[^\s<]+)/g,
    (_, pre, label, url) => `${pre}<a href="${url}" target="_blank" rel="noopener">${label.trim()}</a>`);
}

// ---------------------------------------------------------------- run
async function plan(ev) {
  ev.preventDefault();
  if ($("#planBtn").getAttribute("aria-busy") === "true") return;  // already planning: keep its progress
  const d = readForm();
  save();
  const cfg = toConfig(d);
  $("#error").hidden = true;
  if (!validate(cfg)) return;
  $("#empty").hidden = true;
  $("#output").hidden = true;
  const prog = $("#progress");
  prog.innerHTML = "";
  prog.hidden = false;
  const btn = $("#planBtn");
  if (btn.getAttribute("aria-busy") === "true") return;
  btn.setAttribute("aria-busy", "true");
  btn.textContent = t("planning");
  if (matchMedia("(max-width: 900px)").matches) $("#results").scrollIntoView({ block: "start" });
  try {
    const onStage = (stage) => {
      if (prog.lastElementChild?.dataset.stage === stage) return;
      $$("li", prog).forEach((li) => li.classList.add("done"));
      const li = document.createElement("li");
      li.textContent = T[lang].stages[stage] || stage;
      li.dataset.stage = stage;
      prog.append(li);
    };
    if ($("#engine").dataset.state !== "ready") onStage("engine");
    const { web } = await enginePromise;
    const json = await web.plan_json(JSON.stringify(cfg), onStage, new URL("data/fuel.json", location.href).href,
      new URL("data/eipa.json", location.href).href, new URL("data/stations/", location.href).href,
      localStorage.getItem(TK_KEY) || null, new URL("data/market.json", location.href).href);
    lastResult = JSON.parse(json);
    lastForm = d;
    prog.hidden = true;
    renderResult(lastResult);
    renderExportPicker(lastResult);
  } catch (err) {
    prog.hidden = true;
    const lines = String(err.message || err).split("\n").filter(Boolean);
    const detail = (lines.at(-1) || "").replace(/^[\w.]*(Error|Exception):\s*/, "");
    showError(t("errorPrefix"), detail, t("errorHint"));
    console.error(err);
  } finally {
    btn.removeAttribute("aria-busy");
    btn.textContent = t("plan");
  }
}

function setFieldError(input, msg) {
  input.setAttribute("aria-invalid", msg ? "true" : "false");
}

/** Every problem in the form as [field to focus, message]; marks the fields. */
function collectProblems(cfg) {
  const f = $("#form");
  const problems = [];
  for (const [el, key] of [[f.origin, "needOrigin"], [f.destination, "needDestination"], [f.depart, "needDepart"]]) {
    const bad = !el.value.trim();
    setFieldError(el, bad);
    if (bad) problems.push([el, t(key)]);
  }
  const stopCards = $$("#stops .stop");
  let prev = f.depart.value;
  for (const c of stopCards) {
    const placeEl = $(".s-place", c), depEl = $(".s-depart", c);
    const missing = !placeEl.value.trim() || !depEl.value;
    setFieldError(placeEl, !placeEl.value.trim());
    setFieldError(depEl, !depEl.value || (prev && depEl.value <= prev));
    if (missing) problems.push([placeEl.value.trim() ? depEl : placeEl, t("needStop")]);
    else if (prev && depEl.value <= prev) problems.push([depEl, t("stopOrder")]);
    prev = depEl.value || prev;
  }
  const badReturn = Boolean(f.return_depart.value && prev && f.return_depart.value <= prev && stopCards.length);
  setFieldError(f.return_depart, badReturn);
  if (badReturn) problems.push([f.return_depart, t("stopOrder")]);
  const routesErr = $("#routesError");
  routesErr.hidden = cfg.trip.routes.length > 0;
  routesErr.textContent = t("needRoute");
  if (!routesErr.hidden) problems.push([f.route_fastest, t("needRoute")]);
  if (!cfg.vehicles.length) problems.push([$("#addEv"), t("needVehicle")]);
  if (f.depart.value && f.return_depart.value && f.return_depart.value <= f.depart.value && !stopCards.length) {
    setFieldError(f.return_depart, true);
    problems.push([f.return_depart, t("whenBad")]);
  }
  return problems;
}

/** Before planning: on a problem, go to its step and say what to fix there. */
function validate(cfg) {
  const problems = collectProblems(cfg);
  $$("#form .step-error").forEach((el) => { el.hidden = true; });
  if (!problems.length) return true;
  const el = problems[0][0];
  const i = steps().findIndex((st) => st.contains(el));
  goStep(i, false);
  showStepError(i, problems.filter(([x]) => steps()[i].contains(x)));
  const details = el.closest("details");
  if (details) details.open = true;
  el.focus();
  return false;
}

function showError(...parts) {
  const el = $("#error");
  el.replaceChildren(...parts.filter(Boolean).map((p) => Object.assign(document.createElement("p"), { textContent: p })));
  el.hidden = false;
}

// ---------------------------------------------------------------- render
const money = (x, cur) => new Intl.NumberFormat(lang === "pl" ? "pl-PL" : "en-GB", { style: "currency", currency: cur }).format(x);
const dur = (m) => { m = Math.round(m); const h = Math.floor(m / 60); return h ? `${h} h ${String(m % 60).padStart(2, "0")} min` : `${m} min`; };

const icon = (kind) => `<svg aria-hidden="true"><use href="#i-${kind === "ice" ? "ice" : "ev"}"></use></svg>`;
const routeName = (p) => t("routeNames")[p.route] || p.route;
const kindText = (p) => `<span class="visually-hidden">(${t(p.kind === "ev" ? "kindEv" : p.kind === "phev" ? "kindPhev" : "kindIce")})</span>`;

function renderResult(r) {
  $("#output").hidden = false;
  $("#empty").hidden = true;
  $("#verdict").textContent = r.verdict;
  $("#routeVerdicts").innerHTML = [...r.route_verdicts, ...(r.break_even_lines || [])]
    .map((v) => `<li>${esc(v)}</li>`).join("");
  const rows = [...r.plans].map((p, i) => ({ p, i })).sort((a, b) => a.p.cost.total - b.p.cost.total);
  const cheapest = rows[0]?.p;
  $("#table").innerHTML = `<thead><tr><th scope="col">${t("colVehicle")}</th><th scope="col" class="num">${t("colCost")}</th>
    <th scope="col" class="num">${t("colTolls")}</th><th scope="col" class="num">${t("colTime")}</th>
    <th scope="col" class="num">${t("colStops")}</th></tr></thead><tbody>${rows.map(({ p, i }) => `
    <tr data-plan="${i}" class="${p.feasible ? "" : "bad"}">
      <th scope="row"><button type="button" class="rowlink ${p.kind}" data-plan="${i}">${icon(p.kind)}
        <span>${esc(p.vehicle)} ${kindText(p)}<span class="route-name">${esc(routeName(p))}</span></span></button>
        ${p === cheapest ? `<span class="best-tag">${t("best")}</span>` : ""}
        ${p.feasible ? "" : `<span class="bad-tag">${t("infeasible")}</span>`}</th>
      <td class="num">${money(p.cost.total, r.currency)}</td><td class="num">${money(p.cost.tolls, r.currency)}</td>
      <td class="num">${dur(p.time_min.total)}</td><td class="num">${dur(p.time_min.stops)}</td></tr>`).join("")}</tbody>`;
  $$("#table tbody tr").forEach((tr) => tr.addEventListener("click", () => selectPlan(Number(tr.dataset.plan))));
  $("#breaksNote").textContent = r.breaks_note || "";
  const nights = r.night_lines || [];
  $("#nightSection").hidden = !nights.length;
  $("#nightLines").innerHTML = nights.map((x) => `<li class="${x.trim().startsWith("↳") ? "sub" : ""}">${linkify(esc(x.trim()))}</li>`).join("");
  $("#nightNote").textContent = r.night_note || "";
  const dc = r.dest_charging;
  $("#destSection").hidden = !dc;
  if (dc) {
    const li = (x, cls = "") => `<li class="${cls}">${esc(x)}</li>`;
    $("#destLines").innerHTML = [
      ...dc.base_lines.map((x) => li(x)),
      ...dc.options.map((o, k) => `<li><strong>${esc(o.head)}</strong>${o.kind === "AC" && o.power_kw <= 50
        ? ` <button type="button" class="quiet use-charger" data-k="${k}">${esc(t("useCharger"))}</button>` : ""}</li>`
        + o.lines.map((x) => li("↳ " + x, "sub")).join("")),
      dc.best ? li("» " + dc.best) : "",
    ].join("");
    $("#destNote").textContent = dc.note || "";
    $$("#destLines .use-charger").forEach((b) => b.addEventListener("click", () => useDestCharger(dc.options[Number(b.dataset.k)])));
  }
  const wind = r.wind_lines || [];
  $("#windSection").hidden = !wind.length;
  $("#windLines").innerHTML = wind.map((x) => `<li class="${x.trim().startsWith("↳") ? "sub" : ""}">${esc(x.trim())}</li>`).join("");
  $("#windNote").textContent = r.wind_note || "";
  const load = r.load_lines || [];
  $("#loadSection").hidden = !load.length;
  $("#loadLines").innerHTML = load.map((x) => `<li>${esc(x)}</li>`).join("");
  $("#loadNote").textContent = r.load_note || "";
  const stayH = r.stay_hotel_lines || [];
  $("#stayHotelSection").hidden = !stayH.length;
  $("#stayHotelLines").innerHTML = stayH.map((x) => `<li class="${x.trim().startsWith("↳") ? "sub" : ""}">${linkify(esc(x.trim()))}</li>`).join("");
  $("#stayHotelNote").textContent = r.stay_hotel_note || "";
  const prices = r.country_price_lines || [];
  $("#pricesSection").hidden = !prices.length;
  $("#countryPrices").innerHTML = prices.map((x) => `<li>${esc(x)}</li>`).join("");
  $("#pricesNote").textContent = r.country_price_note || "";

  $("#plans").innerHTML = rows.map(({ p, i }) => `
    <details class="plan" data-plan="${i}" ${p === cheapest ? "open" : ""}>
      <summary><span class="${p.kind}">${icon(p.kind)}</span>
        <strong>${esc(p.vehicle)}</strong> ${kindText(p)}<span class="route-name">${esc(routeName(p))}</span>
        <span class="sum"><span>${money(p.cost.total, r.currency)}</span><span>${dur(p.time_min.total)}</span></span></summary>
      <div class="body">
        ${legSummary(p, r)}
        ${speedCompare(p, r)}
        <h3>${t("strategy")}</h3>
        <ul class="steps">${p.strategy.map((s) => `<li class="${s.trim().startsWith("↳") ? "sub" : ""} ${s.includes("⚠") ? "trap" : ""}">${esc(s.trim())}</li>`).join("")}</ul>
        ${p.phev ? `<h3>${t("phev")}</h3><ul class="steps">${p.phev.lines.map((s) => `<li class="${s.trim().startsWith("↳") ? "sub" : ""}">${esc(s.trim())}</li>`).join("")}</ul>` : ""}
        ${altTable(p, i, r)}
        ${p.stress_lines?.length ? `<h3>${t("stress")}</h3><p class="hint">${esc(p.stress_lines[0])}</p>
          <ul class="steps stress-${esc(p.stress?.status || "ok")}">${p.stress_lines.slice(1).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
        ${p.subscription_lines?.length ? `<h3>${t("subs")}</h3><ul class="steps">${p.subscription_lines.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
          <p class="hint">${esc(p.subscription_note || "")}</p>` : ""}
        ${Object.keys(p.checklist).length ? `<h3>${t("checklist")}</h3>` : ""}
        ${Object.entries(p.checklist).map(([sec, items]) => `<h4>${esc(sec.charAt(0) + sec.slice(1).toLowerCase())}</h4><ul class="checks">${items.map((it) =>
          `<li><label><input type="checkbox"> <span>${esc(it)}</span></label></li>`).join("")}</ul>`).join("")}
      </div>
    </details>`).join("");
  $$("#plans details").forEach((d) => d.addEventListener("toggle", () => { if (d.open) selectPlan(Number(d.dataset.plan), false); }));
  $$("#plans .alts tbody tr").forEach((tr) => tr.addEventListener("click", () => selectAlt(Number(tr.dataset.plan), Number(tr.dataset.alt))));
  $$("#plans .sp-set").forEach((b) => b.addEventListener("click", () => planAtSpeed(Number(b.dataset.kmh))));

  const w = $("#warnings");
  w.hidden = !r.warnings.length;
  w.innerHTML = r.warnings.map((x) => `<p><svg aria-hidden="true"><use href="#i-warn"></use></svg><span>${esc(x)}</span></p>`).join("");
  $("#sources").innerHTML = Object.entries(r.sources).map(([k, v]) => `<li><span translate="no">${esc(k)}</span>: ${esc(v)}</li>`).join("");
  selectPlan(rows[0]?.i ?? 0, false);
}

function altTable(p, i, r) {
  if (p.alternatives_hidden) return `<h3>${t("alts")}</h3><p class="hint">${t("altsHidden")}</p>`;
  const alts = p.alternatives || [];
  if (alts.length < 2) return "";
  const base = alts[0];
  const delta = (x, f) => `${x >= 0 ? "+" : "−"}${f(Math.abs(x))}`;
  return `<h3>${t("alts")}</h3><p class="hint">${t("altsHint")}</p>
    <div class="table-wrap"><table class="alts"><thead><tr><th scope="col">${t("colAlt")}</th>
    <th scope="col" class="num">${t("colCost")}</th><th scope="col" class="num">${t("colTime")}</th>
    <th scope="col" class="num">${t("colAltStops")}</th></tr></thead><tbody>${alts.map((a, k) => `
    <tr data-plan="${i}" data-alt="${k}" class="${k ? "" : "sel"}">
      <th scope="row"><button type="button" class="rowlink" aria-pressed="${!k}">${esc(a.label)}</button>
        <span class="route-name">${a.stops.length ? a.stops.map((s) => `${esc(s.name)} ${s.level_in_pct}→${s.level_out_pct}%`).join(" · ") : t("altNoStops")}</span></th>
      <td class="num">${money(a.cost_total, r.currency)}${k ? `<span class="route-name">${delta(a.cost_total - base.cost_total, (x) => money(x, r.currency))}</span>` : ""}</td>
      <td class="num">${dur(a.time_min)}${k ? `<span class="route-name">${delta(a.time_min - base.time_min, dur)}</span>` : ""}</td>
      <td class="num">${a.stops.length}</td></tr>`).join("")}</tbody></table></div>`;
}

function selectAlt(i, k) {
  const p = lastResult.plans[i];
  $$(`#plans details[data-plan="${i}"] .alts tbody tr`).forEach((tr) => {
    const on = Number(tr.dataset.alt) === k;
    tr.classList.toggle("sel", on);
    $(".rowlink", tr)?.setAttribute("aria-pressed", String(on));
  });
  drawMap(lastResult, p, p.alternatives[k]);
  $("#map")?.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "nearest" });
}

function legSummary(p, r) {
  const all = p.legs || [p.outbound, p.return].filter(Boolean);
  if (all.length < 2) return "";
  const simple = all.length === 2 && p.return;
  const legs = all.map((l, i) => [simple ? t(i ? "returnLeg" : "outbound") : `${l.from} → ${l.to}`, l, p.speed_advice?.[i]]);
  const fmt = (s, vars) => s.replace(/\{(\w+)\}/g, (_, k) => vars[k]);
  const speed = (a) => (a && a.suggested_kmh < a.limit_kmh ? `<span>${fmt(t("legSpeed"), { v: a.suggested_kmh, top: a.limit_kmh, c: money(a.saving, r.currency), m: dur(Math.max(0, a.extra_min)) })}</span>` : "")
    + (a && a.economy_kmh && a.economy_kmh < a.suggested_kmh && a.economy_saving >= 1
      ? `<span>${fmt(t("legEco"), { v: a.economy_kmh, c: money(a.economy_saving, r.currency), m: dur(Math.max(0, a.economy_extra_min)) })}</span>` : "");
  return `<dl class="legs">${legs.map(([k, l, a]) => `<div><dt>${esc(k)}</dt><dd><strong>${dur(l.drive_min + l.stop_min + (l.break_min || 0))}</strong>
    <span>${l.stops.length || l.break_min ? fmt(t("legStops"), { m: dur(l.stop_min + (l.break_min || 0)) }) : t("noStops")}</span>
    <span>${l.stop_cost > 0.005 ? fmt(t("legCost"), { c: money(l.stop_cost, r.currency) }) : t("noPay")}</span>${speed(a)}</dd></div>`).join("")}</dl>`;
}

/** Every cruise limit the leg was simulated at: time, stops, cost, consumption; a click plans at that limit. */
function speedCompare(p, r) {
  const all = p.legs || [p.outbound, p.return].filter(Boolean);
  const simple = all.length === 2 && p.return;
  const stopsText = (n) => (!n ? t("spStops0") : n === 1 ? t("spStops1")
    : t(lang === "pl" && n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14) ? "spStops2" : "spStops5").replace("{n}", n));
  const signed = (x, f) => (Math.abs(x) < 0.5 ? "" : `<small>${x > 0 ? "+" : "−"}${f(Math.abs(x))}</small>`);
  return (p.speed_advice || []).map((a, i) => {
    if (!a || !a.options || a.options.filter((o) => o.feasible).length < 2) return "";
    const base = a.options.find((o) => o.kmh === a.limit_kmh) || a.options[a.options.length - 1];
    const leg = all.length < 2 ? "" : simple ? t(i ? "returnLeg" : "outbound") : `${all[i].from} → ${all[i].to}`;
    const tags = (o) => [o.kmh === a.limit_kmh && t("spPlan"), o.kmh === a.suggested_kmh && o.kmh !== a.limit_kmh && t("spBest"),
      o.kmh === a.economy_kmh && o.kmh !== a.suggested_kmh && t("spCheap")].filter(Boolean);
    const rows = [...a.options].reverse().map((o) => `<tr class="${o.kmh === a.suggested_kmh ? "sel" : ""}">
      <th scope="row"><button type="button" class="link sp-set" data-kmh="${o.kmh}" aria-label="${esc(t("spSet").replace("{v}", o.kmh))}">${o.kmh}&nbsp;km/h</button>
        ${tags(o).length ? `<small class="sp-tag">${esc(tags(o).join(", "))}</small>` : ""}</th>
      ${o.feasible ? `<td>${dur(o.total_min)} ${signed(o.total_min - base.total_min, dur)}<br><small>${esc(stopsText(o.stops))}</small></td>
      <td>${money(o.cost, r.currency)} ${signed(o.cost - base.cost, (x) => money(x, r.currency))}</td>
      <td>${o.consumption_per_100km.toLocaleString(lang === "pl" ? "pl-PL" : "en-GB", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}</td>`
      : `<td colspan="3">${esc(t("spNo"))}</td>`}</tr>`).join("");
    return `<details class="speeds"><summary>${esc(leg ? t("spLeg").replace("{leg}", leg) : t("spTitle"))}</summary>
      <p class="hint">${esc(t("spWhy").replace("{top}", a.limit_kmh).replace("{vot}", `${money(a.time_value_per_h || 0, r.currency)}/h`))}</p>
      <div class="table-wrap"><table class="sp"><thead><tr><th scope="col">${esc(t("spSpeed"))}</th><th scope="col">${esc(t("spTime"))}</th>
        <th scope="col">${esc(t("spCost"))}</th><th scope="col">${esc(t("spUse"))}</th></tr></thead><tbody>${rows}</tbody></table></div>
      <p class="hint">${esc(t("spHint"))}</p></details>`;
  }).join("");
}

function planAtSpeed(kmh) {
  const f = $("#form");
  f.max_speed.value = kmh;
  save();
  goStep(steps().length - 1, false);
  f.requestSubmit();
}

function selectPlan(i, scroll = true) {
  const r = lastResult;
  const p = r.plans[i];
  $$("#table tbody tr").forEach((tr) => {
    const on = Number(tr.dataset.plan) === i;
    tr.classList.toggle("sel", on);
    $(".rowlink", tr)?.setAttribute("aria-pressed", String(on));
  });
  $$(`#plans details[data-plan="${i}"] .alts tbody tr`).forEach((tr) => {
    const on = tr.dataset.alt === "0";
    tr.classList.toggle("sel", on);
    $(".rowlink", tr)?.setAttribute("aria-pressed", String(on));
  });
  drawMap(r, p);
  if (scroll) {
    const d = $(`#plans details[data-plan="${i}"]`);
    if (d) {
      d.open = true;
      const smooth = !matchMedia("(prefers-reduced-motion: reduce)").matches;
      d.scrollIntoView({ behavior: smooth ? "smooth" : "auto", block: "start" });
    }
  }
}

function drawMap(r, p, alt = null) {
  if (!globalThis.L) return;
  if (!map) {
    map = L.map("map", { scrollWheelZoom: false });
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18, attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(map);
  }
  if (mapLayers) mapLayers.remove();
  mapLayers = L.layerGroup().addTo(map);
  const route = r.routes[p.route];
  const color = p.kind === "ev" ? "#1f4fa3" : p.kind === "phev" ? "#2f7d5b" : "#c27300";
  const geoms = route.geometries || [route.geometry, route.geometry_back].filter(Boolean);
  const back = Boolean(p.return);
  const lines = geoms.map((g, i) => L.polyline(g, back && i === geoms.length - 1 && i > 0
    ? { color, weight: 3, opacity: 0.5, dashArray: "6 6" } : { color, weight: 5, opacity: 0.9 }).addTo(mapLayers));
  const line = L.featureGroup(lines);
  const g = geoms[0];
  L.circleMarker(g[0], { radius: 7, color: "#22262b", weight: 2, fillColor: "#ffffff", fillOpacity: 1 }).addTo(mapLayers);
  geoms.slice(0, back && geoms.length > 1 ? -1 : undefined).forEach((gg) =>
    L.circleMarker(gg[gg.length - 1], { radius: 7, color: "#22262b", weight: 2, fillColor: color, fillOpacity: 1 }).addTo(mapLayers));
  const legs = alt ? [{ stops: alt.stops.map((s) => ({ ...s, kind: "charge" })) }] : p.legs || [p.outbound, p.return].filter(Boolean);
  for (const leg of legs) {
    for (const s of leg.stops) {
      if (s.lat == null) continue;
      const label = s.kind === "charge"
        ? `<strong>${esc(s.name)}</strong><br>${Math.round(s.level_in_pct)}% → ${Math.round(s.level_out_pct)}%${s.power_kw ? `, ${s.power_kw} kW` : ""}<br>${money(s.cost, r.currency)}`
        : `${esc(s.name || t("kindIce"))}<br>${money(s.cost, r.currency)}`;
      L.marker([s.lat, s.lon], { title: s.name, alt: s.name }).bindPopup(label).addTo(mapLayers);
      const b = s.backup;
      if (b && b.lat != null) {
        L.circleMarker([b.lat, b.lon], { radius: 6, color: "#22262b", weight: 2, fillColor: "#9aa3ad", fillOpacity: 1 })
          .bindPopup(`<strong>${esc(t("planB"))}: ${esc(b.name)}</strong><br>${esc(s.name)} ✕ → ${Math.round(b.level_pct)}%, ${b.power_kw} kW<br>${money(b.unit_price, r.currency)}/kWh`)
          .bindTooltip(`${t("planB")}: ${esc(b.name)}`).addTo(mapLayers);
      }
    }
  }
  map.fitBounds(line.getBounds(), { padding: [24, 24] });
  setTimeout(() => map.invalidateSize(), 50);
}

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

// ---------------------------------------------------------------- misc actions
function tripUrl(form) {
  const data = btoa(unescape(encodeURIComponent(JSON.stringify(form))));
  return `${location.origin}${location.pathname}#trip=${data}`;
}

function share() {
  navigator.clipboard?.writeText(tripUrl(readForm()));
  flash($("#shareBtn"), t("shared"));
}

// ---------------------------------------------------------------- saved trips (this browser only)
const TRIPS_KEY = "joulney.trips.v1";
const TRIPS_MAX = 30;
let undoTrip = null;

function savedTrips() {
  try { return JSON.parse(localStorage.getItem(TRIPS_KEY)) || []; } catch { return []; }
}

function storeTrips(list) {
  try { localStorage.setItem(TRIPS_KEY, JSON.stringify(list.slice(0, TRIPS_MAX))); return true; } catch { return false; }
}

function tripName(d) {
  const short = (s) => String(s || "").split(",")[0].trim();
  return [d.origin, d.destination].map(short).filter(Boolean).join(" → ") || t("saveTrip");
}

function carsText(n) {
  if (n === 1) return t("savedCars1");
  const few = lang === "pl" && n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14);
  return t(few ? "savedCars2" : "savedCars").replace("{n}", n);
}

function weeksText(n) {
  if (n === 1) return t("weeks1");
  const few = n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14);
  return t(few ? "weeks2" : "weeks5").replace("{n}", n);
}

function tripMeta(d) {
  const when = d.depart ? new Intl.DateTimeFormat(lang === "pl" ? "pl-PL" : "en-GB", { weekday: "long", hour: "2-digit", minute: "2-digit" }).format(new Date(d.depart)) : "";
  return [carsText((d.vehicles || []).length), d.return_depart ? t("savedRound") : t("savedOneWay"), when].filter(Boolean).join(", ");
}

function renderSaved() {
  const list = savedTrips();
  const box = $("#savedTrips");
  box.hidden = !list.length;
  $("#savedSummary").textContent = list.length === 1 ? t("savedOne") : t("savedMany").replace("{n}", list.length);
  $("#savedList").innerHTML = list.map((x, i) => `<li>
    <button type="button" class="saved-open" data-open="${i}" aria-label="${esc(t("savedOpen").replace("{name}", x.name))}">
      <span class="saved-name">${esc(x.name)}</span><span class="saved-meta">${esc(tripMeta(x.form))}</span></button>
    <button type="button" class="link" data-del="${i}" aria-label="${esc(t("savedDeleteLabel").replace("{name}", x.name))}">${esc(t("savedDelete"))}</button></li>`).join("");
}

function savedStatus(text, undo = false) {
  const el = $("#savedStatus");
  el.hidden = false;
  el.innerHTML = esc(text) + (undo ? ` <button type="button" class="link" id="savedUndo">${esc(t("savedUndo"))}</button>` : "");
  clearTimeout(savedStatus.timer);
  savedStatus.timer = setTimeout(() => { el.hidden = true; undoTrip = null; }, undo ? 10000 : 6000);
}

/** Moves the saved dates forward by whole weeks when the departure has passed: same weekday and time. */
function shiftDates(d, now = new Date()) {
  if (!d.depart || new Date(d.depart) > now) return [d, 0];
  const weeks = Math.ceil((now - new Date(d.depart)) / (7 * 864e5));
  const move = (iso) => {
    if (!iso) return iso;
    const x = new Date(iso);
    x.setDate(x.getDate() + 7 * weeks);
    return localIso(x);
  };
  return [{ ...d, depart: move(d.depart), return_depart: move(d.return_depart),
    stops: (d.stops || []).map((s) => ({ ...s, depart: move(s.depart) })) }, weeks];
}

function openSaved(i) {
  const x = savedTrips()[i];
  if (!x) return;
  const [form, weeks] = shiftDates(x.form);
  writeForm(form);
  save();
  $("#savedTrips").open = false;
  const note = $("#shiftNote");
  note.hidden = !weeks;
  if (weeks) note.textContent = t("shiftNote").replace("{w}", weeksText(weeks)).replace("{d}", dateFmt().format(new Date(form.depart)));
  goStep(steps().length - 1);
  savedStatus(t("savedOpened").replace("{name}", x.name));
}

function deleteSaved(i) {
  const list = savedTrips();
  const [gone] = list.splice(i, 1);
  if (!gone) return;
  storeTrips(list);
  undoTrip = { trip: gone, at: i };
  renderSaved();
  savedStatus(t("savedDeleted").replace("{name}", gone.name), true);
}

function toggleSaveRow(show) {
  $("#saveRow").hidden = !show;
  $("#saveBtn").setAttribute("aria-expanded", String(show));
  if (show) {
    const input = $("#saveName");
    input.value = tripName(readForm());
    input.focus();
    input.select();
  }
}

function saveTrip() {
  const name = $("#saveName").value.trim() || tripName(readForm());
  const list = savedTrips();
  const at = list.findIndex((x) => x.name.toLowerCase() === name.toLowerCase());
  if (at >= 0) list.splice(at, 1);
  list.unshift({ name, saved: new Date().toISOString(), form: readForm() });
  if (!storeTrips(list)) { savedStatus(t("savedFull")); return; }
  toggleSaveRow(false);
  renderSaved();
  savedStatus(t(at >= 0 ? "savedReplaced" : "savedDone").replace("{name}", name));
  $("#saveBtn").focus();
}

// A charger found near the destination → the form's destination charger, and plan again
function useDestCharger(o) {
  const f = $("#form");
  f.has_charger.checked = true;
  $("#chargerFields").hidden = false;
  f.ch_name.value = o.name;
  f.ch_power.value = Math.min(50, Math.round(o.power_kw * 10) / 10);
  f.ch_price.value = Math.round(o.price_per_kwh * 100) / 100;
  f.ch_currency.value = o.currency;
  save();
  goStep(steps().length - 1, false);
  f.requestSubmit();
}

// ---------------------------------------------------------------- export: navigation, GPX, calendar, sharing
function renderExportPicker(r) {
  const opts = [];
  r.plans.forEach((p, i) => {
    const name = r.plans.length > 1 && new Set(r.plans.map((x) => x.route)).size > 1 ? `${p.vehicle} [${p.route}]` : p.vehicle;
    opts.push({ v: `${i}:0`, label: name });
    const night = (r.nights || []).some((o) => o.variant === p.route && o.plans.some((np) => np.vehicle === p.vehicle));
    if (night) opts.push({ v: `${i}:1`, label: `${name} – ${t("withNight")}` });
  });
  $("#exportPlan").innerHTML = opts.map((o) => `<option value="${o.v}">${esc(o.label)}</option>`).join("");
  refreshExport();
}

async function refreshExport() {
  const [i, night] = $("#exportPlan").value.split(":").map(Number);
  const { web } = await enginePromise;
  lastExport = JSON.parse(web.export_json(i, !!night, lastForm ? tripUrl(lastForm) : null));
  const a = (url, label) => `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(label)}</a>`;
  $("#exportLinks").innerHTML = (lastExport.links || []).map((l) => {
    const g = l.google.map((u, k) => a(u, l.google.length > 1 ? `${t("google")} ${k + 1}/${l.google.length}` : t("google"))).join(" · ");
    const hops = (key) => `${t(key)}: ${l[key].map((h) => a(h.url, h.to)).join(" → ")}`;
    const car = (l.car || []).map((c, k) => `<button type="button" class="link to-car" data-leg="${l.leg}" data-k="${k}"
      aria-label="${esc(t("toCarLabel").replace("{name}", c.name))}">${esc(c.name)}</button>`).join(" → ");
    return `<li><strong>${esc(l.from)} → ${esc(l.to)}</strong><br>${g}<br>${hops("apple")}<br>${hops("waze")}
      ${car ? `<br><span class="to-car-row">${esc(t("toCar"))}: ${car}</span>` : ""}</li>`;
  }).join("");
  $("#toCarHint").hidden = !(lastExport.links || []).some((l) => l.car?.length);
}

/** One place into the phone's share sheet (the car maker's app or a maps app takes it from there). */
async function sendToCar(btn) {
  const leg = (lastExport?.links || []).find((l) => String(l.leg) === btn.dataset.leg);
  const c = leg?.car?.[Number(btn.dataset.k)];
  if (!c) return;
  const text = `${c.name}\n${c.lat}, ${c.lon}`;
  if (navigator.share) {
    try { await navigator.share({ title: c.name, text, url: c.maps }); return; } catch (err) { if (err.name === "AbortError") return; }
  }
  try {
    await navigator.clipboard.writeText(`${text}\n${c.maps}`);
    flash(btn, t("toCarCopied"));
  } catch {
    window.open(c.maps, "_blank", "noopener");  // no clipboard: the place in Google Maps, shareable from there
  }
}

function exportName(ext) {
  const label = $("#exportPlan").selectedOptions[0]?.textContent || "plan";
  return `joulney-${label.toLowerCase().normalize("NFD").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "")}.${ext}`;
}

function download(text, type, name) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

async function sharePlan(e) {
  const text = lastExport?.text || "";
  if (navigator.share && matchMedia("(pointer: coarse)").matches) {
    try { await navigator.share({ title: "Joulney", text }); return; } catch { /* cancelled: fall back to copying */ }
  }
  await navigator.clipboard?.writeText(text);
  flash(e.target, t("exShared"));
}

function flash(btn, text) {
  const old = btn.textContent;
  btn.textContent = text;
  setTimeout(() => { btn.textContent = old; }, 1600);
}

// ---------------------------------------------------------------- boot
async function boot() {
  applyLang();
  setEngine("loading");
  enginePromise = loadEngine();
  enginePromise.catch(() => {});
  try {
    presets = (await buildInfo).presets;
    subsList = (await buildInfo).subscriptions || [];
    placeField("origin");
    placeField("destination");
    const start = load();
    writeForm(start);
    // a returning user or a shared link starts at the summary; a new trip starts with the route
    goStep(start.origin && start.destination ? steps().length - 1 : 0, false);
  } catch (err) {
    showError(String(err));
  }
  $$(".lang button").forEach((b) => b.addEventListener("click", () => {
    lang = b.dataset.lang;
    localStorage.setItem("joulney.lang", lang);
    applyLang();
    $$("#vehicles .vehicle [data-i18n], #stops .stop [data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
    $$("#vehicles .preset").forEach((sel) => presetOptions(sel, sel.value));
    $$("#vehicles .vehicle").forEach(syncVehicleKind);
    renderQuick();
    updateCrow();
    goStep(step, false);
  }));
  $("#form").addEventListener("submit", (e) => {
    if (step < steps().length - 1) { e.preventDefault(); nextStep(); return; }  // Enter in a field moves on
    plan(e);
  });
  $("#form").addEventListener("input", (e) => {
    save();
    if (e.target.getAttribute("aria-invalid") === "true") e.target.setAttribute("aria-invalid", "false");
    if (e.target.name === "depart" || e.target.name === "return_depart") { renderQuick(); $("#shiftNote").hidden = true; }
  });
  $("#form").addEventListener("click", (e) => {
    const go = e.target.closest("[data-go]");
    if (go) goStep(Number(go.dataset.go));
    const q = e.target.closest(".qchip");
    if (q) {
      const input = q.parentElement.id === "departQuick" ? $("#form").depart : $("#form").return_depart;
      input.value = q.dataset.v;
      renderQuick();
      $("#shiftNote").hidden = true;
      save();
    }
  });
  $("#backBtn").addEventListener("click", () => goStep(step - 1));
  $("#nextBtn").addEventListener("click", nextStep);
  if ("geolocation" in navigator) $("#locateBtn").addEventListener("click", locate);
  else $("#locateBtn").hidden = true;
  $("#hasCharger").addEventListener("change", (e) => { $("#chargerFields").hidden = !e.target.checked; });
  for (const r of $("#form").elements.load) r.addEventListener("change", () => syncLoad(true));
  $("#tkKey").value = localStorage.getItem(TK_KEY) || "";
  $("#tkKey").addEventListener("change", (e) => {
    const v = e.target.value.trim();
    if (v) localStorage.setItem(TK_KEY, v); else localStorage.removeItem(TK_KEY);
  });
  $$(".add-car").forEach((b) => b.addEventListener("click", () => {
    const card = addVehicle({ preset: { ev: "generic-ev-60", ice: "generic-petrol", phev: "generic-phev" }[b.dataset.kind] });
    $(".preset", card).focus();
    save();
  }));
  $("#addStop").addEventListener("click", () => { $(".s-place", addStop()).focus(); save(); });
  $("#shareBtn").addEventListener("click", share);
  $("#saveBtn").addEventListener("click", () => toggleSaveRow($("#saveRow").hidden));
  $("#saveOk").addEventListener("click", saveTrip);
  $("#saveCancel").addEventListener("click", () => { toggleSaveRow(false); $("#saveBtn").focus(); });
  $("#saveName").addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); saveTrip(); }
    if (e.key === "Escape") { toggleSaveRow(false); $("#saveBtn").focus(); }
  });
  $("#savedList").addEventListener("click", (e) => {
    const o = e.target.closest("[data-open]");
    if (o) openSaved(Number(o.dataset.open));
    const d = e.target.closest("[data-del]");
    if (d) deleteSaved(Number(d.dataset.del));
  });
  $("#savedStatus").addEventListener("click", (e) => {
    if (e.target.id !== "savedUndo" || !undoTrip) return;
    const list = savedTrips();
    list.splice(undoTrip.at, 0, undoTrip.trip);
    storeTrips(list);
    undoTrip = null;
    renderSaved();
    $("#savedStatus").hidden = true;
  });
  renderSaved();
  $("#exportPlan").addEventListener("change", refreshExport);
  $("#exShare").addEventListener("click", sharePlan);
  $("#exportLinks").addEventListener("click", (e) => { const b = e.target.closest(".to-car"); if (b) sendToCar(b); });
  $("#exGpx").addEventListener("click", () => download(lastExport?.gpx || "", "application/gpx+xml", exportName("gpx")));
  $("#exIcs").addEventListener("click", () => download(lastExport?.ics || "", "text/calendar", exportName("ics")));
  $("#exLink").addEventListener("click", (e) => { navigator.clipboard?.writeText(tripUrl(lastForm || readForm())); flash(e.target, t("shared")); });
  $("#copyText").addEventListener("click", (e) => { navigator.clipboard?.writeText(lastResult?.text || ""); flash(e.target, t("copied")); });
  $("#downloadJson").addEventListener("click", () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(lastResult, null, 2)], { type: "application/json" }));
    a.download = "joulney-plan.json";
    a.click();
  });
  try {
    await enginePromise;
    setEngine("ready");
    // opened from a shared link: plan it straight away, so a passenger sees the same plan
    if (new URLSearchParams(location.hash.slice(1)).get("trip")) $("#form").requestSubmit();
  } catch (err) {
    console.error(err);
    setEngine("error");
    showError(t("errorEngine"));
  }
  if ("serviceWorker" in navigator && location.protocol === "https:") {
    navigator.serviceWorker.register("sw.js").catch(() => {});
  }
}

boot();
