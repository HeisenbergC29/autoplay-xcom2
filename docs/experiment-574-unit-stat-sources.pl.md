# #574 · Źródła statystyk

Przypadek S9. U Vipera zapisano bazowy unik 15 przy 33 z konfiguracji poziomu Dowódca. Rozstrzygnięcie wymaga równoczesnego odczytu, bez nadpisywania statystyk ani wpływu na rzut.

W SDK X2DataTemplate.SetDifficulty (od 97) wybiera jeden bit poziomu trudności. CreateDifficultyVariants zachowuje DataName i tworzy warianty obiektu. X2DataTemplateManager.FindDataTemplateAllDifficulties (od 67) pozwala odczytać wszystkie wersje bez zmiany cache. Indeks poziomu taktycznego pochodzi z XComGameState_CampaignSettings.GetTacticalDifficultyIndexFromSettings. X2CharacterTemplate.GetCharacterBaseStat, XComGameState_Unit.GetBaseStat i GetCurrentStat mają różne znaczenie. Pierwszy odczyt dotyczy konkretnego obiektu szablonu. Nie musi to być niezmieniony wpis w pliku INI.
