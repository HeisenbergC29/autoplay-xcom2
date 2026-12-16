# Zapis ofert zdolności (#416)

## Źródła i zakres

W WOTC `X2GameRuleset.AvailableAction` zawiera `AbilityObjectRef`,
`AvailableCode`, `bInputTriggered`, `bFreeAim`, `AvailableTargetCurrIndex`
oraz uporządkowane `AvailableTargets`. Każdy `AvailableTarget` zawiera
`PrimaryTarget` i `AdditionalTargets`. Dla swobodnego celowania główny ID
może być zerem. `X2TacticalGameRuleset.GetGameRulesCache_Unit` zwraca
osobny wynik powodzenia odczytu. Niepowodzenie nie potwierdza pustej listy.

W v114 `RecordAvailability` porównuje m.in. liczbę celów. Zmiana jednego
kodu powoduje powtórzenie całej listy. Zastąpienie jednego celu innym może
nie zmienić zapisu. Brakujących identyfikatorów w dawnych raportach
nie można odtworzyć z samej liczby celów.

## Zapis v115

`Observe` po kontroli sesji wybiera własne jednostki. `RecordUnit`
obserwuje oferty jednostek zdolnych do działania. `RecordAvailability`
sprawdza właściciela, zgodność jednostki i indeksu historii z pamięcią
podręczną oraz stabilność historii po odczycie. Korzysta z identyfikatorów
podanych przez grę. Nie rozwiązuje obiektów celu ani nie sprawdza jego
prywatnych zasobów. Zachowuje wynik `AbilityHandler` i obydwu kontroli
szablonu. Nie dodaje wywołań aktywacji ani nie zmienia decyzji planera.

### Jak odtworzyć listę

1. `ability_set` otwiera aktualizację własnej jednostki `unit` w klatce
   `history`. Jej identyfikatorem jest `seq` nagłówka. `base=0` zaczyna
   pełną obserwację. Inna wartość wskazuje poprzedni kompletny nagłówek
   tej samej jednostki w tej sesji.
2. `slots` zaczyna się od `s`. Każdy kolejny element po przecinku to jeden
   slot bieżącej oferty w kolejności gry. Liczba wskazuje indeks poprzedniej
   listy od zera. `x` wymaga nowego wiersza. `slots=s` oznacza potwierdzoną
   pustą listę. Poprzednie egzemplarze bez odwołania wypadają z listy.
3. Bezpośrednio za nagłówkiem następują wiersze `ability` po jednym na
   każdy `x`, w kolejności slotów. `batch` wskazuje `seq` nagłówka, `slot`
   podaje indeks w chwili zapisu, `ability_id` identyfikuje egzemplarz.
   Ostatnie pole `sealed=1` zamyka nagłówek i każdy nowy wiersz.
   Brak wymaganego wpisu lub jego końcówki unieważnia aktualizację.
4. `target_index` to surowe `AvailableTargetCurrIndex`. `target_ids=t`
   oznacza brak grup celów. Przykład `t/12+22+25/0+31` oznacza dwie
   grupy. Pierwsza ma cel główny 12 i dodatkowe 22 oraz 25. Druga ma
   zerowe pole główne i dodatkowy cel 31. Zachowana jest kolejność grup
   i identyfikatorów. Żadne z tych pól nie oznacza wykonania akcji.
5. `ability_gap` oznacza brak wiarygodnej listy. Rejestrator zgłasza
   początek przerwy tylko raz i usuwa podstawę porównania. Po poprawnym
   odczycie zapisuje całą listę, nawet jeśli wcześniej wyglądała identycznie.

Przykładowo `slots=s,x,x,x` z trzema wierszami A, B i C, a potem
`slots=s,2,x,0` z jednym wierszem D daje C, D, A. Wiersz C ma nadal
historyczne `slot=2`, ale jego bieżąca pozycja to 0. Zmiana samego kodu,
celu, indeksu, flagi, identyfikatora lub diagnostyki odświeża wiersz.

### Granice i braki

Dla własnej jednostki zostaje jedna lista do 128 wpisów. Każdy wiersz
ma do 128 odwołań do celów łącznie z głównymi i do 672 znaków szczegółów
przed dodaniem pól obramowania. Mapa slotów ma najwyżej 513 znaków.
Rejestrator w pierwszej kolejności porównuje ten sam slot, a po zmianie
przeszukuje najwyżej 128 poprzednich wierszy. Sprawdza diagnostykę przy
każdym odczycie. Rzeczywisty koszt czasowy wymaga pomiaru w grze.

Brak odczytu, niespójny lub powtórzony identyfikator instancji, przekroczony
limit albo utrata możliwości działania po obserwacji powodują przerwę.
Nie zmieniono `MaxRecords` ani rezerwy zamykającej raport.
Po 31 kolejnych aktualizacjach zależnych od poprzednich danych następna
zmiana daje pełną listę. Identyczny stan pozostaje bez wpisu. Jeśli
utracono fragment pliku i lista się nie zmieni, odtworzenie może pozostać
niemożliwe do końca sesji.

### Analizator

`tools/mission_availability.py` udostępnia `iter_updates`. Dla każdej
pełnej aktualizacji zwraca oryginalne rekordy `rows` w aktualnej kolejności.
`rows=None` oznacza lukę, pusta krotka potwierdzony brak ofert. Przerwa
w numeracji, konflikt rekordów, cofnięcie historii lub utrata kontekstu
unieważnia wcześniejsze podstawy. Do wznowienia potrzebny jest pełny zapis.
Jeżeli brakuje końca raportu, ostatnia obserwacja opisuje wyłącznie chwilę
jej zapisu. Nie daje gwarancji kompletności reszty misji.

Urwany wpis może kończyć się poprawną liczbą, np. `unit=634` zamiast
`unit=63468`. Koniec identyfikatora potwierdza następne pole nagłówka
(`history`) lub informacji o przerwie (`reason`). Przy niepewnym adresacie
lub rozpoznawalnym urwaniu nazwy zdarzenia (`incomplete_identity`)
analizator unieważnia podstawy w tej sesji. Każda jednostka wymaga wtedy
nowego pełnego odczytu. Jeśli pole po identyfikatorze jest już widoczne,
poprawnie rozdzielony wpis z uszkodzoną końcówką unieważnia tylko listę
wskazanej jednostki. Nie można wykryć utraty całego ostatniego wiersza,
jeżeli w pliku nie pozostał żaden ślad jego zapisu.

W wyniku `tools/analyze-mission-log.py --json` sekcja `ability_availability`
podaje liczbę pełnych aktualizacji, liczniki przyczyn przerw i `latest`.
`row_seqs` to odsyłacze do `records` w tej sesji, w kolejności ostatniej
potwierdzonej oferty. Brak jednostki w `latest` oznacza brak potwierdzonej
listy. Jedna utrata danych może spowodować kilka odrzuconych aktualizacji.
Surowe wpisy, w tym odczytane części przerwanych aktualizacji, pozostają
w raporcie. Dotychczasowe liczniki diagnostyczne dotyczą zapisanych
wierszy. Wykonanie rozstrzyga osobny zapis akcji. Starsze raporty bez
nowego formatu nie zyskują sztucznie zrekonstruowanych list.

### Porównanie na atrapach gry

W obu wersjach użyto tych samych 64 ofert, limitu 20 000 wpisów i jednej
naprzemiennej zmiany `AvailableCode` po każdym odczycie. Liczby obejmują
nagłówki i pełne odświeżenie. To test kontrolowany. Oszczędności w danych
z v111 nie da się wiarygodnie wyliczyć z powodu brakujących identyfikatorów.

| Liczba obserwacji | v114 | v115 | W tym nagłówki v115 |
| ---: | ---: | ---: | ---: |
| 1 | 64 | 65 | 1 |
| 2 | 128 | 67 | 2 |
| 32 | 2048 | 127 | 32 |
| 33 | 2112 | 192 | 33 |

Pierwszy odczyt jest droższy. W 33 obserwacjach liczba wpisów spadła
o 90,9%. Porównano wszystkie 33 listy po odtworzeniu. Ten sam układ
sprawdza `tests/test_availability_updates_v115.py` z limitem wystarczającym
do zapisu wyników v115. Jeden test wymaga źródeł WOTC. Pozostałe używają
fragmentów metod moda, atrap gry i właściwego analizatora.

## Próba Windows WOTC

W ramach wspólnej próby sprawdzić w jednej sesji dwie własne jednostki.
Porównać oferty przed i po ruchu zmieniającym cel lub po użyciu jednej
z dwóch zdolności o tym samym szablonie. Porównać odtworzone indeksy
i przyczyny odmowy z ofertami gry. Powtórzyć odczyt po zmianie sesji.
Brak okazji zapisać jako niezweryfikowany.
