# Ogień reakcyjny przed pierwszym kontaktem jawnego oddziału

W obu próbach v71 na Gas Station ruch specjalisty w decyzji 1 miał ocenę 80 i przecinał linię widzenia przeciwnika. Każdy z czterech żołnierzy miał w tym momencie legalną akcję Overwatch. Zapis nie wykazał, które stanowiska faktycznie pokrywały przeciwnika. [Raport prób](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-7628060310).

W v73 ocena wybranej trasy wskazuje pozycję wykrytego przeciwnika w bieżącym zestawie znanych kontaktów. Przed pierwszym kontaktem planer może wykonać jedną akcję Overwatch partnera, jeśli co najmniej dwóch partnerów ma bezpośrednią linię do tego samego przeciwnika i legalne przygotowanie reakcji. Wybór uwzględnia broń przypisaną do reakcji, amunicję, nominalne obrażenia i koszt przygotowania. Sprawdza bieżący odczyt widoczności oraz zasięg i typ celu dla tej broni. Szacunek dotyczy obecnego ustawienia.

Kontroler zużywa maksymalnie 12 odczytów widoczności z budżetu decyzji. Przy liczniku misji, zagrożonych cywilach, pilnym leczeniu lub ewakuacji obowiązuje zwykła kolejność priorytetów. Brak potwierdzonej linii, niedostępna reakcja oraz wcześniejsze wykorzystanie porównania pozwalają kontynuować ruch. Po zaakceptowanym przygotowaniu planer ponownie wybiera akcję w tej samej turze.

## Próba Windows WOTC

1. Na Gas Station włącz nagrywanie przed pierwszym ruchem. Porównaj `revealed_contact_preparation`, wybraną akcję i kolejną decyzję w turze. Sprawdź liczbę stanowisk, koszt AP przygotowania i możliwość ruchu zwiadowcy.
2. Przy powtórzeniu sprawdź układ z zasłoniętym snajperem. Pole bez bezpośredniej linii nie powinno dawać głosu w ocenie wsparcia. Zanotuj również przypadek, w którym pozostali partnerzy mogą pokryć kontakt.
3. Przy aktywnej presji misji sprawdź, czy porównanie przepuszcza potrzebne działanie. Gatunek misji i start oddziału odczytaj z raportu. Dowodem z gry będą legalne akcje oraz oznaczenie `mission-report-v73` lub późniejsze w tej samej paczce.

[Zadanie #320](https://github.com/HeisenbergC29/autoplay-xcom2/issues/320).
