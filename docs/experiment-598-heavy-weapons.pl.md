# #598 · RocketLauncher i ShredderGun

D0 w zapisach 251 i 386 zawiera dwie dostępne oferty gracza z celownikiem. RocketLauncher 65230 należał do 63703 i źródła 64983. ShredderGun 65359 należał do 63719 i źródła 65002. To obserwacja sprzętu, bez potwierdzenia konkretnego bezpiecznego kierunku.

X2Ability_HeavyWeapons definiuje oddzielne szablony. Oba używają X2AbilityCost_HeavyWeaponActionPoints, amunicji i wybuchowego efektu obrażeń. X2TargetingMethod_RocketLauncher nie korzysta z trajektorii granatu. Promień dotyczy lokalizacji po sprawdzeniu toru. ShredderGun używa X2TargetingMethod_Cone, który rozdziela pole kursora i lokalizację końca stożka.

## Wybór v180

APX_WeaponArea wymaga aktualnej oferty celownika, jednego naboju, właściciela, ekwipunku, dostępnego kosztu, natywnego trafienia i zgodnego kształtu. Obowiązuje przełącznik UseExplosiveGrenades. Nie używam broni z ukrycia. Rakieta wymaga bezpośrednio wolnego toru na poziomie podłogi, bez zastępowania przeszkody innym celem ani wyliczania wychylenia. Bezpieczeństwo promienia ocenia istniejące BlastIsSafe. Dla ShredderGun sprawdzam obie listy pól z kursora i przeliczonego końca stożka. Poza nimi musi znajdować się wykonawca. APX_EnvironmentTarget kontroluje chronione jednostki, obiekty, łupy i potencjalne skutki zniszczenia otoczenia. Ograniczenie do widocznych kierunków, limit 512 pól i okrąg opisany na rzucie stożka mogą odrzucić poprawny, ale niepewny strzał.

W obu dostarczonych konfiguracjach rakieta ma 5 ± 1, PlusOne 20, Pierce 0 i Shred 2. Druga broń ma 7 ± 1, PlusOne 58, Pierce 1 i Shred 2. Kod pobiera aktywne parametry i sprawdza zgodność z podglądem efektu dla celu dodatkowego. Na każdy odrębny cel liczy ważoną utratę HP i tarczy po pancerzu oraz przebiciu. Wartość to 8 za punkt straty, 65 razy prawdopodobieństwo eliminacji i 2 za punkt zdjętego pancerza przy przeżyciu. Przy ExplosiveFalloff stosuję ostrożnie połowę wartości strat bez premii za eliminację i pancerz. To przybliżenie, a nie symulacja miejsca upadku. Samotny cel musi uzyskać 65. Od sumy odejmuję 24 za zużycie broni i dodaję 6 jedynie gdy wywołanie ConsumeAllPoints potwierdza zachowanie AP przy więcej niż jednym punkcie.

Przed wykonaniem sprawdzam ponownie koszt, obszar, położenie, kolejność celów i właściciela. Zapis heavy_tiles wiąże alternatywę z pozycją sprzętu i wynikiem. tests/test_heavy_weapons.py współdzieli przygotowanie z KillZone i sprawdza oba wejścia oraz zapis i odczyt wyniku rakiety. Niezależnie porównano 2304 układy broni, pancerza, przebicia, HP z tarczą oraz opcji spadku obrażeń ze zliczeniem wszystkich 300 wyników dla danego układu.

## Kontrole

Lokalnie 3204 zaliczonych, 0 pominiętych, w tym 6 nowych testów z przejściem od decyzji przez zapis do odczytu ZIP. Odwołania SDK dla 70 klas i 31 nazw, git diff --check oraz odtworzenie 9 sesji i 676 wcześniejszych decyzji sprawdzone. Windows WOTC i gra pozostają do próby zbiorczej. Porównać obszary HUD, tor rakiety, amunicję i AP z Salvo i bez, oba źródła obrażeń, osłony oraz skutki uboczne.
