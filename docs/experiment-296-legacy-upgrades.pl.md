# Ulepszenia między misjami Legacy

[#296](https://github.com/HeisenbergC29/autoplay-xcom2/issues/296) obejmuje sześć przejść między siedmioma misjami operacji Blast from the Past. Raport ma zachować obie oferty, ręczny wybór gracza i osobną obserwację wyposażenia w następnej misji.

## Próba Windows WOTC

1. Po zakończeniu etapu odnotuj nazwy obu opcji. Wybierz lewą stronę przy jednym przejściu i prawą przy innym. Jeśli gra wróci do ekranu ofert, sprawdź, czy samo ponowne otwarcie nie zmienia odnotowanego wyboru.
2. Na ekranie żołnierzy po wyborze sprawdź wyposażenie, w tym przynajmniej jedno ulepszenie broni lub przedmiot z filtrem klasy. Porównaj stan żołnierzy przed wyborem i przy starcie następnej misji. Odróżnij nowy przedmiot, przedmiot już obecny oraz brak widocznego zastosowania.
3. Porównaj przejście obejmujące wymianę lub dodanie członka drużyny, jeśli takie wystąpi. Niekompletna obserwacja pozostaje jawna dla danego miejsca w drużynie i etapu.
4. W Blast from the Past ukończ Gas Station, ręcznie wybierz Utility Items i przejdź przez ekran składu do Cemetery. Sprawdź wejście do walki na Cemetery i pojedynczy zapis wyboru oraz odczytu składu dla tego otwarcia. Przy następnym przejściu sprawdź, czy kolejny wybór ma własny zapis. [Awaria z #318](https://github.com/HeisenbergC29/autoplay-xcom2/issues/318).

Kompilację i próbę wykonamy na wspólnej paczce.

## Dane raportu

`UILadderUpgradeScreen` pokazuje `ProgressionChoices1` i `ProgressionChoices2` dla kończącego się etapu. Natywne `OnComplete` dopisuje wybraną opcję do `ProgressionUpgrades` przed zamknięciem ekranu. Czytnik porównuje dokładny stan listy sprzed otwarcia z pojedynczym nowym wpisem po zamknięciu. Ponowne otwarcie bez dopisania wpisu nie potwierdza wyboru. Dwie oferty o tym samym identyfikatorze pozostawiają stronę wyboru nieustaloną.

Na ekranie `UILadderSoldierInfo` obserwator odczytuje wyposażenie i ulepszenia broni z zatwierdzanego `StartState` następnej misji. Tożsamość przejścia łączy skrót identyfikatora kampanii, indeks drabinki, etap i uporządkowaną listę starszych wyborów. Niestandardowa nazwa gracza, nazwiska żołnierzy, identyfikatory konta i surowy czas kampanii pozostają poza zapisem. Porównanie żywych żołnierzy używa miejsca w drużynie i zgodnej klasy oraz szablonu. Dla wymienionego żołnierza raport może potwierdzić obecność przedmiotu po załadowaniu, a przyrost względem starej postaci pozostaje nieporównywalny.

Raport `legacy_upgrades` zachowuje oddzielnie oferty, ręczny wybór, wybór przeniesiony w stanie gry i faktyczne różnice wyposażenia. Stosuje zainstalowane filtry klas i slotów oraz uwzględnia warianty broni, które natywny kod wybiera według `BaseItem`. Rozpoznanie nowego wyposażenia wymaga zmiany względem wcześniejszej obserwacji i uwzględnia standardowe wyposażenie kolejnej misji oraz możliwość pochodzenia z wcześniejszego wyboru. Zajęte gniazda, identyczne warianty, niedostępna konfiguracja i ucięte rekordy mogą pozostawić część wyniku nieustaloną. Odczyt działa również między taktycznymi sesjami F8 i nie liczy przejścia jako osobnej misji. Rewizja nagrania to `mission-report-v72` w schemacie APXREC `v=1`.

Po #318 listener przechowuje ścieżkę i czas utworzenia ekranu jako tekst oraz identyfikator i ścieżkę stanu drabinki. Przy zamknięciu ekranu porównuje te dane z bieżącym stanem przed odczytem ręcznego wyboru. Trwałe pola listenera mają typy proste, więc zmiana mapy może zwolnić poprzedni świat również wtedy, gdy ekran nie zgłosi `OnRemoved`. Ścieżki obiektów i czas utworzenia ekranu służą wyłącznie do porównania w listenerze.
