# Tarcza i obrażenia przy pudle · #510

## Dowody i ograniczenia

W S8 Police Station H744 strzał reakcyjny odebrał 3 punkty tarczy i 5 HP.
W H751 pudło zabrało pozostałe 2 HP. Te wpisy wyznaczają przykłady
skutków. Nie ujawniają poziomu kolby ani pełnej tabeli rzutów. W S9 Gas
Station D14 trafienie było draśnięciem. Sam wynik nie mówi, ile HP
cel straciłby przy pudle. Poniższe parametry prób są syntetyczne.

## Kolejność w SDK WOTC

1. W `X2Ability_WeaponCommon.Add_StandardShot` efekt
   `X2Ability.WeaponUpgradeMissDamage` działa przy pudle, ignoruje bazę
   broni i dopuszcza ulepszenie ze znacznikiem `Miss`.
   `X2Effect_ApplyWeaponDamage.GetDamagePreview` pomija ten efekt.
2. `CalculateDamageAmount` sprawdza zgodność znacznika z
   `BonusDamage` zainstalowanego dodatku. Dla tej gałęzi nie wywołuje
   `GetDamageBonusAmount`. Nie dopisujemy więc samodzielnie premii
   `MISS_DAMAGE_EMPOWER_BONUS`. Przypisania w `X2Item_DefaultUpgrades`
   i `DefaultGameCore.ini` (1624–1626) dają odpowiednio 1, 2 i 3 punkty.
   Są to dane kontrolne. Źródłem wartości jest wyposażony egzemplarz.
3. `XComGameState_Unit.GetArmorMitigation` uwzględnia statystykę
   i dodatkowy pancerz z `X2AbilityArmorHitRolls.RollArmorMitigation`,
   po czym odejmuje zniszczony pancerz. Zero jest dolną granicą.
   `CalculateDamageAmount` odejmuje przebicie strzelca i składnika.
   Dla dodatnich obrażeń redukcja może wynieść najwyżej obrażenia minus 1.
4. `XComGameState_Unit.TakeDamage` (5799–5837) odtwarza wartość
   przed redukcją. Tarcza pochłania z niej tyle, ile może. Pozostałe
   obrażenia pancerz może pochłonąć w całości do ustalonej wcześniej
   granicy. Przy 3 obrażeniach, tarczy 1 i pancerzu 2 ubywa 1 tarczy
   i 0 HP. Ponowne wymuszenie jednego punktu utraty HP byłoby błędem.

## Próba Windows WOTC

Na tym samym zapisie Gas Station porównać dopuszczalne cele karabinu
i działa, także z tarczą oraz kolbą. W tej zmianie planista zachowuje
ścieżki v143 oraz powody `shield` i `miss_damage` dla właściwych
przypadków. Po przyszłej integracji trzeba porównać osobne prognozy
ubytku HP i tarczy z tabelą sprzed decyzji. Jedno pudło nie wystarczy
do sprawdzenia prawdopodobieństwa.
Scenariusz v142 wchodzi do [próby zbiorczej](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8074535794)
po zakończeniu wszystkich zadań.

## Granica obliczeń

`APX_BindMiss.ReadStock` odczytuje jeden efekt pudła z tej samej
zdolności i sprawdza aktualny egzemplarz broni. Rozpoznaje nazwy
zainstalowanych ulepszeń bez zapełniania pamięci podręcznej przedmiotu.
Po wyniku dodatnim brak dopasowania oznacza potwierdzony brak obrażeń
przy pudle. W razie odmowy nie wolno wstawiać zera. Powodem może być
nieznane ulepszenie, więcej niż jedno źródło, odporność, przekierowanie,
złożony efekt, dodatkowa amunicja lub zmiana stanu historii.
Wartość samego trafienia, dostępność akcji, efekty aktywne i odporność
na trafienie nadal wymagają osobnego sprawdzenia przez wywołującego.

`APX_RegenerationChoice.EstimateProtectedShot` wykorzystuje
[rozkład z #506](experiment-506-shot-outcomes.pl.md). Obsługuje zwykły
składnik trafienia podlegający tarczy i pancerzowi. Przekazany pancerz
jest już pomniejszony o przebicie strzelca. Przebicie broni dotyczy
tylko trafienia. Składnik pudła ma własne przebicie, pomijanie pancerza
i omijanie tarczy. Dostaje wyłącznie udział pudeł pozostały po
wspomaganiu. Nie dziedziczy rozrzutu, premii +1 ani krytyka broni.
Każdy wynik startuje z identycznym stanem celu. Średnie są bezwarunkowe.

| Dane kontrolne | Eliminacja | Ubytek HP | Ubytek tarczy |
| --- | ---: | ---: | ---: |
| H744, 7 HP, tarcza 3, pancerz 1, pewne 9 obrażeń | 0% | 5 | 3 |
| H751, 2 HP bez ochrony, pewne pudło za 2 lub 3 | 100% | 2 | 0 |
| D14, 2 HP bez ochrony, brak kolby | 28% | 0,56 | 0 |
| D14, 2 HP bez ochrony, pudło za 1 | 28% | 1,28 | 0 |
| D14, 2 HP bez ochrony, pudło za 2 | 100% | 2 | 0 |
| D14, 2 HP, tarcza 1, bez pancerza, pudło za 3 | 94% | 1,94 | 1 |

D14 zakłada tabelę 19/0/9/72 i rozkład 4–6 z mnożnikiem draśnięcia
0,5. W ostatnim wierszu dwie z trzech wartości draśnięcia zdejmują
tylko 1 HP po tarczy. W H751 ubytek jest ograniczony do ostatnich 2 HP.
Rachunek nie wyznacza prawdopodobieństw strzałów reakcyjnych.

## Integracja i testy

- Zwykła wycena w `APX_ShotOffers` nadal korzysta z bramek v143.
  Przy integracji trzeba rozdzielić sprawdzenie wyposażenia raz na akcję
  od odporności konkretnego celu, zachować `OrdinaryEffects`,
  `StableEffects` i kontrole stanu oraz zastąpić odmowy `shield`
  i `miss_damage` tylko dla rozpoznanych danych.
- `APX_BindMiss.QualifiedShare` zajmuje się progiem uwolnienia z Bind.
  Korzysta ze wspólnego wyszukiwania oraz `PostShieldDamage`, ale nadal
  może użyć minimalnej szkody. Uwolnienie i zabicie kontrolera mogą
  wystąpić w tym samym wariancie. Trzeba zachować pojedynczą premię.
- `APX_RepositionPlanner.ReadNominalMissDamage` i `MissDamageValue`
  dostarczają osobne przybliżenie dla ruchu. Nie wolno dodawać go
  do prognozy zawierającej już udział pudeł. Wycenę ruchu pozostawiono
  bez zmian. Punkty za zdjęcie samej tarczy wymagają osobnej decyzji.
- `tests/test_shield_miss_damage.py` sprawdza funkcje UC w adapterach
  oraz 87 nowych kombinacji przez niezależne zliczanie rozrzutu i +1,
  z progami dla wszystkich 100 rzutów celności. Korzysta z wcześniejszych
  testów konfiguracji TLE, pancerza i rozkładu bez tarczy. Testy SDK
  sprawdzają także domyślny efekt, fabryki i rozliczenie częściowej tarczy.
