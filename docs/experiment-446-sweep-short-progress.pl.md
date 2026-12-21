# Krótki ruch przed zatrzymaniem w Sweep (#446)

## Punkt odniesienia

W v126 przy starcie (0,0) i celach (11,0) oraz (120,0) pojedynczy
krok na (1,0) przy koszcie 1, niezmienionym ryzyku i wsparciu oraz
bez kary pamięci ma zysk 2,75. Zwykły próg wynosi 4. Krok na (1,1)
zbliża do celu o około 0,95 pola i odpada przed odczytem kosztu.
To dwa kontrolowane przykłady. Z raportu v125 nie można ustalić
przyczyny odrzucenia poszczególnych pól w Gas Station.

## Decyzja w v127

Po dwóch nieudanych próbach drogi do różnych celów Sweep każdy żołnierz
nadal pobiera swoją listę pól raz. Najpierw drużyna próbuje zwykłych
tras w tej samej kolejności, z dotychczasowym progiem i podziałem pracy.
Jeśli żadna z nich nie została wybrana, można wydać pozostałe próby
budowy drogi na krótkie podejścia zapamiętane w ramach tej jednej decyzji.
Pierwszeństwo zwykłych tras dotyczy całej drużyny.

Pozostanie na miejscu ma zerowy zysk ruchu. Dla krótkiej próby przyjęto
dwa lokalne progi. Trzeba zbliżyć się do bliższego celu o **więcej niż
pół pola** i uzyskać co najmniej **jeden punkt zysku**. Zysk to trzykrotność
postępu, pomniejszona o wzrost ekspozycji, powiększona o zmianę oceny
ustawienia drużyny i pomniejszona o ćwierć kosztu ruchu oraz karę pamięci.
Wartości progów są heurystyką do weryfikacji w grze.

* Odległość i koszt są ograniczone do 4,5 oraz do zasięgu jednego
  niebieskiego ruchu. Potrzebne są 2 zwykłe AP przed ruchem. Cała droga
  musi zmieścić się w 1 AP. Samo posiadanie wolnych AP nie podnosi oceny.
* Pole odwiedzone w tej turze pozostaje zablokowane. Dodatnia kara
  powrotu lub ponownej wizyty z pamięci dla tego żołnierza i pierwotnego
  znacznika wyklucza krótki wariant. Nadal obowiązują zwykłe warunki
  wsparcia. Na żadnym kroku ekspozycja nie może przekroczyć początkowej.
* Ten sam test stosujemy do próbki podstawowej i pól dodanych pomiędzy
  jej indeksami. Dodatkowy wariant z postępem mniejszym od pełnego pola
  zajmuje tylko miejsce duplikatu lub pozycji bez postępu ponad pół pola.
  Pierwotne podejścia z luk nadal mają pierwszeństwo.
* Wspólne limity wynoszą 48 pozycji i 6 prób budowy drogi. Niewydane
  próby przechodzą na kolejnych żołnierzy. Nie ma ponownego skanowania
  listy, nowego A* ani odnowienia limitów kontaktu, ukrycia i wybuchów.
  Wybór wymaga potwierdzenia drogi z pamięci ruchu, sprawdzenia wszystkich
  kroków oraz aktualności AP i historii. Gdy nie ma bezpiecznego zysku,
  kontroler zachowuje zatrzymanie. Nie wymusza końca tury ani Overwatch.

## Odczyt raportu

W jednym wpisie `sweep_stop_alternative` dla żołnierza pozostaje
[bilans próbki](experiment-444-sweep-rejections.pl.md). `sweep_ranked`
obejmuje obie listy dopuszczonych pól. Suma z `sweep_reject` nadal daje
`sweep_local_sampled`. W v127 `progress` oznacza postęp do pół pola
włącznie, a `gain` obejmuje także niespełnienie warunków krótkiego
wariantu po ocenie kosztu i ekspozycji. `sweep_short_*` nadal dotyczy
tylko pól dodanych z luk. Limity pozostałe w kolejnych wierszach
rozliczają oba etapy według kolejności żołnierzy.

| Pole | Znaczenie |
|---|---|
| brak `sweep_step` | Żaden wariant nie został odłożony do drugiego etapu |
| `sweep_step=held` | Pozostał niewykorzystany wariant, np. wybrano zwykły ruch lub wyczerpano limit |
| `sweep_step=failed` | Drugi etap nie znalazł drogi dla tego żołnierza. Szczegóły podaje `outcome` |
| `sweep_step=verified` | Planer sprawdził drogę. Kontroler może ją jeszcze odrzucić |
| `outcome=sweep_step_clear` | Krótka propozycja przeszła przez kontroler. W wybranej trasie szukaj `route_source=sweep_stop_step` |

Wykonanie rozkazu wymaga osobnego potwierdzenia w zapisie gry.
Testy w `tests/test_sweep_progress_v127.py` używają kontrolowanych danych
gry i metod planera oraz kontrolera. Obejmują dwa przykłady, konkurencję
ze zwykłą drogą innej postaci, sześciu wykonawców, przeszkody na trasie,
brak legalności ruchu i niezmienioną historię.

## Scenariusz do zbiorczej próby

W Legacy Operations, Blast from the Past, Gas Station na Dowódcy
sprawdzić utratę kontaktu, gdy pozostał cel Sweep i żołnierz ma 2 AP.
W miarę możliwości powtórzyć obserwację przy kilku wykonawcach.
Sprawdzić wybór, bezpieczeństwo całej drogi, wykonany rozkaz,
faktyczne przesunięcie oraz pozostałe AP. Przy braku drogi sprawdzić
powód zatrzymania i brak powtórnego szukania po OFF/ON bez zmiany
historii. Nie trzeba wymuszać sytuacji podczas rozgrywki.
