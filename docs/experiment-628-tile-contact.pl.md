# Ocena pól względem niezajętych walką grup · #628

W v192 ocena dodatkowej grupy podczas walki następuje po wyborze jednego ruchu. Alternatywne bezpieczniejsze pole może już wtedy nie być dostępne do porównania. Poza walką ocena drogi sprawdza bieżący stan, bez prognozy ruchu patrolu.

## Źródła i ograniczenia

- `XComGameState_AIGroup.IsEngaged` sprawdza całą grupę, w tym wiedzę absolutną przy pośrednim poziomie alarmu.
- `X2GameRulesetVisibilityManager.GetAllViewersOfLocation` i `X2TacticalVisibilityHelpers.GetAllVisibleEnemiesForLocation` dają wzorzec widoczności pola z perspektywy obserwatora. Samo `CanSeeTileToTile` nie przesądza o wykryciu.
- `XComGameState_Unit` rozróżnia wchodzenie w zasięg wykrywania i podejście obserwatora do nieruchomej ukrytej postaci. W tym drugim przypadku znaczenie ma osłona od strony obserwatora.
- [Patrole](patrol-selection-algorithm.pl.md) mają warianty ruchu. Bez przestawiania postaci i wywoływania decyzji AI nie można potwierdzić przyszłej reakcji silnika.

## Zakres zmian

Ocena jest wewnętrzna. Przy porównywaniu dróg na podstawie bieżącego stanu silnika odróżniamy niezajęte walką grupy od grup już zaangażowanych. W zapisie `tile_contact` wartości `crossing` i `landing` oznaczają odpowiednio środek drogi i pole końcowe. 2 wskazuje warunek bezpośredniej widoczności i wykrycia w ruchu, 1 możliwe podejście obserwatora do stojącego żołnierza, 0 brak znanego zagrożenia w badanych wariantach, −1 brak pełnej oceny. To propozycja jednostki przed wyborem akcji oddziału. Pozytywny sygnał ma pierwszeństwo. Widoczność po ewentualnym odkryciu całego oddziału wymaga oddzielnej oceny.

Na żołnierza i porównanie maksymalnie 48 różnych pól oraz 96 promieni prognozy. Sprawdzamy kierunki z #626 w połowie i na końcu zwykłego ruchu. Są to hipotezy geometryczne, bez gwarancji dojścia, kontaktu czy zasięgu po zmianach terenu. Przy ocenie zysku ponad próg ruchu zostaje 25% przy bezpośrednim wykryciu, 60% przy podejściu, 80% przy braku danych, 100% przy braku znanych zagrożeń. Są to wagi heurystyczne, nie prawdopodobieństwa. Zwykła ocena drogi i kontrola legalności pozostają. Bez zmiany UI. Przy zwykłym ruchu porównać tile_contact dla pola przejściowego i docelowego, ruch przy zagrożeniu oraz utrzymanie istniejącej zasadzki. Sprawdzić również wycofanie, limit czasu i interwencję przy cywilu.

Dokładne wyniki kontroli tej rewizji i ograniczenia są w powiązanym PR. Testy fragmentów UnrealScript korzystają z kontrolowanych odpowiedzi silnika. Kompilację Windows WOTC i rozgrywkę oceniamy na jednej końcowej wersji.
