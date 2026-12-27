# Pierwszy rozkaz dwójki, #542

## Dowody przed zmianą

Gas Station S9 v141, D42 przy H1274. Specjalista 63468 mógł osłonić
siebie albo grenadiera 63486. Q3746 to 52,80 za ochronę grenadiera.
Q3749 to 61,82 za strzał grenadiera do Vipera. W Q3758 wygrał ruch
za 62. Przy H1284 po ruchu pozostał 1 AP i nie było celu dla tej broni.
W D43 wygrywa następny ruch, a w D44 czuwanie specjalisty. Ten zapis
nie wystarcza do ustalenia wyniku innej kolejności.

Punkty 49,66 i 45,82 z Q3753 pochodzą z wewnętrznego porównania
strzałów przy ruchu. Dodanie ich do końcowej oceny rozkazu naliczyłoby
drugi raz część korzyści. Raz utraconą linię rozlicza mechanizm
[prognozy rannego](experiment-538-wounded-shot-lines.pl.md).
W D42 duża redukcja ekspozycji uzasadniała odstąpienie od kary.

## Próba bazowa v155

Na kontrolnej drodze 10–30–11 z test_aid_choice_v140 i strzałem
specjalisty ApplyAidTiming przy legalnym Aid wybierało ochronę
specjalisty 11 (55,72) bez widocznego czuwania. Przy zaobserwowanym
czuwaniu obejmującym pole 30 chroniło podróżującego 12 (57,4).
W MakeDecision warunek przed tym wywołaniem z wcześniej wybranym
ruchem dawał zero wywołań. Przy wybranym strzale ApplyAidTiming
kończyło się na sprawdzeniu nazwy zdolności. To przypadek kontrolny.
Nie zakładamy takiego czuwania w D42.
