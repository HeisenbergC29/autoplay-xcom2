# Wyceń uwolnienie i zakończenie powiązań przy rzucie granatu

[Plan po v195](https://github.com/HeisenbergC29/autoplay-xcom2/issues/1#issuecomment-8185511745), [wynik](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8185510164). Zadanie [#640](https://github.com/HeisenbergC29/autoplay-xcom2/issues/640).

Oprzeć wycenę o rzeczywiste dodatkowe cele oraz próg po pancerzu i tarczy. Powiązać punkt, źródło i jednostki zależne. Korzystać z istniejącej kontroli bezpieczeństwa, świeżości oraz ponownego planowania po rozkazie.

## Próba zbiorcza

C D168–170, porównać granat i niezależny strzał, wariant bez źródła w promieniu, z większym HP, z cywilem i niezależnym zombie.

## Zakres zmian

Przy zwykłym granacie po sprawdzeniu bezpieczeństwa i listy dodatkowych celów minimalne obrażenia po pancerzu muszą pokrywać HP z tarczą. Wyłączone są m.in. staza, odporność na Explosion i nieznany spadek obrażeń. Dopiero wtedy działa istniejąca wycena powiązań źródła, do 90. Osobno trafiony zombie nie daje powtórnej premii. Najlepszy punkt ma best_impact, best_targets oraz best_links (źródło, a dla odzyskanego sojusznika, z dla zombie). Wybór zapisuje liczby widocznych zależności, bez gwarancji uwolnienia lub AP. Przygotowanie rozkazu ponownie sprawdza jego cele, a po rozstrzygnięciu wraca zwykły odczyt właściciela, AP i nowych ofert.

Dokładne wyniki kontroli tej rewizji i ograniczenia są w powiązanym PR. Testy fragmentów UnrealScript korzystają z kontrolowanych odpowiedzi silnika. Kompilację Windows WOTC i rozgrywkę oceniamy na jednej końcowej wersji.
