# #594 · Insanity

W S3 przy D43 (zapis 3863) żołnierz 63559 miał udostępnione Insanity 64679 ze źródła 64330 na cel 63588. Ta obserwacja nie mówi, jaki wypadłby efekt.

X2Ability_PsiOperativeAbilitySet.Insanity pobiera jeden punkt i kończy turę. X2AbilityToHitCalc_StatCheck_UnitVsUnit używa aktualnych PsiOffense i Will. X2AbilityToHitCalc_StatCheck najpierw sprawdza 50 + atak − obrona, potem losuje jeden z pięciu poziomów. Poziomy 1 i 2 dają dezorientację o różnych czasach, 3 i 4 panikę, 5 kontrolę umysłu. Oba zestawy konfiguracji podają odnowienie 4 oraz dla Schism obrażenia 3 ± 1 typu Psi i Rupture 2. Warunek Schism dotyczy posiadania umiejętności przez źródło.

## Wycena v178

Dla widocznego przeciwnika kontroluję zgodę silnika, sprzęt, aktualną przynależność wykonawcy i koszt. Wykluczam cywilów, jednostki mechaniczne, odzyskiwalnych żołnierzy, aktywną kontrolę i odporność Mental lub Psi. Obecna dezorientacja, panika, obezwładnienie lub staza również wstrzymują użycie.

Odczytuję aktualne wartości przez GetAttackValue i GetDefendValue. Dla A i D dodatnich względne wagi kolejnych poziomów po sukcesie to D/A, D/A, 1, A/D, A/D zgodnie z RollForEffectTier. Dzielę przez sumę wag. Wartości taktyczne to odpowiednio 12, 17, 32, 32 i 48. Przy równych statystykach warunkowa wartość wynosi 28,2. Przy 50% szansie i po koszcie 4 za odnowienie zostaje 10,1. To ocena możliwych skutków, bez obietnicy statusu, przejęcia lub dodatkowych rozkazów. Brak użycia generatora losowego.

Osobno potwierdzam pasywne Schism i warunek źródła obrażeń. W gałęzi sukcesu wycena samego efektu zakłada rozkład Damage ± Spread, do 7 punktów za HP do wysokości HP i tarczy celu. Uwzględniam 32 za dobicie albo kontrolę i do 4 za nową podatność wyłącznie w wariantach z przeżyciem. Wycena nie rozstrzyga dodatkowych modyfikatorów aktywowanych po trafieniu. Etap insanity_value dotyczy konkretnego slotu. Po podglądach trzeba ponownie potwierdzić kontrolę i zasadność ataku.

Testy tests/test_insanity.py obejmują zmianę woli pomiędzy wyborami. Niezależnie porównałem 7098 kombinacji z rozwinięciem wszystkich pięciu poziomów i obrażeń po sukcesie.

## Kontrole

Lokalnie 3193 zaliczonych, 0 pominiętych, w tym 6 nowych testów z przejściem od decyzji przez zapis do odczytu ZIP. Odwołania SDK dla 69 klas i 31 nazw, git diff --check oraz odtworzenie 9 sesji i 676 wcześniejszych decyzji sprawdzone. Windows WOTC i gra pozostają do próby zbiorczej. Porównać aktywacje z pasywnym Schism i bez, obowiązujące odporności, wynik testu, skutek i stan kontroli w następnej decyzji.
