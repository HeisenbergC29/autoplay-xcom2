# Koszt czekania przy zerowym zapasie cywilów, #546

## Punkt wyjścia w v157

W Police Station (S8, v125) w turze 10 przez D85–87 oddział przeładowywał
broń, a w D88–93 włączał czuwanie. W 39 wpisach candidate było
6 przeładowań, 28 czuwań i 5 czuwań z pistoletem. Q8404 potwierdza
włączenie ostatniego czuwania w H2479. Nie ma przypisanego wyniku strzału
reakcyjnego. Przy zakończeniu w H2547 pozostało pięciu cywilów przy
wymaganych sześciu. Nie da się na tej podstawie wywnioskować, że
dostępna była konkretna interwencja. Według testera kody dotyczące AP
i ukrycia były wyłączone w czasie pracy Autoplay.

Przy wyniku bazowym 44 i szansie eliminacji 0,8 dotychczasowe
CivilianAttackScore daje 68 dla wroga blisko cywila i 44 poza promieniem.
Sama odległość nie rozróżnia przypadków z linią ognia i za ścianą.
Trzeba zachować możliwość uzyskania 188 za ocenioną na 100% eliminację
ostatniego przeciwnika w aktywnym celu Sweep (S6 D102).

W kontroli #544 na sześciu żołnierzach bez zwykłej drogi, dla ekspozycji
8 na kroku pośrednim dodatkowe zbliżenie otrzymuje 43,51265 punktu.
Wygrywa z 2 i 12, przegrywa z 70. Przy 8,1 droga zostaje odrzucona.
