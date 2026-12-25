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

## Próba zbiorcza Windows WOTC

Po wykonaniu wszystkich zadań na jednym końcowym SHA porównać w Gas
Station dwa legalne cele tego samego strzału, w tym przeciwnika z 2 HP.
Sprawdzić broń z kolbą i bez kolby, działanie Bind oraz wybór z włączonym
i wyłączonym nagrywaniem na tym samym stanie. W misji z tarczownikiem
sprawdzić pełną, częściową i wyczerpaną tarczę dla standardowego strzału.
Zapisać stan przed rozkazem, faktycznie wybrany cel, alternatywę i wynik.
Pojedynczy wynik nie potwierdza prognozowanej częstości. Historyczne
strzały reakcyjne H744 i H751 pozostają przykładami rozmiaru strat.
