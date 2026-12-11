# Okresowe obrażenia i ich aktywny efekt

Zadanie [#298](https://github.com/HeisenbergC29/autoplay-xcom2/issues/298) rozwija zapis natywnych wyników z [#300](experiment-300-native-damage.pl.md). W raporcie Gas Station sprawdzamy osobno pozycję żołnierza po wyjściu z chmury i obrażenia od nadal aktywnego zatrucia.

## Próba Windows WOTC

1. W Gas Station zacznij nagrywanie przed Poison Spit. Po zatruciu przesuń żołnierza na pole poza chmurą i pozwól grze rozliczyć co najmniej jeden tik. Zapisz turę, żołnierza i widoczność Vipera, gdy pojawi się ubytek HP.
2. W analizie sesji sprawdź, czy ubytek ma jeden `damage_key`, grupę tej samej klatki i celu oraz identyfikator aktywnego statusu. W razie niewidocznego Vipera jego źródło ma pozostać ukryte. Zakończenie efektu w klatce ostatniego tiku może współwystępować z obrażeniami.
3. Porównaj Trainyard. Bez potwierdzonego statusu analizator nadal ma zgłaszać nierozpoznane obrażenia, a brakujące klatki mają być jawne.

Windows i gra pozostają do sprawdzenia na wspólnej paczce.
