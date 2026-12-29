# Rozdziel trafienie, zniszczenie pancerza i koszt ostatniego leczenia

[Plan po v195](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1#issuecomment-8185511745), [wynik](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8185510164). Zadanie [#644](https://github.com/HeisenbergC29/autoplay-xcom2/issues/644).

Obsłużyć potwierdzony wariant Shreddera dla strzału, zachować obrażenia kolby i zabezpieczenia dla nieznanych modyfikatorów. Rozdzielić karabin i pistolet. Utrzymać priorytet ratunku przy ograniczonej liczbie ładunków.

## Próba zbiorcza

G D4 i D36, C D109, D163, D172 i D174. Zmieniać pancerz, trafienie, pudło, kontrę, poziom broni, dostępność leczenia i zagrożenie pacjenta.

## Zakres zmian

Pojedynczy standardowy strzał ze zwykłą zdolnością Shredder wymaga zgodności obu podglądów z technologią broni i konfiguracją SDK. Pancerz chroni przed tym trafieniem. Oddzielny zachowawczy składnik wycenia usunięcie pancerza ocalałego za dwa punkty od jednostki. Kolba pozostaje wyłącznie w modelu pudła. Model pary nie symuluje jeszcze zmienionego pancerza. Samoopis kontry Mutona i jej modyfikator uniku StandardMelee są neutralne dla strzału dystansowego. Ostatnie leczenie przy braku zagrożeń, ranie do 2 HP i ponad połowie życia ustępuje innym akcjom. Sprawdzamy amunicję apteczki lub liczbę ładunków Gremlina. Ratunek i usuwanie efektów zachowują pierwszeństwo.

Dokładne wyniki kontroli tej rewizji i ograniczenia są w powiązanym PR. Testy fragmentów UnrealScript korzystają z kontrolowanych odpowiedzi silnika. Kompilację Windows WOTC i rozgrywkę oceniamy na jednej końcowej wersji.
