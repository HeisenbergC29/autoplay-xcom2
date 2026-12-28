# #600 · Interact_OpenDoor

W S2 przy D43 żołnierz 63486 miał wejście 64116 z celem 63876. Zapis 3084 potwierdza dostępność. Nie dowodzi, czy drzwi trzeba było otworzyć na tej trasie.

X2Ability_DefaultAbilitySet.AddInteractAbility wymaga dostępnego punktu bez zużycia. Frakcja celu i brak widocznego przeciwnika nie zastępują warunku X2Condition_Interactive. InteractAbility_BuildGameState sięga do listy X2Condition_UnitInteractions.GetUnitInteractionPoints. Jeśli zabraknie dopasowania, gra zaczyna od indeksu 0. Wymaga to własnego potwierdzenia tożsamości przed wysłaniem. XComInteractiveLevelActor.IsOpenDoor pozwala odróżnić otwarte przejście od zamkniętego bez wnioskowania z licznika interakcji.
