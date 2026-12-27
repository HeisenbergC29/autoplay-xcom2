# Szansa uwolnienia po pojedynczym strzale (#532)

## Gas Station i granice obserwacji

W S9 po D12 Viper 63497 związał żołnierza 63468. W H382 jego HP spadło z 5 do 3. W D14 grenadier 63486 strzelał do Vipera z 2 HP. Podgląd pokazywał 28% i 4–6 obrażeń. Wpis `bind_miss_pct=72` dotyczy obrażeń przy pudle. W H501 gra rozstrzygnęła draśnięcie i śmierć Vipera. W D16 żołnierz 63468 mógł się poruszyć. Brakuje pełnej tabeli rzutów i historii usunięcia każdego efektu. W D47 nie pozostał drugi żołnierz, który mógłby oddać taki strzał.

## Reguły SDK WOTC

- X2Ability_Viper.CreateBindAbility (184–212) dodaje podtrzymanie po stronie ofiary i status Bound po obu stronach. X2StatusEffects.CreateBoundStatusEffect (1656–1678) ustawia również na źródle bCanTickEveryAction. BuildPersistentEffect ustawia bRemoveWhenSourceDies. Obie cechy dotąd wykluczały dokładny podgląd takiego celu.
- X2Effect_Sustained.RegisterForEvents nasłuchuje UnitTakeEffectDamage na źródle po zatwierdzeniu stanu. XComGameState_Unit.TakeDamage (5799–5875) zapisuje LastEffectDamage z DamageAmount po tarczy i pancerzu. Samo wyczerpanie tarczy nie wystarcza.
- XComGameState_Effect.OnSourceUnitTookEffectDamage (623–667) dodaje tę wartość do prywatnego DamageTakenThisFullTurn i usuwa efekt przy dodatnim progu osiągniętym lub przekroczonym. TickEffect zeruje licznik. X2Effect_Sustained usuwa związane efekty według ich nazw i źródła. Nie odczytujemy prywatnego licznika i nie podstawiamy za niego obrażeń z innego okresu.
- W dostarczonych konfiguracjach gry i SDK w DefaultGameData_SoldierSkills.ini BIND_FRAGILE_AMOUNT wynosi 1. Warunek sprawdzamy dla bieżącego efektu. Szansa uzyskania wymaganych obrażeń pojedynczym strzałem i szansa zabicia zależą od różnych progów. Nie obiecują przydziału AP po usunięciu efektu.
