# #522 · Co potwierdza przyciągnięcie Vipera

## Gas Station, S9 w v141

W D45 znacznik Q3944 zapisał na początku trasy przyciągnięcie 64264,
`origin_bind=0` i wartość ochrony 2,4 przy 20 obrony. Log nie zawiera
powodu zera. W tej samej misji działania Vipera 63509 miały trzy różne
przebiegi.

| Decyzja | GetOverHere | Bind 64257 | BindSustained 64270 |
| --- | --- | --- | --- |
| Po D44 | H1317, 55%, trafienie w 63486 | H1320, śmierć grenadiera | Brak |
| Po D46 | H1423, 5%, pudło do 63468 | Brak po tym pudle | Brak |
| Po D47 | H1494, 55%, trafienie w 63468 | H1497, obrażenia specjalisty | H1557, następna tura |

Druga obserwacja dotyczy Vipera 63497. Utrata widoczności w D3
poprzedziła trafienie 95% w H187 po D7 oraz Bind 64172 w H190.
Wyniki opisują kolejne stany gry. Do oceny wcześniejszego zagrożenia
wolno użyć tylko danych dostępnych w danej decyzji.

## Próba zbiorcza

Na końcowej kompilacji Windows WOTC odtworzyć odpowiednik D3 oraz
D42–47 na Dowódcy. Wyłączyć kody przed autoplayem. Zachować zapis
przed decyzją o ochronie oraz po trafieniu i pudle. Osobno sprawdzić
natychmiastowe związanie, późniejsze podtrzymanie i sytuację, w której
przyciągnięcie nie prowadzi do związania.
