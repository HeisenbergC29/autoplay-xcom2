# Pochodzenie obrażeń okresowych (#422)

W Gas Station v111 dwóch żołnierzy straciło przez zatrucie łącznie 7 HP. W logu widać siedem ubytków po 1 HP. Gra ujawniła źródło przy czterech wcześniejszych rozliczeniach. Przy trzech kolejnych zapisała ten sam efekt na właściwej osobie, ale ukryła sprawcę.

## Warunek porównania

Analizator sprawdza poprzednie publiczne rozliczenie tej samej instancji efektu na tym samym celu w jednej ciągłej próbie. Korzysta z [dowodu aktywnego efektu](experiment-298-periodic-damage.pl.md). Nazwa statusu, pozycja w chmurze ani podobny czas trafienia nie wystarczają do przypisania sprawcy.

- Wymagane są zgodne `tick_effect_id`, cel i status oraz wcześniejsze numery `seq` i `history`. Jeżeli podano indeks początku nagrania, oba wyniki muszą pochodzić z późniejszych klatek. Rejestrator inicjuje wtedy `LastNativeDamageHistory` i zaczyna od następnej klatki.
- Wcześniejszy publiczny wpis musi podawać sprawcę i zdolność. Sprzeczne źródła, zmiana celu lub statusu tej samej instancji i cofnięcie historii wykluczają dalsze powiązania dla tej instancji. Przy kilku zgodnych obserwacjach wykorzystywana jest ostatnia publiczna. Wcześniejszy wniosek nie staje się dowodem.
- Gra może zapisać rozliczenie efektu, przy którym odporność zapobiegła utracie HP i tarczy. Taki wynik może potwierdzić lub podważyć pochodzenie efektu. Wskazany numer `seq` prowadzi wtedy do wpisu `damage_result` w `records`. Lista `periodic_damage` nadal zawiera wyłącznie rzeczywiste ubytki.
- Przed połączeniem kopii archiwum sprawdzana jest ciągłość od `start` do wyniku w co najmniej jednym pliku. Zmiana świata, wczytanie gry, koniec próby, utrata kontekstu lub uszkodzenie zapisu przerywają obserwację. Sam `limit` dopuszcza dalsze wyniki z [rezerwy v116](experiment-418-damage-reserve.pl.md).
- Luka w historii obejmująca którąkolwiek z porównywanych klatek lub czas między nimi uniemożliwia powiązanie. Dotyczy to także luk zgłoszonych po wyniku. Luka dotycząca wyłącznie innego celu nie przerywa dowodu. Nowa publiczna obserwacja po luce może być podstawą kolejnego wniosku.
- Jeśli kopie logu różnią się pod numerem późnego zgłoszenia luki, każda wersja zgłoszenia może wstrzymać powiązanie w swoim zakresie. Sprzeczność pozostaje widoczna w ocenie kompletności. Z żadnej spornej wersji nie pobieramy źródła.

## Odczyt raportu

W `unattributed_damage.periodic_damage` przy zamaskowanym ubytku nadal widać `masked_source`, a pola `source` i `ability` pozostają puste. Licznik obrażeń bez bezpośrednio rozpoznanego sprawcy uwzględnia taki wpis również po znalezieniu wcześniejszego źródła.

Tylko w przypadku udanego powiązania pojawia się dodatkowe pole `possible_origin`. Zawiera podstawę `earlier_public_tick`, odnośnik do wcześniejszego wyniku (`seq`, `history`, `damage_key`) oraz zaobserwowane **wtedy** `source_scope`, `source` i `ability`. W tekście odpowiada mu wcięty wiersz `Possible origin for` pod bieżącym ubytkiem. To wskazówka dotycząca pochodzenia efektu. Nie oznacza widoczności sprawcy przy bieżących obrażeniach ani nowego ataku.

## Weryfikacja

`PYTHONPATH=tests python3 -m unittest -v test_periodic_origin` obejmuje metody analizatora oraz rzeczywiste wejście ZIP przez CLI do tekstu i JSON. Przypadki uwzględniają dwa cele, sprzeczne kopie, zamaskowane dane, przerwy zapisu, ponowne użycie identyfikatorów, zatrucie, podpalenie i kwas pochłonięty przez tarczę.

Przy odtworzeniu v111 z `--launch-only` wszystkie trzy zamaskowane ubytki w Gas Station można było powiązać z wcześniejszymi publicznymi wynikami Poison Spit. Siedem ubytków policzono po jednym razie. W Trainyard jedyny okresowy ubytek miał jawne źródło. Nie powstało powiązanie między misjami. Po pominięciu nowych wskazówek tekst i dane JSON pozostały zgodne z analizą sprzed zmiany dla wszystkich czterech sesji.

## Kontrola podczas wspólnej próby

W Legacy Operations, Blast from the Past, Gas Station rozpocząć nagrywanie przed Poison Spit. Porównać ubytki HP na dwóch zatrutych osobach, gdy Viper jest widoczny i po utracie widoczności. Sprawdzić również nowe zatrucie po wygaśnięciu pierwszego oraz następną misję. Jeśli któryś wariant nie wystąpi, zaznaczyć go jako niesprawdzony.

Zmiana dotyczy analizy raportu. Rewizja nagrania pozostaje `mission-report-v116`. Kompilacja Windows WOTC i gra **NOT RUN**.
