# Od oferty Revival Protocol do wyniku oceny pacjenta (#412)

## Sprawdzenie standardowego wariantu WOTC

`X2Ability_SpecialistAbilitySet.RevivalProtocol` definiuje zdolność defensywną
z wyzwalaczem gracza, `DeadEye` i `SingleTargetWithSelf`. W `X2Ability` styl
jest instancją `X2AbilityTarget_Single` z `bIncludeSelf`. Właścicielem
analizowanej instancji musi być wykonawca wskazany przez grę. Dostępny
ładunek, faktyczny koszt AP oraz legalność celu potwierdza gra.

Koszt użycia w deklaracji wynosi 1 AP i 1 ładunek. Początkowa liczba ładunków
w dostarczonym `DefaultGameData_SoldierSkills.ini` wynosi 1. Definicja
tworzy `X2AbilityCharges`. Sama obecność klasy `X2AbilityCharges_RevivalProtocol`
w SDK nie dowodzi premii za GREMLIN-a na tej instancji. O dostępności
rozstrzyga aktualny wynik gry.

W skład testu z SDK wchodzą deklaracje dwóch kosztów, dozwolone rodzaje AP,
początkowy zapas ładunków, kolejność efektów oraz wartości domyślne.
W `X2Effect_RemoveEffectsByDamageType` lista `DamageTypesToRemove` pochodzi
z `MedikitHealEffectTypes` i opisuje usuwane stany. Odrębne `DamageTypes`
należy do `X2Effect` i może wpływać na odporność. Oczyszczanie poprzedza
`X2Effect_RestoreActionPoints`. Sekcja `defaultproperties` wiąże
`ApplyChanceFn` z `DamageTypesRelevant`. Planer porównuje referencje,
nie uruchamia funkcji efektu.

Taki wariant przechodzi rozpoznawanie z #410. W źródłach nie ma potwierdzenia
różnicy wymagającej poluzowania warunków. W grze trzeba sprawdzić właściciela
instancji, ostateczny szablon po inicjalizacji i tożsamość przypisanego
delegata. Starszy raport v111 nie zawiera tych rozstrzygnięć.

`X2Condition_RevivalProtocol` zezwala m.in. na panikę oraz nieprzytomność.
Zakres planera w tej zmianie pozostaje ograniczony do nieprzytomności.
Rozszerzenie zakresu i wycena odzyskanych AP należą do kolejnego zadania.

## Jak odczytać wynik od mission-report-v113

1. Dla tej samej jednostki i instancji zdolności sprawdź najpierw rekord
   `ability`, w tym `revival_template_gate` i kod gry. Przykładowo
   `AA_NoTargets` albo brak zasobów już w ofercie może zatrzymać wybór przed
   oceną pacjenta. Odrzucenie szablonu również nie tworzy oceny pacjenta.
2. Dla rozpoznanej oferty, która dotarła do planera, znacznik
   `revival_evaluation` opisuje wynik rzeczywistego sprawdzenia. Przykładowa
   treść dla drugiej pozycji w oryginalnej liście gry wygląda tak.

   `unit=1 ability_id=126 target_index=1 target=2 gate=not_unconscious`

   `unit` oznacza wykonawcę. `target_index` to indeks od zera, bez ponownego
   sortowania. `target` jest identyfikatorem własnego pacjenta po weryfikacji
   przynależności. Zero oznacza brak potwierdzonego identyfikatora, także
   przy zmianie historii w końcowej kontroli.
3. `gate=qualified` i `score` oznaczają dopuszczenie do porównania akcji.
   Wyboru oraz wykonania szukaj osobno w przebiegu decyzji i wyniku gry.

| Wynik | Znaczenie |
| --- | --- |
| `no_targets` | Do gałęzi Revival dotarła pusta lista. Indeks wynosi −1. |
| `invalid_offer`, `stale_offer` | Nieprawidłowa oferta albo instancje niezgodne z bieżącą historią. |
| `insufficient_ap`, `insufficient_charges`, `activation_rejected` | Gra odmówiła przy ponownej weryfikacji dostępności w istniejącym przebiegu. |
| `invalid_patient` | Nie udało się potwierdzić właściwego sojusznika. |
| `dead`, `bleeding_out`, `carried`, `not_unconscious` | Pierwsza niespełniona przesłanka dotycząca stanu pacjenta. Sama panika u przytomnego daje `not_unconscious`. |
| `other_incapacitation`, `missing_unconscious_effect` | Dodatkowy stan wykluczający albo brak wymaganego efektu. |
| `target_rejected`, `history_changed` | Gra odrzuciła cel albo zmieniła się historia przed wyceną. |
| `utility_rejected` | Wycena nie dopuściła celu do rankingu. |

Rejestrator przechowuje tylko ostatnie wyniki dla danego wykonawcy i emituje
zmienione wpisy. Pusty przebieg czyści pamięć tych wyników. Planer nadal
sprawdza do 32 pozycji na ofertę. Obserwator zapisuje do 32 sprawdzeń łącznie
na wykonawcę w przebiegu, a przy nadmiarze dodaje `gate=truncated`.
Brak nowego wpisu sam w sobie nie przesądza o pominięciu pacjenta.
Nie odtwarzamy brakujących wyników w v111.

## Weryfikacja

`python -m unittest discover -s tests -p 'test_revival_target_v113.py' -v`
uruchamia sześć przypadków z atrapami gry i dwa dodatkowe z lokalnymi
źródłami SDK i konfiguracją. Test korzysta z implementacji metod planera
oraz rejestratora. Tożsamość delegata po utworzeniu instancji w WOTC
wymaga potwierdzenia w grze.

W ramach wspólnej próby Windows WOTC w Blast from the Past, np. na Trainyard,
sprawdź turę specjalisty z dostępnym Revival Protocol, AP i ładunkiem.
Porównaj legalnego nieprzytomnego sojusznika z przytomnym w panice, jeżeli
gra oferuje takie cele. Zestaw listę gry z identyfikatorem, indeksem, powodem
i wynikiem decyzji. Po zużyciu ładunku sprawdź kod gry, a przy braku celów
rozróżnij odmowę gry od pustej listy dopuszczonej do planera. Dla zmiany
stanów przewidzianej w zadaniu 3/16 stosuj oczekiwania docelowego buildu.
Ta zmiana nie wymaga osobnego testu gracza.
