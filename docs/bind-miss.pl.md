# Czy chybienie może uwolnić żołnierza z Bind

[Zadanie #374](https://github.com/HeisenbergC29/autoplay-xcom2/issues/374) · od `mission-report-v96` · [dotychczasowe warunki aktywnej więzi](experiment-169-bind-release-attack.pl.md) · [porównanie celów](target-alternative.pl.md)

Tak, jeśli skutek chybienia zada źródłu więzi wystarczające obrażenia po rozliczeniu tarczy i pancerza. Samo wystąpienie zdarzenia obrażeń nie gwarantuje uwolnienia. Przy pełnej absorpcji przez tarczę do progu trafia zero.

## Co wynika z dostarczonych danych

W konfiguracji `DefaultGameData_SoldierSkills.ini` próg wynosi 1. `DefaultGameCore.ini` przypisuje trzem poziomom ulepszenia odpowiednio 1, 2 i 3 obrażenia z tagiem `Miss`. W `TLE/Config/XComTQL.ini` oraz `TLE/Config/XComGameData_WeaponData.ini` występuje następująca progresja grenadiera w Blast from the Past.

| Misje | Szablon wyposażenia | Deklarowane obrażenia przy chybieniu |
|---|---|---|
| 1–2 | `TLE_Cannon_CV` | 1 |
| 3–4 | `TLE_Cannon_MG` | 2 |
| 5–7 | `TLE_Cannon_BM` | 3 |

`TLE/Classes/X2Item_TLE_Weapons.uc` przypisuje ulepszenia przy pozyskaniu przedmiotu, jeśli lista zainstalowanych ulepszeń jest pusta. Tabela opisuje domyślną konfigurację. Wybór w grze korzysta z aktualnego egzemplarza i jego właściciela, bez warunku na nazwę postaci, klasę żołnierza, numer misji czy nazwę ulepszenia.

## Droga od wyniku do uwolnienia w SDK WOTC

Poniższe klasy znajdują się w `XComGame/Classes`.

1. `X2Ability_WeaponCommon.Add_StandardShot` dodaje osobne efekty dla trafienia i chybienia. `X2Ability.DefaultWeaponUpgradeMissDamage` ignoruje obrażenia bazowe i dopuszcza ulepszenie o zgodnym tagu. `X2Ability.ApplyEffectsToTarget` sprawdza wynik przez natywną klasyfikację gry. `X2Effect_ApplyWeaponDamage.GetDamagePreview` pomija efekt działający wyłącznie przy chybieniu.
2. `X2Effect_ApplyWeaponDamage.CalculateDamageAmount` przyjmuje przedmiot ze zdolności. Osobne `SourceAmmo` ma pierwszeństwo. Dla zgodnego ulepszenia liczą się wartości `BonusDamage` na załadowanym szablonie. Funkcja prezentująca bonus w interfejsie nie jest tu źródłem dodatkowych obrażeń. Nazwy z egzemplarza odczytujemy przez `XComGameState_Item.GetMyWeaponUpgradeTemplateNames`, a szablony przez menedżer przedmiotów. Unikamy napełniania pamięci podręcznej egzemplarza oraz wywoływania funkcji ulepszeń.
3. Dla obsługiwanego przypadku minimalne obrażenia wynoszą `D = Damage - Spread`. Przy dodatnim D pancerz pochłania najwyżej `D - 1`. Przyjmujemy `M = min(D - 1, max(0, pancerz - przebicie))`, a następnie `max(0, D - tarcza - M)`. Uwzględniamy przebicie ulepszenia i bieżącą statystykę strzelca. Pominięcie pancerza lub tarczy musi wynikać z efektu chybienia. Przy D równym 1 sam pancerz pozostawia 1 obrażenie, a 1 punkt tarczy może je wchłonąć w całości.
4. `X2Effect_ApplyWeaponDamage.OnEffectAdded` prowadzi przez `XComGameState_Unit.TakeEffectDamage` do `TakeDamage`. Gra zapisuje w `LastEffectDamage` faktyczną wartość po tarczy i wywołuje `UnitTakeEffectDamage`. `X2Effect_Sustained.RegisterForEvents` rejestruje odbiorcę dla źródła więzi. Po zatwierdzeniu stanu `XComGameState_Effect.OnSourceUnitTookEffectDamage` sumuje obrażenia w pełnej turze i usuwa efekt przy osiągnięciu dodatniego `FragileAmount`. Równość wystarcza. Próg w kodzie moda pochodzi z bieżącej więzi.

## Ocena i jej ograniczenia

`APX_CombatPlanner.ScoreBindReleaseAttack` nadal wymaga potwierdzonego związania własnego żołnierza, właściwego źródła, zgodnego aktywnego efektu na ofierze oraz legalnego pojedynczego ataku. `APX_BindMiss` osobno rozpatruje rzeczywisty efekt chybienia. Sprawdza stan historii, właściciela i wyposażenie, warunki efektu, aktywne przekierowania, odporności, dodatkowe efekty oraz jednoznaczność deklaracji. Odrzuca m.in. nieznane ulepszenia, kilka źródeł tego samego tagu, niezależne źródło amunicji, dodatkowe skutki przy chybieniu z przedmiotu i nieobsługiwane efekty warunkowe. Nie uruchamia losowania ani obliczania przyszłego skutku w silniku.

`X2AbilityToHitCalc.FinalizeHitChance` zawiera draśnięcia w szansie trafienia. Dla spójnej tabeli dodajemy wyłącznie udział `eHit_Miss`, jeżeli minimalna wartość spełnia próg. Pełne trafienie i krytyk zachowują dotychczasowe ostrożne kryterium, w tym brak premii za trafienie przy aktywnej tarczy. Draśnięcie nie otrzymuje premii. Przy 60% pełnych trafień, 10% draśnięć i 30% kwalifikowanych chybień premia wynosi `40 × (60 + 30) / 100 = 36`. Dotychczas wynosiła 24. Obowiązuje jeden limit 40 punktów oceny planera. Szansa eliminacji, koszty, limit trafienia i reguły bezpieczeństwa pozostają bez zmian.

Pomijamy wcześniejsze obrażenia zgromadzone w prywatnym liczniku więzi. Nie przewidujemy zamiany wyniku przez dodatkowy efekt, niestandardowych modyfikatorów obrażeń ani dalszych zdarzeń w tej samej aktualizacji. Ocena jest oszacowaniem dla rozpoznanego mechanizmu. Nie potwierdza faktycznego uwolnienia.

## Dane do oceny decyzji

Dodatnie `bind_miss_pct` w `chosen` opisuje udział chybień uwzględnionych przy ocenianiu wybranego celu, w punktach procentowych. `alt_bind_miss_pct` dotyczy najlepszej legalnej alternatywy z #372. Brak pola może oznaczać brak kwalifikowanej premii lub brak wiarygodnego porównania. Wartość 30 oznacza wkład 12 punktów do oceny ataku przed dalszymi korektami. Rzeczywisty wynik należy powiązać z przyjęciem rozkazu, zdarzeniem trafienia lub chybienia, zmianą HP źródła oraz dalszym stanem więzi.

## Sprawdzenie

- `python -m unittest discover -s tests -p test_bind_miss_v96.py -v` wykonuje fragmenty UC przez adaptery, z kontrolowanymi odpowiedziami gry, aż do zapisu wybranej akcji i odczytu przez parser. Testy źródeł SDK i konfiguracji używają lokalnych danych wskazanych w CONTRIBUTING. Kontrole te nie uruchamiają silnika.
- Dla samej v96 bazą jest `0c0feb0f058218221bb9cb505c5bca3b616e7134` i HEAD [PR #375](https://github.com/HeisenbergC29/autoplay-xcom2/pull/375). W próbie łącznej użyć przypiętej paczki i znacznika z [#4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4). Kompilacja w Windows SDK WOTC i próba w grze pozostają do wykonania.
- W Legacy Operations → Blast from the Past → Gas Station, Commander, użyć zapisu z aktywnym Bind, widocznym źródłem i legalnym strzałem grenadiera. Sprawdzić wyposażenie, szansę trafienia i drugi cel. Po włączeniu autoplaya porównać obie oceny oraz pola dotyczące chybienia. Gdy nastąpi naturalne chybienie, sprawdzić spadek HP źródła i ustanie więzi. Przy kolejnym wyborze po uwolnieniu premia powinna zniknąć.
- Dla kontroli użyć dostępnego strzelca bez pasującego ulepszenia lub celu z pełną absorpcją. Nie oczekiwać premii za chybienie. Jeżeli nie wystąpi odpowiedni stan lub naturalne chybienie, ten wariant pozostaje niezweryfikowany.
