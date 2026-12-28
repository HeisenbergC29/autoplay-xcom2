# #600 · Interact_OpenDoor

W S2 przy D43 żołnierz 63486 miał wejście 64116 z celem 63876. Zapis 3084 potwierdza dostępność. Nie dowodzi, czy drzwi trzeba było otworzyć na tej trasie.

X2Ability_DefaultAbilitySet.AddInteractAbility wymaga dostępnego punktu bez zużycia. Frakcja celu i brak widocznego przeciwnika nie zastępują warunku X2Condition_Interactive. InteractAbility_BuildGameState sięga do listy X2Condition_UnitInteractions.GetUnitInteractionPoints. Jeśli zabraknie dopasowania, gra zaczyna od indeksu 0. Wymaga to własnego potwierdzenia tożsamości przed wysłaniem. XComInteractiveLevelActor.IsOpenDoor pozwala odróżnić otwarte przejście od zamkniętego bez wnioskowania z licznika interakcji.

## Wybór v181

APX_DoorCrossing rozważa wyłącznie pierwszy krok wybranej spokojnej trasy misji. Odpadają m.in. zagrożenie w polu widzenia, ukrycie wykonawcy, pilny ratunek, aktywny limit czasu, ewakuacja oraz wcześniejsze zobowiązanie do innego manewru. Sprawdzam aktualną ofertę StandardMove i Interact_OpenDoor, natywny koszt, warunek obiektu, listę interakcji i unikatową parę gniazd. Punkt źródłowy musi być na polu wykonawcy, a gniazdo docelowe na kolejnym polu. Wartość oceny pochodzi z trasy. Odrzucenie oznacza rezygnację z dodatkowego otwarcia. Normalnie wybrany ruch nadal podlega własnym zasadom.

XComInteractiveLevelActor.InteractionPoints zawiera połączenia SrcSocket i DestSocket. Wymagam potwierdzenia przez GetSocketTransform i właściwej strony drzwi. Brak rozpoznanej pary oznacza brak podstaw do osobnego rozkazu. Wymagam jednego celu bez dodatkowych efektów. Wykluczone są m.in. zamki, łup, cel misji, wymuszone rozbicie i wyzwalacz dotykowy. XComGameState_InteractiveObject.OnObjectInteraction rozsyła zdarzenie przez SeqEvent_OnInteractiveObjectInteracted. Przy obecności takiego skryptu mapa nie kwalifikuje się do tej dodatkowej akcji. Kontrola widoczności wymaga pełnych danych i odrzuca pobliskich wrogów w większym z zasięgów wzroku wykonawcy i przeciwnika z zapasem na rozmiar i drzwi. To ostrożne ograniczenie także dla przeciwnika za inną ścianą, bez polegania na obecnej linii przez zamknięte drzwi.

Wykonuję tylko interakcję. Po zmianie historii ruch podlega ponownemu planowaniu. Etap door_crossing rozróżnia kontrolę każdego slotu od rozkazu i jego wyniku. Ponowna kontrola po podglądzie sprawdza właściciela, identyfikator wejścia, slot i obiekt. W tests/test_door_crossing.py pierwszy wpis należy do innego obiektu. W osobnym sprawdzeniu 2048 kombinacji zasięgu wzroku, geometrii, łupu, kosztu, kontroli, warunku, stanu i skryptów zaakceptowano tylko jeden oczekiwany wariant.

## Kontrole

Lokalnie 3211 zaliczonych, 0 pominiętych, w tym 7 nowych testów z przejściem od decyzji przez zapis do odczytu ZIP. Odwołania SDK dla 71 klas i 31 nazw, git diff --check oraz odtworzenie 9 sesji i 676 wcześniejszych decyzji sprawdzone. Windows WOTC i gra pozostają do próby zbiorczej. Potwierdzić nazwy i położenie gniazd na zwykłych drzwiach, brak dodatkowego rozkazu na obiekcie misji oraz nowe rozpoznanie po otwarciu.
