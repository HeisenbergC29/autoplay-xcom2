# #594 · Insanity

W S3 przy D43 (zapis 3863) żołnierz 63559 miał udostępnione Insanity 64679 ze źródła 64330 na cel 63588. Ta obserwacja nie mówi, jaki wypadłby efekt.

X2Ability_PsiOperativeAbilitySet.Insanity pobiera jeden punkt i kończy turę. X2AbilityToHitCalc_StatCheck_UnitVsUnit używa aktualnych PsiOffense i Will. X2AbilityToHitCalc_StatCheck najpierw sprawdza 50 + atak − obrona, potem losuje jeden z pięciu poziomów. Poziomy 1 i 2 dają dezorientację o różnych czasach, 3 i 4 panikę, 5 kontrolę umysłu. Oba zestawy konfiguracji podają odnowienie 4 oraz dla Schism obrażenia 3 ± 1 typu Psi i Rupture 2. Warunek Schism dotyczy posiadania umiejętności przez źródło.
