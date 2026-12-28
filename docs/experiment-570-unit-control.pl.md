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
