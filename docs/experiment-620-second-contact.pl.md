# Ogranicz niepotrzebny drugi kontakt w czasie walki

[Plan po v182](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1#issuecomment-8166672393), [wynik](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8166662686). Zadanie [#620](https://github.com/HeisenbergC29/autoplay-xcom2/issues/620).

Odróżnić potencjalny nowy kontakt na trasie od już prowadzonej walki. W warunkach bez presji zachować bezpieczniejszą akcję. Nie przypisywać samoczynnego wejścia patrolu, skryptu ani alarmu bez świadectwa ruchowi gracza.

## Próba zbiorcza

D6 i H253. Sprawdzić przebieg wzdłuż drogi, grupę drugą, pierwszą obserwację, pilny cel i limit cywilów.

## Zakres zmian

Osobno wyceniamy przecięcie wzroku w drodze i nową linię do niezaalarmowanej grupy na końcu trasy w zasięgu wzroku powiększonym o jeden ruch. To górna granica, bez założenia kierunku patrolu. Znana już ekspozycja na podejście nie obniża wyniku. Dla zwykłego ruchu bojowego w przedziale (2, 30] koszt sprowadza ocenę do 2, co pozwala wygrać dostępnej rezerwie za 5. Zachowane priorytety pilnych tras, zagrożeń na miejscu, zdrowia, celu i terminu. Marker second_contact zawiera identyfikator grupy, obserwatora i krok. W historii red_alert_change zapisuje zmianę przyczyny alarmu u każdego obserwatora. red_alert_evidence zapisuje pasujące źródła i indeksy analizy wśród pierwszych 32 wpisów. Brak lub kilka źródeł nie rozstrzyga przyczyny.

Dokładne wyniki kontroli tej rewizji i ograniczenia są w powiązanym PR. Testy fragmentów UnrealScript korzystają z kontrolowanych odpowiedzi silnika. Kompilację Windows WOTC i rozgrywkę oceniamy na jednej końcowej wersji.
