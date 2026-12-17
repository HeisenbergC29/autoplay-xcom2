# Gotowość oddziału przed kontaktem (#434)

## Co pokazała próba v111

W Trainyard D108 pierwszy przewidziany kontakt dotyczył Kodeksa. W podglądzie ruchu specjalisty zapisano osiem znanych pozycji i dwie dodatnie próby linii widzenia wroga do pola końcowego. Po ruchu widać było osiem różnych wrogich jednostek. Z tych liczb nie wynika, ile grup dołączyło do walki. Koszt gotowości wyniósł 1 punkt przy 14/14 HP, 1 AP po ruchu, przewidywanej odpowiedzi wykonawcy i braku potwierdzenia wsparcia. Grenadier miał 6/14 HP, a żołnierz psi 4/12. Raport nie rozstrzyga, czy któryś z nich był widoczny dla tych wrogów przed ruchem.

W Gas Station D2 prognoza kontaktu po drodze wskazała jednego Bezkształtnego. Dla pola końcowego wszystkie osiem prób linii widzenia od przeciwników dało wynik ujemny. Po ruchu zapisano dwóch widocznych Bezkształtnych. W D3 nieruszony snajper trafił drugiego z broni głównej. Nie przenosimy tego wyniku do oceny D2.

## Porównanie w v122

[Kontroler](../AutoplayXCom2/Src/AutoplayXCom2/Classes/APX_Controller.uc) sprawdza istniejącą propozycję zwykłego ruchu ujawnionego żołnierza, jeśli trasa już wskazuje możliwy kontakt. Zachowuje dotychczasowe warunki dotyczące pilnych działań, presji czasu i pełnego rozpoznania. Poszukiwanie ostatnio widzianych wrogów nadal korzysta z osobnego porównania. Działanie nie zależy od włączenia zapisu.

1. [Ocena zagrożeń](../AutoplayXCom2/Src/AutoplayXCom2/Classes/APX_ContactEnvelope.uc) zachowuje pierwszego wykrytego przeciwnika, nawet jeśli droga dalej prowadzi za ścianę. Sprawdza dodatkowo koniec trasy, potem pola pośrednie. Dla kolejnych wrogów wymaga dodatniej próby widoczności w zasięgu wzroku. Każdy identyfikator liczy się raz. To prognoza geometryczna. Wrogowie mogą po kontakcie zmienić położenie.
2. [Odpowiedzi](../AutoplayXCom2/Src/AutoplayXCom2/Classes/APX_PreContactPoison.uc) obejmują rozpoznane bezpośrednie strzały z broni głównej. Wykonawca płaci za ruch na kopii punktów akcji po sprawdzeniu niebieskiej trasy. Pozostali zachowują aktualne AP. Partner może wspierać spoza promienia formacji, jeśli ma odpowiedni zasięg i linię ostrzału z miejsca. Postać, która musi opuścić zagrożone stanowisko, nie zapewnia takiego wsparcia.
3. Dla każdego strzelca zapisujemy możliwe cele. Sprawdzamy największą liczbę par strzelec–przeciwnik bez powtórzenia żadnej ze stron. Gdy jeden żołnierz ma dwóch przeciwników w zasięgu, a drugi tylko pierwszego, razem mogą pokryć oba cele. Gdy obaj widzą tylko tego samego, pokrywają jeden.
4. Przy co najmniej dwóch zagrożeniach każde bez niezależnej odpowiedzi kosztuje próbnie 6 punktów. Gdy brakuje odpowiedzi i narażony jest ciężko ranny, dodajemy raz 5 punktów, także przy jednym zagrożeniu. Pułap tej oceny to 18. Zachowujemy większą z niej i wcześniejszej oceny braku odpowiedzi lub wsparcia. Nie dodajemy ponownie ekspozycji terenu. Pozostaje dolna granica oceny użytecznego ruchu. Parametry wymagają obserwacji w grze.

Wykorzystujemy dotychczasową definicję ciężko rannego z [IsFragileSearcher](../AutoplayXCom2/Src/AutoplayXCom2/Classes/APX_CombatPlanner.uc). Jednostka musi być ranna, mieć najwyżej 2 HP lub mniej niż 35% maksymalnych HP. Wykonawca jest narażony na trasie z wykrytym kontaktem. Dla innego żołnierza wymagana jest dodatnia próba widoczności do jego aktualnego pola ze strony jednego z tych przeciwników. Dotyczy to również żołnierza po wydaniu AP.

## Jak odczytać wynik

W istniejącym wpisie `routine_contact_candidate` i opisie wybranej trasy porównać następujące pola.

| Pole | Znaczenie |
|---|---|
| `contact_id`, `response_lane`, `support_id` | Pierwszy kontakt, przewidywany strzał wykonawcy i pierwszy partner mogący do niego strzelać. Zero oznacza brak potwierdzenia, −1 niepełne dane. |
| `after_move_ap` | Pozostałe punkty. −1 oznacza brak potwierdzenia kosztu lub bezpiecznego stanowiska. |
| `route_threats`, `shooters`, `matched_shots` | Różni przeciwnicy, różni strzelcy z co najmniej jednym celem oraz największa liczba par bez powtórzeń. |
| `fragile_exposed`, `readiness_partial` | Zaobserwowane narażenie ciężko rannego oraz sygnał ograniczonej próby lub niepełnego odczytu. |
| `readiness_cost`, `base_score`, `contact_score` | Koszt gotowości i ocena ruchu przed zastosowaniem kosztu oraz po nim. Ostateczny wybór i wykonanie potwierdzają `chosen` i `result`. |

Na propozycję przypada do 12 dodatkowych pól z niewykorzystanej części przydziału wykonawcy, do 96 sprawdzeń par na trasie i do 32 prób widoczności na trasie. Dalsze 32 próby widoczności dzielą strzelcy i ocena narażenia rannych. Przed dodatkową oceną dzielimy pozostałe sprawdzenia par oraz widoczności przez liczbę wykonawców pozostałych do rozpatrzenia, wliczając bieżącego. Odliczamy tylko wykorzystane sprawdzenia. Niewykorzystana część i reszta z dzielenia zostają dla kolejnych jednostek. Podział dotyczy tej oceny, a inne etapy planowania nadal korzystają ze wspólnych limitów decyzji. Odczyt obejmuje do czterech zagrożeń oraz wykonawcę i do sześciu sojuszników spośród najwyżej 96 przeglądanych jednostek. Wynik częściowy zachowuje dodatnie obserwacje. Nie gwarantuje bezpieczeństwa.

## SDK i granice dowodu

W SDK WOTC `X2Ability_WeaponCommon.Add_SniperStandardFire` korzysta z typowego kosztu broni i kosztu amunicji. `X2AbilityCost_ActionPoints.GetPointCost`, dozwolone typy AP i `X2AbilityCost_Ammo.CanAfford` rozstrzygają odrębne warunki. Sprawdzamy bieżący stan wyposażenia i ofertę gry. `AA_NoTargets` może posłużyć tylko do prognozy. Ocena nie przyznaje celu ani strzału. Używa bezpośredniej widoczności z pola strzelca. Może pominąć daleki strzał przez Squadsight, reakcję, pistolet, przedmiot lub nietypową zdolność. Nie odczytuje prywatnej gotowości wroga.

[Testy](../tests/test_opening_readiness.py) wykonują przetłumaczone fragmenty planisty i kontrolera z podstawionymi odpowiedziami silnika. Weryfikują też 512 układów trzech strzelców i trzech wrogów przez bezpośrednie wyliczenie przydziałów. Przy małym zapasie sprawdzeń obliczają od początku oceny dwóch propozycji w obu kolejnościach, przekazując drugiej pozostałą pulę. Różne trasy mogą wymagać różnej liczby sprawdzeń, więc nie gwarantuje to identycznego wyboru przy każdej niepełnej próbie. Testy nie odtwarzają misji. Nie ma dowodu, że zmiana rozstrzygnęłaby historyczne D2 lub D108 inaczej.

## Scenariusz do zbiorczej próby

W Legacy Operations, Blast from the Past na Dowódcy porównać zwykłe podejścia ujawnionego żołnierza bez presji czasu. W Gas Station zwrócić uwagę na kontakt po drodze, gdy na końcu ruchu nie widać zagrożenia. W Trainyard sprawdzić, czy wobec kilku wrogów pomoc zapewnia więcej niż jeden żołnierz i czy krytycznie ranni są narażeni.

1. Przed rozkazem zestawić położenie zagrożeń na trasie, gotowość broni i AP sojuszników. Porównać strzelca stojącego z pełnymi AP i po ruchu. Powtórzyć przy braku amunicji lub konieczności opuszczenia zagrożonego pola.
2. Zestawić porównanie propozycji z ostatecznym rozkazem i wynikiem. Zweryfikować ponowny odczyt dostępnych celów po ruchu. Oddzielić prognozę przed kontaktem od przeciwników zaobserwowanych później.
3. Jeżeli sytuacja nie wystąpi, zaznaczyć brak obserwacji. Nie wyciągać wniosku o liczbie uruchomionych grup z samej liczby znanych pozycji.

Kompilacja Windows WOTC i rozgrywka **NOT RUN**.
