# Szansa dobicia pojedynczym strzałem · #506

W Gas Station v141 specjalista miał w D12 podgląd 3–5 i 98% trafienia.
Viper z 3 HP stracił 1 HP w H357. W D14 grenadier miał 4–6 i 28% trafienia.
Ten sam przeciwnik miał wtedy 2 HP i zginął w H501. Oba wyniki to
`eHit_Graze`. Samo odjęcie wszystkich draśnięć od szansy dobicia
zaniżyłoby wynik drugiego strzału.

## Jak odczytać tabelę WOTC

1. `XComGameState_Ability.GetShotBreakdown` (813–822) deleguje odczyt do
   kalkulatora. Dla StandardAim trafienie, krytyk i unik mogą zależeć od
   aktywnych efektów. Przykładowo ukryty strzelec wyłącza zwykły unik
   (`X2AbilityToHitCalc_StandardAim.uc` 498–511, 576–619, 641–642).
2. `X2AbilityToHitCalc.FinalizeHitChance` (60–122) zachowuje szansę
   trafienia przed ograniczeniem do 100. Od ograniczonej puli odejmuje
   nieujemny krytyk oraz draśnięcie. Dla dodatniego uniku i szansy poniżej
   100 gra zaokrągla do najbliższej liczby całkowitej iloczyn szansy
   trafienia i ułamka uniku. Od 100% dodatni unik znika. Gotowe pola
   `ResultTable` zawierają już ten podział.
3. `X2TacticalGameRulesetDataStructures.uc` 14–25 i 753–766 oraz
   `X2AbilityToHitCalc_StandardAim.InternalRollForAbilityHit` 165–186.
   Gra sprawdza kolejno sumy częściowe dla zwykłego trafienia, krytyka
   i draśnięcia. Wygrywa pierwszy próg większy od rzutu 0–99.
   Przykład `−13 / 30 / 8 / 75` daje progi −13, 17 i 25. Rzeczywiste
   udziały wynoszą **0 / 17 / 8 / 75**. Obcięcie samego pierwszego
   pola do zera przed sumowaniem dałoby 113 punktów procentowych.
4. WOTC może później zamienić wynik. Dla zwykłego strzału XCOM
   wspomaganie celowania zamienia część pudeł w zwykłe trafienia na
   podstawie tego samego rzutu (220–253 i 739–805). Nie przelicza
   od nowa udziałów krytyka i draśnięcia. Korekta nie odbiera trafień
   powyżej limitu pomocy. Wymuszone krytyki i inne zmiany wyniku
   wymagają osobnego rozpoznania.

## Obrażenia

`X2Effect_ApplyWeaponDamage.GetDamagePreview` (452–478 i 581)
podaje zakres przed pancerzem. Dodatnia szansa +1 podwyższa górną
granicę o jeden, także gdy wynosi 100%. Podgląd nie określa wag.
`CalculateDamageAmount` (780–826) rozkłada rozrzut równomiernie,
dodaje premię +1, potem premię krytyczną albo stosuje mnożnik
draśnięcia. W tym ostatnim kroku SDK używa `int *= float`
(`Core/Classes/Object.uc` 794). Dla dodatnich wartości liczymy
z odcięciem części ułamkowej. W konfiguracji gry
`DefaultGameCore.ini` 1845–1846 mnożnik wynosi 0,5.
Dla 3, 4 i 5 obrażeń otrzymujemy więc 1, 2 i 2.
Dopiero po tym etapie występują dalsze efekty i pancerz
(828–987). Dodatnie trafienie po samym pancerzu zachowuje co najmniej
1 punkt. Tarcza ma własną kolejność rozliczenia w
`XComGameState_Unit.TakeDamage` (5799–5837).

## Zakres obliczeń i wyniki kontrolne

`APX_RegenerationChoice.EstimateSingleShot` przyjmuje bieżącą tabelę,
surową szansę oraz skuteczną szansę trafienia dla XCOM po wspomaganiu.
Wywołujący musi potwierdzić reguły zwykłego strzału, jeden składnik
obrażeń i brak dodatkowych modyfikatorów. Przekazuje też podgląd, mnożnik
z konfiguracji oraz stały pancerz po uwzględnieniu przebicia strzelca.
Przebicie broni zostaje w składniku i jest odejmowane tylko raz.

Funkcja wykorzystuje rozkład z #476 bez pancerza. Dla rozrzutu 0–3
powstaje co najwyżej osiem wartości po premii +1. Każda ma do trzech
wyników trafienia. Pudło pozostaje w mianowniku. Funkcja zwraca szansę
eliminacji w skali 0–1 i średni ubytek bieżących HP przed regeneracją,
ograniczony do HP celu. Zwrócone `true` z dwiema wartościami zerowymi
oznacza potwierdzony brak obrażeń. Przy `false` oba pola są zerowane
i nie wolno używać ich do wyceny.

| Próba | Zwykłe / krytyczne / draśnięcie / pudło (%) | HP celu | Zakres | Dobicia | Średni ubytek HP |
| --- | --- | ---: | --- | ---: | ---: |
| D12 | 66 / 0 / 32 / 2 | 3 | 3–5 | 66% | 2,5133 |
| D14 | 19 / 0 / 9 / 72 | 2 | 4–6 | 28% | 0,56 |

Obie tabele są syntetyczne. Zakładamy brak pancerza, tarczy,
dodatkowej premii +1 i obrażeń przy pudle. W D12 draśnięcie zadaje
1 albo 2 obrażenia, a w D14 co najmniej 2. Raport nie zawiera pełnych
tabel. Dla działa TLE1 konfiguracja przewiduje `MissDamageUpgrade_Bsc`.
Wyniku D14 nie można przenieść na tę broń bez sprawdzenia jej ulepszenia.

## Weryfikacja i dalsza praca

W `tests/test_single_shot_outcomes.py` test całego rachunku wykonuje
przetłumaczone funkcje UC. Niezależnie zlicza rzuty 0–99 dla progów
trafienia i dla +1 oraz wszystkie pozycje rozrzutu. Porównuje oba wyniki
dla 1152 kombinacji, w tym przebicia, pancerza i pomocy w celowaniu.
Testy prywatne sprawdzają kolejność działań w SDK oraz wartości z gry.

W #506 nie ma wywołania z planisty. Wersja raportu pozostaje v142.
Kolejny krok to sprawdzenie danych dla konkretnej legalnej alternatywy
oraz użycie wyniku w ocenie i zapisie jej uzasadnienia. Serie, zmiany
wyniku przez efekty, dodatkowe składniki, tarcze, zmienny pancerz
i obrażenia przy pudle wymagają odrębnej obsługi. Do tego czasu przy
niepełnych danych obowiązuje dotychczasowa ocena.

Przy przyszłej integracji w Windows WOTC należy porównać w Gas Station
zwykły strzał z karabinu i strzał z działa z ulepszeniem przeciwko
Viperowi. Zapisać tabelę, stan obrony, modyfikatory i wycenę sprzed
rozkazu lub powód odmowy. Pojedynczy wynik w grze nie mierzy częstości
trafień.
Scenariusz v142 wchodzi do [próby zbiorczej](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8074535794)
po zakończeniu wszystkich zadań.
