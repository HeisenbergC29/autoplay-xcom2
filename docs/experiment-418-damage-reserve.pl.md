# Rezerwa raportu na obrażenia i zgony (#418)

W Cemetery i Trainyard w v111 pozostało odpowiednio 13 i 148 klatek historii po obcięciu szczegółów. Te liczby nie pozwalają ustalić liczby pominiętych trafień.

## Granice zapisu

Z pierwszych 20 000 miejsc wydzielamy 512 końcowych na dowody obrażeń drużyny i jawne luki. To 2,56% przy domyślnej konfiguracji. Pozwala zapisać np. 255 par zmiana HP i wynik obrażeń oraz zachować miejsce na komunikat o utracie danych. Przy małym limicie rezerwa obejmuje najwyżej 10% miejsc, aby zachować większość diagnostyki decyzji. Obie części współdzielą kolejność i format raportu.

## Scenariusz do zbiorczego testu Windows WOTC

W długiej misji Legacy Operations po komunikacie o obcięciu szczegółów porównać zmiany HP, tarczy i zgony widoczne w grze z raportem. Sprawdzić identyfikatory historii, brak powtórzeń, maskowanie niewidocznego źródła, końcowy wynik oraz liczbę oczekujących klatek. Jeśli próba nie osiągnie granicy, oznaczyć ten wariant jako niesprawdzony.
