# Stasis a bezpośredni strzał przy zagrożeniu rannego

Zadanie [#438](https://github.com/HeisenbergC29/autoplay-xcom2/issues/438) obejmuje horyzont do początku kolejnej tury gracza. Porównanie dotyczy akcji dostępnych w bieżącym stanie gry.

## Scenariusze do wspólnej próby

W Legacy Operations, Blast from the Past na Dowódcy porównać sytuacje w Trainyard, w których operator Psi ma dostępne Stasis i bezpośredni strzał.

- D54 w v111. Sprawdzić możliwość dalszego ostrzału tego samego przeciwnika w bieżącej turze. Stasis zapewnia celowi odporność na obrażenia.
- D128 w v111. Przy niskich HP operatora lub jego sojusznika porównać zagrożenie ze strony celu kontroli ze strzałem w innego przeciwnika. Osobno obserwować aktywne oznaczenia obszarowe.

Porównać prognozę w `stasis_evaluation` z rozkazem w `chosen`, jego wynikiem w `result` i faktycznymi zdarzeniami do następnej tury. Brak podobnej okazji w rozgrywce oznacza brak obserwacji.

Kompilacja Windows WOTC i rozgrywka **NOT RUN**.
