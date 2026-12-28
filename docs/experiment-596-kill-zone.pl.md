# #596 · KillZone

W zapisie 190 przy D0 jednostka 63697 miała wejście 65172 z broni 64966. Celownik swobodny, lista celów pusta. Oferta nie dowodzi bezpiecznego kierunku ani przyszłego trafienia.

X2Ability_SharpshooterAbilitySet.KillZone sprawdza AP broni i co najmniej jeden nabój, rezerwuje akcję oraz oznacza stożek dla KillZoneShot. Konfiguracja odnowienia to 4. X2TargetingMethod_Cone odróżnia pozycję kursora od końca wydłużonego kierunku. X2Effect_MarkValidActivationTiles korzysta z lokalizacji w kontekście. Dopiero reakcja wymaga amunicji, odpowiedniego pola oraz żywego widocznego przeciwnika spełniającego warunki silnika.

## Wybór v179

APX_WeaponArea sprawdza ofertę, źródło, koszty, rezerwę, związaną instancję KillZoneShot i dwa natywne zdarzenia ruchu oraz ataku. Obowiązuje dotychczasowe weto bezpieczeństwa ostrzału reakcyjnego. Rozważam tylko odsłoniętego wykonawcę. Źródłem celów są widoczni przeciwnicy. Punkt na podłodze z połową wysokości kondygnacji musi być dostępny zasięgowi kursora. Gra wybiera aktorów według tego punktu, a do kontekstu trafia wektor o długości stożka z poprawką wysokości wylotu broni.

Sprawdzam rzeczywiste pola oznaczone przez grę i wykluczam obecność chronionych jednostek także poza przefiltrowaną listą. Każdy odrębny przeciwnik należy do listy i stożka, nie ma aktywnego znacznika KillZoneTarget ani wyłączenia z walki. Wymagam dwóch kandydatów i dwóch nabojów, chociaż sam silnik pozwala na rezerwę przy jednym. Oczekiwanie reakcji wyceniam po 14 punktów za możliwość do limitu amunicji i czterech okazji, minus 6 za odnowienie. To ocena przyszłej okazji. Żadna reakcja nie jest wymuszona ani zaliczona jako pewne obrażenia.

Po podglądzie sprawdzam stan mapy i gracza, źródło, wektor, każdy indeks, koszt i bezpieczeństwo. Testy tests/test_kill_zone.py z podstawionymi granicami SDK rozdzielają celowanie i pola aktywacji. Zapis zone_tiles poprzedza faktyczny rozkaz. Dodatkowo sprawdzono 2560 kombinacji kontrolnych. Po rozdzieleniu zakresu porównań powtórzono moduły KillZone i Mimic Beacon. Potwierdzono wynik wszystkich 249 modułów.

## Kontrole

Lokalnie 3198 zaliczonych, 0 pominiętych, w tym 5 nowych testów z przejściem od decyzji przez zapis do odczytu ZIP. Odwołania SDK dla 70 klas i 31 nazw, git diff --check oraz odtworzenie 9 sesji i 676 wcześniejszych decyzji sprawdzone. Windows WOTC i gra pozostają do próby zbiorczej. Porównać obie lokalizacje i oznaczone pola z HUD, koszt rezerwy, stan amunicji i niezależne wyniki reakcji po ruchu oraz ataku przeciwnika.
