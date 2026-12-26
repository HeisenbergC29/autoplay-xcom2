# #516 · Otoczenie po ataku stożkowym

[Raport S9 Gas Station](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8069072452)
łączy trzy kolejne obserwacje. W H549 snajper na (26,13,5) zachował 5 HP po pudle ScythingClaws.
W H550 spadł na Z1 i stracił 2 HP bez wskazanego sprawcy. W H565 drugie ScythingClaws
odebrało pozostałe 3 HP. Sam odstęp między zdarzeniami nie pozwala przypisać upadku.

## Co wiadomo z WOTC

- W `X2Ability.ApplyEffectsToTarget` wynik celu obszarowego pochodzi z `MultiTargetHitResults`.
  `X2Effect.ApplyEffect` obsługuje cel. Domyślne `bApplyOnHit` i `bApplyOnMiss` to odpowiednio
  true i false. Z kolei `X2Ability.ApplyEffectsToWorld` sprawdza **główny** `HitResult`
  i osobne `bApplyToWorldOnHit` i `bApplyToWorldOnMiss`. Domyślnie oba są włączone.
- `X2Ability_Faceless.CreateScythingClawsAbility` dodaje ten sam efekt do dwóch list.
  Standardowa ścieżka przechodzi przez obie listy przy obsłudze świata. Odczytujemy
  nominalną wielkość jednego zdarzenia. Liczba wywołań nie rozstrzyga, ile razy i gdzie
  silnik zastosuje zniszczenia. Nie mnożymy kwoty przez liczbę list, pól ani ofiar.
- `X2Effect_ApplyWeaponDamage.ApplyEffectToWorld` wymaga źródła, zdolności, pozycji
  i przedmiotu lub dodatniej wartości środowiskowej efektu. W konfiguracji gry i SDK
  `DefaultGameData_SoldierSkills.ini` podaje 15 dla efektu. Jednostką jest uszkodzenie
  otoczenia. Przy rzeczywistym przedmiocie i wyłączonym `bIgnoreBaseDamage` dochodzi
  `iEnvironmentDamage` z `XComGameState_Item.GetItemEnvironmentDamage`. Silnik może też
  uwzględnić amunicję. Nie odczytujemy jej prywatnego stanu u wroga.
- Dla dodatniej kwoty silnik wymaga linii, dodatniego promienia lub dokładnie `eHit_Miss`.
  Stożek korzysta z `XComGameState_Ability.GetAbilityRadius`, czyli surowego `ConeLength`
  (tu 288 jednostek świata). Zasięg do narożnika stożka dla jednostek z #514 ma inną rolę.
  Przy zerowym promieniu pudło może uszkodzić pole trafienia. Przy dodatnim działa promień.
- `ProjectileHitLocations` mają pierwszeństwo przed `TargetLocations`. Domyślnie liczy
  się pierwsza pozycja, przy `bApplyWorldEffectsForEachTargetLocation` każda.
  `bCheckCollision` dodaje `VisibleTargetedTiles` i `VisibleNeighborTiles`, a
  `bFragileDamageOnly` ogranicza rodzaj obiektów. Dane `CosmeticCone*` służą wizualizacji.
  Przed wykonaniem akcji dokładna lista trafionych pól i droga upadku pozostają nieznane.

## Jak czytać wynik

Po udanym [odczycie ciosów z #514](experiment-514-cone-replies.pl.md) przekazać ten sam obiekt,
żołnierza i pole do nowego `APX_ConeTerrain.Evaluate` z obserwacją otoczenia i licznikiem
pozostałych sprawdzeń bieżącej decyzji. Wynik false unieważnia całość. Zmiana historii,
gracza, stanu o tym samym indeksie lub pola wymaga nowej oceny. Każde pole kosztuje
jedno sprawdzenie, do ośmiu wcześniej ustalonych odpowiedzi i maksymalnie osiem
niższych poziomów kolumny. Nie powtarzamy wyznaczania trasy napastnika do ofiary.

- `ExposureFor` zwraca wielkość dla jednego ID i wyniku głównego albo −1 przy braku
  obserwacji. Zwraca też kierunkowy poziom osłony (−1 przy nieznanym kierunku po ruchu),
  promień oraz flagi 1 dla kruchych obiektów, 2 dla list kolizji i 4 dla każdej pozycji.
  `MaxOnHit` i `MaxOnMiss` opisują najsilniejszy pojedynczy wariant. `Missing` liczy
  nierozpoznane odpowiedzi. Samo 0 w którejkolwiek kwocie nie zapewnia bezpieczeństwa.
- `IsFloorTile` i `TileHasFloorThatIsDestructible` ustalają `FloorKind`. `FloorID`
  wymaga powiązania `GetFloorTileActor` ze zgodnym, żywym stanem obiektu. Niekompletna
  wizualizacja może dać flagę zniszczalności przy ID równym 0. `LowerZ` wymaga kolejnych
  dostępnych pól aż do pierwszego niższego podłoża. `GetFloorTileZ` może zwrócić Z
  argumentu przy braku wyniku, więc pytamy o każde piętro oddzielnie. W zwykłym trybie
  granicą jest pierwsze niewidoczne pole. Pełny wywiad nadal wymaga pola w obrębie mapy.
- `bExposedFloor` oznacza potencjalne zagrożenie dla potwierdzonego obiektu z uwzględnieniem
  `Toughness.bFragile`. `bExposedCover` wskazuje osłonę z kierunku możliwego ataku,
  bez stwierdzenia jej wytrzymałości. Oba sygnały są wyłącznie dodatnimi przesłankami.
  `XComDestructibleActor.ApplyDamageToMe` oraz `GetNewHealth` rozróżniają m.in. obiekty
  z własnym stanem obrażeń, pośrednią fazę uszkodzenia i zniszczenie. Nie uruchamiamy
  tych procedur. Nie odejmujemy 15 od wytrzymałości dachu.
- `bReadyBlast` wskazuje zasięg gotowego wybuchu. `PossibleBlastID` wskazuje jeden
  zagrożony obiekt z uśpionym zdarzeniem rażącym jednostki. −1 oznacza nierozstrzygnięte
  sprawdzenie, 0 brak dodatniego dowodu. Źródłem szansy detonacji może być inny znany
  przeciwnik. Współdzielimy z #54 jeden odczyt do 256 stanów efektów i 256 obiektów,
  po 64 zdarzenia na listę, 512 sprawdzeń zdolności i 12 prób tras. Nadal wymagamy
  widoczności obiektu lub jego pola. Nie sumujemy zdarzeń ani kar.

`tests/test_cone_terrain.py` wykonuje logikę od kontaktu do oceny pola. Położenie pochodzi
z S9, natomiast kolizje, właściwości podłoża i obiekty to kontrolowane odpowiedzi testowe.
Brak wywołania w rankingu. Obowiązuje `mission-report-v144`. Porównanie strzału, odwrotu
i pomocy pozostaje otwarte.

## Próba zbiorcza

Po wszystkich zadaniach na wskazanym wydaniu Windows WOTC sprawdzić w S9 pozycję z D6,
następnie D13–18, w tym pozostanie na dachu, alternatywę (31,14,5) i kontakt na dole.
Porównać wynik główny z wynikiem ofiary, zmianami podłoża, osłony, obiektu wybuchowego,
Z i HP w kolejnych stanach. Przy braku bezpośredniego powiązania pozostawić sprawcę
upadku nieustalonego. Nie wymuszać ponownego pudła. Ten etap sam nie zmienia rozkazów.
