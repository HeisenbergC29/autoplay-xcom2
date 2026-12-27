# Ocena odbiorców Aid Protocol przed rozkazem (#536)

## Kolejność zdarzeń w Gas Station

W S9 paczka Q3676 z historii H1274 obejmowała ofertę 63992 dla specjalisty 63468 i grenadiera 63486. W D42 ochronę grenadiera oceniono na 52,80. Strzał grenadiera do Vipera otrzymał 61,82, a wybrany ruch 62,00. W D43 ochronę oceniono na 34,5390, a ruch na 38,9265.

Decyzja D44 zapadła przy H1286. Specjalista wybrał Overwatch za 5. Gra zatwierdziła go w H1287. W H1313 strzał reakcyjny chybił, w H1317 Viper przyciągnął grenadiera, a w H1320 go związał. Q3878 z kodem braku AP należy do H1354. Q3925 z jednym celem dotyczy H1405. Żaden z tych późniejszych wpisów nie wyjaśnia wcześniejszego wyboru.

## Co wycenia planista

X2Ability_SpecialistAbilitySet.AidProtocol w SDK WOTC dopuszcza samego wykonawcę, pobiera jeden punkt i wyklucza między innymi aktywną ochronę. Właściwa oferta pochodzi z bieżącej pamięci reguł gry. BestSupportTarget porównuje dostępne pozycje, rozstrzyga remis według ID i przekazuje jednego odbiorcę do wyceny zachowanego ataku. [AidTiming](experiment-494-aid-choice.pl.md) może później zmienić kolejność lub odbiorcę, gdy ochrona wygrała pierwszy wybór drużyny.

Przy 2/5 HP, jednym zagrożeniu uwzględniającym obronę i bez dodatków ScoreAidDefense odrzuca 5,9999, a dla 6,0000 daje 32,80. Dla 10,3475 daje 34,5390. Zbieżność z D43 nie dowodzi rzeczywistej wartości ryzyka. Prognoza ruchu i wycena ochrony mogą użyć innych danych.

## Jak czytać v153

Każdy specjalista z rozpoznanym Aid Protocol otrzymuje własny zapis w ramach jednej decyzji. Odczyt jest opcjonalny. Klucz tworzą sesja, numer decyzji, historia sprzed rozkazu, gracz, jednostka, ID zdolności oraz indeks i ID odbiorcy. Bez aktualnej oferty nie można rozstrzygać o przyczynie rezygnacji z ochrony na podstawie późniejszej tury.

1. `aid_offer` pochodzi z bieżącego skanu akcji. Przechowuje kod gry, stan wejścia gracza i swobodnego celowania oraz liczbę celów. `cache_missing` oznacza brak odczytu pamięci, `offer_missing` brak danej zdolności w bieżącym zestawie, `unavailable` niespełniony warunek działania, a `no_targets` dostępną akcję z pustą listą. `unexamined` wskazuje ofertę bez wyceny. Brak całego wpisu pozostawia stan nieznany.
2. Przy `scored` zachowujemy natywną kolejność. Powody wczesnego odrzucenia obejmują m.in. nieodnaleziony obiekt, nieprzytomność lub inną niezdolność, obcy cel i aktywny efekt. Te wpisy nie otrzymują zastępczych statystyk. Dla pozostałych podajemy HP, liczbę zagrożeń przekazaną do ScoreAidDefense, zwykłe i zastosowane ryzyko, premię, ID przyciągnięcia i ewentualnego Bind oraz ocenę ochrony z premią. Pole `uncertain` sygnalizuje niepełne rozpoznanie kontaktów. `no_threat` oznacza zero zagrożeń w wycenie. Nie przesądza o bezpieczeństwie pola.
3. Potwierdzony składnik kontroli podnosi zastosowane ryzyko do co najmniej 6. Przy zwykłym ryzyku 0, pełnym HP i obronie +30 próba z możliwym Bind daje 18,4 za ochronę i 10,8 dodatku, łącznie 29,2. Bez odczytu przyciągnięcia analizator pozostawia wartość obrony nieznaną. Odróżnia `below_threshold` od niższej dodatniej oceny `lower_score`. Przy jednakowym wydruku punktów `same_displayed_score` zachowuje rzeczywistą decyzję planisty. Sam wydruk może ukryć różnicę po zaokrągleniu.
4. `winner` oznacza najlepszego odbiorcę, a `local` wstępny wybór akcji wykonawcy. Prognozę jednego zachowanego ataku zapisujemy tylko dla zwycięskiego odbiorcy. Wartość 0 oznacza brak doliczonego ataku. `aid_timing` może następnie pozostawić wybór, zaproponować wcześniejszy ruch albo przekierować ochronę. `aid_plan` zawiera końcowy plan drużyny sprzed wysłania. `chosen` opisuje odpowiedź na rozkaz, a powiązany wynik wymaga odrębnego potwierdzenia. Plan zachowanego ataku nie powoduje jego wykonania.
5. Analizator udostępnia te dane w `decision_evidence.decisions[].aid_review` i w tekście. Łączy odroczone wpisy również po odpowiedzi gry. Odrzuca sprzeczne nagłówki, powtórzone fragmenty, niepasujące identyfikatory, inny stan historii i błędne wyceny. W starszych wersjach nie rekonstruuje ocen.

## Granice odczytu

Rejestrator korzysta z istniejących danych o ryzyku i koszcie kolejnej akcji. Nie powtarza szukania dróg, prognoz ani testów ataku. Zapisuje najwyżej 16 celów w czterech fragmentach po cztery pozycje. Powyżej tej liczby oznacza ofertę jako `limited`, a planista nadal przegląda wszystkie cele. Zmiana historii, jednostki lub właściciela podczas oceny daje `interrupted`. Wielokrotna oferta jest `ambiguous`. Przy utracie całego fragmentu `incomplete` nie pokazuje częściowego rankingu. Obowiązuje wspólny limit 18 odroczonych wpisów na decyzję, pierwszeństwo rozkazu i rezerwa ostatniego miejsca. Przy wyczerpaniu limitu może zabraknąć całego zapisu.

## Zbiorcza próba Windows WOTC i gry po wszystkich zadaniach

Po zbudowaniu pakietu sprawdzić w jednej serii rozgrywek sytuację analogiczną do D42–44. Specjalista może osłonić siebie i rannego żołnierza, który może też strzelić lub ruszyć się w stronę osłony. Odnotować legalne opcje przed i po ruchu oraz aktualną pozycję Vipera. Porównać obie pozycje oferty z rzeczywistymi HP i aktywnymi efektami. Sprawdzić decyzje zakończone ruchem, ochroną albo Overwatch, w tym brak AP lub aktywną ochronę, jeśli wystąpią. Dopasować wyłącznie dowody z tej samej decyzji, rozróżnić przekierowanie i odrzucenie rozkazu od jego skutku. Po każdej akcji porównać nową ocenę z aktualnym stanem. Sprawdzić, że tylko jednostki gracza otrzymują legalne rozkazy, wrogami nadal steruje gra i wyłączenie rejestracji nie zmienia decyzji przy tym samym stanie.
