# #568 · Odnowa przeciwnika w historii i między odczytami

## Archiwalne Gas Station

We wszystkich dziewięciu sesjach są następujące wzrosty HP między kolejnymi obserwacjami widocznego przeciwnika. Każdy dotyczy jednostki Faceless o maksimum 10 HP. Q to kolejność odczytów, a nie historia działania efektu.

| Sesja | Cel | Q | HP |
| --- | --- | --- | --- |
| S3 | 63506 | 1540 → 1603 | 7 → 9 |
| S9 | 63502 | 652 → 802 | 2 → 4 |
| S9 | 63507 | 1818 → 1825 | 7 → 9 |
| S9 | 63507 | 2009 → 2164 | 3 → 5 |
| S9 | 63506 | 2163 → 2384 | 4 → 6 |
| S9 | 63506 | 2518 → 2584 | 2 → 4 |

W S9 suma dodatnich różnic wynosi 10 HP. Brakuje bezpośredniego dowodu źródła i liczby zdarzeń w tych przedziałach. W szczególności nie używamy jako dowodu wcześniejszej prognozy regeneration_choice.

## Podstawa w SDK WOTC

X2Ability_Faceless.uc od 59 ustawia X2Effect_Regeneration z wartością leczenia i regułą początku tury. XComGameState_Effect.uc, InternalTickEffect od 129, tworzy kontekst i przekazuje zmieniony stan do gry. XComGameStateContext_TickEffect.uc od 98 przypisuje referencję do efektu. X2Effect_Regeneration.uc, RegenerationTicked i wizualizacja, rozdzielają wartość nominalną i różnicę między stanami celu. Zmiana HP jest pomiarem netto.

## Rejestrator v165

W pełnym trybie odczytu `RecordNativeDamageFrame` sprawdza istniejący kontekst TickEffect przed filtrem własnych ofiar. Wymaga poprzedniej klatki, zgodnego właściciela, strony i maksimum, żywej jednostki bez kontroli umysłu i dodatniej zmiany HP w granicach nominalnego leczenia. Pomija jednoczesny nowy wynik obrażeń. Pobiera konkretną instancję z delty historii, także przy wygaśnięciu efektu. Wymaga zgodności celu oraz identyfikatora źródła z danych zastosowania. Dopuszczone są eTeam_Alien i eTeam_TheLost.

Nowy `enemy_regeneration` zapisuje źródło zastosowania, cel, efekt, numer historii, nominalne HP oraz pary zmierzonych wartości HP i tarczy. Dowód mówi o zmianie netto podczas rozliczenia danej instancji. Nie potwierdza wszystkich pośrednich operacji w klatce. Bez wywoływania funkcji efektu, zmiany RNG, punktacji i rozkazów. Zapis korzysta z istniejącego limitu szczegółów. W trybie ograniczonej widoczności pozostają porównania dostępnych próbek.

## Analiza i ograniczenia

W `unattributed_damage` lista `enemy_hp_increases` zawiera wyłącznie zmiany między próbkami, które mogą obejmować okres bez widoczności. Oddzielna `enemy_regeneration_ticks` zawiera pomiary z historii efektów. Przedziały mogą obejmować te same zdarzenia. Raport nie sumuje obu list. Analizator wymaga ciągłego fragmentu od początku sesji w jednym pliku i odrzuca sprzeczne kopie. Brak zapisu nie wyklucza leczenia.

W porównaniu z `29dabfcf6e5d1b962c5d2b01e55c59877152a821` sprawdzono 9 sesji i 676 decyzji. Jedyne dodatki to dwie listy w S3 i S9 oraz sześć wierszy tekstu z tabeli. Brak przypisania efektu w tych archiwalnych sesjach.

Testy w `tests/test_regeneration_history.py` przechodzą przez tłumaczone metody rejestratora z atrapami SDK, odczyt ZIP, tekst i JSON. **Windows WOTC i gra · NOT RUN** do [próby zbiorczej](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8074535794). Przy rannej jednostce Faceless, która przetrwa do początku swojej tury, porównać sąsiednie HP i tarczę, numer efektu, źródło, wartość nominalną oraz różnice widocznych próbek. Sprawdzić również pełne zdrowie i brak użycia rezerwy obrażeń.
