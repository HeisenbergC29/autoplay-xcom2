# Ostatni punkt akcji a regeneracja celu · #396

## Próba porównawcza

Jednostka ma jeden standardowy punkt akcji. Dwa cele mają po 10/10 HP. Przy tej samej szansie zwykłego trafienia (85%) podgląd pokazuje odpowiednio 3 i 2 obrażenia po pancerzu. Bez regeneracji wygrywa pierwszy. W rewizji `94a107a` wygrywał też po dodaniu do niego aktywnego efektu odnawiającego 2 HP. Po poprawce wygrywa drugi. Usunięcie efektu przywraca poprzedni wybór.

## Podstawa w WOTC

- `X2Ability_Faceless.CreateFacelessInitAbility` nakłada na użytkownika `X2Effect_Regeneration` na początku tury gracza. Wartość z konfiguracji tej próby wynosi 2 HP. Planista czyta `HealAmount` z bieżącego efektu. Nazwa jednostki, zdolności i efektu nie decyduje o wycenie.
- `XComGameState_Effect.PostCreateInit` rejestruje zdarzenie początku tury. `X2Effect_Persistent.FullTurnComplete` i `OnEffectTicked` wiążą je z graczem źródłowym i wywołaniem właściwej funkcji. Wymagamy zgodnego źródła, celu, właściciela, aktywnego czasu trwania i pojedynczego standardowego efektu na przeciwniku.
- `X2Effect_Regeneration.RegenerationTicked` może ograniczyć kwotę pozostałym limitem. Gdy jednocześnie istnieją nazwa licznika i dodatni limit, zachowujemy dotychczasową ocenę (`tracked_limit`). Nie odczytujemy ukrytych liczników. Tak samo postępujemy przy niepewnym czasie, własnym kodzie efektu, kilku źródłach lub niepełnych odwołaniach.
- Zakładamy górną granicę `GetMaxStat(eStat_HP)`. Natywna zmiana statystyki, przyszłe przerwania i inne akcje przed początkiem kolejnej tury pozostają do sprawdzenia w grze.

## Jak obliczamy różnicę

Dla każdego z dwóch końców przedziału podglądu odejmujemy od obrażeń część przyjętą przez tarczę. Przy eliminacji celu korekta wynosi zero. Jeśli cel przeżywa, liczymy, ile może odzyskać po trafieniu i ile odzyskałby bez niego. Tylko różnica wpływa na ocenę.

| HP przed decyzją | Leczenie bez trafienia | Leczenie po trafieniu za 3 HP | Dodatkowe leczenie | Wartość strzału po korekcie |
|---|---:|---:|---:|---:|
| 10/10 | 0 | 2 | 2 | 15,20 |
| 9/10 | 1 | 2 | 1 | 22,68 |
| 8/10 | 2 | 2 | 0 | 30,16 |

Przy 10/10 HP wycena `ScoreDamage` spada z 28,80 o 1,70 oczekiwanego HP × 8 punktów. Stosujemy taką samą wagę obu końców jak w `ScoreDamage` i wyłącznie udział zwykłych trafień z `eHit_Success`. Nie zmieniamy wyceny pudła, draśnięcia, trafienia krytycznego ani premii za eliminację. Jest to oszacowanie jednego cyklu. Nie prognozujemy kolejnych ataków sojuszników ani wyniku losowania.

Korekta dotyczy zwykłego strzału do jednego celu za ostatni standardowy AP danego żołnierza. Obowiązuje także przy ocenie kosztu rezygnacji ze strzału na rzecz ruchu. Zachowujemy istniejące wymagania legalności, opłacalności i bezpieczeństwa ruchu. Pilny termin, ewakuacja albo wykrwawianie sojusznika wyłączają korektę. Bezpośrednia ocena ataku pomija ją również przy aktywnym marginesie cywilów.

W kontrolowanych próbach ze stałym ryzykiem Aid Protocol (22,72) i osobno Hunker Down (20,07) wygrywają z wynikiem 15,20. Gdy dostępna jest bezpieczniejsza pozycja, porównujemy jej wartość po uwzględnieniu utraconego strzału. Dla trafienia za 2 HP przy 10/10 HP w próbie ruch uzyskuje 17,60 wobec 8,40 za strzał. Niedozwolone pole lub zbyt mały spadek ryzyka pozostawia strzał. Ochrona i ruch nie dostają nowej premii.

## Odtworzenie i kontrola w grze

1. Uruchom `PYTHONPATH=tests python3 -m unittest test_regeneration_choice_v106`. Próby wykonują przetłumaczone metody i fragmenty kontrolera z kontrolowanym stanem silnika. Testy źródeł SDK i konfiguracji wymagają lokalnych ścieżek `APX_SDK_SOURCE_ROOT` oraz `APX_GAME_CONFIG_ROOT`.
2. Przy kolejnej zbiorczej próbie skompiluj mod dla WOTC. W Legacy Operations, Blast from the Past, w walce bez presji czasu porównaj decyzje żołnierza z jednym AP przy widocznym celu z regeneracją. Sprawdź najpierw cel z pełnym HP, potem ranny, możliwy do wyeliminowania i wariant bez legalnej obrony. Sprawdź pozostałych przy życiu sojuszników.
3. Przy aktywnym nagrywaniu znajdź `regeneration_choice` w raporcie (od `mission-report-v106`). Dla wybranej jednostki zapis dotyczy jednego rozpatrywanego strzału z najwyższą oceną bazową wśród prób z informacją o efekcie. `base` i `adjusted` są sprzed późniejszych premii. `gate` podaje podstawę lub ograniczenie. `expected_recovered_hp` to oczekiwane dodatkowe leczenie, a `winner_score` i `selected` opisują końcowy wybór. Przy `other_action` sprawdź identyfikatory zdolności i celu.
4. Porównaj z zapisem faktycznie przyjętej akcji i stanem celu na początku jego tury. Sam znacznik poprzedza wysłanie akcji. Brak znacznika nie przesądza o braku efektu. Zmiana historii w trakcie odczytu unieważnia wyliczenie. Wyłączenie nagrywania ma zachować ten sam wybór.
