# Odczyt broni pary przed kontaktem

[Zadanie #336](https://github.com/HeisenbergC29/autoplay-xcom2/issues/336) rozwija
[wyszukiwanie pary niezależnej od wykonawcy otwarcia](experiment-321-poison-pair-before-contact.pl.md).
W zapisie `chosen` dla ruchu misyjnego pole `short_partner_gate` podaje wspólny
wynik poszukiwania. Może on dotyczyć kilku par. Szczegóły sprawdzenia broni
trafiają do tego samego `route_contact_assessment`.

## Rozproszenie grupy przy remisie od v105

W [#394](https://github.com/HeisenbergC29/autoplay-xcom2/issues/394) porównujemy
dwie już sprawdzone drogi przed pierwszym kontaktem. Obie muszą ograniczać
zagrożenie i wygrywać ze zwykłym otwarciem. Jeżeli po każdym ruchu pozostaje
tyle samo zagrożonych par i są co najmniej trzy, sprawdzamy, ile osób może
jednocześnie objąć jeden obszar. Wybieramy mniejszą z tych wartości.
Do samego porównania wystarcza geometria, nawet gdy strzelec nie ma
potwierdzonej linii wsparcia. Przy równym wyniku nadal sprawdzamy możliwość
zachowania akcji stacjonarnej zgodnie z [#392](https://github.com/HeisenbergC29/autoplay-xcom2/issues/392).

Przykład z testu kontrolera dla promienia 4 m. Po pierwszym ruchu żołnierze
staliby na jednej linii w odległościach 0, 4,5, 7,5 i 16,5 m od początku.
Pierwsze trzy osoby mieściłyby się w jednym obszarze. Po drugim ruchu
odległości wyniosłyby 0, 4,5, 9 i 13,5 m. Nadal istnieją trzy zagrożone
pary, lecz wspólny obszar obejmie najwyżej dwie osoby. Fragment `chosen`

```text
pairs_current=4 pairs_opening=4 pairs_prepared=3
field_first_unit=12 field_alternate_unit=13
field_peak_first=3 field_peak_alternate=2 field_choice=alternate
```

`field_first_unit` i `field_alternate_unit` identyfikują kandydatów do
ruchu. `field_peak_first` i `field_peak_alternate` opisują cały oddział
po każdym z dwóch możliwych ruchów. `first` lub `alternate` wskazuje
korzystniejszą geometrię. Przy `equal` trzeba sprawdzić dalszą ocenę akcji
i wykonawcę w `chosen`. `unknown_sources`, `center_limit` i `unknown_geometry`
oznaczają odpowiednio niepełne dane o źródłach, przekroczenie limitu
lub niepewny wynik. Wtedy pozostaje pierwszy zakwalifikowany ruch.
Brak tych pól oznacza, że porównanie maksymalnej liczby osób nie zaszło.

Dla każdego rozpoznanego efektu osobno szukamy wspólnego środka na tym
samym poziomie. Najbliższy przeciwnikowi punkt części wspólnej kół może
być jego rzutem na płaszczyznę, najbliższym punktem jednego koła albo
przecięciem dwóch okręgów. Zasięg sprawdzamy w trzech wymiarach. Jedno
ustawienie dopuszcza do 512 kandydatów na środek, licząc kwadrat liczby
żołnierzy razy liczbę efektów. Przy zaokrągleniu można jeszcze raz sprawdzić
punkt przesunięty do wnętrza. Margines 1 mm służy wyłącznie do wykrywania
niepewności. Nie zwiększa potwierdzonego zasięgu ani promienia.

Podstawą są właściwości zainstalowanego efektu i pozycje w bieżącym stanie
gry. To oszacowanie geometryczne. SDK WOTC w `X2TargetingMethod_Grenade`
i `X2Effect_ApplyPoisonToWorld.AddEffectToTiles` uwzględnia też dopasowanie
do pól i widoczność. Prognoza nie przesądza o użyciu zdolności ani trafieniu.
Pozostają aktualne ograniczenia czasu misji, bezpieczeństwa trasy i AP.
Osobna próba wyznaczenia krótkiej trasy oraz wyjście z aktywnej chmury
zachowują dotychczasowe zasady.

### Próba w Windows WOTC dla #394

W Legacy Operations, Blast from the Past, na Gas Station przed pierwszym
kontaktem i bez presji czasu przygotuj cztery jednostki oraz dwa bezpieczne
niebieskie ruchy rozdzielające taką samą liczbę par w zasięgu trucizny.
Jeden ruch ma pozostawiać wspólną trójkę, drugi tylko osobne pary.
Przy przesłoniętej linii snajpera sprawdź w `chosen` wybór ruchu z mniejszym
`field_peak` i jego rzeczywistego wykonawcę. Powtórz z równą ochroną
i dostępną reakcją traconą po ruchu. Sprawdź `primary_weapon_pair`,
`primary_action_preserved` oraz AP snajpera. Przy braku bezpiecznej drogi
porównanie nie powinno wymusić ruchu. Dokładne układy kontrolne odtwarza
`tests/test_preparation_triple_v105.py`.

## Reakcje powiązane z wyposażeniem od v104

W [#392](https://github.com/HeisenbergC29/autoplay-xcom2/issues/392) zmienił się
odczyt używany przed kontaktem. `Soldier.Abilities` zawiera również odwołania do
zdolności biernych i pomocniczych. W SDK WOTC `UpdateAndAddUnitAbilities` dodaje
do pamięci także akcje bez `bInputTriggered`. Długa lista może więc zawierać
tylko jedną gotową akcję gracza.

Po rozpoznaniu dostępnej akcji rezerwującej punkt planer sprawdza powiązanie
z wyposażonym przedmiotem. Przy 65–512 referencjach najpierw używa
`XComGameState_Unit.FindAbility` z identyfikatorem tego przedmiotu.
Klucze pochodzą z `AdditionalAbilities` akcji oraz `Abilities` przedmiotu.
Tak w SDK połączone są m.in. Long Watch i Long Watch Shot. Nazwa służy
do wyszukania wpisu. O użyteczności decydują obecność u tego żołnierza,
właściciel, źródło, rodzaj i koszt rezerwy, zdarzenie ruchu oraz właściwości
strzału. Zmiana stanu gry lub wyposażenia unieważnia odczyt.

W jednym odczycie planer sprawdza do 16 pozycji każdej listy kluczy i wykonuje
łącznie do 16 różnych zapytań o reakcje. Jeśli nie znajdzie zgodnej reakcji,
może jeszcze sprawdzić pierwsze 64 referencje. Przy 64 lub mniej oraz powyżej
512 referencji stosuje tylko ten przegląd. Brak wyniku przy niepełnym
przeglądzie pozostaje nierozstrzygnięty. Pamięć do 512 wpisów ma osobny
limit 64 kwalifikujących się akcji wejściowych przed usunięciem powtórzeń.
Wliczamy akcje bez swobodnego celowania z kodem `AA_Success` lub
`AA_NoTargets`. Rezerwacja punktu wymaga `AA_Success`.

W zwykłym porównaniu równorzędnych dróg zapis `primary_weapon_pair` wskazuje
kolejno żołnierza, który miałby zostać na miejscu, i kandydata do ruchu.
W krótkiej próbie nadal służą do tego `short_weapon_pairs` i po wybraniu
trasy `short_weapon_endpoint`. Przykład syntetyczny z testu kontrolera

```text
primary_weapon_pair=s12.lost.refs65.cache65.input1.ready1.check1.prefix0.find1.los1/m13.retained
```

| Pole | Co zmierzono |
|---|---|
| `refs`, `cache` | Liczbę referencji żołnierza i liczbę wszystkich wierszy w pamięci gry. |
| `input`, `ready` | Liczbę wierszy wejściowych i podzbiór z `AA_Success`, w tym swobodne celowanie. |
| `check` | Ile kwalifikujących się kombinacji identyfikatora i kodu faktycznie sprawdzono. |
| `prefix`, `find` | Ile pozycji z początku listy przejrzano i ile razy wywołano wyszukanie reakcji po kluczu. |
| `los` | Liczbę wykonanych sprawdzeń widoczności. |

Tu ruch pozbawiłby żołnierza 12 potwierdzonej opcji. Żołnierz 13 zachowuje
swoją. `lost_lane_unconfirmed` oznacza niepotwierdzoną linię z miejsca,
`lane_unconfirmed` dotyczy linii sprawdzanej dla opcji mieszczącej się
w pozostałych AP. `reaction_unverified` i `reaction_limit_*` sygnalizują
brak potwierdzenia reakcji. `los_budget`, `action_limit` i `cache_limit`
oznaczają wyczerpanie odpowiedniego limitu. `input_unknown` oznacza pominięcie
liczenia akcji wejściowych. `unchecked` oznacza pominięcie drugiego odczytu.
Potwierdzona linia w bieżącym stanie nie gwarantuje wyzwolenia reakcji.

### Próba w Windows WOTC dla #392

W Legacy Operations, Blast from the Past, przed kontaktem bez presji czasu
porównaj dwie bezpieczne drogi rozdzielające tę samą parę zagrożoną trucizną.
Przygotuj snajpera z dostępnym Long Watch, widoczną linią i dwiema akcjami
oraz partnera, który po niebieskim ruchu zachowa użyteczną akcję. Sprawdź
w `chosen` rozpoznany koszt, `primary_weapon_pair` i decyzję o ruchu partnera.
Porównaj z ustawieniem bez widoczności lub z akcją dostępną po ruchu.
Jeśli zapis zawiera ponad 64 referencje, sprawdź liczbę akcji wejściowych
i zakres wyszukania. Samo `refs65` nie określa pozycji reakcji. Dokładną
zamianę pozycji 64 i 65 odtwarza test kontrolera w `test_precontact_poison.py`.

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

## Historyczne limity w wersjach v87–v103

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
