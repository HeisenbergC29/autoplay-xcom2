# Ostatnia możliwość opuszczenia strefy detonacji (#426)

W Trainyard v111 na Dowódcy strzelec w decyzji 132 miał 3 HP, bez tarczy, i 2 AP. Nominalne obrażenia na jego polu wynosiły 5,62. Po strzale z pistoletu pozostało 0 AP. Psi Bomb zabiła strzelca. Z zapisu nie wynika, czy istniało inne bezpieczne wyjście.

## Kiedy porównujemy jeszcze jedno wyjście

Od `mission-report-v118` dodatkowa próba dotyczy tylko żołnierza, który ma wykonać aktualnie wybrany rozkaz. Najpierw musi zawieść zwykłe szukanie i sprawdzanie zapamiętanej drogi. Przy pełnej informacji o strefach porównujemy nominalne obrażenia na polu z sumą HP i tarczy. Premia za nakładanie się stref wpływa na ocenę ryzyka, ale nie zwiększa prognozy utraty HP. Zachowujemy pierwszeństwo pilnego ratunku, rozkazów o wartości co najmniej 140 i rozpoznanych interakcji z celem misji.

Przed akcją wykonywaną z miejsca kopiujemy punkty i sprawdzamy koszt na tej kopii. W SDK `X2Ability_WeaponCommon.Add_PistolStandardShot` wymaga 1 AP i domyślnie zużywa wszystkie punkty. `X2AbilityCost_QuickdrawActionPoints.ConsumeAllPoints` uwzględnia Quickdraw i slot broni. Klasa bazowa uwzględnia też aktywne efekty i zdolności zmieniające koszt. Liczymy wyłącznie pozostałe typy AP akceptowane przez `StandardMove`, zgodnie z `XComGameState_Unit.NumActionPointsForMoving`. Dla planowanego ruchu dodatkowo wymagamy śmiertelnej prognozy na końcu i sprawdzamy koszt całej trasy.

Wspieramy jeden znany koszt AP oraz towarzyszące koszty amunicji i ładunków. Nie uruchamiamy losowych zwrotów AP ani funkcji ulepszeń dających darmowe przeładowanie. Brak danych, niestandardowy koszt lub niepewny wynik przeładowania nie potwierdza utraty ostatniej możliwości ruchu. Prognoza nie gwarantuje wyniku ataku, ostatecznej liczby AP po efektach ani obrażeń po redukcjach.

## Granice dodatkowej próby

1. Z tej samej listy osiągalnych pól przeglądamy do 24 pozycji od pierwszej luki w próbce. Zachowujemy do 12 różnych pól, pomijając start i pola sprawdzone w zwykłym szukaniu. Usuwamy też cel zapamiętanej drogi. Nie pobieramy listy ponownie.
2. Na całą decyzję przypadają najwyżej dwie dodatkowe próby budowy ścieżki. Ponownie wykorzystujemy oceny dostępnych ataków. Obowiązuje reszta z 24 kontroli osłon żołnierza i wspólnej puli kontroli ukrycia. Sprawdzamy bieżący stan gry, legalność ruchu, koszt kroków, zagrożenia po drodze oraz ekspozycję.
3. Na końcu wymagamy pełnego rozpoznania, zerowego ryzyka, zerowych obrażeń i braku oznaczeń Blazing Pinions. Odrzucamy także pole w zasięgu rozpoznanego obiektu z aktywnym zapalnikiem oraz nieaktualne dane o wybuchach.
4. Sprawdzona droga konkuruje ze zwykłym rozkazem w dotychczasowym porównaniu. Brak wyjścia w próbce pozostawia zwykły wybór. Zmiana historii odracza oba rozkazy. Wysłanie rozkazu nadal odbywa się w jednym miejscu.

## Jak czytać raport

W tym samym wpisie `detonation_choice` pozostają [pola v117](experiment-424-detonation-route.pl.md). `scan_reason` i `retained_exit` nadal dotyczą dwóch wcześniejszych metod. Gdy dowolna metoda znajdzie wyjście, pomijamy przykład odrzuconego odcinka. Przy zmianie historii pozostaje dotychczasowy skrócony wpis `stale_history`.

| Wartość `last_exit` | Znaczenie |
|---|---|
| `not_needed` | Brak przesłanek do dodatkowej próby, np. znaleziono już drogę, żołnierz ma wystarczającą tarczę lub pierwszeństwo ma ratunek. |
| `cost_unknown` | Nie udało się potwierdzić kosztu, danych ruchu lub prognozy końca planowanej drogi. |
| `move_retained` | Po rozkazie pozostaje co najmniej jeden punkt dopuszczony do ruchu. |
| `planned_nonlethal` | Na końcu planowanego ruchu nominalne obrażenia są mniejsze niż suma HP i tarczy. |
| `no_alternative` | W ograniczonej próbce nie zostało inne pole do sprawdzenia. |
| `unverified_landing` | Nie udało się potwierdzić bezpiecznego końca drogi. |
| `verified` | Potwierdzono dodatkową drogę. O wyborze mówią `escape_selected` i `selected_unit`. Wykonanie wymaga potwierdzenia w zapisie gry. |

Pozostałe przyczyny odmowy zachowują znaczenia ze zwykłego szukania, np. `tile_hazard` i `cover_budget`. Opcjonalne `last_limit` opisuje ograniczenie dodatkowej próby. Przykład odcinka w `reject_route` wciąż pochodzi ze zwykłej lub zapamiętanej drogi. Wynik `no_path` dotyczy wyłącznie sprawdzonych możliwości.

## Testy automatyczne

`tests/test_detonation_escape.py` wykonuje fragmenty kontrolera, planisty i rozliczenia punktów aż do wyboru przed wysłaniem rozkazu. Podstawia historię, ścieżki, koszty i wyniki wywołań gry. Dla 3 HP, 2 AP i 5,62 obrażeń sześć dróg oraz zapamiętana droga odpadają przez zagrożenie po drodze. Przy dodatkowym krótkim wyjściu ruch wygrywa ze strzałem ocenionym na 60,6. Po usunięciu wyjścia pozostaje strzał. Osobny test porównuje założenia z prywatnym SDK. `tests/test_blast_bounds_v92.py` sprawdza aktualność danych o wybuchach i zasięg aktywnego zapalnika.

## Scenariusz do zbiorczej próby

1. W Legacy Operations, Blast from the Past, Trainyard włączyć zapis przed oznaczeniem pól przez Psi Bomb. Dla każdej oznaczonej jednostki powiązać decyzję z bieżącym HP, tarczą, AP i prognozą obrażeń.
2. Po odrzuceniu zwykłej i zapamiętanej drogi sprawdzić, czy dodatkowa próba poprzedza rozkaz odbierający ostatnią możliwość ruchu. Powiązać wpis `detonation_choice` z wybranym rozkazem oraz potwierdzonym wynikiem gry.
3. Przy braku drogi sprawdzić brak powtórzeń i zatrzymania z powodu samej odmowy. Przy poprawnej drodze porównać pole docelowe ze wszystkimi oznaczeniami i zasięgiem aktywnych wybuchów. Oddzielnie sprawdzić przeładowanie z zachowanym ruchem i pilny ratunek.

Warianty, które nie wystąpią, pozostają niesprawdzone. Kompilacja Windows WOTC i gra **NOT RUN**.
