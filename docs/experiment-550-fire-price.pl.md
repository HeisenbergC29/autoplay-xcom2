# Odmowa wyceny kolejności strzałów, #550

## Kontrola na źródłach v159

Po #548 wpis fire_order odróżnia niepełny zestaw wierszy od problemu
po kwalifikacji. W Gas Station (S9, v141) D15, D20 i D22 zatrzymały się
z oznaczeniem incomplete. Poniższe przypadki dotyczą następnego etapu
i pochodzą z kontrolowanych danych testowych.

W FireOrderTests na świeżej parze po prepare((70, 90, 80)) wywołujemy
d.Decide(o.a, action(1), 1, 90). W kontroli trzy wiersze z pierwszego
przeglądu przechodzą ponowny odczyt. Wybór zmienia się z 1/11/22 na
2/12/21. Dla każdej pojedynczej zmiany poniżej pozostaje 1/11/22.
Na v159 wszystkie te zmiany dają entry=complete i gate=unpriced.

| Pojedyncza zmiana | Wywołania GetDamagePreview dla żołnierzy 1 i 2 |
| --- | --- |
| Podgląd 3–6 przy oczekiwanym 3–5 | 2 i 1 |
| Darmowy koszt lub koszt 3 przy dwóch AP, osobno | 0 i 1 |
| Shredder lub DeathFromAbove, osobno | 0 i 1 |
| Broń w plecaku lub przypisana drugiemu żołnierzowi, osobno | 0 i 1 |
| Odporność pierwszego celu | 1 i 0 |
| Niespójna szansa trafienia 150 | 1 i 1 |
| Stan ofert z H6 przy decyzji H7 | 0 i 0 |

Po nieaktualnym odczycie nie zostają żadne oferty drugiego przeglądu.
W pozostałych przypadkach są trzy. Każda próba dotarła raz do atrapy
wysłania rozkazu. Te pomiary nie określają wyniku misji.

## Źródła SDK WOTC

- X2TacticalGameRuleset.GetGameRulesCache_Unit i X2GameRuleset.AvailableAction
  określają właściciela, aktualność i dostępność ofert.
- XComGameState_Ability.GetSourceWeapon, GetShotBreakdown i GetDamagePreview
  wiążą broń i podglądy z konkretną zdolnością oraz celem.
- X2AbilityCost_ActionPoints.CanAfford, GetPointCost i ApplyCost odróżniają
  wymóg odpowiedniej liczby i rodzaju AP od zużycia po wykonaniu akcji.
  Odmowa wyceny strzału kończącego turę nie rozstrzyga, czy gracz może
  wykonać zwykłą akcję.

## Reguła v160

Obowiązują te same warunki i kolejność odczytów. W czasie ponownego
przeglądu zapamiętujemy pierwszą odmowę. Strzał bez wyceny pozostaje
wśród zaobserwowanych ofert, więc drugi strzelec nie uzyska z tego powodu
pozornej wyłączności na cel. Usunięcie niepełnego zestawu usuwa wszystkie
oferty i plany. Zostaje wyłącznie krótki opis pierwszej blokady.
Nowy przegląd zeruje opis. Ponowne porównanie bez nowego skanowania
nie korzysta z poprzedniego wyniku porównania.

Przy gate=unpriced istniejący odroczony wpis fire_order może zawierać
jeden dodatkowy element price_stop. Składa się z etapu, przyczyny i ID
żołnierza, zdolności, źródła broni i celu, oddzielonych ukośnikami.
Zero oznacza brak ustalonego ID. Identyfikator broni pochodzi z referencji
zdolności. Sam w sobie nie potwierdza, że żołnierz ma tę broń na wyposażeniu.

| Etap | Co sprawdzono |
| --- | --- |
| scan | Aktualność historii, gracza, jednostek i ofert, cele, ograniczenia i warunki aktywacji. |
| shot | Pierwsza rozpoznana przeszkoda w wycenie konkretnej oferty. |
| pair | Aktualność porównania, kompletność powiązań, ryzyko lub obliczenie wariantów. |
| reply | Potwierdzenie otwarcia w historii, wycena odpowiedzi lub aktualność po wycenie. |
| match | Wiersza z pierwszego przeglądu nie udało się potwierdzić po wycenie. ID dotyczą tego pierwotnego wiersza. |

W próbach z tabeli powyżej podgląd obrażeń daje damage_preview. Darmowy
koszt daje free_cost, a nieudana projekcja typu i liczby AP daje
ap_projection. Shredder zatrzymuje sprawdzenie efektów (effects),
DeathFromAbove założenie o zakończeniu akcji (action_perk). Plecak daje
weapon_slot, inny właściciel weapon_owner, odporność immunity, wynik 150
hit_preview, a H6 zamiast H7 daje cache_history. Kategoria może obejmować
kilka umiejętności. Nie przypisujemy nazwy umiejętności na podstawie
samego kodu odmowy.

Przykład shot/immunity/1/11/31/21 oznacza, że dla zdolności 11 jednostki
1 z referencją broni 31 napotkano odporność celu 21. Zwykła akcja tej
jednostki nadal może trafić do rozpatrzenia wobec celu 22. Przy odmowie
na etapie odczytu, np. scan/cache_history/1/0/0/0, nie znamy jeszcze
tożsamości bieżącej oferty. Próba odpowiedzi bez potwierdzonego
kontekstu dostaje reply/context, a nieudana wycena po zweryfikowaniu
kontekstu może dać reply/price albo bardziej szczegółową przyczynę
z etapów scan lub shot.

W JSON pole decision_evidence.decisions[].fire_order.price_stop jest
opcjonalne. Raport tekstowy pokazuje etap, przyczynę i identyfikatory
obok wcześniejszych danych o kwalifikacji. Odczyt obowiązuje od v160
dla jednoznacznego wpisu właściwego gracza i historii. Odpowiedź gry
i przypisany wynik nadal są osobnymi obserwacjami. Niepewny odczyt
nie pozwala wnioskować o braku legalnego celu. Zachowano budżet kolejki.
Brak wpisu w archiwum nie ustala przyczyny.

## Kontrole i scenariusz do zbiorczego testu Windows WOTC

Testy test_shot_offers oraz test_fire_order_v138 wykonują logikę
planowania, fragmenty kontrolera, zapis odroczony i oba warianty raportu.
Stan gry, odpowiedzi natywne i podglądy są kontrolowane. Weryfikujemy
też pierwszą przyczynę przy kilku blokadach, czyszczenie stanu, brak
drugiego rozkazu, świeżą odpowiedź i zgodność przy wyłączonym rejestrowaniu.

1. Na wyznaczonym wspólnym SHA, w misji bez kodów, zebrać przykład
   dwóch żołnierzy z AP, dwóch widocznych wrogów i trzech zwykłych
   powiązań. Porównać obie kolejności, wybraną akcję i jej wynik.
2. Przy wycenie blokowanej przez wyposażenie lub umiejętność sprawdzić
   w raporcie źródło broni, użytkownika, zdolność i cel. Zestawić
   przyczynę z wyposażeniem i kosztami AP. Nie wymuszać stanu gry
   dla wywołania niespójnego podglądu ani nieaktualnych danych.
3. Po pierwszym rozkazie zweryfikować nową historię, stan celu i oferty
   partnera. Odróżnić brak potwierdzonego kontekstu od nowej wyceny.
   Sprawdzić również pauzę, OFF i przejście do tury przeciwnika.
   Po zmianie sytuacji poprzednia odmowa nie powinna wracać bez nowego
   potwierdzenia.
