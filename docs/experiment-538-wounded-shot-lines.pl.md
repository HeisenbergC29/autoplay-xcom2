# Ranny żołnierz i możliwość strzału po ruchu (#538)

## D42 w Gas Station

W S9 przed ruchem grenadiera 63486 zwykły strzał 64144 z broni 63488 miał dwa cele w Q3725. Przy H1274 strzał do Vipera otrzymał 61,82 w Q3749. Ruch na (25,21,1) uzyskał 62. W Q3753 ruch oceniano na podstawie innych miar. Bieżący strzał miał wartość 49,66, zachowany według kosztu AP 45,82, a możliwość strzału z nowego pola pozostała nieustalona. Q3756–3757 dotyczą widoczności w kierunku od przeciwników. Dopiero w H1284 gra zwróciła AA_NoTargets dla tego samego strzału przy 1 AP i dwóch nabojach (Q3762–3765).

## Co można ustalić przed rozkazem

W SDK WOTC X2GameRulesetVisibilityManager.GetVisibilityInfoFromRemoteLocation zwraca informację o istnieniu relacji widoczności. Gdy nie uzyskano relacji, nie można zaufać domyślnej wartości bClearLOS. UITacticalHUD_EnemyPreview sprawdza następnie bClearLOS, EvaluateConditions z LivingHostileGameplayVisibleFilter oraz X2AbilityTarget_Single.ValidatePrimaryTargetOptionFromRemoteLocation. Źródłem jest strzelec na proponowanym polu. Zmiana kierunku sprawdzenia opisuje inne zagrożenie.

[Dotychczasowa ocena](experiment-323-wounded-move-shot.pl.md) oraz [ekspozycja](experiment-334-wounded-exposure.pl.md) zachowują pierwszeństwo uzasadnionego odwrotu. Dla D42 redukcja ryzyka wynosiła 110,7254 i waga zagrożenia ze stanowisk wynosiła 0. Zwrócenie 62 nastąpiło przed naliczeniem kosztu utraty strzału. Dla kontrolnej wagi 0,5 te same wartości dają 34,123 przy braku danych, 4,34 przy utracie wszystkich analizowanych strzałów i 50,16 przy prognozie za 45,82.
