# Hunker Down i ostrzał drużyny

[Zadanie #348](https://github.com/HeisenbergC29/autoplay-xcom2/issues/348)

## Próba w WOTC

W jednej turze wybierz Hunker Down, a po rozpoczęciu następnej tury gracza
porównaj wynik rozkazu z atakami na chronioną osobę i na pozostałych członków
drużyny. Sprawdź również atak obszarowy na kilka osób, kilka osobnych ataków,
atak po wygaśnięciu ochrony i gaszenie płonącego żołnierza. Porównaj pełny
raport z kopią urwaną przed końcem obserwacji. Brak danych nie powinien
dawać pewnego wyniku zerowego.

## Interpretacja wyniku

Od `mission-report-v84` rejestrator uzupełnia istniejące wpisy wyników
akcji. Po Hunker Down sprawdza obecność efektu oraz stan podpalenia przed
akcją i po niej. Przy działaniu przeciwnika odczytuje listę chronionych
żołnierzy z klatki poprzedzającej rozstrzygnięcie. Lista obejmuje żywe
jednostki bojowe kontrolowane przez lokalnego gracza. Brak danych lub
przekroczenie limitu 256 sprawdzanych jednostek pozostawia wynik niepewny.
Ukryty sprawca pozostaje zamaskowany.

Uruchom `python tools/analyze-mission-log.py raport.zip --json wynik.json`
z nową nazwą pliku wynikowego. Każda sesja ma sekcję `hunker_down`.
Pole `orders` opisuje przyjęte rozkazy autoplaya według żołnierza, tury i
numeru decyzji. Powiązanie wykorzystuje kolejność w historii gry, również
gdy wynik akcji zapisano później.

| Status | Znaczenie |
| --- | --- |
| `zero` | W zamkniętym okresie obserwacji nie odnotowano ataku na chronioną osobę. |
| `one` | Odnotowano jeden atak. Pudło również jest próbą. |
| `multiple` | Odnotowano co najmniej dwa osobne ataki. |
| `unconfirmed` | Brakuje wiarygodnej obserwacji. Pole `reason` wskazuje przyczynę. |

Po udanej aktywacji liczą się wyniki do początku kolejnej tury gracza
albo do w pełni odczytanego końca misji. Pierwsza kompletna lista bez
tej osoby wyklucza tę akcję i dalsze działania. Przejęcie sterowania,
luka historii, niepełna lista celów albo nierozpoznane działanie wobec
drużyny uniemożliwiają pewne zliczenie. W starszych zapisach
`stance=result_only` oznacza udany wynik zdolności bez potwierdzenia stanu.
Przy `unconfirmed` liczniki opisują wyłącznie dostępne obserwacje.

* `observed_self` liczy akcje na chronionego, a `observed_partner` akcje
  obejmujące minimum jednego partnera. `by_partner` podaje liczbę prób
  wobec każdego sojusznika. Ta sama eksplozja może objąć obie grupy.
  `observed_actions` liczy ją raz. Osobne klatki wyników mogą oznaczać
  kilka prób tej samej zdolności. Kolejne ubytki HP i klatki przerwania
  nie zwiększają liczby ataków.
* `defense_possible`, `defense_bypassed` i `defense_unknown` dotyczą
  chronionego. `partner_target_rules` zlicza osobno reguły trafienia
  dla poszczególnych celów wśród sojuszników. W `attacks[].targets`
  zapisano regułę, wynik i odsyłacz do wpisu. Szansa celu głównego
  nie jest przenoszona na dodatkowe cele.
* `possible` oznacza, że model trafienia może użyć obrony. Uwzględnia
  także standardowy atak wręcz. `bypass` obejmuje m.in. DeadEye,
  gwarantowane trafienie, ogień pośredni oraz test innej statystyki,
  np. woli. Unik jest osobną zasadą. Wynik nie rozstrzyga, czy premia
  zmieniła konkretny rzut. Nierozpoznana metoda ataku pozostaje
  `unknown`. Samo pojawienie się osoby na liście bez wykonania rzutu
  zależnego od trafienia celu głównego nie zwiększa liczby prób.
* Pole `fire` odróżnia potwierdzone ugaszenie (`extinguished`), utrzymanie
  ognia, brak ognia, sam zamiar gaszenia oraz brak danych.

Zero prób i wielokrotny ostrzał to sygnały do oceny ustawienia oraz
dostępnych alternatyw. Premia może zadziałać wielokrotnie, a rozkład
ataków nie ujawnia przyczyny wyboru celu przez przeciwnika.
Ten etap dodaje obserwacje. Ocena akcji w planerze i punktacja misji
pozostają bez zmian.

Testy `tests/test_hunker_observation.py` obejmują historię ze stanami
testowymi, rejestrację, analizę ZIP i zapis JSON. Walidacja w WOTC
wymaga wspólnej próby.
