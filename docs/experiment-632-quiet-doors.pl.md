# Podejdź do drzwi bez wyważania i ogranicz przypadkowe odsłonięcie

[Plan po v182](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1#issuecomment-8166672393), [wynik](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8166662686). Zadanie [#632](https://github.com/HeisenbergC29/autoplay-xcom2/issues/632).

Po uwadze właściciela. Obecny filtr MobilityOffer odrzuca każdą ukrytą jednostkę, także przy neutralnej interakcji. Podejście do drzwi musi odpowiadać rzeczywistej krawędzi i legalnej trasie. Preferować spokojne przejście zamiast wybijania szyb, wyważania lub niszczenia ścian. Zastosować wyłącznie dostępną akcję Interact_OpenDoor dla właściwej pary gniazd. Po zmianie drzwi ponownie zaplanować akcję. Przy możliwości zamknięcia porównać linię do innej grupy i zachowanie planowanych linii własnych bez wymuszania przebudowy mapy. Zapobiec zapętlaniu. Rozróżniać regułę Challenge i ryzyko otwarcia widoczności. Zachować presję czasu, ratunek i ucieczkę.

## Próba zbiorcza

W próbie zbiorczej podczas skrytego podejścia sprawdzić trasę z oknem i z drzwiami, opcję otwarcia przy sąsiednim polu, kontrolę ewentualnego zamknięcia, stan ukrycia po akcji i ponowne planowanie. Brak okazji odnotować oddzielnie.
