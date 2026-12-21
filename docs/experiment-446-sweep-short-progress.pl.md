# Krótki ruch przed zatrzymaniem w Sweep (#446)

## Punkt odniesienia

W v126 przy starcie (0,0) i celach (11,0) oraz (120,0) pojedynczy
krok na (1,0) przy koszcie 1, niezmienionym ryzyku i wsparciu oraz
bez kary pamięci ma zysk 2,75. Zwykły próg wynosi 4. Krok na (1,1)
zbliża do celu o około 0,95 pola i odpada przed odczytem kosztu.
To dwa kontrolowane przykłady. Z raportu v125 nie można ustalić
przyczyny odrzucenia poszczególnych pól w Gas Station.

## Scenariusz do zbiorczej próby

W Legacy Operations, Blast from the Past, Gas Station na Dowódcy
sprawdzić utratę kontaktu, gdy pozostał cel Sweep i żołnierz ma 2 AP.
W miarę możliwości powtórzyć obserwację przy kilku wykonawcach.
Sprawdzić wybór, bezpieczeństwo całej drogi, wykonany rozkaz,
faktyczne przesunięcie oraz pozostałe AP. Przy braku drogi sprawdzić
powód zatrzymania i brak powtórnego szukania po OFF/ON bez zmiany
historii. Nie trzeba wymuszać sytuacji podczas rozgrywki.
