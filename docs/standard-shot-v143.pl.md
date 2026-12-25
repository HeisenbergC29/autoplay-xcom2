# StandardShot w porównaniu celów · #508

## Zakres

Punktem wejścia jest bieżąca lista akcji i celów gracza w
`APX_CombatPlanner.ChooseAction`. Dla jednego StandardShot można raz
sprawdzić strzelca, wyposażenie, trudność i licznik pudeł. Każdy legalny
cel ma własną tabelę oraz podgląd odczytane przez `ScoreAttack`.
Porównanie korzysta z tych samych danych także przy wyłączonym nagrywaniu.
Prognozowanie ruchu, koszt rezygnacji ze strzału oraz osobny plan dwóch
strzelców zachowują swoje reguły.

W SDK WOTC `X2AbilityArmorHitRolls.RollArmorMitigation` sumuje statystykę
oraz aktywne efekty dodatkowego pancerza bez losowania. Jednostka odejmuje
utracony pancerz w `XComGameState_Unit.GetArmorMitigation`. W prostym
przypadku bez dodatkowych efektów można użyć wartości
`GetArmorMitigationForUnitFlag` i uwzględnić przebicie raz.
Mnożnik draśnięcia pochodzi z `X2Effect_ApplyWeaponDamage`.
[Opis progów i rozkładów](experiment-506-shot-outcomes.pl.md).

## Próba Windows WOTC

Na zapisie Gas Station z odsłoniętym żołnierzem XCOM i dwoma widocznymi
przeciwnikami porównać legalne cele tego samego karabinu. Zapisać stan HP,
unik, pancerz, broń, dodatki i kolejność rozkazów. Powtórzyć z działem TLE1
z dodatkiem na pudło oraz z przeciwnikiem z tarczą. Sprawdzić, czy
obserwacje sprzed rozkazu dotyczą właściwego strzelca i celu. Porównać
decyzję z nagrywaniem i bez niego na tym samym stanie. Wynik pojedynczego
rzutu nie rozstrzyga o poprawności wyceny prawdopodobieństwa.

Próba przypiętej paczki v142 w #4 pozostaje odrębna.
