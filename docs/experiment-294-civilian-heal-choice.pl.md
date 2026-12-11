# #294 - leczenie rannego ratownika kontra ratunek cywila

Baza: `b0168f35f98a801673258908af0dc319e847db08`. Zakres: jedna decyzja
tego samego żołnierza; nie zmienia globalnego celu misji ani punktacji.
[Zadanie #294](https://github.com/HeisenbergC29/autoplay-xcom2/issues/294).

## Dowód i hipoteza

W raporcie v67 Terror Bar D52 MicroMissiles zmniejszyło HP ratownika z 7 do 4;
D54-58 GremlinHeal na sobie uzyskal 32, D57-58 wybrano dwa ruchy ratunkowe.
Ratunek się udał, żołnierz zmarl pozniej. Cel zaliczono przy 1 uratowanym i
5 dostępnych. To nie dowodzi, ze leczenie uratowaloby go przed smiercia ani ze
ratunek byl zbedny. Problemem rankingu jest porównanie stałej wartości
leczenia z dużą premia ratunku bez porownania następstw dla tej samej jednostki.

## Kontrakt implementacji

- Po istniejącej kwalifikacji licznika i legalnej trasy blue z #257,
  porównanie działa tylko wtedy, gdy ratunek wyprzedziłby aktualny najlepszy
  plan o wartości ponizej 107. Nie zmieniono wyboru trasy, pełnej kontroli
  zagrożeń, kosztow ruchu, ochrony ukrycia ani natywnego zatwierdzania akcji.
- `FindCivilianSelfHeal` odczytuje aktualny native cache, właściciela,
  `AA_Success`, wejście użytkownika i faktycznie dostępny cel self dla
  `MedikitHeal`, `NanoMedikitHeal`, `GremlinHeal` z istniejącej konfiguracji.
  Uwzględnia typy AP i rzeczywiste deklaracje kosztow. Nie generuje akcji,
  nie uzupełnia AP/ładunków i nie gwarantuje kolejnej akcji po ruchu.
- `CivilianSelfHealHP` wymaga pojedynczego bezwarunkowego stock efektu
  `X2Effect_ApplyMedikitHeal` i DeadEye; bierze `PerUseHP`, opcjonalny
  `IncreasedPerUseHP` przy zbadanej technologii oraz `HealingBonus` gremlina,
  ograniczone brakującym HP. Nie traktuje leczenia jako usunięcia dowolnego
  statusu. Odrzuca nieobsługiwane kształty efektow. SDK:
  `XComGame/Classes/X2Effect_ApplyMedikitHeal.uc`,
  `XComGame/Classes/X2Ability_SpecialistAbilitySet.uc`.
- `CivilianNominalHit`, `CivilianThreatHit` i `ReadCivilianMedicalRisk`
  szacują jeden maksymalny nominalny niekrytyczny cios na widocznego
  aktywnego wroga, z konfiguracji broni, pancerza i penetracji. Sprawdzają
  aktualną pozycję, faktyczny koniec legalnej trasy oraz marker cywila.
  Dla strzału używają zasięgu wzroku, jawnego zasięgu broni i tile LOS;
  dla melee istniejącego przybliżenia zasięgu ruch+atak z pełnej tury.
  Nie czytają ukrytych AP, amunicji, cooldownow, intencji ani RNG wroga.
  Liczba gróźb dla cywila to liczba możliwych śmiertelnych bezpośrednich
  ciosow. Oceniana suma obrażeń jest scenariuszem stresowym, nie wartością
  oczekiwana ani kompletnym ograniczeniem obrażeń: nie obejmuje krytyków,
  dodatkowych strzałów, ruchu strzelców, AoE, MicroMissiles, pozostałych
  zdolności, obrażeń okresowych ani celów niewidocznych. Brak linii nie
  dowodzi bezpieczeństwa. Przy nieznanych danych powrót do starego rankingu.
- `CivilianAttackOpportunity` bada tylko juz konkurujacy legalny, widoczny,
  pojedynczy atak stacjonarny tej jednostki. Uzywa istniejącego native
  podgladu i `ScoreAttack`; estymatę zabicia skaluje udzialem pełnego
  trafienia wśród trafien z podgladu, bez liczenia grazes jako zabicia.
  Od progu 0,85 pozwala zachować atak, jeżeli koniec trasy nadal oznacza
  nominalnie śmiertelne narażenie, a odjęcie wkładu tego wroga zmienia
  scenariusz na obecnym polu na nieśmiertelny i przy krytycznym ratunku
  usuwa wszystkie rozpoznane bezpośrednie grozby dla cywila. Nie przypisuje
  atakowi gwarancji zabicia. Nie skanuje dodatkowych list atakow.
- `CivilianMedicalPreference`: zapas = uratowani + dostępni - wymagani,
  ratunek przenosi jednego z dostępnych do uratowanych, nie zwiększa sumy.
  Przy zapasie preferuj leczenie tylko jesli nominalny stres na koncu
  trasy może zabic żołnierza, leczenie wystarcza do przezycia w bieżącej
  pozycji i poprawia margines względem ruchu. Przy zapasie 0 i natychmiast
  zagrozonym cywilu w zasięgu faktycznego ratunku zachowaj ratunek, gdy
  leczenie zużywa ostatnie blue albo ruch nie zwiększa ryzyka i pozostawia
  AP na leczenie. Wyjście z rozpoznanego zagrozenia stacjonarnego nie dostaje
  nowej konkurencji z leczeniem; zachowana polityka hazardów. Przy Ruler
  nie zaklada się bezpiecznej sekwencji dwóch akcji.
- `CivilianMedicalCompetitionScore` podnosi wartość legalnego leczenia
  o tyle, by wygrac lokalna konkurencje (0,25 ponad ratunek, maks. 107,
  bez obniżania native score). Nie daje pierwszeństwa przed mocniejszą
  akcja, np. ratowaniem krwawiącego. `CompareCivilianSelfHeal` ponownie
  sprawdza historię i native legalność; zachowany zwykly dispatch.
  W `civilian_choice` zapisywane sa HP, heal HP, nominalne obrazenia,
  marker/ring, liczba gróźb, pozostałe AP, estymata zabicia i wybór.
- Wspólny budżet: maks. 6 porownan / decyzje, maks. 48 prob zasięgu/LOS
  (3 na wroga), 16 widocznych wrogow, 80 pozycji cache, 128 celów leczenia,
  16 efektow. Nie wykonuje drugiego wyszukiwania dróg. Nie odnawia budzetow.

## Powtarzalny scenariusz i odbior

Test `test_civilian_rescue_choice.py` uruchamia rzeczywiste metody UC przez
adaptery Pythona z kontrolowanymi granicami SDK. E2E: HP 4/7, heal +3,
legalny blue, nominalne 6 obrażeń; przy zapasie wygrywa leczenie, przy
6 dostępnych+uratowanych i bezpośrednim zagrożeniu cywila ratunek. Brak
legalnego self-heal, bezpieczniejszy koniec, nieznane dane, wyczerpany
budżet i hazard nie promują leczenia. Mocny aktualny atak może wygrać,
gdy koniec trasy pozostawia śmiertelne narażenie. Przy progu 6 trasa w
pierścień, która wyprowadza żołnierza spod ostrzału, zachowuje pierwszeństwo
przed tym samym strzałem z 90% szansy zabicia. Atak z dominującymi grazes
odpada w teście. Osobno testy jednostkowe każdej metody
oraz prywatny kontrakt kwoty stock efektu SDK. To test kontrolowanej
konkurencji, nie wykonanie misji w silniku.

Windows WOTC / Terror Bar Dowódca: skompilować wskazany przez LEAD wspólny
SHA. Przy rannym specjaliscie, widocznym cywilu i znanej przewadze ponad
prog porównać decyzje z D54-58: aktualne HP, źródło/kwota leczenia, native
AP/ładunki, odczyt `civilian_choice`, faktyczny punkt koncowy, ubytek HP i
licznik. Przy dokladnie 6 i bezpośrednim zagrożeniu zweryfikować natychmiastowy
ratunek oraz brak wymuszenia leczenia. Osobno brak ładunku/celu self,
bezpieczniejszy ruch, legalny mocny atak i zagrozenie na obecnym polu.
Zachować rzeczywiste obrazenia od zdolności/wybuchów osobno; późniejsza śmierć
nie jest dowodem błędnego konkretnego wyboru. Kompilacja i gra NOT RUN.
Marker rewizji wspólnej paczki do decyzji LEAD.
