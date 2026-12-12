# Który cel przegrał z wybranym atakiem

[Zadanie #372](https://github.com/HeisenbergC29/autoplay-xcom2/issues/372) · od `mission-report-v95` · zapis `APXREC`, zdarzenie `chosen`, `kind=action`.

## Interpretacja

Porównanie dotyczy jednego wykonawcy i jednej instancji zdolności. Wybieramy inny cel główny z najwyższą oceną wśród dostępnych i bezpiecznych kandydatów. Warunki dotyczą chwili wyboru. Pole `accepted` dotyczy wyłącznie wysłanego rozkazu. Wynik i faktyczne obrażenia trzeba odczytać z kolejnych zdarzeń.

| Pole | Znaczenie |
|---|---|
| `target`, `target_index` | Identyfikator wybranego obiektu w historii i indeks na liście gry liczony od zera |
| `target_score`, `alt_score` | Oceny obu celów w planerze walki po zastosowanych korektach, w tych samych jednostkach |
| `score` | Wynik rozkazu w porównaniu całej drużyny, może uwzględniać dodatkową karę za nieprzygotowane otwarcie walki |
| `target_requires_move`, `alt_requires_move` | Czy sprawdzona pozycja ataku różniła się od pozycji początkowej |
| `alt_target`, `alt_index` | Identyfikator i indeks najlepszej innej opcji |
| `alt_kind`, `alt_type` | Dla `unit` szablon postaci. Dla `object` rozpoznany `TransmitterRelay` lub klasa obiektu |

- `alt_status=ranked` oznacza legalną alternatywę. Przy `lower_score` jej wynik był niższy. Przy `tie_native_order` wygrał pierwszy z równych wyników w kolejności gry. Różnicę liczymy jako `target_score - alt_score`. Przykładowo w teście ataku po ruchu ryzyko pola 10 obniżyło ocenę o 6,5. To jednostki oceny planera, niezależne od punktacji Legacy.
- `alt_status=none` oznacza brak drugiej dopuszczalnej opcji. `alt_reason` wskazuje jeden zaobserwowany powód. `single_target` oznacza jedną pozycję, `same_primary` powtórzenie celu, `visibility_or_safety` brak widoczności lub bezpiecznego zestawu celów, `melee_gate` niespełnione warunki ataku wręcz, `blast_zone` zagrożone pole końcowe, a `submission_gate` odmowę kontrolera, np. limit powtórzeń. `attack_gate`, `objective_gate` i `multi_gate` oznaczają zbiorcze odrzucenie przez odpowiednią funkcję oceny. Wartość techniczna odrzucenia nie trafia do raportu jako wynik.
- `alt_status=unknown` oznacza brak wiarygodnego porównania. Przyczyny obejmują zmianę listy, niedostępność zwycięzcy, niezgodność rankingu, niepełny skan lub limit zapisu. Brak pól `alt_*` również nie dowodzi braku innego celu. Tak jest m.in. dla akcji poza zakresem, przy zmianie rozkazu lub stanu i w starszych raportach.

## Granice pomiaru

`APX_CombatPlanner.ChooseAction` przekazuje tylko istniejące oceny, po koszcie ruchu, skupieniu ognia i ewentualnej ocenie ryzyka kontaktu. Kosztowna kontrola kontaktu zachowuje dotychczasowy budżet. Nie każdy cel otrzymał tę kontrolę. W przypadku Faceoff ocena obejmuje cały zestaw ofiar danej opcji. Inny cel główny może też występować jako dodatkowa ofiara zwycięskiej opcji. Swobodne celowanie, porównania pól obszarowych, leczenie i wsparcie są poza zakresem.

`APX_TargetAlternative` istnieje tylko w jednym wywołaniu `MakeDecision`. Pamięta do 256 pozycji w decyzji i do 32 dodatkowych celów w pozycji. Faceoff zachowuje wcześniejszy limit skanu 16. Niepełny skan nie może wskazać drugiego miejsca. Zapis nie uruchamia kolejnego podglądu obrażeń ani budowy trasy. Przed wysłaniem kontroler sprawdza wykonawcę, instancję zdolności, indeks, cel, ocenę, stan historii, listę ocenionych wariantów, widoczność i możliwość użycia. Odrzucenie kolejnego celu pozwala sprawdzić następny. `PrepareChosenAction` dołącza pola do dotychczasowego zdarzenia.

Źródła w SDK WOTC znajdują się w `XComGame/Classes`. `X2GameRuleset.uc` definiuje `AvailableAction` i `AvailableTarget`. `X2TacticalVisibilityHelpers.uc` udostępnia `GetAllVisibleEnemiesForPlayer` oraz `CanXComSquadSeeTarget`. `XComGameStateHistory.uc` pozwala porównać obiekt stanu dla tego samego indeksu. Do repozytorium trafiają tylko kod moda i kontrolowane przypadki testowe.

## Weryfikacja

Polecenie `python -m unittest discover -s tests -p test_target_alternative_v95.py -v` wykonuje fragmenty źródeł UC przez adaptery Pythona. Wykorzystuje kontrolowane wyniki API gry, część istniejących testów wyboru ataku i rzeczywisty parser raportu. Testy osobno sprawdzają podłączenie obu ścieżek wyboru, w tym powrót do zwykłej akcji po porównaniu przeładowania z ruchem.

### Powtarzalna próba Windows po integracji

1. Użyć dokładnego SHA i rewizji z [próby #4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4) po włączeniu #372. Dla osobnej próby v95 obowiązuje HEAD [PR #373](https://github.com/HeisenbergC29/autoplay-xcom2/pull/373) na bazie `cc52906412e757384405a7aaf1553b75ba094200`. Skompilować w SDK WOTC, sprawdzić ostrzeżenia i znacznik rewizji w zapisie startowym.
2. W Legacy Operations → Blast from the Past → Gas Station, Commander, użyć zapisu przed turą, w której strzelec ma przynajmniej dwa widoczne cele tej samej zdolności. Zanotować listę gry i włączyć autopilota z nagrywaniem. Dla pierwszego takiego wybranego ataku sprawdzić identyfikatory, typ, powód, obie oceny oraz `accepted`.
3. Dla zapisu z atakiem wręcz wymagającym dojścia porównać pozycję początkową z polem wykonania. Przy jednym celu lub utracie widoczności drugiego wykluczyć przeniesienie starego identyfikatora. Sprawdzić również kolejną decyzję po OFF/ON. Jeśli misja nie oferuje celu będącego obiektem, odnotować brak okazji, a przypadek zweryfikować przy dostępnym legalnym celu misji.
4. Powtórzyć od tego samego zapisu z wyłączonym nagrywaniem i porównać pierwszy rozkaz, wykonawcę oraz cel. Osobno odnotować brak warunków do sprawdzenia konkretnego wariantu. Kompilacja i gra na etapie PR pozostają do weryfikacji.
