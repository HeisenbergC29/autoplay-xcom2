# Punkt 12 · Który granat oceniono

[Zadanie #496](https://github.com/HeisenbergC29/autoplay-xcom2/issues/496) uzupełnia [zapis wyposażenia](experiment-440-equipment-identity.pl.md) oraz [analizę ofert](experiment-442-equipment-report.pl.md). W `mission-report-v141` można sprawdzić, czy planista ocenił punkty celowania konkretnej oferty granatu i dlaczego odrzucił ostatni z odrzuconych punktów. Nadal można mieć legalną ofertę bez potwierdzonego punktu celowania.

## Porównanie z v140

Na [bazie v140](https://github.com/HeisenbergC29/autoplay-xcom2/tree/dda23b3375343ddd1f18a9d0affd3c325ba8d5e0) oraz v141 żołnierz 1 miał wyrzutnię 50 i dwie oferty LaunchGrenade o różnych referencjach amunicji. Wykonano kod planisty na tych samych kontrolowanych listach punktów i odpowiedziach silnika. Każdy wariant powtórzono w odwrotnej kolejności ofert.

| Próba | Oferta i amunicja | v140 | v141 |
| --- | --- | --- | --- |
| Jeden poprawny punkt | 201, amunicja 51 | Brak zapisanej oceny | Punkt 1 poza zasięgiem |
| Jeden poprawny punkt | 202, amunicja 52 | Kandydat z oceną 32 | Punkt 1 zagraża chronionej jednostce, punkt 2 przyjęty z oceną 32. Kandydat z oceną 32 |
| Bez kandydata | 201, amunicja 51 | Brak zapisanej oceny | Punkt 1 poza zasięgiem |
| Bez kandydata | 202, amunicja 52 | Brak zapisanej oceny | Odrzucono oba punkty. Ostatni zagraża chronionej jednostce |

We wszystkich czterech porównaniach planista zwrócił ten sam wynik co v140. Zbiorcze liczniki w analizatorze pozostały takie same przy tych samych wpisach `grenade_scan`. W pierwszej próbie był jeden punkt poza zasięgiem i jeden odrzucony z powodu wybuchu, w drugiej odpowiednio jeden i dwa. Wynik 32 jest oceną planisty. Nie oznacza obrażeń ani punktów misji.

## Jak odczytać raport

1. W `equipment_evidence.offers` odszukaj żołnierza, `ability_id` oraz `source_weapon_id` i `source_ammo_id`. Dla ThrowGrenade sam granat może być źródłem broni. Zero oznacza brak jawnego odwołania, −1 nieustalony egzemplarz. Można znać wyrzutnię bez identyfikacji granatu. W `items[].observations` flaga `merged` wskazuje scalony zapas w chwili odczytu. Nie tworzy on osobnej oferty.
2. W każdym wpisie `grenade_scans` sprawdź `decision`, `history`, aktualny `batch` i `offer_seq`. Niezmieniona oferta może pochodzić z wcześniejszego wpisu. Każdy skan zachowuje własną decyzję. `tested` oznacza liczbę sprawdzonych punktów, a `accepted_points` liczbę tych, które przeszły kontrole. Numeracja od 1 obowiązuje tylko w liście punktów tej oferty. `best_point` i `best_score` wskazują pierwszy najwyżej oceniony punkt. `rejected_point`, `stage` i `reason` opisują ostatnie odrzucenie. W jednym skanie mogą wystąpić oba wyniki.
3. `evaluation` podsumowuje cały stan oferty. `point_rejected` oznacza, że sprawdzono punkty i wszystkie odrzucono, bez zarejestrowanej pozytywnej kwalifikacji. `no_recorded_evaluation` oznacza brak dowodu oceny. Dotyczy też zera badanych punktów. `scored` może wynikać z poprawnego punktu, nawet jeśli inna oferta wygrała. Żeby ustalić dalszy przebieg tej samej decyzji, osobno sprawdź `candidates`, `orders`, `accepted` i `outcome`. Przyjęcie punktu samo w sobie nie potwierdza wysłania ani trafienia.
4. Tekst pokazuje do 16 stanów ofert, ostatni skan każdego z nich i liczbę pozostałych stanów w JSON. Przy scalonym zapasie wskazuje do 16 par jednostka/przedmiot. Do sum sesji nadal wchodzą wyłącznie zbiorcze znaczniki. Nie wolno ich rozdzielać pomiędzy oferty, także w starszych raportach z Trainyard.

## Źródła i ograniczenia

- W SDK `X2TacticalGameRuleset.uc` (809–810) przypisuje osobno `SourceWeapon` i `SourceAmmo`. `XComGameState_Ability.uc` (10–11, 798–799) opisuje odwołania do egzemplarzy. `XComGameState_Item.GetLoadedAmmoTemplate` (756) zwraca szablon. Nie pozwala wybrać egzemplarza po nazwie. `X2Ability_Grenades.uc` (51, 159) rozdziela efekty rzutu i wystrzelenia.
- `XComGameState_Unit.MergeAmmoAsNeeded` (3924–3955) łączy amunicję według szablonu, ustawia `bMergedOut` i zeruje zapas w dołączonym przedmiocie. Kod przyznający zdolności omija go (4151, 4236, 4271).
- Planista zachowuje jeden wpis `grenade_offer` dla każdej z pierwszych 16 obsługiwanych ofert rzutu lub wystrzelenia na skan jednostki. Każda ma do 64 punktów. Kolejna oferta wywołuje jednokrotnie `grenade_limit`. Obowiązuje też dotychczasowy limit rejestratora. W teście z wabikiem i 18 granatami wygrał osiemnasty, identycznie przy wyłączonym nagrywaniu. Wabik nie zajmuje miejsca w tej szesnastce.
- Ponowna kontrola przed wykonaniem nie dodaje skanu. Zapis korzysta z istniejących sprawdzeń i nie uruchamia kolejnego podglądu. Analizator wymaga bieżącej decyzji, zgodnego indeksu historii, jednostki, partii ofert, zdolności oraz obu referencji. Luki, sprzeczne kopie, błędne liczniki i niepełne dane mogą pozostawić wpis w `gaps` lub `unlinked`. Brak szczegółów po przekroczeniu limitu nie świadczy o odrzuceniu. Raporty v125–v140 zachowują poprzednie zasady. Historycznych dwóch LaunchGrenade z v111 nadal nie da się przypisać do granatów.

## Powtórzenie

`PYTHONPATH=tests python -B -m unittest test_grenade_evidence_v141 test_equipment_report_v125 test_mission_log test_flashbang_utility test_area_exit_v93 test_recording_revision` wykonuje m.in. fragmenty UnrealScript od wyboru oferty przez kontrolę punktu i zapis do tekstu i JSON z ZIP-a. Silnik gry, obiekty natywne, wejściowe punkty i trajektoria są symulowane.

Windows WOTC i misja **NOT RUN**. Po wspólnej integracji w [#4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4) w Legacy Operations, Blast from the Past, na Dowódcy w Trainyard sprawdzić grenadiera z dwiema ofertami LaunchGrenade. Porównać w jednej decyzji obie referencje amunicji, odrzucenia punktów i ocenę. Po ewentualnym wystrzeleniu sprawdzić wybraną ofertę, wynik oraz zużycie przedmiotu. Powtórzyć bez nagrywania z tego samego zapisu. Jeżeli sytuacja nie wystąpi, zaznaczyć brak obserwacji.
