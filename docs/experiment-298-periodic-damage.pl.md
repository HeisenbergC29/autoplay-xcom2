# Okresowe obrażenia i ich aktywny efekt

Zadanie [#298](https://github.com/HeisenbergC29/autoplay-xcom2/issues/298) rozwija zapis natywnych wyników z [#300](experiment-300-native-damage.pl.md). W raporcie Gas Station sprawdzamy osobno pozycję żołnierza po wyjściu z chmury i obrażenia od nadal aktywnego zatrucia.

## Próba Windows WOTC

1. W Gas Station zacznij nagrywanie przed Poison Spit. Po zatruciu przesuń żołnierza na pole poza chmurą i pozwól grze rozliczyć co najmniej jeden tik. Zapisz turę, żołnierza i widoczność Vipera, gdy pojawi się ubytek HP.
2. W analizie sesji sprawdź, czy ubytek ma jeden `damage_key`, grupę tej samej klatki i celu oraz identyfikator aktywnego statusu. W razie niewidocznego Vipera jego źródło ma pozostać ukryte. Zakończenie efektu w klatce ostatniego tiku może współwystępować z obrażeniami.
3. Porównaj Trainyard. Bez potwierdzonego statusu analizator nadal ma zgłaszać nierozpoznane obrażenia, a brakujące klatki mają być jawne.

Windows i gra pozostają do sprawdzenia na wspólnej paczce.

## Dowód w historii

`XComGameStateContext_TickEffect.TickedEffect` wskazuje instancję w klatce rozliczenia. `X2Effect_Persistent.OnEffectTicked` kopiuje dane nałożenia statusu i dodaje indeks skutku `ApplyOnTick`. Rejestrator wymaga zgodności referencji rodzica, celu, źródła, zdolności i przedmiotu oraz sukcesu skutku powodującego obrażenia. Sprawdza klatkę zawierającą wynik, więc stan statusu może już wskazywać usunięcie po ostatnim tiku. Wejście w chmurę oraz pozostające na żołnierzu zatrucie to dwa etapy. Kod wejścia na kafel tworzy ten sam natywny status używany przez jego późniejsze tiki. Źródło przechowywane przez natywną grę pozostaje ukryte, jeśli gra nie ujawnia go przy rozliczeniu. Przy takim źródle raport zachowuje tylko potwierdzony publiczny status zatrucia, podpalenia lub kwasu wraz z identyfikatorem jego instancji na własnym żołnierzu.

Rewizja nagrania to `mission-report-v68`, schemat APXREC pozostaje `v=1`. `periodic_damage` zawiera pozytywne, potwierdzone wyniki tiku. `damage_key` identyfikuje wynik, a `damage_group` łączy go z pomiarem tej klatki i celu. Jedynie kompletna grupa z jednym wynikiem dostaje zmierzoną zmianę HP jako informację o klatce. Przy wielu wynikach raport zachowuje osobne natywne wartości, a znaną zmianę całej klatki wykorzystuje do uzgodnienia z próbkami HP. Ubytki bez takiego uzgodnienia pozostają nierozpoznane. Raport wskazuje, kiedy przedział między próbkami może już obejmować zarejestrowane trafienie. Niepełna klatka, sprzeczne kopie klucza oraz większy spadek stanu niż suma natywnych obserwacji mają jawne oznaczenia. Dotychczasowe raporty bez natywnych wyników zachowują swój odczyt.
