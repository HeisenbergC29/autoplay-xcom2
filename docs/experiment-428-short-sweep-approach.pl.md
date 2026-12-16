# Krótkie podejście w Sweep przed zatrzymaniem (#428)

W Cemetery na Dowódcy w v111 w turze 7 decyzja 51 zakończyła się zatrzymaniem. Pięć osób z 2 AP wykorzystało kolejno 9, 9, 10, 10 i 10 próbek. Każda próba skończyła się wynikiem `sweep_local_no_safe_endpoint`. Do budowy lokalnej drogi nie doszło. Raport nie rozstrzyga, czy poza próbką istniało bezpieczne podejście. W decyzji 52 po ponownym włączeniu historia nadal miała indeks 884 i próba się nie powtórzyła.

## Scenariusz do zbiorczej próby

1. W Legacy Operations, Blast from the Past, Cemetery włączyć zapis przed turą, w której pozostał cel Sweep i nie ma bezpośredniej walki. Odszukać próby po niepowodzeniu wyznaczenia drogi do dwóch różnych celów.
2. W obrębie jednej decyzji odczytać `sweep_stop_alternative` dla kolejnych żołnierzy. Zestawić pola, próby budowy, wykonawcę i końcowy rozkaz. Przy ruchu sprawdzić przebytą trasę, zmianę odległości do celu i pozostałe punkty akcji.
3. Przy braku drogi sprawdzić przyczynę zatrzymania. Jeżeli po ponownym włączeniu stan gry jest ten sam, próba nie powinna się powtórzyć. Po zmianie stanu sprawdzić, czy nowe dane pozwalają na ponowną ocenę.

Warianty niewystępujące w rozgrywce pozostają niesprawdzone. Kompilacja Windows WOTC i gra **NOT RUN**.
