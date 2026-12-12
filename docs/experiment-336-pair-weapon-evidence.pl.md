# Odczyt broni pary przed kontaktem

[Zadanie #336](https://github.com/HeisenbergC29/autoplay-xcom2/issues/336) rozwija
[wyszukiwanie pary niezależnej od wykonawcy otwarcia](experiment-321-poison-pair-before-contact.pl.md).
W zapisie `chosen` dla ruchu misyjnego pole `short_partner_gate` podaje wspólny
wynik poszukiwania. Może on dotyczyć kilku par. Szczegóły sprawdzenia broni
trafiają do tego samego `route_contact_assessment`.

## Wybór spośród kilku par od v88

W [#358](https://github.com/HeisenbergC29/autoplay-xcom2/issues/358)
planer sprawdza sojuszników według rosnących identyfikatorów. Rozpatruje
pary, które jeden obszar może objąć zarówno teraz, jak i po planowanym
otwarciu. Szersze oszacowanie po ruchu przeciwnika nadal wymaga braku
wspólnej pary w bieżącym zasięgu. Odczyt akcji na polu początkowym jest
wspólny dla obu ról w danym przebiegu, również przy niepełnych danych.

Strzelec musi mieć potwierdzoną opcję traconą po ruchu. Kandydat do ruchu
musi mieć możliwość zachowania akcji. Potwierdzona utrata lub nierozstrzygnięta
reakcja stacjonarna z powodu limitu odczytu wyklucza go z ruchu.

Każdy kandydat otrzymuje całkowitą część ilorazu pozostałych próbek
i liczby oczekujących kandydatów. Planer sprawdza maksymalnie 48 próbek
łącznie. Przy dwóch dużych listach pól daje to po 24 próbki. Gdy pierwszy
ma tylko jedno pole, dla drugiego pozostaje 47. Ten sam kandydat z kilkoma
strzelcami korzysta z jednej listy pól.

Po uwzględnieniu kosztu, widoczności pola, zagrożeń, wsparcia i minimalnego
zysku pozycyjnego wygrywa największy spadek liczby zagrożonych par w całym
oddziale. Wliczamy też pary utworzone przez ten ruch. Remis rozstrzyga
wyższy zysk pozycyjny, następnie niższy identyfikator poruszanej jednostki
i współrzędne pola w kolejności X, Y, Z. Jeśli pole rozdziela kilka par
tego samego kandydata, zapis wskazuje strzelca z najniższym identyfikatorem
spośród rzeczywiście rozdzielonych par.

Przykład syntetyczny

```text
short_pair_movers=2 short_pair_pick=s13.m12 short_pair_reduction=1 short_pair_gain=12.0
```

Dwóch sojuszników spełniało warunki wstępne. Do weryfikacji trasy wybrano
ruch 12 przy zachowaniu pozycji 13. Liczba par zmalałaby o jedną, a lokalny
zysk pozycyjny wyniósł 12. Pole `short_partner_endpoints_checked` liczy
próbki wszystkich badanych kandydatów, również odrzucone. Brak odczytu
listy pól może pozostawić ten licznik bez wartości.

Planer buduje tylko jedną trasę. Jeżeli nie przejdzie kontroli trasy,
akcji na końcu lub porównania z otwarciem, `short_pair_pick` pozostaje
w zapisie razem z powodem odrzucenia w `short_partner_gate`. Ostateczną
decyzję podaje `chosen`. Próbkowanie może pominąć użyteczne pole.

### Próba w Windows WOTC dla #358

Przy braku presji czasu przygotuj strzelca i dwóch możliwych partnerów.
Pierwszy według ID ma wyłącznie pola w obszarze wspólnego zagrożenia
lub odrzucone z powodu ryzyka. Drugi może krótkim ruchem rozdzielić
parę i zachować linię strzału. Sprawdź w raporcie wybór drugiego partnera,
stan AP strzelca i wynik końcowej oceny. Powtórz z przesłoniętą linią
na końcu drogi. Przy aktywnym terminie misji sprawdź pominięcie tej próby.

## Zmiana od v87

[#356](https://github.com/HeisenbergC29/autoplay-xcom2/issues/356) rozdziela
długość listy referencji `Soldier.Abilities` i liczbę akcji w
`Cache.AvailableActions`. Obie mogą obejmować wpisy obsługiwane przez grę.
W raporcie gotowe akcje wejściowe rozpoznajemy po `input=True` i
`code=AA_Success` w ostatnim stanie danej jednostki. Konkretny cel, pole
i trasę nadal trzeba sprawdzić. Nie sumujemy kolejnych stanów tej samej osoby.

Bezpośredni strzał korzysta z pamięci akcji. Wyszukanie strzału reakcyjnego
zaczyna się dopiero po rozpoznaniu rezerwacji punktu. Dla jednej takiej
rezerwacji planer sprawdza najwyżej 64 referencje, wliczając brakujące
obiekty. Wpis 64 może jeszcze potwierdzić reakcję. Gdy przegląd jest
niepełny, a reakcja mogłaby wymagać pozostania w miejscu, sama dostępność
innego strzału po ruchu nie wystarcza do wybrania tego żołnierza do ruchu.

Przykłady syntetyczne dla długich list

| Fragment odczytu | Znaczenie |
|---|---|
| `lost.refs85.cache1` | Potwierdzono akcję traconą po ruchu. Jednostka ma 85 referencji i jedną akcję w pamięci. |
| `retained.reaction_limit_lost.refs65.cache2` | Potwierdzono akcję zachowaną, ale nadal istnieje ryzyko utraty innej opcji stacjonarnej. |
| `reaction_limit_retained`, `reaction_limit_both` | Nie rozstrzygnięto reakcji mieszczącej się w AP po ruchu lub obu rodzajów reakcji. |
| `action_limit.refs80.cache65` | Pamięć przekracza oddzielny limit 64 akcji. Analiza tej jednostki pozostaje niepełna. |

Przy próbie Windows sprawdź `short_weapon_pairs` oraz po wyborze trasy
`short_weapon_endpoint`. Długa lista referencji nie powinna sama kończyć
oceny przed sprawdzeniem akcji podstawowej. Przy braku potwierdzonej linii,
braku AP lub odrzuconej ścieżce zachowaj powód odrzucenia. Raporty v79–v86
mogą nadal zawierać historyczny wpis `ability_limit`.

## Jak czytać wynik od v79

Przykład syntetyczny z jednym strzelcem i dwoma kandydatami do ruchu

```text
short_weapon_pairs=s13.lost/m11.no_supported_option,s13.lost/m12.retained short_weapon_endpoint=m12.retained
```

`s13` oznacza własnego żołnierza, który miałby pozostać w miejscu.
`m11` i `m12` to kolejni kandydaci do ruchu. Strzelec 13 straciłby
po ruchu potwierdzoną opcję broni. U pierwszego partnera brakowało
obsługiwanej akcji możliwej po ruchu. Drugi miał taką akcję i potwierdzoną
linię zarówno w miejscu, jak i na badanym końcu trasy. Wynik wyboru trasy
podaje osobno `short_partner_gate`.

| Odczyt | Znaczenie |
|---|---|
| `weapon_missing`, `range_unsupported` | Brak broni głównej lub jej szablonu, albo wartość zasięgu 0 lub poniżej −1 |
| `rules_missing`, `cache_unavailable` | Brak reguł taktycznych albo nieudany odczyt akcji jednostki |
| `ability_limit`, `action_limit` | W v79–v86 ponad 64 referencje zdolności albo ponad 64 wpisy akcji |
| `blue_cost_unconfirmed`, `no_ap_after_blue` | Nie udało się rozliczyć ruchu albo po rozliczeniu zabrakło AP |
| `los_budget` | Wyczerpano wspólny limit sprawdzeń widoczności, również przy ostatniej próbie |
| `unchecked` | Ocena strzelca zakończyła sprawdzanie tej pary przed odczytem broni partnera |
| `no_supported_option` | Żadna akcja broni głównej nie dotarła do testu linii. Dotyczy też poprawnie odczytanej pustej listy |
| `lost`, `retained`, `lost_and_retained` | Potwierdzono opcję utraconą po ruchu, zachowaną albo obie |
| `lost_lane_unconfirmed`, `lane_unconfirmed`, `both_lanes_unconfirmed` | Nie potwierdzono linii dla opcji traconej, zachowanej albo obu |
| `lost_retained_unclear`, `retained_lost_unclear` | Pierwsza wymieniona opcja ma potwierdzoną linię, druga pozostaje niepewna |

Lista obejmuje rzeczywiste odczyty po wstępnej kwalifikacji ruchu.
Gdy przekroczy 256 znaków, kolejne wpisy zastępują ostatni, a `...`
oznacza pominięty fragment. Brak `short_weapon_endpoint` oznacza, że
nie doszło do kontroli broni na końcu trasy. Pole `short_weapon_pairs`
pozostaje dostępne również przy odrzuceniu próby i wyborze zwykłego otwarcia.

## Wybór partnera

Gra udostępnia listę przez `X2TacticalGameRuleset.GetGameRulesCache_Unit`.
Koszt ruchu wylicza `APX_MissionPlanner.ActionPointsAfterBlueMove` na kopii AP.
Jeżeli żaden obsługiwany strzał ani reakcja nie mieści się w pozostałych AP,
ten sam odczyt na końcu drogi nie może potwierdzić zachowania akcji.
Planer może więc sprawdzić kolejnego partnera przed wyznaczeniem trasy.
Wynik `partner_post_blue_option_not_observed` sygnalizuje taki brak opcji.
Brak linii w miejscu pozwala nadal szukać lepszego pola. Obowiązuje jedna
próba trasy i ponowne potwierdzenie linii na jej końcu. Dostępność akcji
spoza obsługiwanego zestawu pozostaje otwarta.

## Próba Windows WOTC

1. Na początku misji bez pilnego celu ustaw dwóch sojuszników w zasięgu
   wspólnej chmury. Zachowaj po dwa AP u obu. Przygotuj strzelca z akcją za
   dwa AP i partnera z akcją za jeden AP. Otwierający może być trzecią osobą.
2. Przy propozycji ruchu otwierającego kontakt sprawdź kolejność badania
   par. Powiąż identyfikatory z własnymi żołnierzami i sprawdź, czy
   stacjonarny strzelec zachowuje AP po wybraniu ruchu partnera.
3. Porównaj sytuację z linią strzału na końcu ruchu i z przesłoniętą linią.
   Gdy propozycja odpada, odczytaj etap odrzucenia oraz dostępne dane
   o broni w zapisie wybranego ruchu. Ustal oddzielnie, czy gra udostępniła
   faktyczny strzał lub reakcję po ruchu.
4. Sprawdź wspólny budżet widoczności i wynik ponownej oceny trasy.
   Brak danych nie potwierdza ani bezpiecznej drogi, ani nieuchronności zatrucia.
