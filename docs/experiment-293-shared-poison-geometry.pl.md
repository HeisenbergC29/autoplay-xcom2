# #293 — wspólny nominalny obszar jadu poza środkiem pary

Baza `9cd38bfd795c2c8d8493c3f1ba0149c5eba2c49d`.
[Zadanie #293](https://github.com/HeisenbergC29/autoplay-xcom2/issues/293) ·
[Diagnostyka #262](https://github.com/HeisenbergC29/autoplay-xcom2/issues/262) ·
[Raport v67](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-7595874051).

## Dowód i ograniczenie

Gas Station D1 w v67: `shared_pair_not_observed`, certainty=sampled,
pozostałe pięć pól budżetu; później strzał snajpera z 82% i wspólny
Poison Spit na dwóch innych żołnierzach. Sam raport nie zawiera
pełnego geometrycznego dowodu pozycji/range w D1. Nie twierdzimy,
że rzeczywista przyczyna była wyłącznie geometryczna ani że
istniała tam legalna i bezpieczna droga przygotowania.

Dotychczasowy CanSharePoisonMidpoint oceniał tylko środek odcinka.
Dwa punkty w promieniu jednego pola mogą mieć wspólny środek bliżej
castera, choć środek odcinka leży poza jego nominalnym zasięgiem.
Przykład syntetyczny (metry, jedna płaszczyzna): żołnierze x=-3
oraz -1,5, caster x=18, r=4 i zasięg 18. Środek -2,25 jest w
odległości 20,25 od castera; środek x=0 jest w odległości 18 i
obejmuje obie pozycje. Zatem nie wystarcza odrzucenie midpointu.

SDK: `X2Ability_Viper.CreatePoisonSpitAbility` ustawia dokładny
cursor z ograniczeniem zasięgu broni i ground-only cylinder z
promieniem broni; #145 zachowuje nominalne metadane. WOTC
`X2TargetingMethod_ViperSpit` dziedziczy metodę granatu, lecz
UseGrenadePath=false. Native SnapToTile i GetFloorPositionForTile
oraz `X2Effect_ApplyPoisonToWorld.FilterForLOS` mogą zmieniać
rzeczywisty obszar. Ten eksperyment nadal szacuje potencjalne
pokrycie punktowych footprintów, nie legalność celowania,
rasteryzację, podłoże, przeszkody, aktualną gotowość, odporność,
przyszły ruch wroga lub faktyczny wynik ataku. Bez nowych zapytań
o obce akcje, AP, amunicję, LOS ataku, RNG lub natywny preview.

## Geometria i zachowane bramki

- `IsSharedPoisonCenter`: konkretny środek w metrach, na tej samej
  płaszczyźnie, oba dystanse do żołnierzy <= radius oraz pełny
  dystans 3D do castera <= throw. Midpoint jest szybkim świadkiem
  w lokalnym układzie; `CanSharePoisonMidpoint` zachowano jako
  historyczny punkt odniesienia testów. Brak midpointu nie wyklucza pary.
- `ClosestPoisonDiskPoint`: najbliższy punkt zamkniętego dysku do
  rzutu castera na płaszczyznę żołnierzy. Brak dzielenia przez zero.
- `CanSharePoisonFieldGeometry`: odrzuć różne poziomy, niedodatnie
  wartości, rozłączne dyski i niemożliwą różnicę wysokości. Oblicz
  geometrię w lokalnym układzie o początku w pierwszym footprintcie,
  zachowując różnicę Z castera. Punkt najbliższy jego rzutowi w
  wypukłym przecięciu dysków jest samym rzutem, punktem jednego
  brzegu najbliższym rzutowi albo jednym z dwóch przecięć okręgów.
  Sprawdź do sześciu świadków (w tym midpoint), bez dodawania
  tolerancji do któregokolwiek ograniczenia. Zbieżne środki nie
  wymagają cięciwy.
- `InteriorPoisonWitness`: przed walidacją kandydatów z brzegu,
  jeśli jest zapas kwadratu zasięgu, przesuń punkt w kierunku
  midpointu. Dla C = kwadrat dystansu kandydata, M = kwadrat
  dystansu midpointu, T = kwadrat zasięgu, wypukłość kwadratu
  normy daje ograniczenie frakcji t <= (T-C)/(M-C), gdy M>T>C.
  Użyj połowy zapasu, najwyżej połowy odcinka. Przy C>=T pozostaw
  kandydat bez zmiany (m.in. styczność). Wynik nadal musi spełnić
  oba oryginalne promienie, płaszczyznę i pełny zasięg 3D.
  To stała liczba dodatkowych operacji arytmetycznych, bez
  dodatkowego sprawdzania środków, ścieżek, pól ani LOS. Przy
  zerowym zapasie/utracie precyzji możliwe konserwatywne odrzucenie;
  nie jest to dowód dokładnej natywnej rasteryzacji pola.
- SharesPoisonField używa jednego predykatu zarówno w wyborze
  pary, jak i dla bieżącej formacji, otwarcia, kandydatów i
  porównania. Zachowujemy <=12 swoich jednostek, <=16 hostiles,
  <=32 koperty, <=48 próbek native blue i dotychczasowe maks.
  osiem kroków. Maks. 66 par * 32 koperty na jedno liczenie,
  do 6 sprawdzeń punktów na kopertę (maks. 4 korekty wewnętrzne); więcej arytmetyki,
  ale bez nowego skanu terenu, natywnych dróg lub budżetu LOS.
- Używamy istniejącego native cache i ChooseShortPreparationPath.
  Strzelec ma nadal potwierdzoną opcję tracącą AP po blue
  (strzał lub powiązana reakcja), partner ma legalne blue i brak
  takiej utraty w miejscu. Dodatkowo po wyborze ścieżki ponownie
  odczytujemy istniejące ReadPreparationWeaponOptions na jej
  faktycznym końcu. Wymagamy RetainsWeaponAction bez LosesWeaponAction;
  brak utraty w miejscu nie dowodzi zachowania ataku na końcu.
  Ten jeden odczyt zużywa wyłącznie pozostałe wspólne LOS; brak
  danych/budżetu/linii odrzuca ścieżkę i zeruje Path/Score.
  `partner_retained_action_unconfirmed`, `partner_retained_action_not_observed`
  lub `los_budget` pozostają w istniejącym short_partner_gate.
  Jest to prognoza linii i native kosztu, nie obietnica legalnego
  strzału po faktycznym ruchu. Nie wybieramy kolejnego endpointu
  po takim odrzuceniu. Zwykła kandydatura pozostaje dostępna.
- Native AP, koszt, cały path, hazard/support, cover/concealment,
  TryFinishBudgetPreparation i Clear, pamięć odwiedzin, świeża
  historia i konkurencja pozostają istniejące. Nie zmieniamy
  premii min(22, 13 * reduction), progu, wyniku zwykłego ruchu,
  dispatch ani flagi przyjęcia. Nie nadajemy drugiego blue.
  Pozostałe mechanizmy zwykłego przygotowania nie dostają nowego
  warunku ataku partnera; dotyczy on tylko celowanego short retry.

## Testy i próba w grze

Testy wykonują rzeczywiste funkcje UC po translacji składni,
nie implementują drugiego algorytmu geometrii. Sprawdzają każde
nowe helper, oba końce cięciwy, projekcje, styczność, różne Z,
brak wspólnej części mimo zasięgu do osobnych dysków, brak danych,
deduplikację par, redukcję bieżącej/hipotetycznej formacji oraz
kontrakt prywatnego SDK (ground, weapon radius, native snap/LOS).

Odbiór LEAD z 11 XII ([regresja PR #306](https://github.com/HeisenbergC29/autoplay-xcom2/pull/306#issuecomment-7613199804)):
A=(30; 46,5), B=(33; 45), caster=(22,5; 30), wspólna Z=0, r=4 m,
zasięg 18 m. W oryginalnym HEAD wynik zależał od translacji, mimo
że środek (30,45) spełniał wszystkie granice ściśle (dystanse
kwadratowe 2,25; 9; 281,25). Test rzeczywistego kodu UC na starym
HEAD nie przeszedł dla położenia absolutnego i dodatkowej translacji.
Nowa regresja wymaga true w obu położeniach wskazanych przez LEAD,
przy dodatkowej translacji XYZ i zamianie kolejności ofiar, również
z zaokrąglaniem operacji wektorowych, square i sqrt do binary32.
Sprawdza też brak pola dla zasięgu 12 m, styczność i dwa przypadki
minimalnie poza granicą. Osobne testy kontraktu InteriorPoisonWitness,
niezmienionego limitu 6 sprawdzeń oraz rzeczywistego licznika par
z wejściem/wyjściem partnera z obszaru. Adapter binary32 nie emuluje
całej maszyny wirtualnej UnrealScript.

E2E: istniejący normalny ChooseMove, ośmiu znanych hostiles,
poison caster poza midpointem i osobny detektor Caution w tej
samej historii. Pierwsza siedmiokrokowa kandydatura odrzucona,
pięć pozostałych pól. Ten sam przypadek na starym midpoint:
shared_pair_not_observed; brak próbkowania/cache path. Nowe
rozpoznanie dla strzału i Long Watch: po wyborze jednej trasy
pięciokrokowej i pełnym Clear, pary 3/3/1; ordinary 32 + 22 = 54
pokonuje opener 41. Strzelec nadal ma dwa AP; kontroler zachowuje
jeden AP partnera i nie przyznaje drugiego blue. Natywne granice
są fixtures, nie symulacją WOTC. Warianty: brak potwierdzonego
pola, zbyt krótki throw, brak linii partnera po ruchu, wyczerpany
LOS, hazard, Unknown kontakt i silniejsze otwarcie pozostawiają
opener. Limit jednego BuildPathToTile, pięciu pól i współdzielone
liczniki są sprawdzane. Pierwsza wersja fixture błędnie dawała
ścieżkę do innego końca, gdy bliższa próbka także rozdzielała
parę; poprawiono próbkę, nie osłabiono kontroli path_native.

Po odbiorze LEAD i kompilacji wspólnej paczki WOTC ponowić
Gas Station na Dowódcy. Porównać D1 `short_partner_gate`,
`short_partner_certainty`, próbki, pary i wynik porównania;
jeżeli ruch przyjęty, sprawdzić prawdziwy koszt AP, późniejszą
akcję broni strzelca i partnera, kontakt i rzeczywisty Poison Spit.
Jeżeli nie ma bezpiecznej drogi lub atak nie jest zachowany,
pozostawienie openera jest dopuszczalne. Nie przypisujemy
syntetycznej geometrii do współrzędnych v67. Natywne make i gra
NOT RUN. Wyniki pełnego zestawu i dokładny SHA w PR.
