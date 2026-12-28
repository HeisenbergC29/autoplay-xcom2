# #572 · Potencjał celu przy eliminacji

Adaptacja [#194](https://github.com/HeisenbergC29/autoplay-xcom2/pull/194), [fd34a7e](https://github.com/HeisenbergC29/autoplay-xcom2/commit/fd34a7ea745e64eb3bc60a2dd1dba3b40b9d289f), dla [#126](https://github.com/HeisenbergC29/autoplay-xcom2/issues/126) i [#120](https://github.com/HeisenbergC29/autoplay-xcom2/issues/120). Kod sprzed zmian wyceny dokładnych strzałów, tarcz i oswobadzania wymaga przeniesienia do obecnych metod. Baza integracyjna po #571.

W Gas Station S9 waga broni Vipera wynosiła 1,5333, a waga celu zatrzymywała się na 1,50 mimo kontroli i efektu obszarowego. W S3 i S5 żołnierze występowali przez pewien czas po stronie wroga. Sam sukces Mindspin nie dowodzi utraty kontroli. SDK X2Ability_Sectoid.uc ustawia próg MinStatContestResult dla tego efektu. Potencjał deklarowany przez wyposażone zdolności oraz czas kontroli to osobne przesłanki. Nie ustalają przyszłego wyniku rzutu.
