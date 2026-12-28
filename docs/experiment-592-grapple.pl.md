# #592 · Grapple

W starszej sesji przy D3 jednostka 63697 miała Grapple 65167 ze źródła 64973. Zapis 627 potwierdza AA_Success, wejście gracza i freeaim, bez listy celów. Nie ma w nim współrzędnych lądowania.

X2Ability_DefaultAbilitySet.AddGrapple wymaga jednego punktu bez zużycia i odnowienia 3. X2TargetingMethod_Grapple przekazuje jedną lokalizację. Grapple_BuildGameState wykorzystuje IsValidGrappleDestination do ustalenia wybitego okna, potem przenosi postać. Własne sprawdzenie dostępności miejsca widocznego dla gracza oraz odrzucenie okna przed rozkazem są niezbędne.

## Wybór v177

Przy wybranym nieawaryjnym ruchu w walce można zachować AP na tym samym polu. Wymagam zainstalowanego źródła, bieżącej własnej oferty, darmowego kosztu z dostępnym AP i odnowieniem oraz dokładnie jednego dopasowania w X2GrapplePuck.HasGrappleLocations. Współrzędne pochodzą z TileLocation, a zmiana wektora nawet w obrębie pola unieważnia wysłanie. Wykluczam ostrzeżenie WillBreakWindow oraz oddzielny WindowToBreak z IsValidGrappleDestination. Pole musi być wolne i bez blokującego zagrożenia.

Scenariusz zachowuje wartość wybranego ruchu. Przy tym samym punkcie końcowym pierwszeństwo ma zachowanie wszystkich AP przez Grapple przed zachowaniem tylko jednego punktu na atak przez RunAndGun. Brak bonusu do wyniku całej trasy. Odnowienie może zostać zużyte jedynie dla oszczędności realnego ruchu w obecności przeciwnika. Po przyjęciu kontroler zapamiętuje początek i koniec ruchu. Raport odróżnia sprawdzenie grapple_landing od rozkazu na współrzędne i wyniku.

Ocena dodatkowego kontaktu obejmuje nowe rozpoznanie w miejscu lądowania. Wykluczam z niej jedynie widocznego członka zweryfikowanej grupy po reakcji bez oczekującej kolejnej. Niejednoznaczność widoczności innych grup lub brak budżetu oznaczają rezygnację. Obowiązują warunki wyboru zwykłej trasy. To ogranicza działanie do wspólnych miejsc docelowych. Nie ma dodatkowej trasy po lądowaniu ani prognozy wykrycia w następnej turze.

Testy tests/test_grapple.py z podstawionymi granicami SDK plus 2304 niezależne kombinacje celu, okna, zajętości, kontaktu, zagrożenia, sprzętu, właściciela, dostępności, stanu historii i współrzędnych. Po dopisaniu brakujących flag mobilności w danych testowych powtórzono pięć modułów i zweryfikowano wyniki wszystkich 247 modułów.

## Kontrole

Lokalnie 3187 zaliczonych, 0 pominiętych, w tym 5 nowych testów z przejściem od decyzji przez zapis do odczytu ZIP. Odwołania SDK dla 69 klas i 31 nazw, git diff --check oraz odtworzenie 9 sesji i 676 wcześniejszych decyzji sprawdzone. Windows WOTC i gra pozostają do próby zbiorczej. Porównać pole docelowe i pozycję po Grapple, zachowane AP, brak zniszczenia okna oraz odrzucenie przy ryzyku kontaktu lub zajęciu miejsca przez inną jednostkę.
