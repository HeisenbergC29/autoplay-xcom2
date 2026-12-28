# #586 · Suppression

Zapis 1216 przy D10, żołnierz 63511, broń 64479, wejście 64709 na 63535. W tym samym wyposażeniu 64721 to odrębna reakcja SuppressionShot bez wejścia gracza. W przesłanych logach występuje 21 rekordów aktualizacji z AA_Success dla gracza. Po 9, 10 i 2 w trzech sesjach. Ich liczba nie jest liczbą utraconych okazji.

## Kontrakt wersji WOTC

X2Ability_GrenadierAbilitySet.uc, Suppression i SuppressionShot. Dwa naboje, wymagany punkt akcji, następnie rezerwa typu Suppression i usunięcie zwykłych punktów strzelca przez X2Effect_ReserveActionPoints.OnEffectAdded. X2Effect_Suppression.OnEffectAdded usuwa rezerwę celu. GetToHitModifiers wyklucza ogień pośredni. UniqueToHitModifiers wyklucza sumowanie. W obu przesłanych DefaultGameCore.ini dla tłumionego wroga obowiązuje SoldierTargetAimPenalty = −50. AlienTargetAimPenalty = −35 dotyczy tłumionego XCOM. Efekt może zakończyć się po uszkodzeniu lub obezwładnieniu źródła. Strzał reakcyjny wymaga zdarzenia ruchu oraz własnych warunków silnika.

## Wycena v174

Po sprawdzeniu obu instancji, aktualnej amunicji i natywnego kosztu AP planista sprawdza widoczny pojedynczy cel. Odrzuca aktywny już efekt, poleganie na pośrednim ataku i nieudokumentowane reakcje. Osobno kontroluje wejście, wybór i aktualność przed wykonaniem. Po raz drugi ocenia użyteczność w chwili wysłania. Nie uruchamia funkcji ani sprawdzania dostępności ataków po stronie przeciwnika.

Składnik ochrony przed zwykłym atakiem używa AimMode, średnich obrażeń broni głównej do 8 i wielkości kary z aktywnego szablonu. Przyjmuję współczynnik 0,75 na możliwość przerwania i niepewność przyszłej akcji. Jedna lub więcej zaobserwowanych rezerw daje 18 punktów łącznie. Odejmuję 4 za zużycie dodatkowego naboju. To wagi taktyczne, bez prognozy pewnego strzału ani zablokowania ruchu. Przy średnich obrażeniach 6 ocena bez rezerwy to 14, z rezerwą 32. Przy samym ogniu pośrednim bez rezerwy akcja nie otrzymuje wartości. Zgoda silnika na wejście nie potwierdza jeszcze skutku.

Osobny etap suppression_value dotyczy wejścia, nie przyszłej reakcji. Próba tests/test_suppression.py z podstawionym API przechodzi od oceny do raportu. Sprawdzono także 2048 kombinacji kary, potencjału broni, rodzaju ataku i rezerwy.

## Kontrole

Lokalnie 3170 zaliczonych, 0 pominiętych, w tym 5 nowych testów z przejściem od decyzji przez zapis do odczytu ZIP. Odwołania SDK dla 69 klas i 31 nazw, git diff --check oraz odtworzenie 9 sesji i 676 wcześniejszych decyzji sprawdzone. Windows WOTC i gra pozostają do próby zbiorczej. Porównać wroga z rezerwą i bez, utratę rezerwy, źródło otrzymujące obrażenia, przerwanie efektu i ewentualny strzał po ruchu.
