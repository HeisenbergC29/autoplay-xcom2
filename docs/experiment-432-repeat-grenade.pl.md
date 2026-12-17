# Powtórne trafienie tej samej pary granatem (#432)

## Punkt odniesienia

W Trainyard na Dowódcy w v111 jeden rzut po D51 trafił dwóch sojuszników (historia 684, straty 4 i 3 HP). Po D58 inny przeciwnik trafił tę samą parę (historia 841, po 5 HP). Drugi rzut nie był znany w D52. W D52 i D53 obaj żołnierze trafili Berserkera i razem go wyeliminowali. Utrata takiej możliwości jest częścią kosztu rozdzielenia.

## Obserwacja w v121

Po zmianie własnej tury kontroler przegląda od końca najwyżej 160 zatwierdzonych stanów od poprzedniej decyzji. Zatrzymuje się na luce lub na najnowszym wspólnym trafieniu. W obu przypadkach z Trainyard odstęp między decyzjami mieści się w tym limicie (625–747 oraz 792–897). Po pierwszym włączeniu, cofnięciu, wymianie ostatniej klatki lub zmianie misji rozpoczyna obserwację od bieżącego stanu. Wyłączenie usuwa pamięć. Druga własna tura wymaga nowego trafienia.

[Odczyt](../AutoplayXCom2/Src/AutoplayXCom2/Classes/APX_RepeatGrenadeRisk.uc) wymaga widocznego w chwili trafienia wroga oraz zgodności kontekstu akcji, źródła, zdolności, przedmiotu i różnych celów. Liczy tylko bezpośrednią utratę HP lub osłony w grupie efektów rzutu, pomija efekty okresowe. Używa publicznego porównania identyfikatorów również przy wyłączonym rejestratorze. W jednej klatce sprawdza do 64 zmienionych jednostek i osiem ostatnich wyników na osobę. Grupa może zawierać do 12 trafionych. Wcześniejsze rzuty, inne typy ataków obszarowych lub brakujące wyniki mogą pozostać bez oceny.

## Wycena

Dla już zaproponowanej trasy walki [planer](../AutoplayXCom2/Src/AutoplayXCom2/Classes/APX_MissionPlanner.uc) wykorzystuje wspólny dla decyzji odczyt widocznych wrogów. [Geometria](../AutoplayXCom2/Src/AutoplayXCom2/Classes/APX_ControlledGrenadeThreat.uc) uwzględnia obecne położenie, deklarowany zasięg, promień i obrażenia podstawowe rozpoznanych rzutów. Nazwa jednostki i przedmiotu nie ustala wartości. Osobna dotychczasowa prognoza dla przejętych sojuszników pozostaje włączona. Limit wynosi 16 widocznych kontaktów, 16 profili i 12 sojuszników. Brak danych, nieobsługiwany przedmiot lub przekroczenie limitu mogą uniemożliwić ocenę.

Na początku ruchu sprawdzamy, czy można ponownie objąć żołnierza i kogoś z tej samej grupy. Na końcu sprawdzamy wszystkich pozostałych sojuszników, również niezdolnych do działania. Wartość ryzyka jest największą nominalną szkodą jednego wspólnego rzutu na osobę. Nie sumujemy możliwości różnych przeciwników. Jest to oszacowanie geometryczne, bez sprawdzenia gotowości wroga, przeszkód dla lotu, jego przyszłego ruchu lub zamiaru.

Dopiero zanik wspólnego zagrożenia może podnieść wycenę ruchu. Alternatywna wartość uwzględnia jeden uniknięty wspólny cios w skali wyjścia ze strefy detonacji, zdrowie z osłoną, koszt trasy i ekspozycję. Mnożnik 0,9 i limit 72 punktów są ustawieniami próbnymi. Odejmujemy utraconą wartość strzału na podstawie dostępnych AP. Zachowujemy większą z dotychczasowej i alternatywnej wartości. Nie dodajemy do siebie dwóch ocen tej samej korzyści. Ostateczne porównanie z pozostałymi akcjami, sprawdzenie odwiedzonych pól i wydanie rozkazu pozostają w kontrolerze.

Dodatkowa preferencja wymaga sprawdzenia całej niebieskiej trasy, łącznie z kosztami pośrednimi, wsparciem, zagrożeniami, zapowiedzianymi detonacjami i osłonami. Brak potwierdzenia pozostawia zwykłą ocenę ruchu. Obowiązują wspólne limity sprawdzeń. Mechanizm nie szuka nowych pól, nie wzmacnia dróg awaryjnych, ruchów w ukryciu ani propozycji ocenionych na najwyżej 2. Priorytety leczenia, cywilów i terminowych celów pozostają odrębne.

## Jak odczytać wynik

W opcjonalnym wpisie `repeat_grenade` pole `repeat_impact` wskazuje historię wspólnego trafienia, `shared_before` i `shared_after` pokazują ryzyko w nominalnych HP. `repeat_reason` opisuje wynik oceny trasy, m.in. `still_shared` (ryzyko pozostaje), `separate` (wzrosła wartość rozdzielenia) i `ordinary_value` (dotychczasowa ocena wystarczyła). `lost_attack_ap` pokazuje wartość utraconego ataku, `repeat_base` i `repeat_value` ocenę przed i po porównaniu. `comparison` oraz `best_here` dotyczą bieżącego etapu. Ostateczną decyzję i wykonanie potwierdzają `chosen` i `result`. Obowiązują limity rejestratora.

[Testy](../tests/test_repeat_grenade.py) wykonują fragmenty kodu z podstawionymi odpowiedziami gry. W D52 żołnierze stali około 3,35 m od siebie. Każdy z dwóch rozważanych ruchów osobno zwiększał odstęp do około 8,08 m. Przy promieniu 4 m oba pola wykluczały wspólne trafienie pierwotnej pary w uproszczonym modelu środków pól. Po dodaniu reszty oddziału oba pola pozostawały w zasięgu wspólnego rzutu z innym sojusznikiem dla profilu z pozycji (19,54,1). To test geometrii, bez dowodu dostępności następnego rzutu. Nie wykorzystujemy przyszłej pozycji drugiego Mutona jako wcześniejszej wiedzy.

## Scenariusz do zbiorczej próby

1. W Legacy Operations, Blast from the Past, Trainyard na Dowódcy odszukać jeden rozstrzygnięty rzut z bezpośrednimi obrażeniami u co najmniej dwóch żołnierzy. Porównać historię, źródło, przedmiot i różne cele w zapisach gry. Nie łączyć dwóch akcji z jednej tury.
2. W najbliższej własnej turze zestawić rozstawienie tej pary z dostępnymi ruchami i strzałami. Uwzględnić drugiego widocznego przeciwnika, odległość od pozostałych sojuszników oraz koszt utraty strzału z pełnymi AP. Odróżnić prognozę od faktycznej dostępności akcji po ruchu.
3. Porównać wycenę ruchu z wybranym rozkazem i wynikiem. Zweryfikować bezpieczeństwo całej trasy. W następnej turze bez nowego wspólnego trafienia stara obserwacja ma wygasnąć. Jeśli scenariusz nie wystąpi, pozostaje niesprawdzony.

Kompilacja Windows WOTC i rozgrywka **NOT RUN**.
