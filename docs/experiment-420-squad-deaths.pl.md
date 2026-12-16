# Licznik zgonów oddziału w raporcie (#420)

W Trainyard v111 zapis indywidualny potwierdza trzy zgony. Licznik gry doszedł do czterech po obcięciu szczegółów. Różnica jednego zgonu nie wystarcza do ustalenia, kto zginął, z jakiej przyczyny ani ile HP stracił.

Porównanie dotyczy jednej próby i ma działać także między zdarzeniami rezerwy v116. Zapis decyzji pozostaje zamknięty po `limit`. Odczyty przed rozpoczęciem sesji, w tym początkowe zero z ładowania misji, nie potwierdzają stanu na końcu nagrania.

## Kontrola podczas wspólnej próby

Porównać indywidualne zgony i ostatni odczyt `XCOM squad units killed` w tej samej sesji po przekroczeniu limitu. Sprawdzić również przypadek, w którym rezerwa zachowała dane wszystkich poległych. Jeśli w logu brakuje licznika w obrębie sesji, raport powinien zaznaczyć ten brak.
