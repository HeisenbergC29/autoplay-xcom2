# Rozpoznawanie Revival Protocol w raporcie (#410)

W v111 gra zwróciła `AA_Success` i jeden cel, ale wybrana przez mod
klasyfikacja to `handler=unhandled`. W starym formacie nie zapisano tożsamości
tego celu ani pierwszej przyczyny odrzucenia. Sam status dostępności nie
przesądza o wyniku oceny pacjenta.

## Porównanie ze źródłami WOTC

- `X2Ability_SpecialistAbilitySet.RevivalProtocol` definiuje defensywną akcję
  gracza, `DeadEye`, `SingleTargetWithSelf`, jeden AP i jeden ładunek.
  `X2Ability` ustawia uwzględnianie siebie na stylu `X2AbilityTarget_Single`.
  Nie jest to osobny typ celu. Domyślna metoda `X2TargetingMethod_TopDown`
  w `X2AbilityTemplate` nie wymaga ścieżki.
- `X2AbilityCost_ActionPoints` ma domyślne dozwolone rodzaje AP.
  `X2AbilityCost_Charges` ma koszt jednego ładunku. Nie mylić tego kosztu
  z początkowym zapasem ani z bieżącą dostępnością.
- `RemoveAdditionalEffectsForRevivalProtocolAndRestorativeMist` tworzy
  `X2Effect_RemoveEffectsByDamageType` z listą usuwanych stanów, w tym
  nieprzytomnością. `DamageTypesToRemove` opisuje typy usuwane przez efekt.
  Sprawdzane przez mod `DamageTypes` jest innym polem. Klasa bazowa
  `X2Effect_RemoveEffects` domyślnie ustawia `bCleanse`. Rozszerzenie ustawia
  `ApplyChanceFn` na `DamageTypesRelevant`. Sprawdzamy tożsamość delegata
  bez jego wywoływania. Po oczyszczeniu występuje `X2Effect_RestoreActionPoints`.
- `X2Condition_RevivalProtocol` przewiduje panikę, dezorientację, oszołomienie
  i nieprzytomność. Obecne `ScoreRevivalTarget` dopuszcza jedynie
  nieprzytomnych i osobno sprawdza legalność. Ocena celu pozostaje bez zmian.
- `X2Helpers_DLC_Day60` oraz `X2Helpers_DLC_Day90` dodają m.in. warunki
  wykonawcy i wyjątki zużycia AP. Nie znaleziono w ich procedurach
  `OnPostAbilityTemplatesCreated` obowiązkowego trzeciego efektu celu dla Revival.

Porównanie deklaracji nie ujawnia pewnego powodu odrzucenia z v111.
Właściciel konkretnej instancji, końcowa postać szablonu po inicjalizacji
gry oraz zgodność delegata wymagają zapisu z gry.
