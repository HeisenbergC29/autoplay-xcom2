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

## Reguła wyboru

W v155 tylko oferta gracza z bieżącej pamięci reguł i ramki historii
przechodzi z ChooseAction do oceny Hunker. Zmiana właściciela, jednostki,
zdolności, historii lub przebudowa świata podczas odczytu unieważnia wycenę.
Sprawdzenie rozkazu w kontrolerze pozostaje obowiązkowe.

APX_HunkerDefense czyta dodatnie zmiany statystyk z zainstalowanego
efektu HunkerDown i rozpatruje widocznych wrogów. Przyjmujemy tę samą
wagę ryzyka kierunkowego co w v154, jeśli przynajmniej jeden z ataków
może uwzględnić przynajmniej jedną podniesioną statystykę. To reguła
planisty. Wysokość premii nie wyznacza procentu unikniętych obrażeń.
Druga przydatna statystyka, dodatkowa zdolność i powtórzony identyfikator
tego samego wroga nie zwiększają jego wagi. Napastnicy walczący wyłącznie
wręcz zachowują dotychczasową osobną karę za bliskość.

1. Dla StandardAim i StandardMelee obrona wymaga danych widoczności.
   CanDodge, stan broni, ukrycie strzelca i ShotsCannotGraze wyznaczają
   możliwość użycia Dodge. SDK odrzuca draśnięcia przy końcowej szansie
   trafienia co najmniej 100%. Nie wywołujemy rzutu ani symulacji
   przyszłego strzału. Niestandardowa funkcja gwarancji trafienia oznacza
   niepewność. Nie wywołujemy jej.
2. Przy braku rzutu głównego sprawdzamy styl dodatkowych celów.
   StatCheck_UnitVsUnit może sprawdzać Defense, Dodge albo inną statystykę.
   DeadEye, gwarancja, ogień pośredni, rzuty procentowe, test paniki
   i test statystyki samego strzelca omijają obie premie.
3. Brak danych, nierozpoznany przelicznik lub ponad 128 wpisów zdolności
   nie świadczą o bezpieczeństwie. Bez potwierdzonego zastosowania premii
   nie przyznajemy punktów za ochronę przed takim źródłem. Dla mieszanego
   zestawu zachowujemy potwierdzoną korzyść i sygnalizujemy alternatywy.
   Powyżej 16 wpisów kontaktów lub przy nieczytelnym efekcie rezygnujemy
   z całej premii za ostrzał. Limit efektów i zmian jednej postawy wynosi
   po 32. Osobno ograniczamy odczyt efektów strzelca do 128 wpisów.
4. CombinedExposure sumuje tylko zakwalifikowane źródła. Wycena
   podpalenia, ukrycia, czuwania, Aid, ruchu i innych akcji zachowuje
   dotychczasowe reguły. Obecność mechaniki nie rozstrzyga dostępności
   ataku w następnej turze, wyboru celu przez AI ani wyniku walki.

## Jak odczytać ofertę

Jeden odroczony znacznik hunker_offer na ocenę mieści się we wspólnej
kolejce 18 wpisów. Najpierw zapisujemy rozkaz. Przy wyczerpaniu limitu
może zabraknąć znacznika. Nie powtarzamy wyceny. Pole frame pochodzi
z decyzji, także gdy zapis znacznika nastąpił po zmianie historii.

W decision_evidence.decisions[].hunker_offers i w wierszach HunkerDown
offer są identyfikatory żołnierza i zdolności, historia, ułamek HP,
premie, przyczyna, wynik i lista źródeł. Każdy wróg ma swój identyfikator,
ryzyko przed agregacją, klasyfikację (both, defense, dodge, bypass,
unknown) oraz informację, czy wniósł ryzyko. Osobne flagi oznaczają
obecność ataku omijającego obie premie i niepełne dane. Wpis limited
pozostawia nieustalone wartości puste. matches_choice porównuje ofertę
z wydanym rozkazem. Faktyczne nałożenie efektu i obserwowane później
ataki pozostają w oddzielnej sekcji hunker_down.

## Próby

Testy automatyczne korzystają z fragmentów kodu UnrealScript oraz atrap
natywnej historii, widoczności, ryzyka na polu, dostępnych akcji i odpowiedzi
gry. Przy 2/5 HP i ryzyku 30 strzał bezpośredni daje 44,2. Przy gwarancji
trafienia wynik spada do 1 i wygrywa własny strzał. Przy jednym strzelcu
i drugim źródle omijającym ochronę pozostaje 44,2. Dwa różne źródła
podatne na ochronę dają ryzyko 61,5. Nie dodajemy dwóch pełnych premii.

Do jednego testu zbiorczego Windows WOTC i gry po wszystkich zadaniach
zachować zapis przed turą z rannym żołnierzem w osłonie. Zanotować SHA
wybranej wersji, rewizję raportu, wyposażenie, HP i punkty akcji.

- Włączyć autoplay przy legalnym Hunker Down i konkurencyjnym rozkazie.
  Porównać w tekście i JSON źródła, ocenę i wybraną akcję. Przy kolejnym
  kontakcie sprawdzić dwa źródła, w tym atak obszarowy lub gwarantowany.
  Sama obecność granatu obok strzału nie dowodzi pełnego obejścia obrony.
- Przy naturalnym podpaleniu sprawdzić wynik 130 i zgaszenie po faktycznej
  aktywacji. Bez legalnej oferty nie powinien powstać wpis wyceny.
- Wczytać ten sam zapis z wyłączonym rejestrowaniem i porównać pierwszy
  rozkaz. Sprawdzić kontrolę gracza, zużycie AP i zwykłą turę AI.
  Nie używać kodów. Brak któregoś wariantu odnotować jako brak obserwacji.

Kompilacja Windows i rozgrywka dla tej zmiany pozostają do próby zbiorczej.
