# #524 · Ryzyko przyciągnięcia po ruchu żołnierza

## Ustalenia z SDK WOTC

- W `X2Ability_Viper.CreateGetOverHereAbility` obowiązuje widoczność
  taktyczna. Odległość mierzymy między środkami pól w trzech wymiarach.
  W dostarczonej konfiguracji przedział wynosi 288–1152 jednostek świata.
  Szablon nie ustawia zakazu wysokiej osłony celu przyciągnięcia.
- `X2Condition_UnblockedNeighborTile` sprawdza miejsce obok wykonawcy.
  Wariant podstawowy używa wysokości podłogi wykonawcy. Wariant
  `RequireVisible` wymaga pola dopuszczonego przez filtr lądowania.
- `X2Effect_GetOverHere.IsTileValidForBind` wymaga linii z domyślnej
  pozycji, bez wychylania i bez wysokiej osłony między źródłem a polem.
  `FindAvailableNeighborTileWeighted` wymaga pustego pola na wysokości
  wykonawcy i preferuje kierunki osiowe. Dopiero gdy zbiór preferowany
  jest pusty i efekt nie wymaga widocznego pola, może dojść do lądowania
  bez spełnienia filtra. Planista nie wybiera pola za grę.
- `CreateBindAbility` ma własny zasięg, wymaganie widoczności taktycznej,
  zakaz wychylania i wysokiej osłony. W konfiguracji zasięg to 96 jednostek.
  Sam filtr lądowania nie wyklucza przekątnej dłuższej niż 96 jednostek.
  Faktyczną aktywację po trafieniu rozstrzyga gra.

## Jak v148 porównuje pozycje

Planista odnajduje zdolność po działaniu efektu i powiązaniu zainstalowanych
zdolności z [v147](experiment-522-pull-bind.pl.md). Używa zakresów
i ograniczeń z szablonów danej jednostki. W trybie pełnej wiedzy ocena
ruchu obejmuje też znane źródła poza widocznością. Pomoc obronna nadal
korzysta z własnej listy kontaktów. Wspólny odczyt danych i otoczenia
obowiązuje dla konkretnej historii, klatki, mapy i jej numeru przebudowy.
Odczyt nie zmienia położenia jednostek ani decyzji AI.

1. Dla pozycji początkowej odczytujemy widoczność taktyczną z perspektywy
   przeciwnika. Dla pola końcowego prognozujemy linię między polami,
   sprawdzamy promień widzenia i możliwość wychylenia źródła.
   Zmiana pozycji wroga i przyszłe decyzje AI pozostają nieustalone.
2. Badamy osiem kierunków wokół źródła. Puste pole musi spełnić warunek
   wysokości. Brak potwierdzenia podłogi jest istotny, bo funkcja szukająca
   wysokości może zwrócić wejściowe Z. Warianty osiowe mają pierwszeństwo
   przed ukośnymi wśród pól spełniających filtr. W odpowiedniej grupie
   badamy istnienie pola w zasięgu związania. Ostateczne miejsce lądowania,
   trafienie, dostępność akcji i widoczność po przyciągnięciu rozstrzyga gra.
3. Dla zwykłego manewru bojowego porównujemy ryzyko ogólne z największą
   wagą przyciągnięcia. Zostaje większa wartość. Wagi 12 dla przemieszczenia
   i 36 dla możliwego związania pochodzą ze skali ochrony z v147.
   Przy braku linii w zasięgu lub niepewnej widoczności stosujemy 35%
   tej wagi, tak jak przy niepewnej linii w ocenie zagrożenia. To heurystyka
   planisty. Nie wyraża prawdopodobieństwa ataku, obrażeń ani punktów misji.
   Poza zasięgiem pozostaje ogólna ocena. Nie sumujemy wariantów. Dla
   Aid Protocol wartość ochrony zależy od premii obrony i potwierdzonej
   geometrii. Utrata linii nie daje premii za bieżącą ochronę.
4. Filtr dotyczy zwykłych próbek bojowych. Zachowane są reguły dotyczące
   ewakuacji, terminów, ratunku, skrytości, sabotażu i ucieczki z trucizny.
   Dla wybranej propozycji nadal wymagane są sprawdzenia drogi, zagrożeń
   oraz aktywnego gracza, jednostki i jej legalnej akcji ruchu.

## S9 Gas Station i przypadki kontrolne

W D3 Viper 63497 był w odległości 21,94 i 16,41 pola. Obie są większe
niż 12 pól w poziomie. Trafienie po D7 nie potwierdza możliwości ataku
z wcześniejszej pozycji. W D42–43 przeciwnik 63509 był bliżej. W D43
żołnierz 63486 miał 2 HP i 1 AP. Dystans zmalał z 11,40 do 10,44 pola.
W obu pozycjach raport wskazuje brak linii między polami. Wartości
14,0727 i 4,2218 opisują łączne ryzyko żołnierza. Sam przeciwnik 63509
odpowiadał za 5,3667 i 1,6100 przed połączeniem zagrożeń.

W próbie kontrolnej z dwiema przesłoniętymi pozycjami i wolnym polem
do związania dolna granica wynosi 36 × 0,35 = 12,6. Pozostaje spadek
z 14,0727 do 12,6. To mniej niż wymagane 8 punktów poprawy przy ostatnim
AP. Wariant tylko z przemieszczeniem daje granicę 4,2 i zachowuje zwykłe
wartości w tej próbie. W starym logu brakuje potwierdzenia sąsiedztwa
wroga i jego widoczności taktycznej w D43. Wyniku historycznej decyzji
po poprawce nie da się ustalić na tej podstawie.

## Odczyt raportu

Znacznik `pull_geometry` wiąże jednostkę i historię z parami `origin`
i `end`. Każda zawiera pole, ID przeciwnika, ID przyciągnięcia i jego
następstwa, warunek rozpoznania pary, linię, lądowanie, zwykłe ryzyko
i dolną granicę. Największy wkład na obu polach może pochodzić od
różnych wrogów. Wskazany jest jeden najsilniejszy wariant dla każdej
pozycji. `ready=unverified` oznacza niepotwierdzoną gotowość przeciwnika.

- `priced` wskazuje propozycję ruchu po ocenie ryzyka. `risk_veto` wskazuje
  pierwszą próbkę odrzuconą przez zmianę oceny, gdy planista nie zaproponował
  ruchu. Dla takiej próbki nie potwierdzono drogi.
- `observation` oznacza sam opis propozycji bez wpływu tej oceny na ranking.
  Wartość wejściowa -1 oznacza brak pomiaru zwykłego ryzyka w tym porównaniu.
- `bind_possible` oznacza możliwość warunkową. `outside_bind` oznacza zbyt
  dużą odległość, a `wall`, `high_cover`, `peek` i `mixed` opisują
  przeszkody przy dopuszczalnym lądowaniu alternatywnym. `visible_required`
  wyklucza to lądowanie. Nieznana zajętość, warunek lub podłoga pozostają
  niepotwierdzone. `aid_timing` zachowuje osobno rozpoznany związek,
  warunek lądowania i rzeczywistą premię.
- Analizator sprawdza historię, kolejność i spójność wpisów. Zgodność pola
  i aktora z wybraną propozycją zapisuje jako `matches_choice`. Przyjęcie
  i wykonanie akcji wymagają odrębnych dowodów. Starsze rewizje pozostają
  czytelne bez dopisywania brakujących obserwacji.

## Próba zbiorcza

Na końcowej kompilacji Windows WOTC na Dowódcy odtworzyć odpowiednik
D3 oraz D42–47 z S9 Gas Station. Zachować pozycje przed i po decyzji,
zmianę widoczności i położenie przeciwnika w chwili jego późniejszej akcji.
Oddzielnie sprawdzić pudło, samo przemieszczenie, związanie i podtrzymanie.
Nie używać kodów podczas autoplay. Nie przypisywać wyników po D7 do D3.
Porównać obie pozycje w `pull_geometry` z raportem o widoczności, polami
wokół źródła i rzeczywistym końcem ruchu. Sprawdzić również wariant
tylko z przekątną, z przeszkodą, po zmianie piętra i przy braku pola.
Porównać `aid_timing` z dostępnymi legalnymi akcjami gracza. Przy zmianie
kontroli nad jednostką sprawdzić, że nie wydano nieaktualnego rozkazu.
