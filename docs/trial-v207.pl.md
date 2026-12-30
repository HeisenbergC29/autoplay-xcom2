# Autoplay XCOM 2 · próba zbiorcza v207

**Odbiór wymaga siedmiu zwycięstw na Dowódcy w jednym przejściu Blast from the Past, dodatniego wyniku każdego etapu i sumy co najmniej 80 000 punktów.** Użyj tego samego buildu od Gas Station do Dam. Poprzednie wyniki i wczytane warianty zachowaj oddzielnie. [Indeks etapów](blast-from-the-past-coverage.pl.md) opisuje cele oraz możliwe składy.

## Jeden build na całą próbę

Pierwsza paczka `5ceee5a` przerwała kompilację na analizie amunicji Tracer. Po poprawce [#664](https://github.com/HeisenbergC29/autoplay-xcom2/issues/664) rozpakuj nowe źródła do osobnego katalogu. Zachowaj nowy log także w razie kolejnego błędu. Numer raportu pozostał ten sam.

1. Użyj ZIP źródeł przypiętego w [#4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4). Zamknij grę. Po rozpakowaniu otwórz PowerShell w katalogu zawierającym `tools` i `AutoplayXCom2`.
2. Wstaw swoją ścieżkę do SDK WOTC. Dodaj `-BuildBase`, jeżeli brakuje bazowych pakietów SDK.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\build.ps1 -SdkPath 'D:\SteamLibrary\steamapps\common\XCOM 2 War of the Chosen SDK'
```

3. Zachowaj `.build\mod-make.log`. Po udanej kompilacji zainstaluj świeży `dist\AutoplayXCom2.zip` zgodnie z [instrukcją](../AutoplayXCom2/INSTALL.pl.md). Katalog `release` zawiera starszą paczkę.
4. Uruchom WOTC z oficjalnymi dodatkami i jedną kopią moda. Po F8 sprawdź w `Launch.log` wpis `revision=mission-report-v207`. Używaj tej samej wersji we wszystkich misjach próby.

## Przebieg próby

Zachowaj losowy układ mapy. Nie ustawiaj żołnierzy kodami. Autoplay ma korzystać z legalnych akcji kontrolowanych przez gracza postaci. Przejęcie postaci przez wroga powinno wyłączyć ją z rozkazów aż do potwierdzonego odzyskania kontroli. Patrole i inne oddziały AI wykonują własne ruchy.

1. Włącz F8. Dla każdej grupy zapisz, ilu żołnierzy mogło uczestniczyć w otwarciu, ilu faktycznie uczestniczyło i co przeszkodziło pozostałym. Rozróżnij przygotowanie, uzbrojenie reakcji, oddanie strzału i trafienie.
2. Przy braku presji sprawdź, czy zamiast samotnego wejścia w kontakt drużyna mogła się przegrupować i kryć to samo podejście. W walce oceń dostępne akcje każdego ocalałego. Samo wykorzystanie wszystkich AP nie świadczy o korzyści.
3. **Zatrzymanie Autoplay w trakcie misji oznacza przegraną próby.** Zostaw stan bez zmian. Nie wznawiaj F8, nie ustawiaj warty i nie kończ tury za automat. Zanotuj turę, komunikat i zbierz raport. Jedynym wyjątkiem pozwalającym na interwencję jest wyraźna pętla. Wtedy przerwij ją i opisz, jakie czynności powtarzały się bez postępu. Późniejsze zdarzenia służą wyłącznie do diagnozy. Zwykłe zakończenie misji przez grę nie jest takim zatrzymaniem.
4. Dla każdego poniższego przypadku wybierz **zgodne**, **błąd**, **brak okazji** albo **brak danych**. Tylko pierwsza kategoria potwierdza zachowanie. Kolejność spotkań, pola i numery decyzji mogą się zmieniać.

## Co ocenić

[Opis dziewięciu zmian](experiment-662-mission-survival.pl.md) wskazuje obserwacje z poprzedniej próby i przyjęte progi.

| Zakres | Obserwacja w jednej próbie |
|---|---|
| 1. Ratunek | Od pierwszej tury zanotuj zapas, odległość ratowników, tempo strat, osłonę i pierwsze potwierdzenie ratunku. Zestaw zakończenie przez eliminację wrogów z licznikiem gry. |
| 2. Cywile | Porównaj `available`, `eligible`, `unknown_pairs` i faktyczne kręgi. Przy małym zapasie sprawdź liczbę prób i zmianę prowadzącego. |
| 3. Zatrzymanie | Przy odmowie zapisz numer tury, stan przed ingerencją i ewentualny legalny krótszy ruch. Sprawdź `no_plan_move_scan`, `sweep_stop_alternative` i powtórki. |
| 4. Pole rażenia | Zapisz wszystkie zagrożone postacie, moment śmierci sprawcy, legalne wyjścia, zniknięcie efektu i rzeczywisty wynik. |
| 5. Leczenie | Zestaw ostatni ładunek, HP, truciznę, krwawienie i bezpośrednie zagrożenia. |
| 6. Przeżycie | Przy Aid porównaj osłonę i celność, przy regeneracji i walce wręcz szansę dobicia, AP oraz bezpieczeństwo odwrotu. |
| 7. Wejście | Porównaj zasięg wzajemnej pomocy, przygotowanie zasadzki, okna, drzwi, drugą grupę po zrzuceniu ukrycia oraz presję czasu. |
| 8. Wyposażenie | Zestaw `shot_gate`, `shot_pierce`, `shot_shred`, sprzęt i efekty z wynikiem. Zanotuj realne pominięte możliwości, w tym Grapple i Run and Gun. |
| 9. Długi zapis | Porównaj ostatnią decyzję, rozkaz, wynik, zmiany HP, status celu i ekran końcowy. Zachowaj też porażki i raport z informacją o limicie. |

## Karta wyniku

| Etap | Wynik misji | Punkty etapu | Suma z gry | Straty, uratowani, interwencje |
|---|---|---:|---:|---|
| 1. Gas Station | — | — | — | — |
| 2. Cemetery | — | — | — | — |
| 3. Terror Bar | — | — | — | — |
| 4. Trainyard | — | — | — | — |
| 5. Police Station | — | — | — | — |
| 6. Farm | — | — | — | — |
| 7. Dam | — | — | — | — |

## Zapis raportu

Zabezpiecz każdy zakończony fragment próby, zanim gra obróci logi. Po zamknięciu gry w PowerShell w katalogu `XComGame\Mods\AutoplayXCom2\Diagnostics` uruchom poniższe polecenie, jeśli chcesz zebrać tylko bieżący log i usunąć go po weryfikacji ZIP.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Collect-MissionRecording.ps1 -RemoveLaunchLog
```

Ten wariant domyślnie pomija kopie zapasowe. Jeśli brakuje wcześniejszej sesji po ponownym uruchomieniu gry, użyj zwykłego zbierania bez przełącznika. Pozostawi ono pliki na miejscu. Jeden log może zawierać kilka bitew. Przełącznik nie usuwa zapisów gry.

Zachowaj archiwa w `Dokumenty\AutoplayXCom2-Reports` oraz `.build\mod-make.log`. Przekaż komplet po próbie wraz z wynikami, ewentualnym zatrzymaniem i opisem przerwanej pętli, jeśli wystąpiła.
