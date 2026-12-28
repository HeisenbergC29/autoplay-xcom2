# #586 · Suppression

Zapis 1216 przy D10, żołnierz 63511, broń 64479, wejście 64709 na 63535. W tym samym wyposażeniu 64721 to odrębna reakcja SuppressionShot bez wejścia gracza. W przesłanych logach występuje 21 rekordów aktualizacji z AA_Success dla gracza. Po 9, 10 i 2 w trzech sesjach. Ich liczba nie jest liczbą utraconych okazji.

## Kontrakt wersji WOTC

X2Ability_GrenadierAbilitySet.uc, Suppression i SuppressionShot. Dwa naboje, wymagany punkt akcji, następnie rezerwa typu Suppression i usunięcie zwykłych punktów strzelca przez X2Effect_ReserveActionPoints.OnEffectAdded. X2Effect_Suppression.OnEffectAdded usuwa rezerwę celu. GetToHitModifiers wyklucza ogień pośredni. UniqueToHitModifiers wyklucza sumowanie. W obu przesłanych DefaultGameCore.ini dla tłumionego wroga obowiązuje SoldierTargetAimPenalty = −50. AlienTargetAimPenalty = −35 dotyczy tłumionego XCOM. Efekt może zakończyć się po uszkodzeniu lub obezwładnieniu źródła. Strzał reakcyjny wymaga zdarzenia ruchu oraz własnych warunków silnika.
