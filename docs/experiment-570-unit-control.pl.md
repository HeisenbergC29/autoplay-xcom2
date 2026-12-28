# #570 · Strona jednostki i właściciel w historii

## Obserwacje

W dziewięciu sesjach po v141 trzy jednostki widoczne wcześniej jako własne pojawiły się po stronie wroga, a później ponownie jako własne. Q oznacza kolejność zapisu, H stan historii gry.

| Misja | Jednostka | Q własna → wróg | Q wróg → własna | Atak po stronie wroga |
| --- | --- | --- | --- | --- |
| Gas Station S3 | 63486 | 1382 → 1607 | 1978 → 2020 | H928 LaunchGrenade odbiera 4 HP jednostce 63474 |
| Cemetery S5 | 63436 | 2699 → 2993 | 3488 → 3663 | H704 StandardShot odbiera 3 HP jednostce 63448 |
| Cemetery S5 | 63448 | 6850 → 7171 | 7171 → 7541 | Brak potwierdzonego trafienia jako wróg |

W S3 Q1613 przekazuje Mindspin H632 już po Q1607. W S5 H584 zachowuje zamaskowanego sprawcę, a H1534 to wynik Mindspin na 63448. Samo następstwo w logu nie określa chwili ani przyczyny zmiany kontroli.

## Źródła

W WOTC SDK XComGameState_Unit.uc, GetAssociatedPlayerID od wiersza 1151 zwraca ControllingPlayer.ObjectID. X2Effect_MindControl.uc od 6 i 83 zmienia i przywraca kontrolującego. X2Ability_Sectoid.uc w AddMindspinTemplate definiuje różne skutki tej zdolności. Udany Mindspin nie wystarcza do ustalenia kontroli.

## Rejestrator v166 i odczyt

W pełnym odczycie `unit_control` zachowuje identyfikatory poprzedniego i nowego właściciela, H i obie flagi IsMindControlled z sąsiednich stanów tej samej żywej jednostki. Jeden z właścicieli musi odpowiadać graczowi sesji. Zapis pomija klatkę przerwania i brak poprzednika. Używa zwykłego limitu szczegółów. Odczyt nie zmienia właściciela, nie określa prawa do akcji i nie wywołuje AI.

W JSON pod `unattributed_damage` pole `observed_side_changes` zawiera przedziały Q dla tej samej żywej jednostki i szablonu. `ownership_changes` wymaga jawnego pomiaru H, ciągłości i zgodnych kopii. To dwie perspektywy, których nie należy sumować. `enemy_also_seen_friendly` wyróżnia tylko potwierdzony atak wroga widocznego przy rozliczeniu. Bez przypisania sprawcy ukrytemu wynikowi, dokładnej daty próbkom ani przyczyny zmianom. Brak wpisów nie wyklucza innych zmian kontroli.

Porównanie z `cdf30e66958a19fbe49ba3d9a76c0e81005ec3d3` na 9 sesjach i 676 decyzjach dało sześć przejść i dwa dopiski przy istniejących atakach, w sumie osiem dodatkowych wierszy tekstu. Po wyłączeniu nowych pól identyczny JSON. W starych sesjach zero dokładnych pomiarów właściciela.

`tests/test_unit_control_history.py` sprawdza metody i przejście od tłumaczonych metod rejestratora z atrapami SDK przez ZIP do tekstu i JSON. **Windows WOTC i gra · NOT RUN** do [próby zbiorczej](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8074535794). Przy zmianie strony porównać obie pary właścicieli i flag, brak rozkazów dla żołnierza poza kontrolą gracza oraz ponowną weryfikację akcji po odzyskaniu kontroli.
