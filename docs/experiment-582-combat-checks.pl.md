# #582 · Kontrole ofert walki

W S9 wśród 489 stanów ofert brakowało indywidualnie zarejestrowanej oceny 16 stanów, w tym 3 pistoletu, po 2 miecza, Aid, Hunker i Reload, jednego StandardShot oraz 4 ruchów z odrębnej ścieżki planowania. Brak wyniku przy ofercie nie rozstrzyga, czy została odrzucona, czy przegrała z lepszą propozycją. Dostępność AA_Success nie ustala też, czy cel przeszedł kontrole planisty.

Źródła w bieżącym kodzie to natywny GameRulesCache_Unit, skan APX_CombatPlanner.ChooseAction, wyniki ScoreAttack, BestSupportTarget i ScoreSelfAction oraz zwykłe aktualizacje APX_MissionRecorder.WriteAvailability. Zapis dotyczy propozycji przed późniejszymi porównaniami na poziomie oddziału.
