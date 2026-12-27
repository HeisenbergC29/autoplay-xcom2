# #552 · Wsparcie przy pierwszym kontakcie

## Co wiadomo z Gas Station (S9, v141)

W D2 Q446 po ruchu 63480 pozostałby 1 AP. Dla 63501 przewidziano zero bezpośrednich odpowiedzi, koszt gotowości 2,5 i ocenę trasy 70,5744. Częściowy odczyt Q451 dotyczył innej trasy 63486. Q462 rejestruje ruch 63480 na (27,16,5). Q464 dla tej trasy ma 0 linii wsparcia i prepared=False. Nie da się przypisać przyczyny.

W D3 Q484 są dwie groźby, zero dopasowanych strzałów i koszt gotowości 12. Q505 to ruch 63468 na (18,22,1) za 68. Brak wpisu o przygotowaniu pozostawia je nieustalone. D4 i D5 to już samodzielne decyzje po zmianie stanu. Do celu 63502 strzelają 63486 (70%, Q552) i 63468 (85%, Q615). W Q553 i Q616 kolejność pary była poza zakresem przy 4 i 3 aktorach z AP. Nie ma podstaw do przypisywania tych strzałów przygotowaniu w D2.

## Kontrola na v160

Dla każdej próby użyto świeżej konfiguracji z tests/test_revealed_contact_preparation.py. Zachowano zwiadowcę 1 na początku i zmieniano tylko kolejność partnerów w Roster. Strzelcy 2/22 i 3/23 mają odpowiednio 4 i 3 nominalnych obrażeń na AP, snajper ma karabin 4/24 (10 za 2 AP) oraz pistolet 4/25 (2 za 1 AP).

| Dostępne odczyty widoczności | Ruch 1 | Czuwanie 2/22 | Czuwanie 4/24 |
| --- | --- | --- | --- |
| 1 | 6 | 0 | 0 |
| 2 | 2 | 2 | 2 |
| 3, 4 lub 40, każda seria osobno | 0 | 0 | 6 |

Przy 40 odczytach v160 zużywa cztery dla trzech partnerów. Z jednym AP snajpera wygrywa 2/22. Gdy wszystkim brakuje amunicji, zasięgu, widoczności lub zgody na akcję, gdy ich pola są niebezpieczne albo budżet wynosi zero, pozostaje ruch. To kontrolowane próby, które nie wyjaśniają wstecz Q464.

## Źródła WOTC SDK

* X2GameRulesetVisibilityManager.uc, GetVisibilityInfoFromRemoteLocation (173) przyjmuje identyfikatory źródła i celu, pole, wynik i opcjonalną historię. Klucz odczytu widoczności nie zawiera broni.
* X2AbilityTarget_Single.uc, ValidatePrimaryTargetOptionFromRemoteLocation (22) jest metodą stylu celu. UITacticalHUD_EnemyPreview.uc (139) sprawdza ją dla pola podglądu. Sama widoczność nie przesądza o dopuszczalności strzału.
