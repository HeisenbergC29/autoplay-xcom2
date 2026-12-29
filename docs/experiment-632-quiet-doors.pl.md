# Podejdź do drzwi bez wyważania i ogranicz przypadkowe odsłonięcie

[Plan po v182](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1#issuecomment-8166672393), [wynik](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8166662686). Zadanie [#632](https://github.com/HeisenbergC29/autoplay-xcom2/issues/632).

Po uwadze właściciela. Obecny filtr MobilityOffer odrzuca każdą ukrytą jednostkę, także przy neutralnej interakcji. Podejście do drzwi musi odpowiadać rzeczywistej krawędzi i legalnej trasie. Preferować spokojne przejście zamiast wybijania szyb, wyważania lub niszczenia ścian. Zastosować wyłącznie dostępną akcję Interact_OpenDoor dla właściwej pary gniazd. Po zmianie drzwi ponownie zaplanować akcję. Przy możliwości zamknięcia porównać linię do innej grupy i zachowanie planowanych linii własnych bez wymuszania przebudowy mapy. Zapobiec zapętlaniu. Rozróżniać regułę Challenge i ryzyko otwarcia widoczności. Zachować presję czasu, ratunek i ucieczkę.

## Próba zbiorcza

W próbie zbiorczej podczas skrytego podejścia sprawdzić trasę z oknem i z drzwiami, opcję otwarcia przy sąsiednim polu, kontrolę ewentualnego zamknięcia, stan ukrycia po akcji i ponowne planowanie. Brak okazji odnotować oddzielnie.

## Zakres zmian

Przy skrytym podejściu planista porównuje rzeczywiste ścieżki do osiągalnych pól. Preferuje zatrzymanie przed przeszkodą, a przy szybie szuka spokojnego obejścia. Obowiązuje zwykła kontrola kosztów, zagrożeń i legalności. Jeśli nie ma użytecznej alternatywy, pozostaje możliwość koniecznego przejścia. Dobrowolne ustawienie do zasadzki wyklucza niszczenie przejścia. W `XComGameState_Unit` brak `XComGameState_ChallengeData` jest jednym z warunków bezpośredniej utraty ukrycia przez `bPathCausesDestruction`. Otwarcie nowej linii widzenia może nadal prowadzić do wykrycia.

`X2Ability_DefaultAbilitySet.AddInteractAbility` wymaga dostępnego punktu i oferuje bezpłatną interakcję. Przy widocznym przez grę `Interact_OpenDoor` sprawdzamy właściciela, wymagania akcji, jednoznaczną parę gniazd, stan i cel. Wyjątek od zakazu działania w ukryciu w MobilityOffer dotyczy tylko drzwi. Dla bliskiego obserwatora sprawdzamy zapas odległości od członków drużyny, w tym przy wykrywającym cywilu. Cywile nadal uczestniczą w ocenie wykrycia w ruchu, nie wymagamy od nich przynależności do grupy bojowej.

Zamknięcie przed bezpośrednim otwarciem ognia rozważamy, gdy strzelec przy drzwiach jest w podstawowym, bezpośrednim polu widzenia innej niezaangażowanej grupy po drugiej stronie. Cel i oddział muszą pozostać po stronie strzelca. To geometryczna hipoteza dla sąsiednich pól na tym samym poziomie. Bez symulowania zmiany drzwi nie potwierdzamy zablokowania widoku. Zachowane są wyłączenia dla skryptów interakcji, zamków, obiektów misji, sytuacji pilnych i aktywnego przygotowania patrolowego. Po interakcji planowanie od nowa, z ochroną przed powtórnym przełączeniem drzwi w tej samej turze.

[Próba zbiorcza v195](trial-v195.pl.md) obejmuje również [ocenę pól](experiment-628-tile-contact.pl.md) i [ryzyko po ataku](experiment-630-squad-reveal.pl.md).

Dokładne wyniki kontroli tej rewizji i ograniczenia są w powiązanym PR. Testy fragmentów UnrealScript korzystają z kontrolowanych odpowiedzi silnika. Kompilację Windows WOTC i rozgrywkę oceniamy na jednej końcowej wersji.
