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

## Próba zbiorcza

Po wszystkich zadaniach na wskazanym wydaniu Windows WOTC sprawdzić w S9 pozycję z D6,
następnie D13–18, w tym pozostanie na dachu, alternatywę (31,14,5) i kontakt na dole.
Porównać wynik główny z wynikiem ofiary, zmianami podłoża, osłony, obiektu wybuchowego,
Z i HP w kolejnych stanach. Przy braku bezpośredniego powiązania pozostawić sprawcę
upadku nieustalonego. Nie wymuszać ponownego pudła. Ten etap sam nie zmienia rozkazów.
