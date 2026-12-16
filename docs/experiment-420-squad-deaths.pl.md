# Licznik zgonów oddziału w raporcie (#420)

W Trainyard v111 zapis indywidualny potwierdza trzy zgony. Licznik gry doszedł do czterech po obcięciu szczegółów. Różnica jednego zgonu nie wystarcza do ustalenia, kto zginął, z jakiej przyczyny ani ile HP stracił.

## Odczyt wyniku

Każda misja ma w podsumowaniu wiersz `Squad deaths`, a w JSON obiekt `squad_deaths`. `identified` to dotychczasowe `observed_deaths.friendly`, domyślnie 0. `game_count` oznacza ostatni wiarygodny stan licznika `XCOM squad units killed` w nagraniu. `unidentified` podaje, o ile licznik przewyższa liczbę indywidualnych zgonów. `source` zawiera rodzaj dowodu, nazwę pliku, numer wiersza i numer poprzedzającego wpisu APXREC. Informacja dotyczy nagranego fragmentu. Przy braku danych pole liczbowe ma wartość `null`.

| Stan | Znaczenie |
| --- | --- |
| `matched` | Licznik i zapis indywidualny są zgodne. Różnica wynosi 0. |
| `unidentified` | Licznik przewyższa liczbę potwierdzonych indywidualnie zgonów. |
| `unavailable` | Brak odczytu w sesji lub przerwanie ciągłości zapisu. Różnica pozostaje nieznana. |
| `conflict` | Licznik spadł, kopie są sprzeczne albo odczyt jest niższy od liczby potwierdzonych zgonów. W ostatnim przypadku widać obie liczby. Różnica pozostaje nieznana. |

`reason` wyjaśnia brak danych lub konflikt. Porównanie nie zmienia zapisów HP, indywidualnych zgonów, przypisania obrażeń, oceny kompletności, punktacji ani wyniku misji. Anonimowe powiadomienia o śmierci, kary punktowe, stany ewakuowanych i pozostających w grze są oddzielnymi informacjami.

## Zakres dowodu

- `SquadDeathReader` zaczyna od `start` o numerze 1 w bieżącym pliku. Licznik musi wystąpić między kolejnymi poprawnymi wpisami tej samej sesji. Początkowe zero sprzed `start` nie potwierdza stanu końcowego. Zero odczytane w obrębie sesji jest prawidłową wartością.
- Po `limit` dalej można odczytać licznik, także między wpisami rezerwy v116. Śledzenie decyzji pozostaje zamknięte. `end` może potwierdzić ostatni odczyt. Zmiana świata, wczytanie, zmiana próby, `recording_context_lost` lub koniec pliku nie potwierdzają otwartego przedziału. Nie da się w ten sposób potwierdzić liczby widocznej wyłącznie w urwanym końcu pliku.
- Porównanie kopii dotyczy zmian licznika między odpowiadającymi sobie wpisami APXREC. Powtórzenie tej samej wartości nie zwiększa wyniku. Dla zgodnego krótszego zapisu można wybrać dłuższy, niezależnie potwierdzony zapis. Uszkodzenie lub sprzeczność powoduje ostrożne wstrzymanie porównania. Dane z różnych plików nie uzupełniają jednego przedziału.
- Zgony muszą dotyczyć tych samych osób w podsumowaniu sesji i w ciągłym fragmencie pliku z licznikiem. Wpis rezerwy może wystąpić po ostatnim odczycie Kismet, o ile nadal trwa ta sama próba. Gdy drugi zgon przy liczniku 2 potwierdza dopiero inny plik lub zapis po wczytaniu gry, raport zachowuje dotychczasowe dane indywidualne, ale wstrzymuje porównanie (`unavailable`, `death_scope_mismatch`). Wartości `game_count`, `unidentified` i `source` pozostają wtedy puste. Późniejsze wpisy punktacji lub obserwacje żywych jednostek, które nie zmieniają listy poległych, nie unieważniają pomiaru.

## Testy

`PYTHONPATH=tests python3 -m unittest -v test_squad_death_count` sprawdza czytnik i wykonuje rzeczywistą analizę sztucznych archiwów ZIP do tekstu i JSON. Próba z trzema indywidualnymi zgonami i licznikiem 4 daje różnicę 1. Gdy w rezerwie v116 znajduje się też czwarty zgon, różnica wynosi 0. Oba raporty zachowują informację o obcięciu szczegółów.

W prywatnym archiwum v111 wybrano `--launch-only`. Poniżej są wyłącznie wyniki. Po pominięciu nowych pól i wierszy tekst i JSON dla 67 503 wpisów z czterech misji pozostały zgodne z analizą sprzed zmiany.

| Misja | Indywidualne zgony | Ostatni odczyt gry | Dodatkowe bez ustalonej osoby |
| --- | ---: | ---: | ---: |
| Gas Station | 1 | 1 | 0 |
| Cemetery | 0 | brak | brak danych |
| Terror Bar | 0 | brak | brak danych |
| Trainyard | 3 | 4 | 1 |

## Kontrola podczas wspólnej próby

W jednej misji Legacy Operations po `limit` porównać indywidualne zgony z ostatnim potwierdzonym licznikiem gry. Sprawdzić również przypadek, w którym rezerwa zachowała dane wszystkich poległych. Po wczytaniu kolejnej misji upewnić się, że nie odziedziczyła licznika poprzedniej. Brak odpowiedniej sytuacji oznacza niesprawdzony wariant.

Zmiana obejmuje wyłącznie analizator. Rewizja nagrania pozostaje `mission-report-v116`. Kompilacja Windows WOTC i gra **NOT RUN**.
