# V207 · ratowanie cywilów i przeżywalność drużyny

[Zadanie #662](https://github.com/HeisenbergC29/autoplay-xcom2/issues/662) · [PR #663](https://github.com/HeisenbergC29/autoplay-xcom2/pull/663) · [Karta próby](trial-v207.pl.md)

## Co pokazała próba v206

W pierwszej operacji Legacy na Dowódcy cztery wygrane i jedna porażka dały 97 900 punktów. Po ósmej stracie na Police Station można było ocalić najwyżej 5 z wymaganych 6 osób. Zwycięstwo w każdym etapie pozostaje obowiązkowe. Farm i Dam nie pojawiły się w tym przejściu.

W pięciu misjach było 669 decyzji z pełnym początkiem. Do 658 dopasowano rozkaz i jego wynik. Jedenaście zatrzymań dotyczyło siedmiu różnych stanów. Historia przechowuje odrzucone próby i powody. Nie zawiera pełnej siatki dostępnych tras, dlatego nie dowodzi istnienia bezpiecznego wyjścia w każdym stanie.

| Miejsce i historia v206 | Sygnał w śladzie | Co sprawdzić w v207 |
|---|---|---|
| Gas Station H1809 | Ryzyko jednej trasy wzrosło z 3,03 do 82,61. Trzy krótkie podejścia medyka przekroczyły koszt. | Krótszy krok z potwierdzonym kosztem albo inny prowadzący. |
| Cemetery H2411, H2478, H2545 | Powtórzył się ten sam układ pięciu zatrzymanych żołnierzy. | Osłonięty krok w bok do pomocy i dostęp do następnego pola. |
| Trainyard H1348, H1898 | W pierwszym stanie zabrakło przydatnej trasy. W drugim część prób skończyła się z powodu limitu inspekcji. | Oddzielić odrzucone pola od niewykonanych sprawdzeń. |
| Police Station H1986 | Przy zerowym zapasie jedna alternatywa odpadła przez ekspozycję. | Osobne próby ratowników oraz wcześniejsze podejście przed utratą zapasu. |

Współrzędne, identyfikatory, numery decyzji i nazwę mapy pozostawiono poza regułami wyboru. Planowanie może korzystać z pełnych danych. Każdy rozkaz wymaga dostępnej akcji gracza dla aktualnie kontrolowanej postaci. AI gry nadal steruje wrogami. Nie zmieniono AP, ukrycia, wyniku ani zasad śmierci Centrala.

## Dziewięć zmian

1. **Czas dojścia.** Od początku potwierdzonego celu ratunkowego kontroler porównuje zapas z poprzednią turą gracza. Pierwsze oszacowanie to jedna strata na turę. Kolejne mają zakres od zera do czterech. Horyzont od jednej do czterech tur przy sześciu polach na turę jest przybliżeniem. Premia za podejście zależy od faktycznego postępu na sprawdzonej trasie. Bezpośrednie zagrożenie można usunąć strzałem. Zachowano priorytet zakończenia walki przez likwidację ostatniego wroga i ochronę pilnego leczenia.
2. **Kogo ratować.** Licznik misji pozostaje rozstrzygający. Krąg musi należeć do żywej, aktywnej jednostki neutralnej bez cechy obcego. Przy pełnej informacji można zaplanować legalny marsz do kręgu poza widocznością. W trybie ograniczonym pozostaje warunek widoczności. Zapas 0 lub 1 daje 24 zwykłe próby i 4 dodatkowe na alternatywy różnych ratowników. Nieznana linia ognia obniża premię dla danego cywila. Brak danych o całej broni jest wspólną niepewnością. Sam ruch nie potwierdza ratunku.
3. **Zatrzymania.** Przeszukanie sprawdza do 240 dodatkowych współrzędnych zwróconych przez grę i do 24 zapisanych kosztów na postać. Wprowadza najwyżej trzy krótkie propozycje do istniejącej puli. Obrona przed powtórką, limity budowania tras i weryfikacja całej drogi nadal obowiązują. Boczny krok może służyć poprawie bezpieczeństwa lub zbliżeniu do pomocy przy otwartej dalszej drodze.
4. **Opóźniona eksplozja.** Poprzednio rozpoznane pole jest sprawdzane ponownie według obiektu efektu, drugiej zdolności, czasu historii, mapy i środka. Jeśli efekt trwa po śmierci sprawcy, można odzyskać podgląd mimo jego nieobecności. Zniknięcie efektu unieważnia pole. Przy wyjściu z mierzalnego zagrożenia próg wzrostu ekspozycji może wzrosnąć o maksymalnie 12. Ocena nadal odejmuje pełny koszt. Pozostałe ruchy nie dostają ulgi.
5. **Ostatnia dawka.** D80 w Trainyard zużyła ostatni ładunek na 7 z 10 HP. Przy ranie do 3 HP, ponad połowie życia i ocenie do 32 automat zachowuje ostatni ładunek, jeśli nie ma bezpośredniego zagrożenia. Usuwalny efekt, krwawienie i pilne leczenie wyłączają tę preferencję.
6. **Przeżycie odpowiedzi.** Aid ocenia różnicę nominalnej celności przed i po obronie z uwzględnieniem kierunku osłony. To przybliżenie dla groźnej broni palnej. Zweryfikowane dobicie dostaje premię proporcjonalną do szansy uniknięcia regeneracji istniejącej rany. Nowa rana jest rozliczana oddzielnie. Przy szansie dobicia do 15% i śmiertelnej dolnej granicy odpowiedzi można wybrać sprawdzone wycofanie z zachowaniem AP. Kolejny wybór następuje po rzeczywistym wyniku.
7. **Wspólne wejście.** Po wykryciu luki w osłonie bez presji czasu krótszy, wspierany krok musi zachować co najmniej 60% wartości postępu powyżej zwykłej warty. Wymaga tej samej trasy wyjściowej, celu, bezpiecznego przeliczenia i 1 AP. Dodatkowe rozciągnięcie zespołu kosztuje więcej, gdy poszerza kontakt lub po zrzuceniu ukrycia ujawnia kilka grup. Pozostają kontrole szyb, drzwi, patroli i alarmu na trasie.
8. **Strzał i wyposażenie.** Obecność celu ratunkowego sama nie wyłącza już dokładnego rozkładu. Amunicja AP wymaga powiązanego przedmiotu i zgodnego przebicia w obu granicach podglądu. Tracer wymaga zerowego dodatku obrażeń. Celność pochodzi z gry. Holo można pominąć w wycenie bieżącego ubytku HP, bez założenia kolejnego strzału. Dodatkowe obrażenia, efekty losowe, np. egzekucja, i niezweryfikowane kombinacje nadal korzystają z ostrożniejszej wyceny. Analizator wskazuje warunek do sprawdzenia dla gotowych ofert bez oceny. W Gas Station oferta StandardShot wygasła przed zarejestrowaną decyzją. Dla RunAndGun i Grapple brakuje dowodu zatwierdzonej trasy.
9. **Długie misje.** Domyślny limit to 50 000 rekordów. Od jednej trzeciej limitu pomijane są powtarzalne podsumowania oczekiwania, szukania rzutu i zmiany stanowiska. Od połowy zamykane są serie ofert znacznikiem przerwy dla każdej jednostki. Szczegóły wiązane z tymi ofertami będą niepełne. Pozostają rozkazy, wyniki, HP, cele i wynik gry. Limit wciąż jest skończony. Po jego osiągnięciu pozostaje rezerwa obrażeń oraz zapis końca. Cztery późne straty z v206 mają osobne wpisy w `reserved_transitions`. Zostały już uwzględnione w stratach zatwierdzonych przez grę.

## Podstawa i ograniczenia

Punkty odniesienia w SDK to `XGAIPlayer`, `X2Ability_Cyberus`, `X2AbilityToHitCalc_StandardAim`, `X2Effect_ApplyWeaponDamage`, `X2Effect_APRounds`, `X2Effect_TracerRounds`, `X2Item_DefaultAmmo` i `X2AmmoTemplate`. Kontrole w Pythonie używają metod z kodu moda i podstawionych obiektów silnika. Test długiego zapisu obejmuje 320 decyzji, każdy wynik, zmiany HP, zatrzymanie, cel, punktację i koniec. To nie jest odtworzenie całych misji w silniku. Dowodem gry będzie dopiero [wspólna próba](trial-v207.pl.md).
