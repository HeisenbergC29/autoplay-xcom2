# Warunkowe obrażenia od pazurów · #514

## Co wiadomo o Gas Station

W S9 D15 snajper miał 5 HP. Stał na (26,13,5), a wrogowie 63506
i 63507 na (27,13,5) oraz (23,13,5). Dwa zwykłe trafienia po 3–4
dają łącznie 6–8 obrażeń przed ograniczeniem do pozostałych 5 HP.
To scenariusz do porównania decyzji. W historii H549 pierwszy cios
chybił, w H550 upadek kosztował 2 HP, a w H565 cios za 4 odebrał
pozostałe 3 HP. Zapis nie rozstrzyga, co zniszczyło podłogę.

## Skąd pochodzi wartość ciosu

* W TLE `XComEncounters.ini` (22–33) grupy GasStationDiner przy
  dystrybutorach i sklepie w wariancie Hard mają po dwóch Faceless.
  Ten wariant spotkania i trudność taktyczna to odrębne dane.
  W `DefaultGameData_CharacterStats.ini` (454, 2343) wariant Diff_2
  zmienia HP z 8 na 10, mobilność z 12 na 14 i celność z 60 na 75.
  Takie wartości mobilności i celności mają wpisy Q826 i Q828.
* W SDK WOTC `X2Character_DefaultCharacters.CreateTemplate_Faceless`
  przyznaje ScythingClaws postaci. W dostarczonych INI nie znaleziono
  wyposażenia przypisanego do Faceless_Loadout.
  `X2Item_DefaultWeapons.CreateTemplate_Faceless_MeleeAoE` tworzy
  osobną broń z umiejętnością StandardMelee. Wpisy S9 mają
  `primary_weapon=unknown`. Sama obecność definicji broni nie ustala
  źródła obrażeń konkretnej zdolności.
* `X2Ability_Faceless.CreateScythingClawsAbility` instaluje ten sam
  obiekt ApplyWeaponDamage na celu głównym i obszarze.
  `DefaultGameData_WeaponData.ini` (572) daje 3, rozrzut 0, premię
  +1 w 50% przypadków i +2 przy krytyku. Do scenariusza wchodzą
  wyłącznie zwykłe trafienia. Dla tej umiejętności
  `DefaultGameData_SoldierSkills.ini` (526–528) daje długość 3 pola,
  średnicę końca 5 pól oraz 15 obrażeń środowiskowych.
  Uszkodzenia terenu nie wchodzą do sumy uszkodzeń jednostki.
* `X2TacticalGameRuleset.InitAbilityForUnit` wiąże przedmiot
  ze stanem zdolności. `X2Effect_ApplyWeaponDamage.CalculateDamageAmount`
  pobiera obrażenia związanego przedmiotu, gdy nie są pomijane, i dodaje
  wartość z GetBonusEffectDamageValue. Dla sprawdzonej klasy efektu
  jest to EffectDamageValue. Podwójny wpis tego samego efektu w listach
  celów nie stanowi dodatkowego składnika.
