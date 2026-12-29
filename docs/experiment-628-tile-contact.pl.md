# Ocena pól względem niezajętych walką grup · #628

W v192 ocena dodatkowej grupy podczas walki następuje po wyborze jednego ruchu. Alternatywne bezpieczniejsze pole może już wtedy nie być dostępne do porównania. Poza walką ocena drogi sprawdza bieżący stan, bez prognozy ruchu patrolu.

## Źródła i ograniczenia

- `XComGameState_AIGroup.IsEngaged` sprawdza całą grupę, w tym wiedzę absolutną przy pośrednim poziomie alarmu.
- `X2GameRulesetVisibilityManager.GetAllViewersOfLocation` i `X2TacticalVisibilityHelpers.GetAllVisibleEnemiesForLocation` dają wzorzec widoczności pola z perspektywy obserwatora. Samo `CanSeeTileToTile` nie przesądza o wykryciu.
- `XComGameState_Unit` rozróżnia wchodzenie w zasięg wykrywania i podejście obserwatora do nieruchomej ukrytej postaci. W tym drugim przypadku znaczenie ma osłona od strony obserwatora.
- [Patrole](patrol-selection-algorithm.pl.md) mają warianty ruchu. Bez przestawiania postaci i wywoływania decyzji AI nie można potwierdzić przyszłej reakcji silnika.
