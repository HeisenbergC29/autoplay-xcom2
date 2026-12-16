# Zapis ofert zdolności (#416)

## Źródła i zakres

W WOTC `X2GameRuleset.AvailableAction` zawiera `AbilityObjectRef`,
`AvailableCode`, `bInputTriggered`, `bFreeAim`, `AvailableTargetCurrIndex`
oraz uporządkowane `AvailableTargets`. Każdy `AvailableTarget` zawiera
`PrimaryTarget` i `AdditionalTargets`. Dla swobodnego celowania główny ID
może być zerem. `X2TacticalGameRuleset.GetGameRulesCache_Unit` zwraca
osobny wynik powodzenia odczytu. Niepowodzenie nie potwierdza pustej listy.

W v114 `RecordAvailability` porównuje m.in. liczbę celów. Zmiana jednego
kodu powoduje powtórzenie całej listy. Zastąpienie jednego celu innym może
nie zmienić zapisu. Brakujących identyfikatorów w dawnych raportach
nie można odtworzyć z samej liczby celów.

## Cel w v115

Dla każdej obserwowanej własnej jednostki zapisać najpierw całą listę,
a potem tylko zmiany wraz z informacją o kolejności. Zachować powody
rozpoznania i odrzucenia Stasis oraz Revival. Odtwarzać tylko kompletne
obserwacje. Po przerwaniu ciągłości wymagać nowej pełnej listy.
Zapis diagnostyczny nie wywołuje zdolności ani nie przyznaje akcji.

## Próba Windows WOTC

W ramach wspólnej próby sprawdzić w jednej sesji dwie własne jednostki.
Porównać oferty przed i po ruchu zmieniającym cel lub po użyciu jednej
z dwóch zdolności o tym samym szablonie. Porównać odtworzone indeksy
i przyczyny odmowy z ofertami gry. Powtórzyć odczyt po zmianie sesji.
Brak okazji zapisać jako niezweryfikowany.
