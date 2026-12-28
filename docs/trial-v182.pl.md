# Autoplay XCOM 2 · próba zbiorcza v182

Do zbudowania użyj commitu wskazanego przez LEAD w [#4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4). Obowiązuje jedna rewizja dla całej próby. To etap weryfikacji [planu po v141](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1#issuecomment-8069073826). Mod nie ma jeszcze potwierdzonego wyniku tej próby.

## Budowanie

1. Rozpakuj ZIP źródeł. Otwórz PowerShell w katalogu zawierającym `tools` i `AutoplayXCom2`.
2. Wstaw własną ścieżkę do SDK WOTC. Gdy w SDK nie ma jeszcze zbudowanych pakietów bazowych, dopisz `-BuildBase`. Zamknij grę na czas instalowania aktualizacji.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\build.ps1 -SdkPath 'D:\SteamLibrary\steamapps\common\XCOM 2 War of the Chosen SDK'
```

3. Zachowaj `.build\mod-make.log`. W przypadku błędu dołącz go razem z pierwszym komunikatem kompilatora. Po powodzeniu zainstaluj świeży `dist\AutoplayXCom2.zip` zgodnie z [instrukcją](../AutoplayXCom2/INSTALL.pl.md). Archiwum w katalogu `release` pochodzi ze starszej wersji.
4. Uruchom WOTC z oficjalnymi dodatkami i jedną kopią moda. Na osobnym zapisie sprawdź po F8 wpis `revision=mission-report-v182` w `Launch.log`. Inna rewizja oznacza, że gra wczytała inny pakiet.

## Wspólna próba

Priorytetem są Gas Station i Trainyard na Dowódcy. Wykorzystaj dostępne zapisy dodatkowych misji do sytuacji, których tam nie było. Oznacz brak okazji, gdy zdarzenie nie wystąpi. Nie trzeba powtarzać prób każdej pośredniej wersji. Podczas autoplaya kody muszą być wyłączone. Jeśli wcześniej ręcznie ustawiano oddział, zanotuj moment wyłączenia nielimitowanych AP i ukrycia oraz pierwszą pełną turę po wyłączeniu.

| Punkt planu | Sytuacja i co porównać w jednej wersji |
| --- | --- |
| 1–3 | [Powiązania funkcji](experiment-504-effect-bindings.pl.md). Trainyard po stabilizacji nieprzytomnego pacjenta i przy braku pacjenta. Odczytać `revival_fn`, `revival_cdo`, `revival_default`, przyczynę kwalifikacji, AP, ładunek, stan przed i po oraz zagrożenie Psi Bomb. Gas Station przy nieuszkodzonym i rannym Faceless. Sprawdzić `regeneration_choice`, `tick_fn`, `tick_cdo`, `tick_default`, przyczynę odrzucenia i faktyczne HP na początku tury. Pola domyślne pojawiają się przy rozbieżności. Przyczyna rozbieżności z v125 i v141 pozostaje do rozstrzygnięcia. Samo podobieństwo nazwy funkcji nie znosi odmowy. |
| 4 | Zwykły strzał przy granicy dobicia przez draśnięcie. Osobno cel z tarczą oraz broń z obrażeniami przy pudle. Porównać szanse, skutki i wynik dla zwycięzcy i alternatywy. |
| 5–7 | Dwóch Faceless, walka na piętrze i osłona, możliwy Pull i Bind, ostatni żołnierz i dostępny ratownik. Porównać strzał z miejsca, odwrót, Aid, Hunker i realną możliwość strzału po pomocy. |
| 8 | Police Station przy braku zapasu strat cywilów. Porównać ratunek, usunięcie zagrożenia i koszt czekania. Terror Bar przy szansie zwycięstwa przez ostatnią eliminację. |
| 9–10 | Dwóch strzelców z jednym wspólnym celem i alternatywą. Sprawdzić nowe planowanie po pierwszym rozstrzygnięciu. Przy braku kontaktu śledzić kolejne tury Sweep i Overwatch, obejście oraz wsparcie partnera. |
| 11 | Atak w dwóch celach, utrata tarczy, stabilizacja, leczenie, odnowienie, zmiana maksymalnych HP i przejęcie kontroli. Każdy skutek ma mieć właściwą historię. Nierozpoznane źródło powinno pozostać nieustalone. |
| 12 | Porównać aktualne statystyki, poziom trudności, ulepszenia TLE, amunicję, PCS, aktywne efekty i broń przeciwnika z HUD. Sprawdzić wpływ pazurów oraz utraty kontroli na ocenę celu. |
| 13 | Zestawienie poniżej. Najważniejsze są brak obcych rozkazów, ponowna ocena po wyniku i prawidłowe źródła obrażeń. |

### Umiejętności i bezpieczeństwo

- [ChainShot](experiment-584-chain-shot.pl.md), [Suppression](experiment-586-suppression.pl.md) i [Demolition](experiment-588-demolition.pl.md). Sprawdzić amunicję, drugie trafienie warunkowe, rezerwę, zniszczalną osłonę i odmowę przy zagrożeniu cywila.
- [RunAndGun](experiment-590-run-and-gun.pl.md) i [Grapple](experiment-592-grapple.pl.md). Sprawdzić specjalny punkt lub pole lądowania oraz następną decyzję bez z góry wysłanej kolejki.
- [Insanity](experiment-594-insanity.pl.md) i [KillZone](experiment-596-kill-zone.pl.md). Porównać warunki Schism, zmianę strony, rezerwę i rzeczywiste reakcje silnika. Tura wroga pozostaje pod kontrolą gry.
- [Broń ciężka](experiment-598-heavy-weapons.pl.md) i [drzwi](experiment-600-open-door.pl.md). Porównać HUD, obszar, efekt Salvo, możliwość otwarcia zwykłych drzwi na trasie i ponowne rozpoznanie po interakcji.
- [Uprawnienia i granaty](experiment-602-order-guard.pl.md). Sprawdzić odrębne identyfikatory żołnierza, wyrzutni i granatu, najlepiej przy dwóch identycznych granatach. Przy przejęciu i odzyskaniu jednostki sprawdzić, kto wydał rozkaz. Jeśli wystąpi `player_order_rejected`, zapisać numer decyzji, akcję, punkty i następną próbę.

## Zbieranie wyników

Po misji, zanim gra zastąpi logi, otwórz PowerShell w katalogu `XComGame\Mods\AutoplayXCom2\Diagnostics` i wykonaj poniższe polecenie.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Collect-MissionRecording.ps1
```

Zachowaj wygenerowany ZIP z katalogu `Dokumenty\AutoplayXCom2-Reports`, log budowania i informację o wyniku, stratach, trudności, punktach misji i sumie operacji. Dołącz momenty ręcznych działań i ewentualnego zatrzymania. Jeden ZIP może zawierać kopie starszych sesji. Podstawą oceny tej próby są sesje v182. Zwycięstwo z dodatnią punktacją misji i cel siedmiu zwycięstw oraz 80 000 punktów w jednej operacji oceniamy na podstawie rzeczywistej gry.
