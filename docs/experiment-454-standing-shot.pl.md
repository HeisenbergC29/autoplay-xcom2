# Strzał z tego samego pola w cel ciosu z dojściem

[Zadanie #454](https://github.com/HeisenbergC29/autoplay-xcom2/issues/454) obejmuje zachowanie alternatywy z bieżącej decyzji ostatniego żołnierza. Zmiana wyboru rozkazu należy do części 4B2.

## Przypadek kontrolny

Na [v130](https://github.com/HeisenbergC29/autoplay-xcom2/commit/d094164303e02de5cd6f32c23bbd2e460274b9ad) sprawdzono skan `ChooseAction` w adapterze z zadanymi ocenami i drogą. Widać dwóch przeciwników. W walce rutynowa polityka przeładowania jest wyłączona.

| Zdolność | Cel | Ocena planera | Oszacowanie eliminacji |
| --- | --- | ---: | ---: |
| 120, strzał z miejsca | 10 | 61 | 0,88 |
| 120, strzał z miejsca | 11 | 64 | 0,95 |
| 140, cios z dojściem | 10 | 65 | 1,00 |

W obu kolejnościach zdolności i obu kolejnościach celów strzału wygrywa 140 na cel 10. Wewnętrzne porównanie dla Stasis wskazuje 11. Żaden wynik skanu przekazywany ostatniemu żołnierzowi nie zachowuje 120 na cel 10. Potrzebny jest indeks 0 lub 1 z oryginalnej oferty, zależnie od kolejności celów.

## Scenariusz do zbiorczej próby

W Blast from the Past na Dowódcy, gdy pozostanie jeden zdolny do walki żołnierz, sprawdzić sytuację z załadowaną bronią, możliwością ciosu wymagającego dojścia i dostępnym strzałem w tego samego widocznego przeciwnika. Drugi widoczny przeciwnik może mieć wyżej oceniony strzał. Porównać ofertę, cel i indeks z wpisem ostatniego żołnierza. Sprawdzić również wariant z odwrotem z #452.

Kompilacja Windows WOTC i gra **NOT RUN**.
