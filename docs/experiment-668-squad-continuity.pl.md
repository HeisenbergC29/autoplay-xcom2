# v208 · ciągłość planowania i wspólna walka

[Zadanie #668](https://github.com/HeisenbergC29/autoplay-xcom2/issues/668) wynika z [analizy dwóch sesji v207](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1#issuecomment-8236496231). Obydwie zakończyły się zatrzymaniem Autoplay. Zwycięstwo w grze po ręcznej pomocy pozostaje osobną informacją. [Karta próby](trial-v208.pl.md) obejmuje cały cykl.

## 1. Odczyt historii

W Gas Station H1809 i Cemetery H1016 zabrakło powiązania warty z bitwą. SDK w `XComGameStateHistory.uc` opisuje warunek dla `GetStartState()`. Stan startowy musi być na szczycie historii. Teraz `APX_SweepReserve` sprawdza zakres `FindStartStateIndex()` i pobiera konkretną ramkę. Warunki dotyczące gracza, właściciela akcji, tury i bieżącej ramki nadal obowiązują. Dopiero potwierdzone dotarcie na pole po przyjętym ruchu pozwala odnowić limit w kolejnej turze. Odmowa i przełączenie F8 nie odnawiają limitu.

## 2. Obejścia

Po dwóch nieudanych próbach długiej trasy planista uzupełnia próbkę krótkich przejść. Rozróżnia obie strony kierunku celu, wyższy i niższy poziom oraz oś podejścia. Wymienia tylko pozycję początkową lub cofnięcie większe niż 0,75 pola. Bada do 192 pozycji z pamięci ruchu i do 32 kosztów na żołnierza. Porównuje osłonę, odległość wsparcia, postęp i koszt. Przy kroku bocznym może znaleźć sąsiednie przejście także poza próbką. Wspólny limit pozostaje równy 48 ocenianym końcom i 6 próbom budowy ścieżki. Nadal liczą się legalność każdego ruchu, AP, zagrożenia po drodze oraz aktualna geometria. Ograniczony przegląd może pominąć istniejącą trasę.

## 3. Wejście w kontakt

Podczas szukania lokalnego obejścia udział nieaktywnego patrolu w ocenie ekspozycji wynosi połowę zwykłej wagi. Warunki to brak bezpośredniej widoczności, zweryfikowana grupa, brak rozpoczętego lub oczekującego rozbiegnięcia oraz ujemny wynik `XComGameState_AIGroup.IsEngaged()`. Niepewny stan zachowuje pełną wagę. Kontrola kontaktu na trasie obowiązuje nadal.

Gdy bieżąca geometria potwierdza wejście bez wystarczającej odpowiedzi drużyny, żołnierz może przyjąć legalną postawę obronną także przy słabszym ostrzeżeniu dla samego pola. Najpierw porównywani są inni prowadzący, krótsza droga i reakcja partnera. Przeczekanie całej tury jest ograniczone. Termin, ratunek, pilne leczenie, walka i ewakuacja zachowują pierwszeństwo. Każda decyzja korzysta ze świeżej obserwacji, także po utracie ukrycia.

## 4. Powroty i warty

Ponowny powrót tego samego żołnierza do niedawnego początku ruchu w drodze do tego samego celu otrzymuje dodatkowy koszt. Inny kierunek może wtedy wygrać. Po wykorzystaniu rezerwowej warty kontroler pamięta dwa ostatnie układy drużyny, ukrycia, obu celów trasy i wykrytych przeciwników. Powrót do takiego układu blokuje kolejną serię rezerwowych wart z powodem `position_cycle`. Zmiana numeru historii niczego nie odnawia. Dwa różne użyteczne ruchy pomiędzy wartami nadal są dozwolone. Przy braku legalnej alternatywy jawne zatrzymanie pozostaje przegraną.

## 5. Kolejność ataków

W D39 strzał w zombie miał ocenę 117,165, cios w twórcę 115,9348, a niezależny cel grenadiera 43,36. `APX_TargetAlternative` porównuje zwykły strzał z najlepszym lokalnym atakiem innej postaci. Wymaga żywego powiązania `SireZombieLink`, zdolności `KillSiredZombies` i dostępnej alternatywy. Na wypadek zabicia twórcy przyznaje 20% wartości najlepszej niezależnej alternatywy, maksymalnie 12 punktów, pomnożone przez szansę eliminacji. W pozostałych wynikach nie dolicza przekierowania. Szansa uwzględnia model obrażeń po pudle tam, gdzie jest dostępny. To ograniczone porównanie kolejności. Nie przewiduje zmian całej mapy po ciosie. Kontroler zleca wyłącznie pierwszą akcję i po jej rzeczywistym wyniku ponownie ustala cele oraz legalność.

## 6. Ochrona i utrata strzału

`X2Ability_Viper.uc` definiuje przyciągnięcie za jeden punkt bez zużycia całej tury. Po pudle wciąż możliwy jest ostrzał. Jeśli cel wydał już zwykłe AP, a wróg ma odpowiednio skonfigurowane przyciągnięcie i załadowaną broń z potencjalnie śmiertelną linią, wartość ochrony przed bronią rośnie o połowę. W kontrolnym remisie D5 daje to 13,125 zamiast 8,75 i pozwala wyprzedzić premię 4 za apteczkę. To ocena zagrożenia przed rzutem. Nie rozstrzyga, kogo zaatakuje Viper.

Przy co najwyżej 2 HP z osłoną i utracie ostatniego strzału można odjąć od wartości odwrotu do 12 punktów. Warunki obejmują potwierdzoną regenerację, dostępny strzał partnera w tego samego wroga oraz śmiertelny zasięg stożka przed ruchem i po nim. Gdy ucieczka usuwa takie ryzyko lub brakuje dowodu, dodatkowy koszt wynosi zero. Dla liczb z D43 i spełnionych warunków koszt wynosi 10, więc 50,8527 spada do 40,8527 wobec 42,52 za strzał. Sam zapis v207 nie dowodzi spełnienia wszystkich tych warunków.

## 7. Odczyt i źródła obrażeń

Porównanie tego samego Launch.log v207 obejmuje 14 093 rekordy, 152 decyzje i 149 dopasowanych wyników. Odczyt Aid uwzględnia ograniczenie celności, obronę i wersję rejestratora. Przywraca 19 ocen adresatów w D2–5 oraz D89, razem 301. Cztery profile Faceless mają opis naturalnego ataku z efektu, z zakresem 3–4 i średnią 3,5 przed krytykiem. Brakująca broń podstawowa pozostaje nieznana.

W H412 Cemetery trafienie z reakcji i zgodna zmiana 4 → 0 HP pozwalają przypisać wskrzeszonego wroga do strat przeciwnika mimo braku wcześniejszej migawki. Bilans przeciwnika to 20 HP. W H1323 Gas Station bezpośredni zapis efektu wielocelowego i zmiana 5 → 1 HP wskazują `ScythingClaws`. Opis dotyczy tej samej zmiany HP, nawet jeśli główny wynik ma cel 0 i pudło. Odczyt niczego nie dodaje drugi raz.

## Weryfikacja

`test_squad_continuity_v208.py`, `test_reply_evidence_v208.py` i rozszerzone scenariusze sprawdzają metody UnrealScript na kontrolowanych danych, przejścia między etapami decyzji oraz odczyt raportów. Natywne usługi są zastąpione obiektami testowymi. Kontrola odwołań SDK nie potwierdza kompilacji ani wyniku operacji. Liczby z przykładów służą wyłącznie do porównania zachowania. Kod nie używa numerów decyzji, identyfikatorów konkretnych postaci ani współrzędnych prób.
