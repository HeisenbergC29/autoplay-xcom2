# Autoplay XCOM 2 · próba zbiorcza v206

**Odbiór wymaga siedmiu zwycięstw na Dowódcy w jednym przejściu Blast from the Past, dodatniego wyniku każdego etapu i sumy co najmniej 80 000 punktów.** Użyj tego samego buildu od Gas Station do Dam. Poprzednie wyniki i wczytane warianty zachowaj oddzielnie. [Indeks etapów](blast-from-the-past-coverage.pl.md) opisuje cele oraz możliwe składy.

## Jeden build na całą próbę

1. Użyj ZIP źródeł przypiętego w [#4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4). Zamknij grę. Po rozpakowaniu otwórz PowerShell w katalogu zawierającym `tools` i `AutoplayXCom2`.
2. Wstaw swoją ścieżkę do SDK WOTC. Dodaj `-BuildBase`, jeżeli brakuje bazowych pakietów SDK.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\build.ps1 -SdkPath 'D:\SteamLibrary\steamapps\common\XCOM 2 War of the Chosen SDK'
```

3. Zachowaj `.build\mod-make.log`. Po udanej kompilacji zainstaluj świeży `dist\AutoplayXCom2.zip` zgodnie z [instrukcją](../AutoplayXCom2/INSTALL.pl.md). Katalog `release` zawiera starszą paczkę.
4. Uruchom WOTC z oficjalnymi dodatkami i jedną kopią moda. Po F8 sprawdź w `Launch.log` wpis `revision=mission-report-v206`. Używaj tej samej wersji we wszystkich misjach próby.

## Przebieg próby

Zachowaj losowy układ mapy. Nie ustawiaj żołnierzy kodami. Autoplay ma korzystać z legalnych akcji kontrolowanych przez gracza postaci. Przejęcie postaci przez wroga powinno wyłączyć ją z rozkazów aż do potwierdzonego odzyskania kontroli. Patrole i inne oddziały AI wykonują własne ruchy.

1. Włącz F8. Dla każdej grupy zapisz, ilu żołnierzy mogło uczestniczyć w otwarciu, ilu faktycznie uczestniczyło i co przeszkodziło pozostałym. Rozróżnij przygotowanie, uzbrojenie reakcji, oddanie strzału i trafienie.
2. Przy braku presji sprawdź, czy zamiast samotnego wejścia w kontakt drużyna mogła się przegrupować i kryć to samo podejście. W walce oceń dostępne akcje każdego ocalałego. Samo wykorzystanie wszystkich AP nie świadczy o korzyści.
3. Jeżeli automat się zatrzyma, zanotuj turę i stan przed interwencją. Zachowaj też porażkę. Oznacz ręczne akcje, wznowienia, zmiany wyposażenia i wczytanie stanu. Po interwencji dalsza gra dostarcza danych diagnostycznych, ale nie potwierdza samodzielnego przejścia.
4. Dla każdego poniższego przypadku wybierz **zgodne**, **błąd**, **brak okazji** albo **brak danych**. Tylko pierwsza kategoria potwierdza zachowanie. Kolejność spotkań, pola i numery decyzji mogą się zmieniać.

## Priorytety v206

[Opis ośmiu zmian #657](experiment-657-squad-survival.pl.md) podaje progi, przesłanki i ograniczenia. Do oceny użyj bieżących pól, grup i postaci.

| Sytuacja | Co porównać |
|---|---|
| Pazury | Zestaw `raw_cone`, tarczę, pancerz, rodzaj trafienia, stratę HP i niezależne zniszczenia terenu. |
| Zwarcie i odwrót | Sprawdź odległość od wsparcia po ataku. Przy śmiertelnym zagrożeniu przejrzyj `cone_retreat`, `first_veto`, `alternate_probes`, AP, drogę i koniec ruchu. |
| Przeszukanie | Po odmowie sprawdź krótkie obejście, asekurację, nową informację i ewentualny powrót do tego samego stanu. |
| Utrata ostatniej pary | Zestaw `pull_geometry`, `origin_pair_cost`, `end_pair_cost`, możliwy ratunek, granaty przejętych postaci i rzeczywisty ruch wroga po alarmie. |
| Kontakt | Przy `contact_choice` porównaj pozostałe budżety, konkurencyjnego prowadzącego, krótszą drogę i możliwość ostrzału z warty. |
| Wspólny cel | Po każdym wyniku sprawdź pozostałe AP, szansę dobicia, regenerację i legalny strzał pomocnika. |
| Aid i granaty | Porównaj `gun_value` i `kit_value`, jeśli wystąpiły. Sprawdź osłonę celu granatu, dostępne późniejsze strzały i ryzyko dla sojusznika. |
| Raport | Zestaw rozkazy, panikę, przejęcia, `impact_totals`, powiązania eksplozji, unikalne zdarzenia punktowe i końcowy ekran. |

## Kontrole wejścia z v205

[Opis ośmiu zmian #655](experiment-655-squad-entry.pl.md) podaje warunki i ograniczenia. Zapisuj tylko przypadki, które wystąpiły w tej próbie.

| Sytuacja | Co porównać |
|---|---|
| Cała droga | Zestaw `entry_groups`, `exposed_groups`, `team_fronts`, `partial` i obserwatorów z alarmami. Sprawdź kontakt po drodze, po utracie ukrycia i przy zielonym końcu trasy. |
| Wsparcie | Po cichym ruchu, zmianie zwiadowcy lub tury sprawdź ponowny wybór warty i jej rzeczywisty wynik. |
| Pierwsza akcja | Przy kilku grupach sprawdź innego prowadzącego, krótszą trasę, stanowisko snajpera i `formation_hold`. Zwróć uwagę na powtarzanie tur bez postępu. |
| Rozstawienie | Oceń wspólny ostrzał i pomoc, skupienie przy wybuchu, utratę ukrycia przez okno lub drzwi i różnicę między trasą przewidywaną a rzeczywistą. |
| Cios na piętrze | W `cone_retreat` porównaj `chain_only`, koszt ruchu, osłonę i zasięg z rzeczywistym ciosem, zniszczeniem podłogi, upadkiem oraz eksplozjami. |
| Regeneracja | Zestaw stan ran, kolbę, faktycznie pozostałe AP, dostępnych strzelców i dodatkowe leczenie do kolejnej tury. |
| Kontrola | Sprawdź dostępność ratownika, `pull_geometry`, `isolation_relief` i rzeczywisty ruch wroga. Przejęty żołnierz ma pozostawać chroniony. |
| Raport | Zestaw rozkazy, wyniki, końcowe HP, miejsce wybuchu i zmiany punktów. Oddziel nieustalone przyczyny od trafień z potwierdzonym źródłem. |

## Kontrole wcześniejszych funkcji

| Co sprawdzić w grze | Warunek i dowód w raporcie |
|---|---|
| [Zbiórka](experiment-634-regroup.pl.md) | Po odrzuceniu dalekiej trasy porównać legalny objazd, osłonę i odstęp od reszty. Sprawdzić `squad_stretch`, `formation=rally` oraz faktyczny ruch. Ślepy zaułek może uzasadniać zatrzymanie. |
| [Druga grupa](experiment-636-squad-exposure.pl.md) | Porównać `fixed_fronts`, `team_fronts`, `adds_front` oraz faktyczne alarmy na całym odcinku do następnej tury. Drugi obserwator tej samej grupy nie jest drugim patrolem. Osobno zaznaczyć pilny ratunek, termin lub ewakuację. |
| [Ciosy i odwrót](experiment-638-impact-refusal.pl.md) | Porównać pazury i atak z innego źródła, wysokość, utratę przytomności oraz pozostanie przy strzale. Przy braku wyceny odczytać pierwszą przyczynę i obiekt odmowy. |
| [Granat i kontrola](experiment-640-area-links.pl.md) | Porównać `best_impact`, `best_targets`, `best_links` z wykonanym rzutem. Sprawdzić HP, pancerz, tarczę i bezpieczeństwo cywila. Uwolnienie i dostępne AP potwierdzić dopiero po wyniku. |
| [Zasadzka i kolejność](experiment-642-squad-participation.pl.md) | Policzyć wspólne linie do tego samego pola. Po zablokowaniu pierwszej drogi sprawdzić kolejnych członków zespołu. Zestawić strzelca z jedynym celem ze strzelcem mającym wybór. Po pierwszym strzale użyć nowych danych. |
| [Sprzęt i leczenie](experiment-644-shred-medicine.pl.md) | Rozdzielić HP i zniszczenie pancerza po trafieniu, obrażenia kolby przy pudle oraz kontrę w zwarciu. Porównać `shot_shred`, `shot_surviving_shred`, pozostałe leczenia i ryzyko odroczenia pomocy. |
| [Droga i patrol](experiment-646-patrol-trace.pl.md) | `tile_contact` to wariant. `movement_review` w JSON wiąże go z rozkazem. Sprawdzić `plan`, `context`, `recorded_positions`, `committed` i `alerts`. Historia może zawierać tylko koniec, szczególnie przy przerwaniu ruchu. Brak zapisu alarmu nie dowodzi bezpieczeństwa. |
| [Wyniki i HP](experiment-647-evidence-window.pl.md) | Dopasować wynik tylko raz. Osobno opisać reakcje, akcje ręczne i zdarzenia automatyczne. Porównać zmiany HP po czasie historii, także przy końcu misji. Zmiana netto może obejmować kilka znanych zdarzeń. |
| [Ukrycie i drzwi](experiment-632-quiet-doors.pl.md) | Sprawdzić ciche obejście szyby, podejście do drzwi, legalne otwarcie lub zamknięcie i ponowną ocenę widoczności. Przed atakiem sprawdzić zwykłe pole widzenia wszystkich, którzy stracą ukrycie, w tym sojuszników bez AP. Porównać z rzeczywistymi aktywacjami. |

W `tile_contact` wartość 2 oznacza wykrycie według dostępnych danych na wejściu, 1 oznacza możliwy kontakt, 0 oznacza brak znanego zagrożenia w badanych wariantach, a −1 oznacza niepewność. `crossing` dotyczy drogi, `landing` końca ruchu. `ordinary_sight_groups` uwzględnia zwykły zasięg widzenia po utracie ukrycia. Obliczenia nie przewidują pewnego losowania AI.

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

Po każdej misji zabezpiecz logi przed nadpisaniem. W katalogu `XComGame\Mods\AutoplayXCom2\Diagnostics` uruchom polecenie poniżej.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Collect-MissionRecording.ps1
```

Zachowaj archiwa z `Dokumenty\AutoplayXCom2-Reports` oraz log budowania. Możesz przekazać komplet razem po próbie. W każdym etapie podaj wynik, straty, liczbę uratowanych cywilów, jeśli dotyczy, i wynik łączny pokazany przez grę. Jedna kopia starszej sesji nie jest kolejną rozegraną misją.
