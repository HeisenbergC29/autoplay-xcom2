# Ostatni żołnierz pod groźbą przyciągnięcia (#534)

## Gas Station D47

Żołnierz 63468 miał 3 HP, dezorientację i 2 AP. Dla strzału do Sektoida 63513 z 8 HP zapisano 54%, podgląd 3–5, estymatę dobicia 0 oraz ocenę 24,44. Dla Vipera 63509 znamy ocenę 17,16. Brakuje pełnych danych tego strzału. Propozycja ruchu do (18,22,1) uzyskała 20,7781. Przy ryzyku początkowym 11,4289 porównanie zatrzymało się na `new_exposure`. Zera w polach szczytu i końca nie potwierdzają bezpieczeństwa.

Po pudle nastąpiło przyciągnięcie, związanie i podtrzymanie. W SDK WOTC X2Ability_Viper.CreateGetOverHereAbility (726–820) przewiduje koszt jednego punktu i specjalny punkt GOHBind. CreateBindAbility (136–138) dopuszcza ten punkt. Sama geometria nie przesądza o wyborze AI ani trafieniu. Ostatni żołnierz nie może liczyć na [ratunek strzałem drugiej jednostki](experiment-532-bind-shot-chance.pl.md).

## Rozbieżność v151

APX_MissionPlanner używa prognozy [przyciągnięcia po ruchu](experiment-530-pull-after-move.pl.md) i [skutków Bind](experiment-528-bind-impact.pl.md). Osobne porównanie strzału z ruchem w APX_LastSoldier liczy zwykłą ekspozycję wzdłuż drogi. Sprawdza też odpowiedzi wręcz i strzeleckie. Uniknięcie śmiertelnego strzału nie dowodzi uniknięcia związania.
