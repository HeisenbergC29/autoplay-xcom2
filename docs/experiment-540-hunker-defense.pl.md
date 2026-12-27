# Ochrona w miejscu, v155, #540

## Co rozstrzyga D43

W Gas Station v141, S9, H1284 grenadier 63486 miał 2/5 HP. Po ruchu
w D42 jego StandardShot zwracał AA_NoTargets. Specjalista 63468 mógł
udzielić ochrony (Q3776, 34,5390). HunkerDown 64135 dostał 8,5240
(Q3779), kolejny ruch 38,9265 (Q3786). Późniejsze przyciągnięcie
i Bind nie dowodzą, który atak wybrałoby AI po innym rozkazie.

Izolacja w v154 przy 2/5 HP i jednym kontakcie o ryzyku 30 daje
CombinedExposure(30, 30, 1) = 42. ScoreSelfAction przyznaje 44,2
zarówno za obronę przed zwykłym strzałem, jak i przed ogniem pośrednim,
trafieniem gwarantowanym, DeadEye oraz nierozpoznanym przelicznikiem.
Bez kontaktu wynik to 1, przy podpaleniu 130. To próba kontrolna.
Zapis v141 nie wystarcza do ponownego wyliczenia wyniku D43.

## Podstawa w SDK WOTC

- X2Ability_DefaultAbilitySet.AddHunkerDownAbility wymaga osłony, zużywa
  pozostałe punkty, dopuszcza DeepCover i usuwa Burning. Efekt do początku
  tury gracza daje w otrzymanych konfiguracjach DefaultGameCore.ini gry
  i SDK +30 Defense i +50 Dodge.
- X2AbilityToHitCalc_StandardAim.RollForAbilityHit rozdziela rzut główny
  i dodatkowe cele. bMultiTargetOnly wyłącza pierwszy rzut. Dodatkowy
  może zależeć od trafienia pierwszego celu.
- W StandardAim bezpośredni atak uwzględnia Defense przy dostępnej
  informacji o widoczności. Unik zależy osobno od ukrycia strzelca,
  CanWeaponBeDodged i CanDodge. AddModifier pomija obie statystyki przy
  gwarancji trafienia. StandardMelee dziedziczy te reguły.
- X2AbilityToHitCalc_StatCheck_UnitVsUnit czyta konkretny DefenderStat.
  Użycie statystyki nie daje gwarancji pudła ani zmniejszenia obrażeń.
  Skutki pudła oraz osłona wymagają osobnej oceny.
