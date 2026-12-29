# Oceń dodatkowe grupy po odsłonięciu całego oddziału

[Plan po v182](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1#issuecomment-8166672393), [wynik](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8166662686). Zadanie [#630](https://github.com/HeisenbergC29/autoplay-xcom2/issues/630).

Po uwadze właściciela. Żołnierz bezpieczny podczas skrytego ruchu może stać w zwykłym zasięgu wzroku innej grupy. Porównać sytuację przed i po możliwej utracie ukrycia na polu docelowym i przed otwarciem zasadzki. Sprawdzić regułę wybranej zdolności, zachowanie indywidualnego ukrycia, cały oddział także bez AP i grupy już zaangażowane. Oddzielić grupę atakowaną od dodatkowych. Preferować bezpieczniejszą legalną pozycję, gdy można poprawić otwarcie bez utraty możliwości ostrzału i bez naruszania priorytetów misji. Nie ryzykować dodatkowej aktywacji samym przygotowaniem. Bez wymuszania opóźnień w nieskończoność.

## Próba zbiorcza

W próbie zbiorczej porównać zasięg wykrywania i zwykłą widoczność drugiego patrolu. Sprawdzić gotowość, wybór i wynik po otwarciu, w tym przypadek obserwatora widzącego jedynie skrzydłowego. Zachować ślad sytuacji bez legalnej korekty.

## Zakres zmian

Mapa pól zapisuje `ordinary_sight_groups` osobno od bezpośredniego wykrycia i prognozy ruchu. Podczas skrytego podejścia zwykła widoczność pola przez co najmniej dwie niezajęte walką grupy oznacza ostrzeżenie. Przed rozważanym atakiem używamy `XComGameState_Ability.MayBreakConcealmentOnActivation` oraz reguły `XComGameState_Unit.BreakConcealmentNewGameState`. Przy możliwym ujawnieniu zapis `squad_reveal` pokazuje grupę główną, liczbę pozostałych grup i wystawione jednostki nawet bez AP. Jedna grupa liczona jest raz niezależnie od liczby obserwatorów i żołnierzy. Przy braku celu głównego nie wyłączamy żadnej grupy.

Przy legalnym otwarciu na pojedynczy cel koordynator może wykonać jedną bezpieczniejszą zmianę pozycji przed strzałem lub rezerwą. Musi zostać opłacalny w AP i amunicji bezpośredni strzał do tego samego celu, u otwierającego ta sama zdolność. Uczestnik zachowujący indywidualne ukrycie nie wymaga korekty. Pozycja, reakcje i wejścia sprawdzane są ponownie w następnej decyzji. Termin, ewakuacja, wymuszony kontakt, brak danych lub brak poprawy nie wymuszają czekania. Przy ataku obszarowym jest obserwacja, bez zmiany pozycji na podstawie domniemanych celów. Nie przewidujemy wyniku warunkowego zachowania ukrycia ani zmian terenu wywołanych trafieniem.

Dokładne wyniki kontroli tej rewizji i ograniczenia są w powiązanym PR. Testy fragmentów UnrealScript korzystają z kontrolowanych odpowiedzi silnika. Kompilację Windows WOTC i rozgrywkę oceniamy na jednej końcowej wersji.
