# Od oferty Revival Protocol do wyniku oceny pacjenta (#412)

## Sprawdzenie standardowego wariantu WOTC

`X2Ability_SpecialistAbilitySet.RevivalProtocol` definiuje zdolność defensywną
z wyzwalaczem gracza, `DeadEye` i `SingleTargetWithSelf`. W `X2Ability` styl
jest instancją `X2AbilityTarget_Single` z `bIncludeSelf`. Właścicielem
analizowanej instancji musi być wykonawca wskazany przez grę. Dostępny
ładunek, faktyczny koszt AP oraz legalność celu potwierdza gra.

W skład testu z SDK wchodzą deklaracje dwóch kosztów, dozwolone rodzaje AP,
początkowy zapas ładunków, kolejność efektów oraz wartości domyślne.
W `X2Effect_RemoveEffectsByDamageType` lista `DamageTypesToRemove` pochodzi
z `MedikitHealEffectTypes` i opisuje usuwane stany. Odrębne `DamageTypes`
należy do `X2Effect` i może wpływać na odporność. Oczyszczanie poprzedza
`X2Effect_RestoreActionPoints`. Konstruktor domyślny wiąże
`ApplyChanceFn` z `DamageTypesRelevant`. Planer porównuje referencje,
nie uruchamia funkcji efektu.

Taki wariant przechodzi rozpoznawanie z #410. W źródłach nie ma potwierdzenia
różnicy wymagającej poluzowania warunków. W grze trzeba sprawdzić właściciela
instancji, ostateczny szablon po inicjalizacji i tożsamość przypisanego
delegata. Starszy raport v111 nie zawiera tych rozstrzygnięć.

`X2Condition_RevivalProtocol` zezwala m.in. na panikę oraz nieprzytomność.
Zakres planera w tej zmianie pozostaje ograniczony do nieprzytomności.
Rozszerzenie zakresu i wycena odzyskanych AP należą do kolejnego zadania.
