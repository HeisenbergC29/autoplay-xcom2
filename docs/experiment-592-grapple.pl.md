# #592 · Grapple

W starszej sesji przy D3 jednostka 63697 miała Grapple 65167 ze źródła 64973. Zapis 627 potwierdza AA_Success, wejście gracza i freeaim, bez listy celów. Nie ma w nim współrzędnych lądowania.

X2Ability_DefaultAbilitySet.AddGrapple wymaga jednego punktu bez zużycia i odnowienia 3. X2TargetingMethod_Grapple przekazuje jedną lokalizację. Grapple_BuildGameState wykorzystuje IsValidGrappleDestination do ustalenia wybitego okna, potem przenosi postać. Własne sprawdzenie dostępności miejsca widocznego dla gracza oraz odrzucenie okna przed rozkazem są niezbędne.
