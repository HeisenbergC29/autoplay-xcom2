# #172 — ograniczona kontrola pojedynczego celu

Baza: `b94c618527afc9ebc69d8c534ce2687a05058033`. HELPER; rewizja v58 pozostaje do wspólnej integracji LEAD.

## SDK i zakres

Źródła prywatne (tylko względne odwołania, bez kopiowania SDK): XComGame/Classes/X2Ability_PsiOperativeAbilitySet.uc (Stasis), X2Condition_StasisTarget.uc, X2Effect_Stasis.uc, X2Effect_RemoveEffects.uc, X2Effect.uc (ApplyEffect, TargetIsValidForAbility), X2Effect_Persistent.uc (BuildPersistentEffect/FullTurnComplete), X2AbilityToHitCalc_DeadEye.uc, X2AbilityCost_ActionPoints.uc oraz XComGameState_Effect.uc (AffectedByStasis_Listener).

Stock: jeden AP, DeadEye, pojedynczy cel, usunięcie podtrzymywanego Bind na celu, następnie Stasis do początku kolejnej tury źródła. Blokada AP i odporność na obrażenia; Chosen wyłączony przez warunek natywny. StasisShield dopuszcza sojusznika w native cache, ale nie w tym konsumentcie. Natywny listener może dodatkowo usuwać efekty wymienione w zainstalowanej konfiguracji Stasis; nie przyznajemy za nie dodatkowej premii.

## Implementacja

- `IsPlainStasisEffect`: odrzuca losowe/warunkowe/obrażeniowe efekty i nieznane callbacki szansy.
- `IsSupportedStasis`: rozpoznaje dokładne klasy i kombinację dwóch efektów, koszt jednego AP bez modyfikatorów, źródłowy zegar i warunki celu; brak dodatkowych celów, eventów, ticków i gameplay callbacks samego efektu. Nazwa zdolności nie jest warunkiem rozpoznania (zwykła konkurencja wcześniej obsługiwanych skonfigurowanych akcji pozostaje bez zmian).
- `ScoreStasisTarget`: istniejący AA_Success, owner i native AvailableTarget, widoczny żywy wrogi cel, bez dodatkowych celów, bez concealment, bez Chosen, już wyłączonych, usuniętych lub możliwych do odzyskania żołnierzy; odczyt odporności efektu przez TargetIsValidForAbility. Nie wywołuje ApplyEffect, buildera, RNG ani prywatnego stanu AP przeciwnika.
- `ScoreStasisUtility`: ryzyko od tego wroga na obecnej pozycji wykonawcy (istniejące ThreatRiskAtTile). Dla risk >= 6, 1 AP i dodatniego HP: min(30, 3 * risk - 8 - 6 * AP - 8 * (1 - clamp(healthFraction, 0, 1))). Ujemna/zerowa wartość odrzucana. 8 punktów to jawny koszt czasowej ochrony przeciwnika przed dalszym ostrzałem, do kolejnych 8 za utratę możliwości dobicia rannego. Nie jest to prognoza dokładnych utraconych strzałów. Skala 30 nie wyprzedza dobrej pewnej eliminacji ani pilnego ratunku w bazowym rankingu.
- Zwykły ChooseAction, maksymalnie 32 natywne cele na zdolność, niezmieniony AvailableAction/TargetIndex i oba rankingi #166. Bez zmian dispatchu, wyszukiwania ścieżek, punktacji misji, innych efektów i plików kontrolera/recorder.
- GetActionReason: dla nieznanej skonfigurowanym listom nazwy rozwiązuje native owned FindAbility, sprawdza mechanizm i zwraca temporary_single_target_control. To etykieta obsługi, nie dowód legalności celu; recorder już używa tej funkcji.

## Próby automatyczne i ograniczenia

`tests/test_single_target_stasis.py` wykonuje ciała nowych funkcji i wycinek rzeczywistego ChooseAction (native cache, atak, medycyna, kontrola; nie wykonuje pozostałych niedostarczonych akcji). API natywne (w tym geometria, odporność i damage preview) są jawnie kontrolowanymi fixture. Przypadki: zmieniona nazwa, ta sama nazwa z nieznanym efektem, nieznane callbacki, AP, zasięg czasowy, AoE, cel odporny/stary, StasisShield przy sojuszniku, mocna eliminacja, mało użyteczny strzał, pilna stabilizacja, zwykły/premium rank oraz handler. Nie wykonuje natywnego efektu ani callbacków.

Wartości 6/8/6/8/30 są heurystyką, wymagają próby. Konserwatywnie badamy tylko zagrożenie dla wykonawcy; nie oceniamy innych członków drużyny ani pełnego kosztu utraconych ataków. Nie certyfikujemy dowolnego podmienionego BuildNewGameStateFn ani globalnych listenerów, modowych kosztów, innych klas efektu czy kolizji z istniejącą nazwą w allowliście. Warunki celu natywnego cache pozostają obowiązujące. Pełny prywatny audyt repo i kompilacja nie zostały wykonane (lokalny checkout GitHub niedostępny w tym środowisku); do analizy zweryfikowano integralność całego dostarczonego ZIP SDK: 4171 wpisów, brak błędów CRC. CI przypisany do końcowego SHA w PR.

## Próba Windows (NOT RUN)

W misji z operatorem psi (np. żołnierzem wyposażonym w Stasis), widocznym aktywnym wrogiem w zasięgu Stasis, drugim wrogiem i mało użytecznym legalnym strzałem obserwować zwykły wybór akcji, AP przed/po i stan celu do kolejnego PlayerTurnBegin źródła. Sprawdzić log temporary_single_target_control, brak ataków na chroniony cel i następny legalny wybór po wygaśnięciu. Powtórzyć przy dobrej eliminacji, celu odpornym, już wyłączonym i sojuszniku (StasisShield). Porównać przebieg z bazą. Raport do LEAD; nie wymuszać wyników, nie korzystać z ukrytego AP wroga. Nie publikować ani nie kompilować pośredniego PR zamiast końcowego pakietu LEAD.
