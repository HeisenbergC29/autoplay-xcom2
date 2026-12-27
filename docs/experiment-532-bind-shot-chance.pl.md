# Szansa uwolnienia po pojedynczym strzale (#532)

## Gas Station i granice obserwacji

W S9 po D12 Viper 63497 związał żołnierza 63468. W H382 jego HP spadło z 5 do 3. W D14 grenadier 63486 strzelał do Vipera z 2 HP. Podgląd pokazywał 28% i 4–6 obrażeń. Wpis `bind_miss_pct=72` dotyczy obrażeń przy pudle. W H501 gra rozstrzygnęła draśnięcie i śmierć Vipera. W D16 żołnierz 63468 mógł się poruszyć. Brakuje pełnej tabeli rzutów i historii usunięcia każdego efektu. W D47 nie pozostał drugi żołnierz, który mógłby oddać taki strzał.

## Reguły SDK WOTC

- X2Ability_Viper.CreateBindAbility (184–212) dodaje podtrzymanie po stronie ofiary i status Bound po obu stronach. X2StatusEffects.CreateBoundStatusEffect (1656–1678) ustawia również na źródle bCanTickEveryAction. BuildPersistentEffect ustawia bRemoveWhenSourceDies. Obie cechy dotąd wykluczały dokładny podgląd takiego celu.
- X2Effect_Sustained.RegisterForEvents nasłuchuje UnitTakeEffectDamage na źródle po zatwierdzeniu stanu. XComGameState_Unit.TakeDamage (5799–5875) zapisuje LastEffectDamage z DamageAmount po tarczy i pancerzu. Samo wyczerpanie tarczy nie wystarcza.
- XComGameState_Effect.OnSourceUnitTookEffectDamage (623–667) dodaje tę wartość do prywatnego DamageTakenThisFullTurn i usuwa efekt przy dodatnim progu osiągniętym lub przekroczonym. TickEffect zeruje licznik. X2Effect_Sustained usuwa związane efekty według ich nazw i źródła. Nie odczytujemy prywatnego licznika i nie podstawiamy za niego obrażeń z innego okresu.
- W dostarczonych konfiguracjach gry i SDK w DefaultGameData_SoldierSkills.ini BIND_FRAGILE_AMOUNT wynosi 1. Warunek sprawdzamy dla bieżącego efektu. Szansa uzyskania wymaganych obrażeń pojedynczym strzałem i szansa zabicia zależą od różnych progów. Nie obiecują przydziału AP po usunięciu efektu.

## Zmiana w v151

W rankingu zwykłego StandardShot żołnierza gracza nadal obowiązuje bieżąca dostępność akcji, widoczny legalny cel i kontrola dodatkowych celów. APX_CombatPlanner.ReadBindingSource potwierdza własny status wiążącego, identyfikator zdolności, aktywne podtrzymanie oraz odpowiadający mu efekt na żywym sojuszniku. Wyjątek dla źródła dotyczy wyłącznie statystycznego efektu Bound przy takim strzale. Pozostałe efekty nadal przechodzą zwykłe kontrole. Porównanie dwóch strzelców i prognoza odwrotu nie uzyskują tego wyjątku.

APX_RegenerationChoice.EstimateProtectedShot w jednym przebiegu liczy wagę osiągnięcia progu przed ograniczeniem obrażeń do HP i wagę zabicia. Zwykłe trafienie, trafienie krytyczne, draśnięcie po mnożniku i pudło mają rozłączne udziały. Wspomaganie celowania przenosi część pudeł do trafień. Przy pudle liczy się tylko potwierdzony składnik wyposażenia. Każdy wariant uwzględnia swój pancerz, przebicie i tarczę. Wyczerpanie samej tarczy ma wagę zero w obu licznikach.

XComGameState_Effect rejestruje również usunięcie podtrzymania po śmierci źródła. Dla tej samej wartości obrażeń zdarzenia „przekroczono lub osiągnięto próg” oraz „wyczerpano HP” zawierają się jedno w drugim. Stąd szansa przerwania to większa z obu wartości. APX_ShotOffers.StandardBindValue przyznaje raz dotychczasowe 40 punktów pomnożone przez tę szansę. Przy progu większym od 1 jest to ostrożna wycena samego strzału bez kredytu za możliwe wcześniejsze obrażenia. Punkty za eliminację nadal zależą od osobnej szansy zabicia.

Dla nieobsługiwanej broni, nieustalonych efektów, odporności albo niespójnego podglądu pozostaje wcześniejsza wycena z przyczyną w `shot_gate`. Brak potwierdzonego statusu źródła przy poprawnym podglądzie daje `shot_bind_gate=source_unverified` i wcześniejszą ocenę ratunku. Nadal działa [prognoza po przeładowaniu](bind-reload.pl.md) bez rozszerzenia o przyszłe draśnięcia. Prognoza przyciągnięcia po ruchu nie otrzymuje zniżki za samo istnienie drugiego żołnierza.

APX_ContactApproach.TargetsBind na podstawie stanu celu w chwili planowania włącza ponowną kontrolę Ready także bez porównania tras. Sama nazwa efektu uruchamia wyłącznie kontrolę. Sprawdzamy bieżącą turę, historię, żołnierza, właściciela zdolności, dostępność akcji i cel. Kontroler przekazuje pojedynczy rozkaz gracza, potem podejmuje nową decyzję. Nie wywołujemy efektów, nie zmieniamy AP i nie wydajemy rozkazów Viperowi.

## Przykład kontrolny i raport

Dla 2 HP bez ochrony i obrażeń 4–6 z mnożnikiem 0,5 przyjąłem testową tabelę 19 / 0 / 9 / 72. Każde draśnięcie zadaje co najmniej 2. Strzał bez kolby daje 28% szansy zabicia i 28% uwolnienia. Kolba zadająca 1 przy pudle daje dalej 28% zabicia, a przy progu 1 pozwala uwolnić w 100% wariantów. Dla 8 HP, tarczy 3 i braku kolby pozostaje tylko 19% uwolnienia, bez możliwości zabicia.

W próbie z kolbą i konkurencyjnym celem o szansie trafienia 72% ocena strzału ratunkowego wynosi 75,31 zamiast 71,71 po pominięciu samych draśnięć w premii. Alternatywa ma 74,20. W historycznym D14 rzeczywiste oceny wyniosły 75,98 i 55,52. Przykład sprawdza zmianę wyboru przy małej różnicy, a nie odtworzenie wszystkich parametrów misji.

W zapisie wybranego strzału i jego alternatywy pola `shot_bind_*` oraz `alt_shot_bind_*` oznaczają status, ID efektu, ID ratowanego, próg, szansę osiągnięcia progu oraz szansę przerwania. Ułamki są w zakresie 0–1. Dotychczasowe `bind_miss_pct` zawiera wyłącznie kwalifikujące się pudła w punktach procentowych. Analizator sprawdza dane z zamrożonej tabeli oraz broni. W JSON prognoza trafia do `shot_comparison` dla danego celu. Przyjęcie rozkazu, wynik trafienia i zaobserwowane usunięcie efektu to osobne fakty.

## Zbiorcza próba po zakończeniu kolejki

Na Windows skompilować wskazane przez LEAD źródła zawierające v151. W WOTC na Dowódcy z pełnym wywiadem i kodami wyłączonymi przed autoplay odtworzyć odpowiedniki Gas Station D12–16 i D47. Porównać aktywne powiązanie, kolbę i jej brak, tarczę, zwykły strzał, draśnięcie oraz pudło. Sprawdzić również brak amunicji, AP, linii i drugiego żołnierza. Zanotować pola wybranego celu oraz alternatywy, rzeczywiste HP, usunięcie obu efektów, właściciela rozkazu i kolejną decyzję. Próby fragmentów UC z atrapami silnika nie weryfikują działania natywnych zdarzeń ani kompilacji Windows.
