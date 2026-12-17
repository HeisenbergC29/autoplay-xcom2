# Wyposażenie i dowody użycia w analizatorze

[Zadanie #442](https://github.com/HeisenbergC29/autoplay-xcom2/issues/442) dotyczy
odczytu [zapisu v125](experiment-440-equipment-identity.pl.md).

## Jak czytać raport

Pole `equipment_evidence` w JSON dotyczy jednej sesji v125 i własnej drużyny.
Analizator korzysta z tych samych rekordów, które pozostają w `records`.
Numery `seq` obowiązują tylko w danej sesji. Raport bez początku może zawierać
to zestawienie, jeżeli ocalały wpisy `equipment`. Dawne sesje z inną rewizją
pozostają bez zmian. W szczególności dwóch ofert `LaunchGrenade` z Trainyard
v111 (seq 239 i 240) nie da się przypisać do konkretnych granatów.

### Wyposażenie

- `equipment` zawiera kolejne odczyty według żołnierza, klatki i numeru
  wpisu. Poprawna pusta lista z `complete=true` to potwierdzenie pustego
  wyposażenia. Zero odczytów oznacza brak wiedzy. Przy `complete=false`
  rozpoznajemy tylko jawnie wymienione przedmioty.
- `items` grupuje zaobserwowane egzemplarze według pary żołnierza i ID
  przedmiotu. W `observations` są szablon, miejsce i flaga scalenia amunicji.
  `offer_seqs` wskazuje pierwsze wpisy powiązanych stanów ofert. Pusta lista
  oznacza brak zaobserwowanego powiązania. Kamizelka może działać pasywnie.
  Egzemplarz z `merged=true` nie stanowi osobnego źródła akcji.
- `source_weapon_id` i `source_ammo_id` w ofercie są osobne. Dodatnia
  wartość wymaga zgodnego odczytu. Zero oznacza brak jawnego odwołania,
  a `-1` brak identyfikacji. Można potwierdzić wyrzutnię bez rozstrzygania,
  który granat wystrzelono. Odczyt po użyciu nie uzupełnia poprzednich luk.

### Oferty, oceny i wykonania

`counts.offer_states` liczy różne zaobserwowane stany ofert.
Grupowanie w `offers` uwzględnia żołnierza, instancję zdolności, źródła,
kod dostępności, sposób obsługi, typ wejścia, grupy celów i diagnostykę
szablonu. Kopia logu, ponowny zapis identycznej listy, przesunięcie kursora
i zmiana kolejności nie zwiększają liczby stanów. Jeden stan może zawierać
kilka różnych rozkazów. Liczba stanów nie mierzy straconych okazji.

- `evaluation` rozdziela brak wejścia gracza, niedostępność, brak obsługi,
  zapisaną ocenę punktową, kontrolę celu i brak zarejestrowanej oceny.
  Oryginalne `code` i `handler` są niezależnymi polami. Zero celów
  przy `freeaim=true` nie wyklucza legalnego ataku obszarowego.
- `checks` pokazuje kontrole celu Revival lub Stasis z identyfikatorem
  instancji. `gate` wskazuje wynik kontroli. Ogólny `grenade_scan`
  pozostaje w diagnostyce skanu. `candidates` zawiera zaobserwowane
  propozycje, cele, etykiety i dostępne oceny. Etykieta kandydata
  nie dowodzi powodu przegranej w rankingu.
- `orders` zachowuje osobno wybór, odpowiedź gry `accepted` i `outcome`.
  Przy potwierdzaniu wyniku analizator weryfikuje dopasowanie
  z `decision_evidence` oraz zgodność dodatniego ID zdolności z oryginalnym
  wynikiem własnej akcji. Różne cele w `outcome.targets` należą do jednego
  wykonania. Chybienie jest wynikiem. Brak wyniku pozostawia skutek nieustalony.
  Samo trafienie nie potwierdza wielkości obrażeń ani dalszych efektów.
- `seq` oferty odnosi się do pierwszej obserwacji stanu. `offer_seq`
  i `equipment_seq` przy konkretnej ocenie lub wyborze pozwalają odszukać
  właściwy odczyt także po pełnym odświeżeniu. Wynik może pojawić się
  w logu przed potwierdzeniem rozkazu albo już w następnej decyzji.
- `gaps` wylicza przerwy i niepełne odczyty. `unlinked` wskazuje wpisy,
  których nie można jednoznacznie przypisać do oferty. Brak podstaw do
  przypisania przedmiotu nie usuwa potwierdzonego wykonania samej zdolności.

W tekście wiersze `Equipment`, `Offer evidence` i `Linked orders`
podsumowują ten zakres. Licznik wykonań dotyczy rozkazów powiązanych
z ofertami. Raport nie ocenia liczbowo wszystkich skutków wyposażenia,
zdolności biernych ani zasobów wroga.

## Sprawdzenie automatyczne

`tests/test_equipment_report_v125.py` uruchamia fragmenty rejestratora
na obiektach zastępujących grę, przetwarza ZIP za pomocą zwykłego CLI
i sprawdza tekst oraz JSON. Pozostałe przypadki w tym module używają
kontrolowanych strumieni wpisów. Zmiana dotyczy wyłącznie analizatora.

## Scenariusz do zbiorczej próby

W Legacy Operations, Blast from the Past, na Dowódcy w Trainyard sprawdzić
grenadiera z dwiema ofertami LaunchGrenade. Porównać obie referencje amunicji,
ocenę kandydata i ewentualny wybór z wynikiem po wydaniu granatu. Wiele celów
jednego ataku powinno odpowiadać jednemu wykonaniu. Gdy zabraknie takiej sytuacji,
zaznaczyć brak obserwacji.

Kompilacja Windows WOTC i rozgrywka **NOT RUN**.
