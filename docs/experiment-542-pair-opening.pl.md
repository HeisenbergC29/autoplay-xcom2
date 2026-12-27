# Pierwszy rozkaz dwójki, #542

## Dowody przed zmianą

Gas Station S9 v141, D42 przy H1274. Specjalista 63468 mógł osłonić
siebie albo grenadiera 63486. Q3746 to 52,80 za ochronę grenadiera.
Q3749 to 61,82 za strzał grenadiera do Vipera. W Q3758 wygrał ruch
za 62. Przy H1284 po ruchu pozostał 1 AP i nie było celu dla tej broni.
W D43 wygrywa następny ruch, a w D44 czuwanie specjalisty. Ten zapis
nie wystarcza do ustalenia wyniku innej kolejności.

Punkty 49,66 i 45,82 z Q3753 pochodzą z wewnętrznego porównania
strzałów przy ruchu. Dodanie ich do końcowej oceny rozkazu naliczyłoby
drugi raz część korzyści. Raz utraconą linię rozlicza mechanizm
[prognozy rannego](experiment-538-wounded-shot-lines.pl.md).
W D42 duża redukcja ekspozycji uzasadniała odstąpienie od kary.

## Próba bazowa v155

Na kontrolnej drodze 10–30–11 z test_aid_choice_v140 i strzałem
specjalisty ApplyAidTiming przy legalnym Aid wybierało ochronę
specjalisty 11 (55,72) bez widocznego czuwania. Przy zaobserwowanym
czuwaniu obejmującym pole 30 chroniło podróżującego 12 (57,4).
W MakeDecision warunek przed tym wywołaniem z wcześniej wybranym
ruchem dawał zero wywołań. Przy wybranym strzale ApplyAidTiming
kończyło się na sprawdzeniu nazwy zdolności. To przypadek kontrolny.
Nie zakładamy takiego czuwania w D42.

## Kolejność w v156

MakeDecision zbiera w jednej ramce opcje dwóch zdolnych do działania
żołnierzy gracza. Potrzebuje dokładnie jednej oferty Aid Protocol
z rannym partnerem poniżej połowy HP. Specjalista może też być legalnym
odbiorcą. Identyfikację zapewniają ID i indeksy w natywnej ofercie.
Trzeci aktor, dodatkowy odbiorca albo niejednoznaczna oferta wykluczają
zmianę. Gdy już zwyciężył Aid, dotychczasowe ApplyAidTiming zachowuje
własne porównanie. Nowa ścieżka obejmuje wybrany ruch rannego, jego
strzał lub HunkerDown i strzał specjalisty.

W SDK WOTC X2Ability_SpecialistAbilitySet.AidProtocol dopuszcza
SingleTargetWithSelf i koszt jednego AP bez zużywania całej puli.
CanCompare sprawdza aktualny efekt, czas odnowienia i koszt na kopii
punktów. Threat Assessment pozostaje poza tym modelem. Po strzale
i ruchu rannego powstają dwie niezależne projekcje AP. Po ochronie
specjalisty sprawdzamy najwyżej jeden dalszy atak z reszty jego puli.
Dodatni stan AP nie tworzy celu. Porównanie korzysta z tych samych
kontroli ruchu, broni, widoczności i historii co zwykły planista.

Przy niewiarygodnej obserwacji, priorytecie ratowania, ważnym celu,
terminie misji, przygotowanej zasadzce, zagrożeniu na miejscu lub reakcji
Władcy porównanie nie uzyskuje prawa do zmiany rozkazu. Wcześniejsze
bramki mogą też całkowicie wyłączyć zbieranie opcji. Przed wysłaniem
wybranego rozkazu kontroler ponownie sprawdza ramkę, mapę, aktywnego
gracza, wykonawcę i ofertę w pamięci gry. Przy zmianie na Aid sprawdza
też zachowaną drogę partnera. GameStateMoveUnitSingle lub
ActivateAbility_ReturnContext wysyła jeden rozkaz. Po odpowiedzi żadna
z tych propozycji nie jest automatycznie kontynuowana. Wrogami kieruje
zwykłe AI gry.

## Rachunek w punktach planisty

1. Bierzemy końcową ocenę ruchu M i legalnego strzału rannego S.
   M zawiera już wpływ zmiany linii z [#538](experiment-538-wounded-shot-lines.pl.md).
   HunkerDown jest oddzielną możliwością. Jeżeli wygrał lokalnie,
   strzał nie może zastąpić ruchu. Nie dodajemy punktów Hunker do Aid.
2. Dla każdej pozycji wyceniamy ochronę A przez ScoreAidDefense z HP,
   ryzyka ataków podatnych na obronę i najwyżej jednej premii za
   przyciągnięcie. Oceniamy osobno specjalistę, rannego w miejscu,
   przejście oraz koniec drogi. Dla przejścia mierzymy największe
   ryzyko od pierwszego kroku do końca drogi. Uznajemy korzyść tylko
   przy jednym potencjalnym strzelcu na drodze i zaobserwowanym
   czuwaniu. To dowód zagrożenia, bez gwarancji reakcji. Przy kilku
   potencjalnych strzelcach nie przypisujemy im łącznie jednej obserwacji.
3. Dla potwierdzonego strzału specjalisty F po Aid stosujemy istniejącą
   funkcję P(A) = max(A, F + min(20, A/2)) przy dodatnim A. W pozostałych
   przypadkach P(A) = A. Koszt alternatywny K to maksimum z wyceny
   niezależnego strzału, Hunker, pozostałych zwycięskich akcji lub
   zachowanego ruchu specjalisty, F i P(ochrona siebie), o ile dostępne.
   Użycie maksimum zachowuje tylko jedną alternatywę i ogranicza premię
   za dalszy strzał do jej przyrostu.
4. Przyrost G(A) = max(0, P(A) − K). Porównujemy S + G(w miejscu)
   z M + G(max(przejście, koniec)). Nie sumujemy ryzyka tych dwóch
   etapów ani unikniętych obrażeń z punktacją ruchu. Zachowujemy próg
   z AidTiming, czyli 2 + min(4, liczba tur odnowienia). Wynik to
   heurystyka porządkowania. Nie wyraża szans trafienia ani liczby HP.
5. Przy pierwszeństwie strzału lub Hunker czekamy na rzeczywisty wynik
   tej akcji. Ruch z redukcją ryzyka co najmniej 8 i odstąpieniem od kary
   za linię zachowuje pierwszeństwo. Podobnie działa niepewne czuwanie.
   Pozostały ruch może ustąpić zwycięskiemu lokalnie strzałowi, gdy
   wariant w miejscu wygrywa ponad próg, ryzyko przyciągnięcia nie rośnie
   i prognoza linii jest pełna lub koszt ruchu wyklucza zachowanie strzału.
   Przy potwierdzonej utracie wartości linii nadal wymagamy takiej samej
   legalnej oferty strzału. W przeciwnym razie osłona partnera może
   poprzedzić ruch, jeżeli istnieje zaobserwowane zagrożenie na przejściu
   oraz dodatnia wycena osłony tam, a przyrost na trasie przekracza próg.
   Późniejsze priorytety kontrolera nadal mogą zmienić propozycję.

## Próby kontrolne i zapis

W test_pair_opening_v156 przy 2/8 HP, dwóch standardowych AP każdego
uczestnika i wycenie dalszego strzału specjalisty 41 koszt K wynosi
55,72. Na drodze 10–30–11 przy M = 64 i S = 62 bez obserwacji
czuwania wygrywa ruch. Po obserwacji obejmującej 30 przyrost na drodze
wynosi 5,28 przy progu 4. Pierwszy rozkaz to ochrona 12 w obu
kolejnościach badania aktorów i odbiorców. W innej próbie bez czuwania,
przy S = 63 i utracie obu linii, wygrywa strzał (68,28 wobec 64).
Przy zachowaniu wartości linii, niepełnej geometrii albo krytycznym
odwrocie ruch pozostaje pierwszy. Wartości pochodzą z kontrolowanych
atrap reguł gry. Nie są rekonstrukcją wyniku alternatywnego D42.

Do kolejki rejestratora trafia najwyżej jeden dodatkowy znacznik
pair_opening na decyzję, w istniejącym limicie 18 i bez zwiększania
limitu sesji. Zapis korzysta z obliczonych już pól. JSON w
decision_evidence.decisions oraz tekst rozróżniają initial, gate,
plan i matches_choice od statusu odpowiedzi. Przy plan=keep identyfikatorem
wyboru jest initial. selected i selected_slot opisują tylko podmianę.
Przy niedokończonym porównaniu brak wyników planów. Wartość −1 w polach
AP oznacza brak potwierdzonej projekcji, a pozostałe wartości podają
liczbę punktów po danej akcji. Przy braku strzału ID, jego punkty i
shot_plan wynoszą zero. Koszt K ma jednostkę punktów oceny. Dane
o liniach, ochronie i Hunker należy czytać wraz z indywidualnymi wpisami
[#536](experiment-536-aid-recipients.pl.md), #538 i
[#540](experiment-540-hunker-defense.pl.md). Brak opcjonalnego wpisu
nie potwierdza braku oferty.

## Jedna próba zbiorcza Windows WOTC po wszystkich zadaniach

Na wyznaczonej ostatecznej rewizji, z samym modem, bez kodów, w ramach
serii sprawdzić następujące sytuacje.

- D42. Przy dwóch aktywnych żołnierzach zapewnić legalną ochronę własną
  i partnera, rannego z dwoma celami i zwykłą niebieską drogę za osłonę.
  Porównać ramkę, indeksy, pozostałe AP, kierunki widoczności, ryzyko
  przyciągnięcia, przyczynę odstąpienia od kary i rzeczywistą ofertę
  broni po ruchu. Uwzględnić naturalne przypadki z obserwowanym czuwaniem
  na przejściu i bez niego. Nie wymuszać reakcji AI.
- D43. Przy jednym AP i AA_NoTargets sprawdzić oba cele Aid,
  HunkerDown, ruch oraz osobno zagrożenie zależne od obrony i omijające ją.
  Brak legalnego strzału musi pozostać widoczny.
- D44. Gdy może działać już tylko specjalista, sprawdzić w aid_offer
  i aid_plan każdego odbiorcę, bramkę, wynik wyboru i rzeczywistą
  odpowiedź. Nie przenosić statusu z późniejszych ramek. Nie oczekiwać
  nowej decyzji dwójki po wyczerpaniu AP partnera.
- Zachować mod-make.log i raport z prób. Sprawdzić jeden rozkaz na
  decyzję, zmianę historii, następny wybór, odpowiedzi przeciwników
  i skutki. Kompilacja oraz zachowanie natywne pozostają do sprawdzenia.
