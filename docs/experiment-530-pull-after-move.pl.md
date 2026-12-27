# Przyciągnięcie po ruchu przeciwnika (#530)

## Obserwacje i SDK

W S9 Gas Station D3 odległość od Vipera 63497 zmalała z 21,94 do 16,41 pola. Bez zmiany jego pozycji oba dystanse przekraczają zasięg przyciągnięcia. Dopiero po D7 widać trafienie. W D43 żołnierz 63486 miał 2 HP i 1 AP. Odległość od Vipera 63509 zmalała z 11,40 do 10,44 pola przy braku linii między polami. Związanie po D44 nie przesądza o dostępności akcji w D43.

W DefaultAI.ini gry i SDK TryGetOverHere występuje również w ViperRedLastActionSelector. Wcześniejsze gałęzie i inne cele nadal mogą zmienić wybór AI. CreateGetOverHereAbility wymaga jednego punktu i przyznaje osobny punkt GOHBind dla kontynuacji. Odczytujemy instalację na konkretnej jednostce. GiveStandardActionPoints rozróżnia przyszły zwykły przydział i punkty utracone przez ogłuszenie. UpdateAbilityCooldowns działa w TurnPhase_Begin. Nie zakładamy odnowienia po każdym ruchu ani po przekazaniu sterowania między graczami.

W trzech obserwacjach trasy Vipera w bieżącej misji APX_FlankRoute.Read wykazał koszt solvera 1,5, modyfikator i pustą listę typów przejść. Taki zapis pozostaje niepewny. W prognozie szukamy dodatkowego dowodu z X2PathSolver.BuildPath dla konkretnej jednostki i GetPathPointsFromPath. Sam odczyt ścieżki nie wydaje polecenia ruchu ani nie zmienia decyzji AI.

## Co robi v150

APX_AidExposure porównuje pola żołnierza w tej samej ocenie ruchu bojowego co w [v148](experiment-524-pull-geometry.pl.md). Dla najsilniejszej obecnej linii z możliwym związaniem pomija dodatkową prognozę. Dla pozostałych uprawnionych celów sprawdza jedną możliwość ruchu przeciwnika przed przyciągnięciem. Wyliczenie nie zmienia listy legalnych akcji, walidacji wykonawcy, priorytetów misji, ceny Aid Protocol ani zachowania AI.

### Punkty i zdolności

- APX_PullApproach czyta z historii konkretnego przeciwnika, jego właściciela, ruch oraz zdolności powiązane przez [v147](experiment-522-pull-bind.pl.md). Sprawdza unieruchomienie, bieżącą zdolność działania, ogłuszenie, jawne wykluczenia efektów i odnowienie. Wykorzystuje APX_FlankForecast.ReadShotEffectCondition bez wywoływania kodu wyboru AI.
- Liczba pozostałych zwykłych punktów teraz jest obserwacją. Przyszły budżet to StandardActionsPerTurn pomniejszone o StunnedActionPoints, z dolną granicą zero. Obejmuje zwykłą turę bez innych zmian stanu. Brak standardowych AP podczas tury gracza nie przekreśla ruchu po przydziale. Dodatkowe punkty, aktywacja patrolu, przerwania i inne modyfikacje inicjatywy nie są gwarantowane.
- Dla przyciągnięcia sprawdzamy osobno iCooldown i licznik właściciela GetCooldown. Dodatni licznik wyłącza dodatkową prognozę. Dla możliwego związania sprawdzamy też odnowienie powiązanej zdolności. Gdy dostępne jest tylko przemieszczenie, nie doliczamy obrażeń Bind. Warunkowa prognoza zachowuje działanie poprzedniej oceny bieżącej linii także przy brakach danych.

### Trasa i geometria

Skan obejmuje osiem kierunków po poziomie przeciwnika. Każdy ma do trzech próbek oddalonych o jedno pole, połowę i pełny zasięg zwykłego ruchu. Odległość do próbkowania ograniczamy do 32 jednostek kosztu i skracamy na przekątnej. Pomijamy duplikaty. Do 24 odczytów BuildPath na źródło współdzielą wszyscy żołnierze, warianty zdolności i rozważane pola tej decyzji. Ograniczenie dotyczy kosztu obliczeń. Brak potwierdzonego wariantu nie dowodzi bezpieczeństwa.

APX_FlankRoute.Read pozostaje czytnikiem ścieżki bez jednostki. Nowa prognoza współdzieli z nim ReadTile. Korzysta z niezależnej ścieżki BuildPath od aktualnej pozycji konkretnej jednostki z wyłączonym ograniczeniem do bieżących AP. Nie odświeża pamięci podręcznej AI. Weryfikuje kolejne pola, możliwość zakończenia ruchu, wysokość podłogi, zajętość i zwykłe punkty przejścia bez przenikania. Odrzuca niepotwierdzoną geometrię, skoki poziomu i przejścia specjalne. Cena ruchu z APX_FlankForecast.ReadMovementCost wynika z kosztu solvera i aktualnej mobilności. Jest to oszacowanie. Gra wylicza wzrost kosztu akcji z własnej listy kosztów wzdłuż zleconej drogi.

Przejście przez przyszłe pole gracza jest wykluczone. Droga przez jego właśnie zwolnione pole wymagałaby potwierdzenia na zmienionej mapie, więc nie podnosi oceny. Dla miejsc lądowania APX_PullGeometry odróżnia zajęte pole docelowe od zwolnionych pozycji początkowych obu stron. Gdy uczestnik odchodzi, pozostali aktorzy i inne jednostki nadal blokują miejsce. Zestaw sąsiadów zależny od żołnierza odczytujemy osobno. Sprawdzamy zasięg w trzech wymiarach, linię z możliwej pozycji i widoczność z domyślnej pozycji przy lądowaniu. Nie przestawiamy żadnej jednostki.

### Ocena i przykłady kontrolne

Przyjąłem wagę 0,60 dla potwierdzonej ścieżki otwierającej linię. Jest wyższa od 0,35 stosowanej w v148 przy niepewnej linii i niższa od 1 dla linii bez dodatkowego ruchu. Wymaga wydania akcji i wyboru AI spośród kilku możliwości. To heurystyka do sprawdzenia w grze, bez interpretacji jako szansa ataku. Stosujemy maksimum zwykłego ryzyka, progów bez ruchu i progów po ruchu. Dla każdego wariantu osobno stosujemy wynik [v149](experiment-528-bind-impact.pl.md) tylko przy możliwym związaniu.

| Próba na danych kontrolnych | Bez ruchu wroga | Po możliwym ruchu | Wynik |
| --- | --- | --- | --- |
| D3, 5 HP, 2 AP, cel po ruchu | Poza zasięgiem | Możliwe związanie | Ryzyko pola rośnie z 3,6907 do 21,6. Przy ryzyku początkowym 77,5055 ruch pozostaje dopuszczony. |
| D43, 2 HP, 1 AP, obie pozycje | Próg 25,2 | Próg 43,2 | Brak wymaganej poprawy o 8. Ruch odrzucony. |
| Bezpośrednie związanie niedostępne przez odnowienie po ruchu wroga, sama linia otwarta | Poza zasięgiem | Tylko przemieszczenie | Próg 7,2. |
| Brak potwierdzonej trasy przy 96 polach i drugim żołnierzu | Zachowana ocena v149 | Próbka niepełna | Łącznie 24 wywołania solvera jednego przeciwnika. |

Przy D3 odtwarzamy odległości 21,9374 i 16,4088 z funkcji TileDistance raportu, która mnoży różnicę Z przez 0,5. Dla zasięgu zdolności stosujemy pozycje świata. Współrzędne względne, wolne pola, trasy i możliwości nowej linii są danymi kontrolnymi. Raport nie pozwala potwierdzić dokładnego wyniku tych decyzji po aktualizacji.

### Raport i próba zbiorcza

Znacznik `pull_geometry` zachowuje obecną linię i dodaje `origin_approach` oraz `end_approach`. Po statusie podaje AP teraz, budżet warunkowy, koszt przyciągnięcia, odnowienie lokalne, wspólne i oczekiwanie na Bind. Wartość −1 oznacza brak odczytu. Po skanowaniu dopisuje liczbę zapytań, liczbę obsługiwanych tras i pierwszą lukę. Dla `possible` dołącza współrzędne proponowanego źródła, koszt, punkty ruchu, wariant lądowania, ID ruchu, bieżącą pozycję źródła i mobilność. Analizator wylicza oba progi, waliduje wspólne pola i rozdziela obserwację, propozycję, dopasowanie rozkazu oraz jego późniejszy wynik. Brak przewagi żadnej próbki nie oznacza braku innych dróg.

Po zakończeniu kolejki skompilować wskazane przez LEAD źródła zawierające v150. W WOTC na Dowódcy, z pełnym wywiadem i kodami wyłączonymi przed autoplay, odtworzyć odpowiedniki D3 i D42–47. Zestawić linię za przeszkodą, ruch otwierający kąt, drogę zużywającą wszystkie punkty, zajęte otoczenie, zmianę poziomu i odnowienie po użyciu zdolności. Porównać koszt z zasięgiem jednego ruchu, liczbę zapytań, właściciela rozkazu i działania podjęte później przez natywne AI. Szczególnie sprawdzić rodzaje punktów przejścia i przypadki `path_unconfirmed`. Testy fragmentów UC z atrapami silnika nie weryfikują działania natywnej funkcji BuildPath w misji. Kompilacja Windows i gra pozostają do próby zbiorczej.
