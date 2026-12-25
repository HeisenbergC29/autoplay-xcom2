# Tarcza i kolba przy wyborze celu · #512

## Zakres

Punktem wejścia jest bieżąca lista legalnych celów `StandardShot`.
Stosujemy [rachunek #510](experiment-510-shield-miss.pl.md) do
[porównania z #508](standard-shot-v143.pl.md). Dla każdego celu liczymy
oddzielnie oczekiwany ubytek tarczy, ubytek HP i prawdopodobieństwo
eliminacji. Każdy punkt stracony przez cel jest wart 8 punktów oceny.
Samo zdjęcie tarczy nie daje premii za zabicie przeciwnika.

## Tarcza ADVENT

W SDK WOTC `X2Ability_AdventShieldBearer` tworzy `EnergyShield` oraz
`EnergyShieldMk3`. Oba warianty korzystają z `CreateShieldedEffect`
dla źródła i sojuszników. Efekt `X2Effect_EnergyShield` dodaje
`eStat_ShieldHP`. W sprawdzonej konfiguracji gry
`DefaultGameData_SoldierSkills.ini` (322–324) początkowe wartości
wynoszą 3 i 5. Bieżące punkty tarczy pochodzą ze stanu jednostki.
Początkowa wartość służy wyłącznie do sprawdzenia spójności.

`XComGameState_Unit.TakeDamage` odejmuje pochłoniętą szkodę
i po wyczerpaniu tarczy zgłasza `ShieldsExpended`.
`X2Effect_EnergyShield.RegisterForEvents` wiąże zdarzenie z
`XComGameState_Effect.OnShieldsExpended`, które usuwa aktywny efekt.
Efekt ma też ograniczony czas, obserwuje koniec tury gracza i ustaje
po śmierci źródła. Nie przewidujemy przyszłej tury ani utraty innych
tarcz po zabiciu ich źródła. Wpis H744 nie identyfikuje typu tarczy.

## Decyzja i zapis v144

`BeginStandard` sprawdza aktualny egzemplarz broni i jego ulepszenia
raz na akcję. Odczyt stanu celu, odporności i obrony odbywa się osobno
dla każdego miejsca na liście. Ocena kandydata i zapis decyzji korzystają
z tych samych danych do czasu zmiany historii, broni lub listy.
Składnik pudła otrzymuje wyłącznie udział pudeł pozostały po wspomaganiu
celności. Przy Bind ten sam potwierdzony składnik może uzasadnić uwolnienie.
Premię przyznajemy raz za łączny udział rozłącznych wyników. Zachowujemy
ostrożny próg pełnego trafienia oraz wyłączenie draśnięć z tej premii.

| Nowe pola obok pól v143 | Znaczenie |
|---|---|
| `shot_shield`, `shot_shield_loss` | Bieżące punkty tarczy i ich oczekiwany ubytek. Pole `shot_loss` nadal dotyczy samych HP. |
| `shot_stock`, `shot_miss_damage` | Nazwa zainstalowanego dodatku i jego surowe obrażenia przy pudle. Znak `-` z zerami oznacza potwierdzony brak składnika. |
| `shot_miss_pierce`, `shot_miss_ignore_armor`, `shot_miss_bypass_shields` | Przebicie składnika pudła oraz flagi pomijania pancerza i tarczy. Przebicie strzelca pozostaje w `shot_pierce`. |

Drugi cel ma przedrostek `alt_shot_`. Tylko `priced` potwierdza prognozę.
Przykładowo `miss_effect` oznacza odmowę wyceny pudła dla danego celu.
Nie traci się przez to prawidłowej wyceny drugiego celu. Przy brakującym
polu lub sprzecznych danych tej samej broni analizator pomija porównanie.
Odczyt wcześniejszych rewizji pozostaje bez zmian. Reakcje, serie, osobny
plan pary, geometria ruchu i punktacja misji pozostają poza zakresem.

## Przypadki kontrolne

* W syntetycznym wariancie D14 strzał za 4–6 z szansą 28%, w tym
  9 punktów procentowych draśnięcia, przeciw 2 HP bez ochrony daje
  28% szansy dobicia. Kolba za 1 podnosi oczekiwaną stratę HP z 0,56
  do 1,28. Kolba za 2 daje 100% szansy dobicia i zmienia wybór celu
  względem konkurencyjnego strzału o celności 65% w 3 HP i 1 tarczę.
  Nie znamy pełnej tabeli historycznego strzału z D14.
* Przy 3 obrażeniach, 1 tarczy i 2 pancerza znika tylko tarcza.
  Wartość samych strat wynosi 8. Pancerz może pochłonąć całą resztę.
* Przy 50% celności, w tym 10 punktach procentowych draśnięcia,
  i wspomaganiu do 65% pozostaje 35% pudeł. Gdy próg Bind osiąga
  zarówno pełne trafienie, jak i kolba, premia wynosi 40 × 0,90 = 36.

## Próba zbiorcza Windows WOTC

Po wykonaniu wszystkich zadań na jednym końcowym SHA porównać w Gas
Station dwa legalne cele tego samego strzału, w tym przeciwnika z 2 HP.
Sprawdzić broń z kolbą i bez kolby, działanie Bind oraz wybór z włączonym
i wyłączonym nagrywaniem na tym samym stanie. W misji z tarczownikiem
sprawdzić pełną, częściową i wyczerpaną tarczę dla standardowego strzału.
Zapisać stan przed rozkazem, faktycznie wybrany cel, alternatywę i wynik.
Pojedynczy wynik nie potwierdza prognozowanej częstości. Historyczne
strzały reakcyjne H744 i H751 pozostają przykładami rozmiaru strat.
