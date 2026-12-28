# Rozpoznaj pazury i zagrożenie dla pozycji po ataku

[Plan po v182](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1#issuecomment-8166672393), [wynik](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8166662686). Zadanie [#610](https://github.com/HeisenbergC29/autoplay-xcom2/issues/610).

Gas Station D13, D15 i D18. Oddzielić ocenę broni od obrażeń źródłowego efektu stożka, zapisać powód braku kwalifikacji. Uwzględnić zasięg dwóch przeciwników, zniszczenie podłogi i otoczenie po ciosie.

## Próba zbiorcza

Porównać nieuzbrojonego Faceless, piętro i zejście poza zasięg, miejsce po ciosie oraz punkt bez legalnej drogi wyjścia. Po utracie przytomności Centrala sprawdzić karę mimo 1 HP.

## Zakres zmian

v184 zapisuje pierwszy etap odmowy stożka i identyfikator odrzuconej zdolności tam, gdzie jest dostępny. Rozdziela pasywne efekty obrońcy od obrażeń napastnika. Przy ryzyku utraty podparcia lub wybuchu uwzględnia też górny próg dwóch ciosów. Przed atakiem z ruchem obniża ocenę lądowania przy nakładaniu się zasięgów innych widocznych napastników lub dodatkowym zagrożeniu terenu. Zasięg w poziomie jest przybliżeniem, nie potwierdza przejścia między piętrami. W v182 brak szczegółowego etapu odmowy, ustalenie żywej przyczyny wymaga nowego zapisu.

Dokładne wyniki kontroli tej rewizji i ograniczenia są w powiązanym PR. Testy fragmentów UnrealScript korzystają z kontrolowanych odpowiedzi silnika. Kompilację Windows WOTC i rozgrywkę oceniamy na jednej końcowej wersji.
