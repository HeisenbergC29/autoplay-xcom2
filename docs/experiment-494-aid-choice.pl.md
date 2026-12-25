# Punkt 11 · Kogo chronić i kiedy użyć Aid Protocol

[Zadanie #494](https://github.com/HeisenbergC29/autoplay-xcom2/issues/494) porównuje `mission-report-v140` z [v139](https://github.com/HeisenbergC29/autoplay-xcom2/tree/e99d1fe1c4d6e1c4de6fd74a2df26506b87cf5ea). Próby poniżej wykonują kod planisty i fragmenty kontrolera z kontrolowanymi odpowiedziami silnika. Punkty oznaczają wewnętrzną ocenę propozycji. Wpływu na liczbę trafień ani wynik misji jeszcze nie zmierzono.

## Co zmienia decyzję

Specjalista 11 i żołnierz 12 mają po 8 z 8 HP. Obaj są legalnymi celami tej samej oferty. Na obecnej pozycji żołnierz 12 ma ryzyko 42 i ocenę ochrony 32,8. Trasa 10 → 30 → 11 ma ocenę 26. Po dojściu za osłonę prognozowane ryzyko wynosi 4,2, poniżej progu 6. Specjalista ma ryzyko 33,6 i ocenę 29,44. Zanim użyje Aid Protocol, może sam dojść na pole o ryzyku 0.

W v139 ocena pozostałych odbiorców korzystała z obecnego zasięgu ruchu specjalisty. Uwzględniała jego ucieczkę także wtedy, gdy omawiana sekwencja zużywała ostatnie AP. Istniejące wykrycie widocznego włączenia Overwatch i ryzyka w trakcie przejścia już działało.

| Obserwacja przy tej samej trasie | v139 | v140 |
| --- | --- | --- |
| Jedno AP wykonawcy | Ruch 12 | Ochrona 11 za ostatnie AP, ocena 29,44 |
| Dwa AP i brak zachowanego strzału | Ruch 12 | Ruch 12, nowa ocena po zatwierdzeniu ruchu |
| Dwa AP i legalny strzał wart 41, kończący ruch | Ruch 12 | Ochrona 11, ocena sekwencji 55,72 |
| Ten sam strzał oraz zaobserwowane włączenie Overwatch z linią tylko do pola 30 | Ochrona 12 | Ochrona 12 przed przejściem, ocena 57,4 |

W dodatkowej próbie v140 nieruchomy sojusznik 13 z ryzykiem 37,8 wygrywa we wszystkich sześciu kolejnościach celów. Jego ochrona jest warta 31,12. Przy strzale za 41 ocena sekwencji wynosi 56,56. Każdy wariant wysyła najwyżej jeden rozkaz. Po zatwierdzeniu ruchu lub ochrony potrzebna jest nowa ocena z aktualnej pozycji.

## Podstawa w SDK i konfiguracji

- `X2Ability_SpecialistAbilitySet.AidProtocol` oraz `AidProtocolEffect` (wiersze 123–175 i 454–466) dopuszczają także siebie, wykluczają już aktywny efekt, wymagają jednego AP i ustanawiają ochronę do początku tury. `X2AbilityCooldown_AidProtocol` określa dwie tury odnowienia i dodatkową przy Threat Assessment. Ulepszona wersja z dodatkowym ogniem zachowuje zwykłą kolejność.
- `X2Effect_AidProtocol.OnEffectAdded` (116–139) oraz sekcja `XComGame.X2Effect_AidProtocol` w `DefaultGameData_SoldierSkills.ini` dają bazowe 20 obrony i dodatek z wyposażonego GREMLIN-a. Przykład kontrolny używa dodatku 10.
- `X2AbilityToHitCalc_StandardAim` (326–402) uwzględnia obronę przy zwykłym celowanym strzale. Atak pośredni, gwarantowane trafienie i DeadEye omijają ten wpływ. Sam wybuch nie daje wartości tej ochronie. Przy zagrożeniach mieszanych każda widoczna jednostka z rozpoznanym atakiem zależnym od obrony jest liczona raz. Jest to oszacowanie ekspozycji wobec jej możliwości, bez prognozy konkretnego ataku AI.
- `X2AbilityCost_ActionPoints.GetPointCost`, `ApplyCost` i `ConsumeAllPoints`, `X2Ability_DefaultAbilitySet.AddStandardMoveAbility` (111–129) i `X2AbilityCost_QuickdrawActionPoints` określają koszt i kolejność wydawania typów AP. Punkt ruchu i Momentum mogą wystarczyć do ruchu. Run and Gun może zostać zużyty przez ochronę przed zwykłym punktem. `X2AbilityTemplate.CanAfford` sprawdza koszty, w tym koszt amunicji. Po projekcji ochrony ponownie sprawdzamy zgodność typów AP z kosztem strzału.

## Granice oceny i zapis

`ReadContacts` uwzględnia do 16 kontaktów i do 128 wpisów zdolności na przeciwnika. Nieznana mechanika bez potwierdzonego strzału nie przynosi punktów obrony. Brakująca obserwacja blokuje zmianę kolejności, a przekroczenie limitu kontaktów wyłącza ograniczoną ocenę obrony. Zachowano ochronę przed rozpoznanym przyciągnięciem i związaniem. Przy nieznanej gotowości do reakcji wciąż liczą się zdrowie, ryzyko na trasie i poprawa po ruchu. Samo zaobserwowane włączenie reakcji nie gwarantuje strzału.

`APX_AidTiming` zachowuje do 16 tras po 32 pola z bieżącej decyzji. Ocenia do 16 celów, do 256 pól z pamięci ruchu na osobę i łącznie 384 pary pole–kontakt w przeglądzie alternatyw. Osobno sprawdza każdy krok zatwierdzonej propozycji niebieskiego ruchu względem mobilności i aktualnego limitu kosztu. Odczyt reakcji obejmuje do 256 stanów historii. Trasa używana do porównania już przeszła zwykłą kontrolę ruchu. Samo osiągalne pole nie upoważnia do wysłania ruchu.

`ReadSequence` ocenia zachowany strzał raz dla porównywanej oferty, niezależnie od liczby odbiorców. Obowiązuje limit 128 akcji i 32 celów w odczycie, sprawdzenie właściciela, aktualności oferty, zasobów, bezpiecznych celów i powtórzeń. Wartość to większa z samej ochrony i wartości jednego strzału powiększonej o połowę wartości ochrony, maksymalnie o 20. Nieopłacalny strzał nie wyklucza ruchu. Projekcja używa kopii punktów. Poza przypadkiem ich całkowitego zużycia wykluczenie ruchu wymaga potwierdzonego kosztu StandardMove. Brak danych o koszcie nie dowodzi unieruchomienia.

W `aid_timing` pola `caster_after_aid`, `retained_ability`, `retained_target`, `retained_value` i `caster_after_shot` uzupełniają ryzyko na początku, po drodze i na końcu. −1 w polu pozostałych AP oznacza brak projekcji. `other_basis` rozróżnia wykorzystanie ostatniego AP przez ochronę albo strzał i pozostawienie wyłącznie niezgodnych punktów. Kontroler ponownie sprawdza ofertę, wybraną osobę, odnowienie, efekt, gracza, mapę, historię, pauzę, OFF i powtórzenia. Gdy wygrywa ruch, sprawdza zarówno zastępowaną ochronę, jak i ruch. Odrzucenie przed wysłaniem ma powód `order_changed`. Nie zmieniono priorytetów misji, ratunku, leczenia ani kontroli detonacji.

## Jak powtórzyć

`PYTHONPATH=tests python -B -m unittest test_aid_choice_v140 test_aid_timing test_aid_exposure_v94 test_action_economy` uruchamia porównania, odczyt mechanik, kontrolę typów AP i fragmenty do granicy wysłania. Testy korzystają z tych samych scenariuszy i adapterów, bez ponownego odkrywania starszych klas testowych. Próg 6, margines zależny od czasu odnowienia oraz reguła łączenia wartości pochodzą z wcześniejszej wersji.

Windows WOTC i misja **NOT RUN**. Po wspólnej integracji w [#4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4) odtworzyć z tego samego zapisu przejście pod obserwowanym ostrzałem i przejście bez niego. Porównać osłonięty koniec trasy, drugiego sojusznika bez ruchu i możliwość ochrony wykonawcy z jednym oraz dwoma AP. Sprawdzić pustą broń, strzał kończący turę, sam wybuch i zagrożenia mieszane. Zestawić zapis z faktycznym celem, efektem obrony, pozostałymi punktami i dostępnością kolejnego strzału. Powtórzyć bez nagrywania oraz z pauzą lub OFF przed wysłaniem.
