# Tarcza i obrażenia przy pudle · #510

## Dowody i ograniczenia

W S8 Police Station H744 strzał reakcyjny odebrał 3 punkty tarczy i 5 HP.
W H751 pudło zabrało pozostałe 2 HP. Te wpisy wyznaczają przykłady
skutków. Nie ujawniają poziomu kolby ani pełnej tabeli rzutów. W S9 Gas
Station D14 trafienie było draśnięciem. Sam wynik nie mówi, ile HP
cel straciłby przy pudle. Poniższe parametry prób są syntetyczne.

## Kolejność w SDK WOTC

1. W `X2Ability_WeaponCommon.Add_StandardShot` efekt
   `X2Ability.WeaponUpgradeMissDamage` działa przy pudle, ignoruje bazę
   broni i dopuszcza ulepszenie ze znacznikiem `Miss`.
   `X2Effect_ApplyWeaponDamage.GetDamagePreview` pomija ten efekt.
2. `CalculateDamageAmount` sprawdza zgodność znacznika z
   `BonusDamage` zainstalowanego dodatku. Dla tej gałęzi nie wywołuje
   `GetDamageBonusAmount`. Nie dopisujemy więc samodzielnie premii
   `MISS_DAMAGE_EMPOWER_BONUS`. Przypisania w `X2Item_DefaultUpgrades`
   i `DefaultGameCore.ini` (1624–1626) dają odpowiednio 1, 2 i 3 punkty.
   Są to dane kontrolne. Źródłem wartości jest wyposażony egzemplarz.
3. `XComGameState_Unit.GetArmorMitigation` uwzględnia statystykę
   i dodatkowy pancerz z `X2AbilityArmorHitRolls.RollArmorMitigation`,
   po czym odejmuje zniszczony pancerz. Zero jest dolną granicą.
   `CalculateDamageAmount` odejmuje przebicie strzelca i składnika.
   Dla dodatnich obrażeń redukcja może wynieść najwyżej obrażenia minus 1.
4. `XComGameState_Unit.TakeDamage` (5799–5837) odtwarza wartość
   przed redukcją. Tarcza pochłania z niej tyle, ile może. Pozostałe
   obrażenia pancerz może pochłonąć w całości do ustalonej wcześniej
   granicy. Przy 3 obrażeniach, tarczy 1 i pancerzu 2 ubywa 1 tarczy
   i 0 HP. Ponowne wymuszenie jednego punktu utraty HP byłoby błędem.

## Próba Windows WOTC

Na tym samym zapisie Gas Station porównać dopuszczalne cele karabinu
i działa, także z tarczą oraz kolbą. W tej zmianie planista zachowuje
ścieżki v143 oraz powody `shield` i `miss_damage` dla właściwych
przypadków. Po przyszłej integracji trzeba porównać osobne prognozy
ubytku HP i tarczy z tabelą sprzed decyzji. Jedno pudło nie wystarczy
do sprawdzenia prawdopodobieństwa. Próba v142 z #4 pozostaje odrębna.
