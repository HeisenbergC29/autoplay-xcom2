# Powiąż przewidywane pola z historią ruchu i fazą przeciwnika

[Plan po v195](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1#issuecomment-8185511745), [wynik](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8185510164). Zadanie [#646](https://github.com/HeisenbergC29/autoplay-xcom2/issues/646).

Odróżniać pola przewidywane od zapisanych w kontekście ruchu oraz faktycznego końca. Zarejestrować obserwatora, kierunek promienia i źródło prognozy. Sprawdzać alarm bez ingerencji w patrol.

## Próba zbiorcza

G D1 i D62, C D61, D98, D133 i D150. Zmienić współrzędne, wysokość, aktualność celu i dostępność historii.

## Zakres zmian

Porównujemy pełne XYZ proponowanej i wybranej ścieżki z MovementPaths gracza w kontekście StandardMove oraz oddzielnie z pozycjami zapisanymi w historii (również przy przerwaniu). Pole końcowe nie dowodzi przejścia przez wszystkie pola pośrednie. Limit wynosi 48 pól, a brak, nadmiar i niejednoznaczność mają oddzielne oznaczenia. Świadek na trasie i na końcu, kierunek obserwator → pole, aktualność celu oraz brak kierunków lub geometrii są częścią opisu wariantu. W JSON movement_review wiąże go tylko z taką samą trasą, jednostką, decyzją i historią. Zdarzenia alarmowe są obserwacjami, do kolejnego ruchu lub granicy tury z odcięciem luk i pauz. Nie przypisujemy ruchowi przyczyny alarmu ani punktom patrolu pewnego prawdopodobieństwa.

Dokładne wyniki kontroli tej rewizji i ograniczenia są w powiązanym PR. Testy fragmentów UnrealScript korzystają z kontrolowanych odpowiedzi silnika. Kompilację Windows WOTC i rozgrywkę oceniamy na jednej końcowej wersji.
