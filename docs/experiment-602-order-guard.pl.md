# #602 · Ostateczna kontrola wykonawcy i źródła

Zmiana strony po przygotowaniu rozkazu unieważnia założenia planisty. Dotyczy to ruchu, zwykłych akcji oraz broni celowanej. Wiedza o przeciwnikach i dane mapy nie są źródłem uprawnień. Dla każdej czynności decyduje bieżący gracz, jego oferta oraz kontrolowany wykonawca.

W starszych raportach dwie wyrzutnie lub dwa identyczne granaty nie są wymienne. Raport ma zachować jednostkę, identyfikator wejścia, broń i amunicję przez ofertę, rozkaz i wynik. Przy częściowych danych nie przypisuje skutku przez samą zgodność nazwy.

## Weryfikacja v182

APX_OrderGuard zapamiętuje obiekt aktywacji, nazwę, stan mapy i obie instancje sprzętu przed diagnostyką. Używa APX_NativeSkill.CurrentActor, porównuje referencje z listą wyposażenia i historią oraz odczytuje jeden aktualny wpis z X2TacticalGameRuleset.GetGameRulesCache_Unit. Odrzuca cudzą turę, jednostkę niedostępną lub kosmetyczną, bierny efekt, zmianę właściciela, rozbieżność nazwy, wymianę przedmiotu, nieaktualny koszt, zmieniony wybór i niejednoznaczną ofertę. Obowiązuje natywne AA_Success. Wymagam potwierdzonego źródła broni i oddzielnego granatu dla LaunchGrenade. ThrowGrenade wskazuje sam granat jako broń. W 166 wcześniejszych wierszach LaunchGrenade z aktywnym celownikiem występowała referencja do amunicji.

Porównuję bieżący slot, cel główny i uporządkowane dodatkowe cele. Dla broni z celownikiem obszar musi przejść własne ponowne sprawdzenie, a syntetyczny slot nie może udawać oferty silnika. Osobno zachowano Grapple oraz PlaceEvacZone z ponowną kontrolą bezpieczeństwa strefy. Przy ruchu XComTacticalController.GameStateMoveUnitSingle pobiera jednostkę z identyfikatora wizualizacji. Sprawdzam tę zgodność, początek trasy i legalną ofertę StandardMove przed wyczyszczeniem punktów gracza.

Kontroler sprawdza jeszcze bieżący stan gry i właściciela wejścia. Przy odmowie w tym samym stanie zapisuje player_order_rejected i ponawia planowanie jeden raz. Powtórzenie odmowy przerywa automat. Zmiana historii odrzuca starą decyzję. Odrębne kontrole poszczególnych planistów i odmowa silnika zachowują własne przyczyny. Nie powstaje dodatkowe polecenie reakcji ani polecenie przeciwnika.

Testy tests/test_order_guard.py obejmują obie ścieżki wysłania z podstawionym wywołaniem silnika, wycofanie kontroli, anulowanie, prawidłowy powrót, drugi granat o identycznej nazwie i osobny zapis dwóch właścicieli w jednym ZIP. Starsze próby wyboru trasy kończą się na swojej obserwacji albo używają poprawnej zgody na wejściu do już przetestowanej ścieżki wysłania. Po poprawieniu zakresu wspólnego testu powtórzono pełny zestaw. Niezależnie wyliczono 4096 kombinacji warunków zgody. Również dodatkowe porównanie liczby argumentów w 3886 rozpoznanych wywołaniach z 317 deklaracjami SDK nie wykazało rozbieżności. Nie obejmuje to wszystkich typów, dynamicznych wywołań ani kompilacji.

[Instrukcja budowania i wspólnej próby Windows WOTC](trial-v182.pl.md). W szczególności sprawdzić #504 przed ponowną kwalifikacją dotąd nierozpoznanych funkcji RevivalProtocol i regeneracji.

## Kontrole

Lokalnie 3219 zaliczonych, 0 pominiętych, w tym 8 nowych testów z przejściem od decyzji przez zapis do odczytu ZIP. Odwołania SDK dla 72 klas i 31 nazw, git diff --check oraz odtworzenie 9 sesji i 676 wcześniejszych decyzji sprawdzone. Windows WOTC i gra pozostają do próby zbiorczej. Sprawdzić zmianę strony, legalne odzyskanie kontroli, ruch i dwie różne wyrzutnie. Wspólna próba obejmuje także diagnostykę #504, bez domyślnej akceptacji nierozpoznanej funkcji.
