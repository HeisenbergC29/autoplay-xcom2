# Autoplay XCOM 2 · próba zbiorcza v192

**Cel to siedem zwycięstw i co najmniej 80 000 punktów łącznie w tej samej próbie pierwszej operacji Legacy, Blast from the Past, na Dowódcy.** Dla każdego etapu zapisz wynik misji i sumę operacji z gry. Osobno sprawdzamy dodatni wynik każdego zwycięstwa. Zachowaj też porażkę lub przerwanie. Wynik nieznany pozostaje nieznany. [Indeks etapów](blast-from-the-past-coverage.pl.md) opisuje cele oraz możliwe składy.

## Jeden build na całą próbę

1. Użyj ZIP źródeł przypiętego w [#4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4). Zamknij grę. Po rozpakowaniu otwórz PowerShell w katalogu zawierającym `tools` i `AutoplayXCom2`.
2. Wstaw swoją ścieżkę do SDK WOTC. Dodaj `-BuildBase`, jeżeli brakuje bazowych pakietów SDK.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\build.ps1 -SdkPath 'D:\SteamLibrary\steamapps\common\XCOM 2 War of the Chosen SDK'
```

3. Zachowaj `.build\mod-make.log`. Po udanej kompilacji zainstaluj świeży `dist\AutoplayXCom2.zip` zgodnie z [instrukcją](../AutoplayXCom2/INSTALL.pl.md). Katalog `release` zawiera starszą paczkę.
4. Uruchom WOTC z oficjalnymi dodatkami i jedną kopią moda. Po F8 sprawdź w `Launch.log` wpis `revision=mission-report-v192`. Używaj tej samej wersji we wszystkich misjach próby.

## Co sprawdzić

Kolejność spotkań, pola, grupy, wyposażenie i warunki ostrzału mogą się zmienić. Porównuj stan przed decyzją, legalne możliwości i rzeczywiste następstwa. Oznacz brak okazji, gdy sytuacja nie wystąpi. Nie odtwarzaj na siłę pozycji z raportu. Wyłącz kody podczas całej próby punktowej. Zaznacz każdą interwencję ręczną, pauzę i wczytanie stanu.

| Moment | Dane i kryterium |
| --- | --- |
| Przed ujawnieniem i po nim | Rola każdego żołnierza, koszt ruchu, dostępność karabinu i pistoletu, uwolnienie oraz granat. Gdy tylko jeden strzelec ma kilka celów, po pierwszym strzale kolejna decyzja uwzględnia wynik. |
| Walka z zagrożeniem na różnych piętrach | Odczytać wszystkie przesłanki priorytetu, wycenę odwrotu, zasięg ciosów, podparcie i zagrożenie wybuchem. Zachować pierwszą przyczynę braku wyceny. |
| Kolejna grupa | Porównać `second_contact` z `red_alert_change` i `red_alert_evidence`. Wartość 1 przy `sight_or_approach` oznacza możliwość podejścia, 2 bezpośrednią geometrię. Związek czasowy nie dowodzi przyczyny. Pilna ewakuacja, cel lub cywile mają pierwszeństwo. |
| Zasadzka bez ukrycia | Porównać `contact_snapshot`, `routine_overwatch_position`, `repeat_overwatch` i `routine_overwatch_window`. Sprawdzić wspólne i samotne linie przed i po ruchu oraz osobne wyniki rezerw. Wpis `unused` mówi o braku potwierdzonego strzału. Przyczyna wewnątrz silnika może pozostać niedostępna. |
| Ranny pod ostrzałem | Przy dostępnej pomocy porównać `pair_opening`, utratę linii, `escape_premium`, ryzyko w drodze i widoczność po dojściu. Po ruchu potwierdzić koszt AP i aktualne legalne opcje. |
| Przejęcie, obrażenia i regeneracja | Przy Mindspin sprawdzić właściciela, przyciągnięcie, Bind i koszt ratunku. Zestawić `impact_delta`, `terrain_event`, `terrain_destroyed`, `fall_origin` oraz `move_actor`. Raport przypisuje bezpośrednie referencje osobno od kandydatów. Jeden przyrost i odpowiadający mu efekt liczą się raz. |
| Misje z cywilami i późniejsze etapy | Sprawdzić ratunek, termin, tarczę i skutki uboczne. Przy Psi Bomb, stabilizacji, leczeniu i Revival Protocol porównać faktyczny stan pacjenta i zachowaną możliwość działania. Dodatkowe przypadki broni i umiejętności opisano w [poprzedniej liście](trial-v182.pl.md#umiejętności-i-bezpieczeństwo). |

Autoplay wydaje tylko legalne rozkazy postaciom kontrolowanym przez gracza. AI wroga wybiera swoje akcje. Obserwacja wariantów ruchu nie zapewnia widoczności ani prawa do strzału. Przy odrzuceniu rozkazu zapisz numer decyzji, wykonawcę i akcję.

## Zapis raportu

Po każdej misji zabezpiecz logi przed nadpisaniem. W katalogu `XComGame\Mods\AutoplayXCom2\Diagnostics` uruchom polecenie poniżej.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Collect-MissionRecording.ps1
```

Zachowaj archiwa z `Dokumenty\AutoplayXCom2-Reports` oraz log budowania. Możesz przekazać komplet razem po próbie. W każdym etapie podaj wynik, straty, liczbę uratowanych cywilów, jeśli dotyczy, i wynik łączny pokazany przez grę. Jedna kopia starszej sesji nie jest kolejną rozegraną misją.
