# #566 · Leczenie i stan pacjenta

## Odtworzenie

W dziewięciu sesjach po v141 są następujące jawne wyniki działań medycznych. Numer H oznacza stan historii w obrębie jednej sesji.

| Misja | Stan | Wynik |
| --- | --- | --- |
| Gas Station S4 | H1035 | MedikitHeal 1 → 5 |
| Cemetery S5 | H828 | GremlinHeal 2 → 5 |
| Trainyard S7 | H844, H851 | GremlinStabilize 1 → 1, GremlinHeal 1 → 6, pacjent 63537 nadal niezdolny do działania |
| Trainyard S7 | H960 | ThrowGrenade odbiera 63537 pięć HP |
| Trainyard S7 | H1017, H1020 | GremlinHeal 3 → 8 u 63551 i ponownie 1 → 6 u 63537 |
| Trainyard S7 | H1419 | RevivalProtocol 6 → 6, po rozliczeniu 63537 nie jest już niezdolny do działania |
| Police Station S8 | H2326, H2329 | GremlinHeal 11 → 14 i 14 → 17, dwa różne cele |
| Gas Station S9 | H356 | MedikitHeal na sobie 2 → 5 |

## Podstawa w SDK

X2Ability_DefaultAbilitySet.uc od 2504 definiuje leczenie apteczką. X2Ability_SpecialistAbilitySet.uc od 557, 641 i 709 rozdziela GremlinHeal, GremlinStabilize i RevivalProtocol. Stabilizacja usuwa wykrwawianie i nakłada nieprzytomność. Zdolności leczące mogą też usuwać efekty. APX_MissionRecorder.uc w ObservedTargetHealthFields zapisuje stan po rozliczeniu oraz HP i tarczę celu przed i po. Zmierzony wzrost HP może być mniejszy niż nominalna wartość leczenia.
