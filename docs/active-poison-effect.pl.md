# Aktywne zatrucie własnej jednostki

[Zadanie #196](https://github.com/HeisenbergC29/autoplay-xcom2/issues/196)
wprowadza jeden odczyt na potrzeby [wyceny detoksu #195](https://github.com/HeisenbergC29/autoplay-xcom2/issues/195).
`APX_UnitStats.ReadActivePoisonEffect` przyjmuje bieżącą historię taktyczną,
jej indeks oraz ID żywej jednostki lokalnego gracza XCOM. Odczytuje maksymalnie
128 referencji `AffectedByEffects` z tej samej ramki i potwierdza ID celu w
każdym stanie efektu. Końcowa kontrola odrzuca wynik, gdy historia się zmieniła.

| Wynik | Znaczenie |
| --- | --- |
| `true`, dodatnie ID | Jeden aktywny efekt zatrucia odpowiada deklaracji WOTC. |
| `true`, ID `0` | Kompletny odczyt bez aktywnego pasującego efektu. Usunięty stan z potwierdzonym celem nie jest aktywny. |
| `false`, ID `0` | Brak dostępu, niepełna historia, nieobsługiwany efekt oznaczony jako trucizna lub więcej niż jeden pasujący efekt. |

Rozpoznanie wymaga `X2Effect_PersistentStatChange` z typem obrażeń `Poison`
i dokładnie jednego wpisu `ApplyOnTick` klasy `X2Effect_ApplyWeaponDamage`.
Wpis musi opisywać obrażenia `Poison` niezależne od bazowych obrażeń broni.
Taki kształt deklaruje `X2StatusEffects.CreatePoisonedStatusEffect` w WOTC SDK.
Zmiana nazwy efektu, zdolności lub jednostki nie zmienia tej identyfikacji.
Odczyt nie wykonuje tiku ani delegata. Żaden planer jeszcze go nie wywołuje.
[Licznik #197](https://github.com/HeisenbergC29/autoplay-xcom2/issues/197)
i [obrażenia tiku #198](https://github.com/HeisenbergC29/autoplay-xcom2/issues/198)
mają osobne kontrakty.

## Próba Windows WOTC

W debugerze taktycznej sesji Gas Station wywołać czytnik dla tego samego
żołnierza przed wejściem w chmurę, po nałożeniu trucizny, po opuszczeniu
chmury z utrzymanym efektem i po skutecznym detoksie. Porównać ID z bieżącym
`AffectedByEffects` i natywnym statusem. Oczekiwane są kolejno ID `0`, bieżące
ID, bieżące ID i ponownie `0`. Przesłanie starego indeksu historii ma dać
`false, 0`. Automatyczne testy wykonują logikę czytnika z kontrolowanym stanem
historii i efektów. Próbę z debugerem oraz kompilację należy zapisać osobno.
