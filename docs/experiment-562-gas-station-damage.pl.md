# #562 · Gas Station · upadek, eksplozja i utrata przytomności

## Obserwacje na bazie v164

W dwóch sesjach Gas Station powtarzają się identyfikatory jednostek. Każdy pomiar należy do swojej sesji. H oznacza stan historii gry, Q kolejność zapisu.

| Sesja | H | Q | Jednostka | Obserwacja | Wartość efektu | HP | Tarcza |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S3 v125 | 650 | 1626 | 63468 | Explosion | 6 | 1 → 0 | 0 → 0 |
| S3 v125 | 793 | 1880 | 63480 | Explosion | 6 | 5 → 0 | 0 → 0 |
| S3 v125 | 1410 | 3168 | 63474 | KnockoutSelf | — | 1 → 1 | 0 → 0 |
| S9 v141 | 550 | 1840 | 63480 | Kontekst upadku | 2 | 5 → 3 | 0 → 0 |
| S9 v141 | 692 | 2169 | 63474 | Explosion | 6 | 1 → 1 | 0 → 0 |
| S9 v141 | 695 | 2170 | 63474 | KnockoutSelf | — | 1 → 1 | 0 → 0 |

W S9 pudło ScythingClaws w H549 nie wskazuje sprawcy upadku, a trafienie w H565 odbiera osobno 3 HP. We wszystkich trzech eksplozjach obiekt i inicjator pozostają nieustaleni. W H692 ślad radialny jest niejednoznaczny. W obu sesjach 63474 jest żywy, nieprzytomny i nie wykrwawia się po KnockoutSelf. W S3 wcześniej zarejestrowano truciznę w H1408, w S9 eksplozję w H692. Kolejność nie dowodzi związku przyczynowego.

## Źródła

- WOTC SDK, XComGameStateContext_Falling.uc, wiersze 64, 91 i 104. Obrażenia może otrzymać także jednostka, na którą spadła inna. Kontekst nie określa roli ofiary.
- WOTC SDK, X2Ability_DefaultAbilitySet.uc, AddKnockoutSelfAbility od wiersza 3318. Szablon wskazuje samego wykonawcę i nakłada efekt nieprzytomności.
- APX_MissionRecorder.uc, NativeDamageTypes od 2290, rozpoznanie kontekstu od 2937 i ObservedTargetHealthFields od 3307. Zapis rozdziela typy obrażeń, kwotę efektu i zdrowie w sąsiednich stanach historii.
