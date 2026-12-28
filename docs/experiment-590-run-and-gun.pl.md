# #590 · RunAndGun

S3, przy D0, D12 i D22 dostępne wejście 64435 dla 63531 na siebie, bez broni i amunicji. Przy D8 ten sam identyfikator miał AA_CannotAfford_ActionPoints. Samo wystąpienie w raporcie nie potwierdza zysku.

X2Ability_RangerAbilitySet.RunAndGunAbility ma neutralne wejście gracza, własny cel, koszt jednego AP z bFreeCost, odnowienie i jeden X2Effect_GrantActionPoints. StandardMove w X2Ability_DefaultAbilitySet wyklucza RunAndGunActionPoint. Analiza może przeliczyć taki pojedynczy punkt na kopii listy, grze pozostawia przyznanie i wydanie punktów.

## Wybór v176

Dla wybranego, nieawaryjnego ruchu misyjnego w walce kontroler zachowuje tożsamość żołnierza i punkt docelowy. Nie opiera tego na fladze zwykłej trasy, która wyklucza bezpośrednią walkę. Odstępuje od przygotowania m.in. dla pilnego leczenia, licznika, ewakuacji, scenariusza ratunkowego, przewidywanej detonacji i widocznego władcy.

Przygotowanie ma wartość wybranego ruchu tylko gdy wszystkie zwykłe AP zostałyby wydane, typ przyznanego punktu jest wyłączony z ruchu, wystarcza do dostępnego obecnie strzału i pozostaje linia do bezpiecznego, widocznego wroga. Analiza wykorzystuje koszt zainstalowanej umiejętności, ofertę i warunki celu oraz widoczność z planowanego pola. Nie wycenia strzałów niedostępnych przed ruchem. Odnowienie warto zużyć tylko dla dodatkowej możliwości, bez sztucznej premii do wyniku trasy. Odrzucenie planu pozostawia grze standardowe akcje.

Etap run_lane oznacza sprawdzenie możliwości w aktualnym stanie. Po podglądach trzeba ponownie potwierdzić tę samą instancję. Po aktywacji na siebie żadna prognozowana akcja nie zostaje w kolejce. Testy w tests/test_run_and_gun.py obejmują faktyczny fragment wyboru kontrolera i walidację po podglądach z podstawionymi granicami silnika. Wspólne testy wcześniejszych decyzji kończą odpowiedni fragment przed etapem mobilności. Niezależnie sprawdzono 1152 kombinacje z rzeczywistą metodą CanAttackWithActionPoints. Po usunięciu błędów w adapterach powtórzono pięć modułów objętych ostatnią zmianą i zweryfikowano wyniki wszystkich 246 modułów.

## Kontrole

Lokalnie 3182 zaliczonych, 0 pominiętych, w tym 7 nowych testów z przejściem od decyzji przez zapis do odczytu ZIP. Odwołania SDK dla 69 klas i 31 nazw, git diff --check oraz odtworzenie 9 sesji i 676 wcześniejszych decyzji sprawdzone. Windows WOTC i gra pozostają do próby zbiorczej. Sprawdzić dostępne AP i typy po aktywacji, faktyczny kolejny wybór, odnowienie oraz odrzucenie przy zniknięciu linii lub zmianie strony.
