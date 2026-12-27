# Próba dodatkowego podejścia do cywila, #544

## Dowody przed zmianą

W Police Station (S8, v125) od D73 do D93 uratowano 0 cywilów,
pozostało 6, wymagano 6. W D83–88 sześć kolejnych wpisów Q7817,
Q7859, Q7888, Q7986, Q8017 i Q8055 wskazywało brak wolnych prób.
Nie sprawdzono żadnego dodatkowego podejścia. W trzynastu innych
decyzjach ostatnią przeszkodą była ekspozycja, w dwóch ważniejszy
plan. Te dane nie przesądzają, czy istniała bezpieczna droga.
Uwzględniamy stan podczas działania Autoplay. Według testera kody
dotyczące AP i ukrycia były wtedy wyłączone.

## Kontrola na v156

W test_civilian_rescue_choice, przy 6 pozostałych i 6 wymaganych,
tylko żołnierz 100 miał dodatkowe pole (2,1,1). Pięciu żołnierzy
zużyło 20 zwykłych prób i 4 dodatkowe. Wybrano postęp ku cywilowi
20 za 55,51265. W odwrotnej kolejności 100 znalazł się na piątym
miejscu i nie sprawdzono jego drogi. Przy sześciu żołnierzach obie
kolejności dały 24 zwykłe próby, 0 dodatkowych i zachowanie planu
za 2. Gdy szósty żołnierz mógł dojść bezpośrednio do pierścienia
ratunku, wygrał za 105 po 23 próbach w obu kolejnościach.
