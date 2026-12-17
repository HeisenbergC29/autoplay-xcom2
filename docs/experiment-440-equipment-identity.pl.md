# Ekwipunek i tożsamość akcji w zapisie misji v125

W [Trainyard v111](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-7755136818)
grenadier miał dwie oferty `LaunchGrenade` z takim samym kodem i pustą listą
celów. Tamten zapis nie rozstrzyga, który granat był źródłem oferty.
[Zadanie #440](https://github.com/HeisenbergC29/autoplay-xcom2/issues/440)
rozszerza [obserwację ofert](experiment-416-ability-updates.pl.md).
Wybór akcji, wycena i podsumowania analizatora pozostają bez zmian.

## Co można połączyć

1. W obrębie sesji i własnej jednostki `unit` czytaj `equipment` w kolejności
   `seq`. Wpis zawiera indeks historii i kończy się `sealed=1`. Pole `gear`
   zaczyna się od `g`. Każdy element ma format
   `/id:slot:merged:template`. Zachowujemy osobno także identyczne egzemplarze
   oraz przedmioty bez oferty. `merged=1` oznacza egzemplarz, którego amunicję
   gra scaliła z innym. Nie przypisujemy mu niezależnej akcji.
2. `complete=true` i samo `g` potwierdzają pusty odczyt. Przy `complete=false`
   znane są tylko wymienione egzemplarze. Brak wpisu na liście nie potwierdza
   zdjęcia przedmiotu. Przy utracie spójnego odczytu `history=-1` unieważnia
   poprzedni zestaw. Po zmianie lub odzyskaniu danych następuje kolejny wpis.
   Przy braku zmian rejestrator odświeża powiązania w bieżącej klatce bez
   powtarzania listy. Nie przenosić informacji przez lukę w logu lub między sesjami.
3. Dla oferty z bieżącego `ability_set` odczytaj osobno `source_weapon_id`
   i `source_ammo_id`. Dodatnie ID wymaga sprawdzenia właściciela zdolności,
   egzemplarza i jego obecności w odczycie z tej samej klatki. Zero oznacza
   brak jawnego odwołania. Wartość `-1` oznacza nieustalony egzemplarz,
   także dla wyrzutni bez jawnej referencji amunicji. Sam szablon nie pozwala
   wybrać egzemplarza. Zmiana powiązania odświeża wiersz oferty.
4. Porównaj `ability_id` oferty z kandydatem i zamrożonym wyborem akcji
   bezpośredniej lub obszarowej. Wyniki własnej akcji pobierają ID z kontekstu
   wykonania także po zużyciu przedmiotu. Uwzględnij wykonawcę, kolejność,
   historię, cel i potwierdzenie rozkazu. To samo ID zdolności może wystąpić
   w kolejnych turach. `interrupted` nie potwierdza skutku.
   `ap_combo_followup_ability_id` dotyczy prognozy. Starsze zapisy, brak
   podglądu i zbiorcze powody odrzucenia mogą nie zawierać ID.

## Granice odczytu i źródła

Rejestrator czyta do 48 referencji, pomija plecak i łupy, ogranicza pole
`gear` do 600 znaków. Obcięcie, niejednoznaczne separatory, duplikat ID,
nieznane miejsce lub niepotwierdzony przedmiot oznaczają odczyt częściowy.
Obowiązują dotychczasowe limity ofert, 672 znaków szczegółów wiersza
i wspólny budżet wpisów z rezerwą na obrażenia.

W SDK WOTC sprawdzono w `XComGame/Classes` pliki
`XComGameState_Unit.uc` (łączenie amunicji i tworzenie osobnych ofert dla
granatów), `XComGameState_Item.uc` (właściciel, miejsce, `bMergedOut`,
`GetLoadedAmmoTemplate`), `X2TacticalGameRulesetDataStructures.uc`
(`InventorySlotIsEquipped`), `X2TacticalGameRuleset.uc` i
`XComGameState_Ability.uc` (inicjalizacja źródeł i właściciela).
Porównaj też `APX_AreaAttackPlanner.uc` przy rozpoznawaniu granatu.
Testy w `tests/test_equipment_identity_v125.py` wykonują fragmenty
rejestratora na zastępczych obiektach gry i czytają wynik parserem raportu.

## Scenariusz do zbiorczej próby

W Legacy Operations, Blast from the Past na Dowódcy sprawdzić w Trainyard
grenadiera z dwiema ofertami `LaunchGrenade`. Porównać wyposażenie i źródła
obu ofert, a przy wyborze jednej z nich sprawdzić tożsamość rozkazu i jego
wyniku po ewentualnym zużyciu granatu. Sprawdzić również zwykły strzał.
Brak takiej okazji w rozgrywce oznacza brak obserwacji.

Kompilacja Windows WOTC i rozgrywka **NOT RUN**.
