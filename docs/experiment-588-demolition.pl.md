# #588 · Demolition

Zapis 1520 przy D15, żołnierz 63518 miał wejście 64767 na 63535 z broni 64486. AA_Success, input=True, freeaim=False. Dostępność sama nie potwierdza bezpiecznego zniszczenia tej osłony.

W X2Ability_GrenadierAbilitySet.Demolition są dwa naboje, koszt broni kończący akcję i odnowienie. W przesłanej konfiguracji DEMO_HIT_BONUS to 10 i DEMOLITION_COOLDOWN to 4. X2AbilityToHitCalc_RollStat używa aktualnej statystyki. X2Effect_ApplyDirectionalWorldDamage działa na osłonę i teren w stronę strzelca, na polu celu i nad nim. Wartość 30 dotyczy środowiska. Wymuszona wizualizacja eHit_Miss nie jest dowodem wyniku mechaniki.

## Wycena v175

Planista sprawdza aktualny kierunek, osłonę i obiekty wybrane przez GetAdjacentDestructibles. Potrzeba choć jednego zniszczalnego obiektu, sam symbol osłony nie wystarczy. Ochrona obejmuje otoczenie 3 × 3 na dwóch poziomach, obserwowane jednostki i ich rozmiary, łup, cele misji i ryzyko efektów wtórnych. Niepewność, domyślne efekty bez znanych skutków i zmiana mapy wykluczają ofertę.

Wartość otwarcia wynosi 12 razy liczba sojuszników z dostępnym aktualnie strzałem przez osłonę z podobnego kierunku (iloczyn skalarny co najmniej 0,9), do trzech osób, razy szansa z GetShotBreakdown, minus 4 za dodatkowy nabój. Kandydat wymaga dodatniego wyniku. 80% i jeden sojusznik dają 5,6. To heurystyka poprawy ostrzału, bez dopisania HP celu ani gwarancji usunięcia osłony. Kontrola celu i wartości powtarza się po podglądach. Nie wydajemy żadnego dodatkowego rozkazu sojusznikowi.

Testy w tests/test_demolition.py używają rzeczywistych metod ochrony i podstawionych granic SDK, w tym kierunku, kontroli właściciela, zmiany oferty sojusznika i etapu demolition_value.

## Kontrole

Lokalnie 3175 zaliczonych, 0 pominiętych, w tym 5 nowych testów z przejściem od decyzji przez zapis do odczytu ZIP. Odwołania SDK dla 69 klas i 31 nazw, git diff --check oraz odtworzenie 9 sesji i 676 wcześniejszych decyzji sprawdzone. Windows WOTC i gra pozostają do próby zbiorczej. Porównać osłonę przed i po, reakcję cywilów i otoczenia, koszt oraz faktyczną dostępność następnych strzałów.
