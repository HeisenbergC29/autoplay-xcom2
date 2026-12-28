# #572 · Potencjał celu przy eliminacji

Adaptacja [#194](https://github.com/HeisenbergC29/autoplay-xcom2/pull/194), [fd34a7e](https://github.com/HeisenbergC29/autoplay-xcom2/commit/fd34a7ea745e64eb3bc60a2dd1dba3b40b9d289f), dla [#126](https://github.com/HeisenbergC29/autoplay-xcom2/issues/126) i [#120](https://github.com/HeisenbergC29/autoplay-xcom2/issues/120). Kod sprzed zmian wyceny dokładnych strzałów, tarcz i oswobadzania wymaga przeniesienia do obecnych metod. Baza integracyjna po #571.

W Gas Station S9 waga broni Vipera wynosiła 1,5333, a waga celu zatrzymywała się na 1,50 mimo kontroli i efektu obszarowego. W S3 i S5 żołnierze występowali przez pewien czas po stronie wroga. Sam sukces Mindspin nie dowodzi utraty kontroli. SDK X2Ability_Sectoid.uc ustawia próg MinStatContestResult dla tego efektu. Potencjał deklarowany przez wyposażone zdolności oraz czas kontroli to osobne przesłanki. Nie ustalają przyszłego wyniku rzutu.

## Źródła i odbiór

Przeniesiono odczyt danych i testy z [fd34a7e](https://github.com/HeisenbergC29/autoplay-xcom2/commit/fd34a7ea745e64eb3bc60a2dd1dba3b40b9d289f). Zachowano regułę broni 0,75–1,50, kontrolę 0,15, obszar 0,10 i wsparcie 0,10. Dla X2Effect_MindControl z rozpoznanym skończonym zegarem każdy kolejny deklarowany tik po pierwszym dodaje 0,025 do trzech razy. Dla alternatyw liczy się najdłuższa obsługiwana deklaracja. Łącznie najwyżej 1,925. The Lost zachowują 0,6. Gdy nie znamy średniej obrażeń, udział broni pozostaje neutralny.

SDK WOTC XComGameState_Item.GetItemAimModifier potwierdza płaski Aim z szablonu. X2Effect_MindControl.GetStartingNumTurns wybiera dodatnie iNumTurnsForAI dla kontrolera AI, może też przedłużyć działanie zależnie od zastosowania. Planista nie wywołuje tej funkcji. Dodatkowy tik techniczny i warunkowa zmiana czasu nie zwiększają oceny. Zero w polu czasu oznacza brak potwierdzonego dodatniego czasu w obsługiwanym modelu. Nie gwarantuje odporności celu. Wartość dotyczy potencjalnej utraty kontroli, a faktyczne uwolnienie ofiary jest rozliczane oddzielnie.

W obecnej ścieżce ScoreAttack priorytet dotyczy wyłącznie udziału eliminacji (65 razy jej prawdopodobieństwo razy waga). Najpierw używany jest wynik PriceStandard, w tym dokładne zero. Gdy go brak, pozostaje ocena z podglądu. Jedna ofiara bez stylu wielocelowego korzysta z nowej skali. Dla ekspozycji i ataków z wieloma celami obowiązuje dotychczasowe 1,50. Zasady trafień, ochrony przejętego żołnierza, tarcz, odnowy i uwolnienia pozostają bez zmian.

Wpisy enemy_knowledge w v167 zachowują starą wagę oraz osobno direct_kill_threat, weapon_aim i mind_control_nominal_turns. W JSON equipment_evidence.enemy_profiles pokazuje kolejne zmiany profilu, tekst do 12 pomiarów. Są to parametry celu widocznego w chwili obserwacji. Nie dowodzą, że oddział rozważał konkretny strzał, ani że przeciwnik miał gotową zdolność.

## Sprawdzenie

Dla 2688 zestawów wagi broni, flag, długości i szans eliminacji oba warianty funkcji oceny zgadzają się z niezależnym obliczeniem. Na 85 archiwalnych profilach przy zachowaniu zgłoszonej siły broni i zerowym dodatku czasowym nowa waga pojedynczego celu byłaby wyższa w 33 przypadkach. W 12 zapisach Vipera rośnie z 1,50 do 1,75. To symulacja samej zmiany skali. Nie przypisuje starym logom nowych danych.

W tests/test_attack_target_threat.py są testy z tłumaczonymi metodami wyceny, konkurencją legalnych akcji, dokładnym zerem i ułamkiem, brakami i duplikatami, kontrolą API SDK oraz ZIP do tekstu i JSON. **Windows WOTC i gra · NOT RUN** do [próby zbiorczej](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8074535794). Porównać dwa legalne cele o równej szansie eliminacji i różnym potencjale. Zweryfikować ponowny wybór po chybieniu, utratę kontroli oraz brak dodatkowej premii dla niedobijającego strzału.
