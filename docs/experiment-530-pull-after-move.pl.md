# Przyciągnięcie po ruchu przeciwnika (#530)

## Obserwacje i SDK

W S9 Gas Station D3 odległość od Vipera 63497 zmalała z 21,94 do 16,41 pola. Bez zmiany jego pozycji oba dystanse przekraczają zasięg przyciągnięcia. Dopiero po D7 widać trafienie. W D43 żołnierz 63486 miał 2 HP i 1 AP. Odległość od Vipera 63509 zmalała z 11,40 do 10,44 pola przy braku linii między polami. Związanie po D44 nie przesądza o dostępności akcji w D43.

W DefaultAI.ini gry i SDK TryGetOverHere występuje również w ViperRedLastActionSelector. Wcześniejsze gałęzie i inne cele nadal mogą zmienić wybór AI. CreateGetOverHereAbility wymaga jednego punktu i przyznaje osobny punkt GOHBind dla kontynuacji. Odczytujemy instalację na konkretnej jednostce. GiveStandardActionPoints rozróżnia przyszły zwykły przydział i punkty utracone przez ogłuszenie. UpdateAbilityCooldowns działa w TurnPhase_Begin. Nie zakładamy odnowienia po każdym ruchu ani po przekazaniu sterowania między graczami.

W trzech obserwacjach trasy Vipera w bieżącej misji APX_FlankRoute.Read wykazał koszt solvera 1,5, modyfikator i pustą listę typów przejść. Taki zapis pozostaje niepewny. W prognozie szukamy dodatkowego dowodu z X2PathSolver.BuildPath dla konkretnej jednostki i GetPathPointsFromPath. Sam odczyt ścieżki nie wydaje polecenia ruchu ani nie zmienia decyzji AI.
