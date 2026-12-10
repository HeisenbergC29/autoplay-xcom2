# #291 — sprawdzenie zachowanej trasy wyjścia spod Psi Bomb

Baza: `6ad96a77fa2b29657b68b2075dcd5cf57787e4d9` (v67).
[Zadanie #291](https://github.com/HeisenbergC29/autoplay-xcom2/issues/291) ·
[Raport v67](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-7595874051).

## Przyczyna i zakres dowodu

Trainyard D131: żołnierz 63559 z 2 AP, oszacowanie 5,62 na
(7,50,1), zero na (13,51,1) w rankingu zwykłego ruchu,
`no_path` w ograniczonej próbie ewakuacji. Następnie Reload i
strzał; późniejszy ubytek HP 12→7 z zamaskowanym wykonawcą.
Rozbieżność wskazuje pominiętą kandydaturę, nie dowodzi jednak
jej legalności, rzeczywistej wartości obrażeń ani sprawcy.
Analogicznie D122–126 i D135–136. Techniczne powiązanie
oznaczenia z detonacją i wynikiem obrażeń należy do #302.

## Kontrakt

- `CaptureDetonationDecision` zeruje wszystkie zachowane
  kandydatury, przypina istniejącą migawkę zagrożeń do obiektu
  historii, indeksu i konkretnej klatki. Wymaga tej samej klatki
  przed/po przechwyceniu. Żadna trasa nie przechodzi między
  decyzjami, również po Reload.
- `RememberDetonationMove` w już istniejącym ScoreDetonationMove
  zachowuje jedną ścieżkę na jednostkę, maksymalnie osiem
  (limit obecnego porównania wyjść), 2–64 pola. Wymaga rzeczywistego
  startu i innego końca, dodatniego zmierzonego ryzyka startu,
  zera na końcu i dodatniego coverage obu pól. Większy zwykły
  score zastępuje kandydaturę; remis zachowuje pierwszą.
  To tylko kopia obserwacji, bez kolejnego natywnego zapytania.
- Najpierw działa dotychczasowe ChooseDetonationExit. Jeżeli nie
  znajdzie drogi, `TryRetainedDetonationExit` pobiera co najwyżej
  jedną zachowaną drogę tego samego Soldier.ObjectID.
  Nie ma dodatkowej enumeracji mapy, A* ani wyboru innego celu.
  Natywne szukanie zakończone sukcesem zachowuje dotychczasową
  politykę. Nie powtarzamy prób na innych zapisanych ścieżkach.
- `CheckRetainedPsiExit` ponownie odczytuje ReadDelayedRisk z
  dodatnim coverage obu końców. Wymaga znanego dodatniego
  składnika Psi na starcie, zera całkowitego ryzyka na końcu
  i braku zaznaczonego środka Pinions na końcu. Inny nakładający
  się obrys lub nierozstrzygnięte coverage odrzuca tę kandydaturę.
  Nie zmieniamy istniejącej polityki częściowej ulgi Pinions ani
  przechowywania jego obrysu po śmierci wykonawcy. Nie przyznajemy
  gwarancji rzeczywistego rozliczenia HP ani ukrytego obrysu.
- `VerifyRetainedDetonationPath`: ponownie sprawdza zdolność do
  działania i legalny StandardMove, AP ruchowe, origin/cache,
  mobility, osiągalność, wiedzę o polu i wsparcie. Wykonuje
  dokładnie jedną próbę BuildPathToTile do zachowanego końca.
  `SameDetonationPath` wymaga identycznych uporządkowanych pól.
  Inna zwrócona droga nie jest certyfikatem tej zapisanej.
  Każdy krok ma dodatni koszt w aktualnym limicie cache oraz
  kategorii blue/dash (ReadDetonationPathAP). CheckTimedObjectPath
  sprawdza pozostałe hazardy, truciznę, ekspozycję, wybuchowe
  osłony i ryzyko ujawnienia na całej drodze z pozostałym
  budżetem cover/concealment. Nie zwiększamy limitów istniejącego
  wyszukiwania. Przecięcie opóźnionego obrysu przed detonacją
  jest nadal dozwolone przy bezpiecznym końcu.
- Ponownie sprawdzamy obrys, aktualną klatkę i dostępność ruchu
  po natywnych odczytach, używamy dotychczasowego ScoreDetonationExit
  z faktyczną kategorią AP, kosztem, szacowaną ulgą i kosztem utraty
  ataku. Przy zachowanej ścieżce nie uznajemy innej zwykłej ścieżki
  o tym samym końcu za tę zweryfikowaną. Priorytety pilnych
  medycznych i ratunkowych rozkazów nie zmieniają się.
- ReloadKeepsDetonationExit nadal może wybrać stock Reload
  tylko gdy natywna projekcja kosztu pozostawia potrzebny AP.
  Jeśli wyjście wymaga dash, konkurencja zachowuje jego wartość
  przed utratą AP. Po Reload nowa decyzja odczytuje pole, aktualne
  AP i trasę od początku. Nie zakładamy przyszłej legalności.
- `CanCompareCurrentDetonationDecision` odrzuca nieświeżą
  aktywną migawkę z jednym diagnostycznym wpisem starego indeksu.
  MakeDecision przed następnymi bramkami i natywnym dispatch
  odkłada decyzję, jeżeli aktywna klatka została zastąpiona.
  Nie wysyła starego ruchu ani starego przeładowania.
- Istniejący marker `detonation_choice` otrzymuje
  `retained_exit=retained_exit_verified` lub przyczynę
  (brak kandydatury, nieświeża historia, brak AP/StandardMove,
  nieznana geometria, drugi obrys, cache, tożsamość ścieżki,
  koszt/AP, brak budżetu, odrzucenie CheckTimedObjectPath).
  `retained_exit_other_path_hazard` to zbiorczy wynik istniejącego
  CheckTimedObjectPath, nie diagnoza konkretnego zagrożenia.
  Outcome/escape_selected nadal rozróżniają zweryfikowaną
  kandydaturę od rzeczywiście wybranej akcji.

## Testy i próba Windows

Testy test_detonation_escape.py wykonują rzeczywiste metody UC
po translacji składni/out-parametrów. Kontrolowane natywne
warunki obejmują obrys 5,62, pominięty osiągalny endpoint,
pełną ścieżkę przez oznaczone pole, poprawny dash przed Reload,
blue po legalnym Reload i ponowną ocenę pola po symulowanym
natywnym ruchu, zbyt mało AP, inną jednostkę, drugi obrys,
niepełne coverage, inny cache path, pozostałe hazardy, koszt,
wyczerpany budżet oraz zmianę klatki przy tym samym indeksie.
Istniejące testy Pinions zachowują niezależność od życia źródła.
Dokładne wyniki końcowego CI w PR. Fixture nie uruchamia silnika.

Po wspólnym odbiorze LEAD i natywnej kompilacji WOTC przejść na
Dowódcy do Trainyard. Gdy zwykły planer raportuje dodatnie
risk_before i zero risk_end, a natywny scan nie daje ścieżki,
porównać pole retained_exit i rzeczywisty wynik chosen/accepted.
Sprawdzić zachowaną kategorię AP i decyzję następującą po Reload;
nie przypisywać samego risk_end=0 ani verified jako dowodu
wykonania ruchu. Powtórzyć odczyt pola przed detonacją.
Jeśli znane dodatkowe zagrożenie lub brak legalnego wyjścia,
oczekujemy konkretnego odrzucenia, nie wymuszonej ucieczki.
Wynik gry i kompilacji na nowej paczce pozostają NOT RUN.
