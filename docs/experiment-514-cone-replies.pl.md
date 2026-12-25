# Warunkowe obrażenia od pazurów · #514

## Co wiadomo o Gas Station

W S9 D15 snajper miał 5 HP. Stał na (26,13,5), a wrogowie 63506
i 63507 na (27,13,5) oraz (23,13,5). Dwa zwykłe trafienia po 3–4
dają łącznie 6–8 obrażeń przed ograniczeniem do pozostałych 5 HP.
To scenariusz do porównania decyzji. W historii H549 pierwszy cios
chybił, w H550 upadek kosztował 2 HP, a w H565 cios za 4 odebrał
pozostałe 3 HP. Zapis nie rozstrzyga, co zniszczyło podłogę.

## Skąd pochodzi wartość ciosu

* W TLE `XComEncounters.ini` (22–33) grupy GasStationDiner przy
  dystrybutorach i sklepie w wariancie Hard mają po dwóch Faceless.
  Ten wariant spotkania i trudność taktyczna to odrębne dane.
  W `DefaultGameData_CharacterStats.ini` (454, 2343) wariant Diff_2
  zmienia HP z 8 na 10, mobilność z 12 na 14 i celność z 60 na 75.
  Takie wartości mobilności i celności mają wpisy Q826 i Q828.
* W SDK WOTC `X2Character_DefaultCharacters.CreateTemplate_Faceless`
  przyznaje ScythingClaws postaci. W dostarczonych INI nie znaleziono
  wyposażenia przypisanego do Faceless_Loadout.
  `X2Item_DefaultWeapons.CreateTemplate_Faceless_MeleeAoE` tworzy
  osobną broń z umiejętnością StandardMelee. Wpisy S9 mają
  `primary_weapon=unknown`. Sama obecność definicji broni nie ustala
  źródła obrażeń konkretnej zdolności.
* `X2Ability_Faceless.CreateScythingClawsAbility` instaluje ten sam
  obiekt ApplyWeaponDamage na celu głównym i obszarze.
  `DefaultGameData_WeaponData.ini` (572) daje 3, rozrzut 0, premię
  +1 w 50% przypadków i +2 przy krytyku. Do scenariusza wchodzą
  wyłącznie zwykłe trafienia. Dla tej umiejętności
  `DefaultGameData_SoldierSkills.ini` (526–528) daje długość 3 pola,
  średnicę końca 5 pól oraz 15 obrażeń środowiskowych.
  Uszkodzenia terenu nie wchodzą do sumy uszkodzeń jednostki.
* `X2TacticalGameRuleset.InitAbilityForUnit` wiąże przedmiot
  ze stanem zdolności. `X2Effect_ApplyWeaponDamage.CalculateDamageAmount`
  pobiera obrażenia związanego przedmiotu, gdy nie są pomijane, i dodaje
  wartość z GetBonusEffectDamageValue. Dla sprawdzonej klasy efektu
  jest to EffectDamageValue. Podwójny wpis tego samego efektu w listach
  celów nie stanowi dodatkowego składnika.
## Jak korzystać z wyniku

Dla jednego żołnierza, rozpatrywanego pola i bieżącego indeksu historii
utworzyć osobny `APX_ConeReplies`. Przekazać do `Evaluate` aktualną listę
widocznych przeciwników, najwyżej osiem wpisów. Po wyniku ujemnym
odrzucić obiekt. Ponowne wywołanie unieważnia poprzednią ocenę. Przed
wykorzystaniem sum sprawdzić `Threat()`. Zmiana historii, klatki lub
lokalnego gracza unieważnia dowód, również przy takim samym numerze klatki.

Zakres obejmuje wrogów walczących wyłącznie wręcz. Bierzemy zdolność
wskazaną przez `GetMeleeThreatReach` dla najdalszej nominalnej odpowiedzi.
Sprawdzamy kształt stożka i pojedynczy koszt kończący akcje. Gdy nie
można potwierdzić tej postaci, nie wybieramy zastępczo innego ataku.
Inne rodziny broni, alternatywy tego samego wroga i inne rodzaje
zagrożeń wymagają własnej wyceny. Kod nie rozpoznaje ataku po nazwie.

| `PositionFor(ID)` | Dowód dla rozpatrywanego pola |
|---|---|
| 1 | Cios z aktualnej pozycji mieści się na osi. Jest widoczność i potwierdzenie przez `GetCollisionValidTilesForLocation`. |
| 2 | Możliwe podejście według bieżącej geometrii, ścieżki, kosztu ruchu i widoczności. Z nowej pozycji nie ma natywnego potwierdzenia kolizji stożka. |
| 0 | Poza zasięgiem uwzględniającym ruch i zewnętrzny promień stożka. |
| −1 | Brak oceny dla ID. Obejmuje m.in. różnicę pięter, niejednoznaczny efekt, brak potwierdzenia trasy lub brak aktualnego wpisu. |

Dla mobilności 14 przewidywany zasięg z jednym ruchem to
14 × 64 / 96 + √(3² + 2,5²) ≈ 13,2385 pola, zgodnie z D6 Q677.
Sama oś ma 3 pola. Promień opisujący narożniki nie zastępuje osi.
Na każdego wroga przypada co najwyżej jedno sprawdzenie kolizji stożka
z miejsca. Dopiero przy potrzebie ruchu odczytujemy zwykłe przejście
i używamy mechanizmu z #450, najwyżej cztery próby odtworzenia drogi.
Nie zmieniamy położenia jednostki. Nie odczytujemy aktualnych AP,
amunicji, ładunków ani przyszłej decyzji wroga.

## Przedział strat

`Standing` i `Approaching` zliczają potwierdzone położenia napastników.
Każdy identyfikator wnosi co najwyżej jeden cios. `Outside` i `Missing`
pozostają osobne. `RawLow/RawHigh` dotyczą potencjału wszystkich
potwierdzonych trafień, `ShieldLow/ShieldHigh` utraty tarczy, a
`LossLow/LossHigh` ubytku HP ograniczonego do stanu żołnierza.
Przy brakach są to jedynie sumy częściowe. `Threat()` zwraca −1 przy
brakach lub pustym zbiorze właściwych kontaktów, 0 poniżej progu HP,
1 przy osiągnięciu go tylko górnym krańcem i 2 gdy wystarcza już dolny.
Żadna z tych liczb nie jest prawdopodobieństwem trafienia.

Wykorzystujemy [kolejność z #510](experiment-510-shield-miss.pl.md).
Wzrost surowych obrażeń nie zmniejsza strat żołnierza. Dla ustalonego
krańca przedziału pozostała tarcza po zbiorze ciosów zależy wyłącznie
od ich surowej sumy. Wystarczy zatem dla każdego podzbioru rozważyć,
kto uderza ostatni, i zachować najmniejszy albo największy ubytek HP.
Dla ośmiu wrogów daje to 256 podzbiorów i 1024 przejścia na kraniec.
Przy braku pancerza lub tarczy nie trzeba sprawdzać kolejności.

Przykład kontrolny z 10 HP, tarczą 3 i pancerzem 2. Jeden z dwóch
ciosów za 3–4 przebija cały pancerz. Jeżeli ten cios za 3 trafi w tarczę
jako pierwszy, z kolejnych 3 zostanie 1 punkt szkody HP. Jeżeli zwykły
cios za 4 trafi pierwszy, tarcza i pancerz zatrzymają go, a drugi
cios z przebiciem może odebrać 4 HP. Przedział wynosi 1–4 HP.

## Granice i weryfikacja

To izolowana ocena na aktualnych statystykach i podstawowych składnikach
obrażeń. Wykluczamy m.in. osobne źródło amunicji, dodatkowe efekty
obrażeń, odmienne trafienia na obu listach, nieznane aktywne modyfikatory
i kruszenie pancerza. Nie prognozujemy krytyków, leczenia, bieżącej
gotowości, wyboru celu, walki na innej wysokości, wybuchu ani upadku.
Położenie po hipotetycznym ruchu jest próbką. Trasa nie uprawnia do
wydania rozkazu. W #514 nie ma wywołania w rankingu. Zachowujemy
`mission-report-v144` oraz dotychczasowe decyzje ostatniego żołnierza.

W `tests/test_cone_replies.py` dane z D6 oraz D13–18 dostarczają
współrzędnych i progów HP. Trasy, kolizje i odpowiedzi interfejsu
silnika są kontrolowane w teście. Na przyjętej otwartej trasie do
pola (31,14,5) nadal mogłyby podejść obie jednostki. Dla D18 jeden
ostatni odczyt wroga jest na dachu, drugi na dole. Nie potwierdzamy
bezpiecznego odwrotu ani obecności obu wrogów w zasięgu.

W [teście zbiorczym po wszystkich zadaniach](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8074535794)
użyć jednej końcowej kompilacji Windows WOTC i Gas Station na Dowódcy.
Po integracji porównać dla 5 HP na dachu ocenę miejsca, odwrotu
i wsparcia przy dwóch oraz jednym Faceless. Sprawdzić również różnicę
pięter, zasłoniętą oś, brak przejścia i strzał usuwający zagrożenie.
Zanotować ID, broń źródłową, efekty, pola, pancerz, tarczę i ocenę
sprzed rozkazu. Oddzielnie odnotować obrażenia od trafienia, podłogi
i otoczenia. Przy ustawianiu pozycji oba kody wyłączyć przed autoplayem.
