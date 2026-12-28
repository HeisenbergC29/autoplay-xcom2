# #574 · Źródła statystyk

Przypadek S9. U Vipera zapisano bazowy unik 15 przy 33 z konfiguracji poziomu Dowódca. Rozstrzygnięcie wymaga równoczesnego odczytu, bez nadpisywania statystyk ani wpływu na rzut.

W SDK X2DataTemplate.SetDifficulty (od 97) wybiera jeden bit poziomu trudności. CreateDifficultyVariants zachowuje DataName i tworzy warianty obiektu. X2DataTemplateManager.FindDataTemplateAllDifficulties (od 67) pozwala odczytać wszystkie wersje bez zmiany cache. Indeks poziomu taktycznego pochodzi z XComGameState_CampaignSettings.GetTacticalDifficultyIndexFromSettings. X2CharacterTemplate.GetCharacterBaseStat, XComGameState_Unit.GetBaseStat i GetCurrentStat mają różne znaczenie. Pierwszy odczyt dotyczy konkretnego obiektu szablonu. Nie musi to być niezmieniony wpis w pliku INI.

## Zapis v168

Przy obserwacji własnej jednostki lub widocznego przeciwnika powstaje `unit_stats` z numerem historii, identyfikatorem i stroną. Zapis przy zmianie jednej z wartości, szablonu, trudności, strony lub dostępności porównania. Zachowuje zwykły limit szczegółów i wymaga bieżącej referencji w niezmienionej historii. Nie tworzy ani nie ustawia szablonów.

Każde pole statystyki składa się z czterech liczb w kolejności widocznej w JSON pod `equipment_evidence.unit_stats`.

- `returned_template` pochodzi z bieżącego GetMyTemplate.
- `difficulty_template` to jednoznaczny wariant poziomu taktycznego (variant) lub jawnie współdzielony szablon (shared). Brak danych (unavailable) i konflikt (ambiguous) dają znak zapytania w logu i null w JSON.
- `unit_base` jest wartością bazową z instancji, która może już zawierać zastosowane premie.
- `current` to stan bieżący, w tym zera i wartości ujemne.

Zapisywane są HP, celność, obrona, mobilność, krytyk, unik, wola, psi, statystyka pancerza, obrona przed hakowaniem, wykrywanie i tarcza. Tekst pokazuje do 12 próbek i sześć cech, JSON wszystkie pomiary. Statystyka pancerza nie zastępuje natywnej redukcji obrażeń. Parametry jednostki nie opisują całej tabeli rzutu do konkretnego celu.

## Kontrole

Testy w tests/test_stat_sources.py korzystają z produkcyjnych metod tłumaczonych na potrzeby atrap SDK, odczytu ZIP oraz kontroli źródeł SDK. Oddzielny audyt 1024 masek dla każdego z pięciu indeksów dał 5120 zgodnych rezultatów. Dla archiwalnych 9 sesji i 676 decyzji wynik JSON i tekst pozostają bez nowych danych w porównaniu z #573.

**Windows WOTC i gra · NOT RUN** do [próby zbiorczej](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8074535794). Sprawdzić przy Viperze i własnym żołnierzu, czy wiersze mają kompletne cztery kolumny. Porównać stan przed i po zmianie efektu. Brak lub konflikt wariantu wymaga odczytu identyfikatora oraz flag szablonu w tej samej wersji gry.
