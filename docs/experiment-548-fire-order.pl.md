# Dlaczego zabrakło strzału w porównaniu kolejności, #548

## Gas Station w v141

W sesji S9 jest 13 wpisów fire_order. Dziesięć ma oznaczenie scope.
W D4 i D5 gra dopuściła do przeglądu odpowiednio czterech i trzech
żołnierzy z AP. Porównanie dotyczy pary i późniejszej odpowiedzi partnera.
Pozostałe trzy wpisy mają oznaczenie incomplete.

| Decyzja | Oferty i wybór | Co zachował wpis fire_order |
| --- | --- | --- |
| D15, H515 | Q1679 strzał 63468 do 63506, 78%, 3–5. Q1685 strzał snajpera 63480 do 63507, 61%, 4–6, wybrany w Q1692. | Q1694 tylko 63468/63979/63506 za 33,08. |
| D20, H660 | Q2049 czuwanie 63468. Q2054 przeładowanie 63486 za 35, wybrane w Q2059. | Q2060 zero strzałów. |
| D22, H760 | Q2255 przeładowanie 63468 za 35. Q2258 StandardShot 63486/64144 do 63507, 87%, 4–6, za 105,109, wybrany w Q2264. | Q2267 zero strzałów. |

Te dane nie pozwalają odtworzyć wszystkich celów ani kolejności odrzuceń.
W D22 strzał potwierdza osobny zapis wyboru. W D20 sam brak wiersza
nie pozwala ustalić, czy któryś żołnierz miał możliwość strzału.

## Kontrola na źródłach v158

W FireOrderTests z test_fire_order_v138 na świeżej parze po
prepare((70, 90, 80)) wywołujemy d.Decide(o.a, action(1), 1, 90).
Przy trzech wierszach zwycięża drugi żołnierz z ofertą 2/12/21.
Gdy podstawimy pierwszej zdolności nazwę Reload, APX_FireOrder.Capture
przerywa kwalifikację. Wiersze są puste, także dla drugiego żołnierza.
Tak samo wygląda wynik po wyczerpaniu powtórzeń 1/11/21 lub przy wycenie
pierwszego strzału równej 2. Z nazwą SniperStandardFire dla 12 pozostają
oba wiersze pierwszej jednostki. Są to kontrolowane zmiany danych testowych.
Nie można przypisać tych przyczyn wstecz do D15, D20 i D22.

## Granice odczytu SDK WOTC

X2GameRuleset.AvailableAction opisuje referencję zdolności, dostępność,
rodzaj aktywacji i tablicę celów. AvailableTarget odróżnia cel główny od
dodatkowych. X2TacticalGameRuleset.GetGameRulesCache_Unit przygotowuje
dane dla wskazanej jednostki. Slot ma znaczenie w obrębie tej oferty
i tej decyzji. APX_Controller.CanUseAction odrębnie sprawdza właściciela
i liczbę użyć dla danej jednostki, zdolności i celu. Odczyt danych
diagnostycznych nie może dopisać strzału do porównania ani ponowić rozkazu.

## Zasada v159

Przegląd dotyczy zwycięskiej akcji bojowej każdego żołnierza.
Przy dwóch celach uwzględnia też słabszy cel tej samej zdolności.
Nadal wystarcza jedna odmowa, aby przerwać kwalifikację. Po niej
odczytujemy z dalszej oferty tylko identyfikatory, rodzinę i kształt
akcji. Nie uruchamiamy kolejnego podglądu obrażeń ani sprawdzenia drogi.
Wynik porównania nie tworzy drugiego rozkazu. Nowa decyzja korzysta
z aktualnych danych gry.

W istniejącym odroczonym wpisie fire_order pole gate zachowuje
dotychczasowe znaczenie. Pole entry podaje powód na wejściu.

| gate | entry | Znaczenie |
| --- | --- | --- |
| scope | frame, targets, actors | Brak stanu gry, inna liczba celów lub liczba żołnierzy z AP poza zakresem. |
| scope | no_receipt | Jeden żołnierz bez zapamiętanego otwarcia. |
| incomplete | interrupted | Konkretna oferta przerwała kwalifikację. |
| incomplete | winner | Brakuje zwycięskiej akcji co najmniej jednej jednostki. |
| incomplete | rows | Za mało powiązań żołnierzy z celami, by porównać warianty. |
| incomplete | baseline | Nie udało się potwierdzić wyboru bazowego wraz z jego punktacją. |
| dalsza ocena | complete | Wejście do porównania jest kompletne. Stosujemy nadal wszystkie kontrole priorytetu, wyceny i aktualności. |

Dla jednej lub dwóch jednostek first i second pokazują kolejno ID
żołnierza, ID i nazwę zdolności (do 64 znaków), numer slotu, ID celu
i przyczynę. Przy przerwaniu na konkretnym celu wskazują ten slot.
W przeciwnym razie wskazują slot wybrany dla jednostki. Przy braku
oferty (no_offer) ID zdolności i celu wynoszą zero, a slot −1.
Licznik winners obejmuje tylko kompletnie zakwalifikowane akcje.
Licznik qualified odpowiada liczbie wierszy shot (do czterech).
Wiersz może zostać zachowany, mimo że kolejny cel tej samej zdolności
zablokował całą parę.

- unsupported_family oznacza rodzinę nieobsługiwaną przez to porównanie.
  skipped oznacza pominięcie sprawdzenia po wcześniejszej odmowie.
  Żaden z tych powodów nie wyklucza zwykłego wyboru danej akcji.
- no_ledger, no_ability, input, slot i limit wyjaśniają blokady oferty.
  ledger_limit, identity, no_value, duplicate, moving, low_value,
  bind, target i multiple dotyczą wyceny konkretnego celu.
  Przy wcześniejszym odrzuceniu zachowujemy powód z przedrostkiem
  rejected_, np. rejected_visibility_or_safety. unavailable oznacza
  niepotwierdzoną dostępność lub własność. repeat dotyczy limitu
  użyć tej zdolności przez tego żołnierza wobec tego celu.
- source rozróżnia opening, reply_pending i fresh_reply. Ostatnie
  oznaczenie wymaga potwierdzenia historii oraz kontekstu otwarcia.
  Przy reply_pending potwierdzenie mogło nie zostać sprawdzone, np.
  gdy wcześniej zabrakło drugiego celu dostępnego dla strzelca.

Raport tekstowy oraz decision_evidence.decisions[].fire_order w JSON
odróżniają offers od shots, wysłanego rozkazu i odpowiedzi. Odczyt
wymaga jednoznacznego wpisu v159 dla gracza i historii decyzji.
Zachowujemy limit kolejki i pierwszeństwo właściwego rozkazu. Brak
opcjonalnego wpisu nie przesądza o przyczynie pominięcia. Nie
uzupełniamy starszych sesji wnioskami z nowych testów. Szczegóły
dalszej blokady unpriced i wspólnego otwarcia pozostają poza #548.

## Kontrole i scenariusz do zbiorczego testu Windows WOTC

Testy test_fire_order_v138 korzystają z funkcji planisty, fragmentów
kontrolera, kolejki rejestratora oraz obu postaci raportu. Stan natywny,
podglądy, dostępne oferty i odpowiedź silnika zastępują dane kontrolne.
W próbach odpowiadających D15, D20 i D22 drugi żołnierz nadal wykonuje
odpowiednio strzał snajpera, przeładowanie i zwykły strzał. W ostatniej
próbie oferta strzału pozostaje widoczna jako skipped mimo zera wierszy.

1. Na wyznaczonym wspólnym SHA bez kodów włączyć Autoplay przy dwóch
   widocznych wrogach. Zachować zapis z dwoma żołnierzami z AP oraz
   dla porównania z trzema. Sprawdzić owner, history, actors i targets.
2. Przy przeładowaniu pierwszej jednostki i zwykłym strzale drugiej
   sprawdzić w raporcie oba ID i cele, powód blokady i rozkaz faktycznie
   przyjęty przez grę. Porównać z parą, w której strzela snajper.
3. Dla dwóch zwykłych strzelców z trzema powiązaniami sprawdzić obie
   kolejności, pojedynczy rozkaz i zmianę historii. Po trafieniu albo
   pudle porównać nową ocenę partnera z jego bieżącymi celami i AP.
   Sprawdzić oddzielnie brak celu, pauzę, OFF i odmowę gry. Nie zakładać,
   że wynik był znany w chwili pierwszego wyboru.
