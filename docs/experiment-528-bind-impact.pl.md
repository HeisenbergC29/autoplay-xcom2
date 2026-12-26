# Pierwszy skutek związania przez Vipera (#528)

W Gas Station (S9 v141) H382, H1320 i H1497 mają źródło Bind, efekt celu o indeksie 2, bez przedmiotu. W H1320 obrażenia 3 przy 2 HP oznaczają utratę 2 HP. W H1497 żołnierz przeżył z 1 HP. Późniejsze 2 obrażenia w H1557 pochodzą z BindSustained. Po D46 przyciągnięcie chybiło.

## Podstawa w SDK

- X2Ability_Viper.CreateBindAbility wiąże osobno cel i źródło. DeadEye trafia przy wykonaniu. Punkt do zakończenia związania dostaje źródło. Kierunkowe obrażenia świata są osobnym efektem.
- X2StatusEffects.CreateBoundStatusEffect i BoundEffectAdded zerują mobilność i ustawiają unieruchomienie. X2AbilityTemplate.GetShooterEffectExclusions zwykle wyklucza Bound. Można to pominąć w deklaracji. Samo związanie nie dokumentuje wyzerowania wszystkich AP.
- X2Effect_ViperBindSustained zmienia obrażenia późniejszej zdolności dopiero po odpowiedniej liczbie pełnych tur. Ten etap nie prognozuje podtrzymania ani ratunku.
- DefaultGameData_WeaponData w grze i SDK podaje 2 obrażenia bez rozrzutu, z premią 1 w 25% przypadków i przebiciem −1. X2Effect_ApplyWeaponDamage.CalculateDamageAmount odejmuje przebicie tylko przy dodatnim pancerzu. Po redukcji dodatnie obrażenia wynoszą co najmniej 1 przed osłoną.

## Model v149

W ocenie ruchu gracza APX_AidExposure korzysta z APX_BindImpact tylko po rozpoznaniu związania (#522) i możliwego lądowania w jego zasięgu (#524). Jedna decyzja współdzieli wynik dla pary jednostek i konkretnego ID zdolności. Zmiana historii, przebudowa świata lub utrata jednostki unieważniają odczyt. Wycena Aid Protocol pozostaje na skali v148. Żaden odczyt nie uprawnia do wydania rozkazu wrogowi.

**Warunek obliczenia** to wykonane związanie. DeadEye w X2AbilityToHitCalc_DeadEye.RollForAbilityHit daje trafienie. Zerowe pole szansy w relacji z wykonania nie rozstrzyga o pudle. Osobną niewiadomą jest to, czy AI wybierze i trafi przyciągnięciem, czy cel wyląduje na właściwym polu i czy nastąpi związanie. Nie losujemy i nie przenosimy jednostek w celu wykonania podglądu.

**Obrażenia** pochodzą z jednego efektu celu X2Effect_ApplyWeaponDamage bez przedmiotu. Weryfikujemy typy ViperCrush i Melee, odporności, deklarację bez rozrzutu, oba końce podglądu i ich modyfikatory. Zachowujemy wagi z PlusOne. Uwzględniamy przebicie atakującego, pancerz po zniszczeniu jego części i osłonę. Wykorzystujemy APX_BindMiss.PostShieldDamage po przeliczeniu ujemnego przebicia. Prognoza opisuje obecne modyfikatory. Przyszłe efekty, podtrzymanie i ewentualne zmiany otoczenia pozostają poza obliczeniem. Spadek HP do zera może oznaczać również wykrwawianie.

**Akcje** liczymy z aktualnej listy gracza. Zliczamy dostępne zdolności wejściowe, po jednej na zdolność, niezależnie od liczby celów. Wśród nich oznaczamy jawne wykluczenia Bound oraz wymaganie zerowej wartości unieruchomienia jak w AddStandardMoveAbility. To dolna granica liczby zablokowanych zdolności. Pozostałe mogą mieć inne warunki. Nie prognozujemy liczby AP ani gwarantowanych akcji po związaniu. Ostatniego zdolnego do działania wyznacza brak innego lokalnego członka oddziału spełniającego IsLocalSoldier i IsAbleToAct. Wydane AP lub sama blokada ruchu nie dowodzą utraty zdolności działania.

### Skala ryzyka

Dla p równego warunkowemu prawdopodobieństwu wyczerpania HP mnożymy próg v148 przez `1 + p`. Jeśli to ostatni zdolny do działania, dodajemy do mnożnika `0,5 × (1 − p)`. To założenie taktyczne do weryfikacji w grze. Gałąź przeżycia z unieruchomieniem ostatniego żołnierza waży połowę dodatkowego kosztu spadku HP do zera. Bierzemy maksimum ze zwykłego ryzyka i progów wszystkich źródeł. Przy niepewnej linii pozostaje waga 0,35 z v148.

| HP bez ochrony | P(HP = 0 po Bind) | Próg przy pełnej linii | Próg dla ostatniego |
| --- | --- | --- | --- |
| 2 | 100% | 72 | 72 |
| 3 | 25% | 45 | 58,5 |
| 5 | 0% | 36 | 54 |

Przy identycznym ryzyku początkowym 46 poza zasięgiem i koszcie zwykłym pola docelowego 3 tylko próg 36 daje wymaganą redukcję o co najmniej 8 przy ostatnim AP. To przykład kontrolny dla ruchu bojowego, bez nadrzędnego priorytetu misji.

### Odczyt

W znaczniku `pull_geometry` pola `origin_impact` i `end_impact` opisują najsilniejsze źródła odpowiednio na początku i końcu. Wartość `not_applicable` oznacza brak podstaw do wyceny związania na danym polu. Przy braku danych utrzymujemy próg v148 i zapisujemy przyczynę. Przykładowo `defense_unknown` obejmuje nierozstrzygnięte efekty, efekt Rupture i mechanizmy przeżycia, `preview_unknown` obejmuje niespójny podgląd, `actions_unknown` niekompletne dane wykonawcy. Pozostałe przyczyny to `source_unknown` oraz `hit_unknown`.

Dla `preview` lub `immune` po statusie następują liczby oddzielone przecinkami. Kolejność to HP, uwzględniona osłona, uwzględniony pancerz, przebicie, dolny i górny wynik, procent premii, procent wyczerpania HP, flaga ostatniego, liczba dostępnych akcji i liczba jawnie wykluczonych. Przy odporności wyniki obrażeń i przebicie są zerowe. Analizator oblicza osobno obrażenia po ochronie i faktycznie możliwy ubytek HP. Odrzuca uszkodzone porównanie. Nadal odróżnia obserwację, odrzuconą próbkę, propozycję i potwierdzony rozkaz.

### Zbiorcza próba Windows WOTC i gry

Po zakończeniu kolejki skompilować wskazane przez LEAD źródła zawierające v149. Na Dowódcy, z pełnym wywiadem i kodami wyłączonymi przed autoplay, odtworzyć odpowiedniki sytuacji D12 i D44–47 w Gas Station. Porównać pole w zasięgu z polem poza zasięgiem przy 2, 3 i 5 HP. Powtórzyć z osłoną, pancerzem i ostatnim zdolnym do działania. Sprawdzić próg, listę akcji, właściciela, rozkaz i wynik w kolejnych stanach historii. Oddzielić pudło, pierwsze obrażenia, uwolnienie, późniejsze podtrzymanie i śmierć. Zanotować też brak danych. Testy Python wykonują fragmenty UC z zastąpionymi wywołaniami natywnymi. W tej zmianie nie wykonano kompilacji Windows ani próby w grze.
