# Ostatni żołnierz i ostatni punkt akcji

[Zadanie #352](https://github.com/HeisenbergC29/autoplay-xcom2/issues/352)

## Próba w WOTC

W końcówce walki porównaj decyzje ostatniego zdolnego do działania żołnierza
z jednym punktem akcji. Sprawdź sytuację, w której przewidywane obrażenia
nie wystarczą do eliminacji, oraz sytuację z pewną eliminacją. Przy ruchu
sprawdź dostępność całej trasy, ryzyko w punkcie wyjścia i na końcu oraz to,
czy przeciwnik rzeczywiście mógł odpowiedzieć w następnej turze.

## Kiedy zmienia się wybór

Od `mission-report-v86` kontroler zachowuje jedną przegraną propozycję zwykłego
ruchu bojowego. Po wyborze najlepszej akcji porównuje ją z ruchem tego samego
żołnierza. Jeżeli inny członek drużyny nadal jest zdolny do walki, obowiązuje
zwykły wybór także wtedy, gdy sojusznik wydał już wszystkie punkty akcji.

Porównanie dotyczy ujawnionego żołnierza z jednym zwykłym AP i legalnego
strzału w jeden widoczny cel. O wyborze decydują koszt, sposób celowania,
efekty, szablon użytego przedmiotu i podgląd obrażeń z gry. Zdolności
z osobnym podglądem, niestandardowymi efektami albo zachowujące AP pozostają
przy dotychczasowej ocenie. Pierwszeństwo zachowują m.in. ewakuacja,
aktywny licznik, pilna pomoc, ratunek cywilów i reakcja na oznaczone pole.

Jeśli nominalne obrażenia po pancerzu mogą wystarczyć do eliminacji, zostaje
strzał. Sprawdzany jest też znany dolny próg obrażeń przy pudle. Osobno
odczytywane są szansa krytyczna, podstawowy bonus krytyczny oraz zadeklarowane
procenty ulepszeń dających eliminację lub zwrot akcji. Procenty z szablonów
nie obejmują wszystkich premii kampanii, odporności ani efektów pasywnych.
Kod nie uruchamia losowania. Szanse warunkowe zwiększają wymaganą poprawę
oceny pola z 50% do maksymalnie 90%. To heurystyka, a suma wag nie wyraża
prawdopodobieństwa przeżycia. Pełny zwrot lub warunkowa eliminacja przy
100% odpowiedniej szansy chronią strzał przed zastąpieniem.

Ruch musi kosztować jeden AP. Kontroler ponownie sprawdza aktualność
decyzji i ograniczenia powrotu na odwiedzone pole. Na trasie nie może być
szkodliwego pola ani ryzyka większego niż w punkcie wyjścia. Poprawa musi
wynieść co najmniej 8 punktów i spełnić wymagany próg procentowy. Wzrost
ryzyka z innego kierunku do co najmniej 8 punktów blokuje zmianę.
Sprawdzenie obejmuje najwyżej 32 pola, 24 znane kontakty i 8 widocznych.

Dodatkowo musi zniknąć przynajmniej jedna rozpoznana możliwość zadania
obrażeń wystarczających do wyczerpania HP i tarczy. Dla ataku wręcz
sprawdzamy nominalny zasięg ruchu i ataku z uwzględnieniem kosztu akcji.
Dla strzału porównujemy linię z aktualnego pola oraz jedną próbę strzału
z sąsiedniego pola po ruchu. Ta próba wymaga potwierdzenia drogi, geometrii
i pozostałych AP. Zachowana groźna odpowiedź, zaobserwowane uzbrojenie
reakcji albo niepełne dane o sprawdzanej odpowiedzi blokują zmianę.
Inne drogi wroga i inne zdolności nadal mogą pozwolić mu zaatakować.

## Odczyt w raporcie

Wyszukaj `kind=last_soldier` i zestaw z `chosen` dla tej samej decyzji.
Zapis dotyczy porównania, a o wysłaniu rozkazu świadczy `chosen`.
Przy wczesnym zakończeniu niewyliczone pola liczbowe pozostają zerowe.

| Pole | Znaczenie |
| --- | --- |
| `shot_score`, `move_score` | Pierwotne oceny przed dodatkowym porównaniem |
| `nominal_min`, `nominal_max`, `target_health` | Zakres po pancerzu i zdrowie celu z właściwym uwzględnieniem tarczy |
| `hit`, `full_hit`, `crit_chance`, `crit_bonus`, `miss_floor` | Podgląd szans w procentach i oddzielne składniki obrażeń |
| `upgrade_kill_pct`, `upgrade_free_pct` | Wartości warunkowe z ulepszeń |
| `risk_before`, `risk_peak`, `risk_after` | Ryzyko startowe, najwyższe na trasie po wyjściu oraz końcowe |
| `required_reduction`, `escaped` | Minimalny względny spadek ryzyka i liczba rozpoznanych zagrożeń wyeliminowanych przez zmianę pola |
| `reason`, `prefer_move` | Przyczyna i wynik porównania |

W przypadku `escape_lethal_reply` sprawdź pozycję i rzeczywistą odpowiedź
wroga w następnej turze. Powtórz próbę z końcem trasy nadal w zasięgu
(`reply_remains`) oraz z aktywnym licznikiem (`priority`).
W razie braku legalnej alternatywy porównanie może się w ogóle nie pojawić.

Testy automatyczne uruchamia polecenie
`python -m unittest discover -s tests -p test_last_soldier.py`. Wykonują
kod porównania i fragmenty kontrolera na symulowanych danych gry.
