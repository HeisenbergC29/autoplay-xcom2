# #568 · Odnowa przeciwnika w historii i między odczytami

## Archiwalne Gas Station

We wszystkich dziewięciu sesjach są następujące wzrosty HP między kolejnymi obserwacjami widocznego przeciwnika. Każdy dotyczy jednostki Faceless o maksimum 10 HP. Q to kolejność odczytów, a nie historia działania efektu.

| Sesja | Cel | Q | HP |
| --- | --- | --- | --- |
| S3 | 63506 | 1540 → 1603 | 7 → 9 |
| S9 | 63502 | 652 → 802 | 2 → 4 |
| S9 | 63507 | 1818 → 1825 | 7 → 9 |
| S9 | 63507 | 2009 → 2164 | 3 → 5 |
| S9 | 63506 | 2163 → 2384 | 4 → 6 |
| S9 | 63506 | 2518 → 2584 | 2 → 4 |

W S9 suma dodatnich różnic wynosi 10 HP. Brakuje bezpośredniego dowodu źródła i liczby zdarzeń w tych przedziałach. W szczególności nie używamy jako dowodu wcześniejszej prognozy regeneration_choice.

## Podstawa w SDK WOTC

X2Ability_Faceless.uc od 59 ustawia X2Effect_Regeneration z wartością leczenia i regułą początku tury. XComGameState_Effect.uc, InternalTickEffect od 129, tworzy kontekst i przekazuje zmieniony stan do gry. XComGameStateContext_TickEffect.uc od 98 przypisuje referencję do efektu. X2Effect_Regeneration.uc, RegenerationTicked i wizualizacja, rozdzielają wartość nominalną i różnicę między stanami celu. Zmiana HP jest pomiarem netto.
