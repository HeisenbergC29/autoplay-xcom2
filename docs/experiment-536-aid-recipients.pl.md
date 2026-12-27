# Ocena odbiorców Aid Protocol przed rozkazem (#536)

## Kolejność zdarzeń w Gas Station

W S9 paczka Q3676 z historii H1274 obejmowała ofertę 63992 dla specjalisty 63468 i grenadiera 63486. W D42 ochronę grenadiera oceniono na 52,80. Strzał grenadiera do Vipera otrzymał 61,82, a wybrany ruch 62,00. W D43 ochronę oceniono na 34,5390, a ruch na 38,9265.

Decyzja D44 zapadła przy H1286. Specjalista wybrał Overwatch za 5. Gra zatwierdziła go w H1287. W H1313 strzał reakcyjny chybił, w H1317 Viper przyciągnął grenadiera, a w H1320 go związał. Q3878 z kodem braku AP należy do H1354. Q3925 z jednym celem dotyczy H1405. Żaden z tych późniejszych wpisów nie wyjaśnia wcześniejszego wyboru.

## Co wycenia planista

X2Ability_SpecialistAbilitySet.AidProtocol w SDK WOTC dopuszcza samego wykonawcę, pobiera jeden punkt i wyklucza między innymi aktywną ochronę. Właściwa oferta pochodzi z bieżącej pamięci reguł gry. BestSupportTarget porównuje dostępne pozycje, rozstrzyga remis według ID i przekazuje jednego odbiorcę do wyceny zachowanego ataku. [AidTiming](experiment-494-aid-choice.pl.md) może później zmienić kolejność lub odbiorcę, gdy ochrona wygrała pierwszy wybór drużyny.

Przy 2/5 HP, jednym zagrożeniu uwzględniającym obronę i bez dodatków ScoreAidDefense odrzuca 5,9999, a dla 6,0000 daje 32,80. Dla 10,3475 daje 34,5390. Zbieżność z D43 nie dowodzi rzeczywistej wartości ryzyka. Prognoza ruchu i wycena ochrony mogą użyć innych danych.
