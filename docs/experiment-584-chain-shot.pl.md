# #584 · ChainShot

S8 Police Station. D72, zapis 6881, jednostka 63703, umiejętność 65237, broń 64974, cel 63781. D75, zapis 7199, ten sam strzelec i broń, cel 63786. W obu przypadkach AA_Success, input=True, freeaim=False, jeden cel. W zapisie 271 umiejętność 65250 ChainShot2 tej samej broni ma AA_Success i aż 21 celów, ale input=False. To nie jest lista celów dla gracza.

## Kontrakt wersji WOTC

X2Ability_GrenadierAbilitySet.uc, ChainShot, ChainShotDamagePreview, ChainShot2. Pierwsze wejście wymaga dwóch nabojów, bezpośrednio pobiera jeden. Drugą instancję uruchamia silnik zdarzeniem po trafieniu w ten sam cel. XComGameState_Ability.uc, ChainShotListener, GetShotBreakdown, NormalDamagePreview. Podgląd pary sumuje składowe nawet dla strzału, który może się nie odbyć. Obie instancje używają modyfikatora celności z szablonu. W przesłanym DefaultGameData_SoldierSkills.ini CHAINSHOT_HIT_MOD wynosi −15, CHAINSHOT_COOLDOWN wynosi 4.

## Wycena i zabezpieczenia v173

APX_NativeSkill rozdziela aktualne wejście od powiązanej instancji bez wejścia gracza. Sprawdza kontrolę, turę, własność, źródło broni, koszt natywny wraz z odnowieniem i wymaganiem dwóch nabojów, dodatkowe cele oraz bezpośrednie właściwości efektów obu strzałów. Odrzuca efekt wybuchowy, zły wyzwalacz, cywila, przejętą jednostkę, brak widoczności i cofnięcie zgody silnika. Przed aktywacją odświeża właściwy slot i potwierdza jeszcze raz gracza oraz budżet rozkazu. Drugie odrzucenie na tej samej aktualnej klatce zatrzymuje planistę. Wysyłany jest wyłącznie oryginalny ChainShot.

Kalkulator używa osobnego rozkładu szans i zwykłego podglądu obrażeń każdego strzału. Dla każdej wartości pierwszego trafienia rozdziela natychmiastową eliminację i przeżycie. Drugi strzał wnosi wartość wyłącznie przy przeżyciu po pełnym trafieniu. Średnia utrata jest ograniczona pozostałymi punktami wraz z tarczą. Pancerz i przebicie rozliczane są dwukrotnie, bez kredytu za możliwe późniejsze zmniejszenie pancerza. Przy 3 i 4 obrażeniach, 80% i 50% pełnego trafienia oraz 7 HP szansa eliminacji wynosi 40%. Przy 2 HP wynosi 80%.

To szacunek taktyczny. Używa równomiernego przybliżenia wewnątrz podglądu. Pomija dodatkowe obrażenia krytyczne, draśnięcia, obrażenia przy chybieniu i przyszłą zmianę warunków między trafieniami. Efekty środowiska po pośrednim zniszczeniu osłony pozostają niepewne. Przyjęta heurystyka odejmuje 4 punkty za użycie odnawialnej umiejętności i do 3 za prawdopodobne zużycie drugiego naboju. To wagi planisty, oddzielne od rzeczywistych kosztów gry. Bazowy zapis raw_min_damage i raw_max_damage nadal jest natywnym podglądem sumarycznym. Wycena slotu ma etap chain_value. Wybór, wynik wejścia i możliwy wynik automatycznej kontynuacji są odrębnymi obserwacjami.

Testy w tests/test_chain_shot.py używają podstawionych stanów silnika. Niezależne przeliczenie 5508 konfiguracji z wyliczeniem wyników obu strzałów zgadza się z rachunkiem drugiego rozkładu. Uzupełniono listę klas do kontroli pakietu po kompilacji.

## Kontrole

Lokalnie 3165 zaliczonych, 0 pominiętych, w tym 7 nowych testów z przejściem od decyzji przez zapis do odczytu ZIP. Odwołania SDK dla 69 klas i 31 nazw, git diff --check oraz odtworzenie 9 sesji i 676 wcześniejszych decyzji sprawdzone. Windows WOTC i gra pozostają do próby zbiorczej. Sprawdzić trafienie z kontynuacją, chybienie, dobicie, zużycie amunicji po każdej z tych sytuacji oraz zmianę strony przed rozkazem.
