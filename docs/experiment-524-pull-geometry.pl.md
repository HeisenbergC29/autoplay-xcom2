# #524 · Ryzyko przyciągnięcia po ruchu żołnierza

## Ustalenia z SDK WOTC

- W `X2Ability_Viper.CreateGetOverHereAbility` obowiązuje widoczność
  taktyczna. Odległość mierzymy między środkami pól w trzech wymiarach.
  W dostarczonej konfiguracji przedział wynosi 288–1152 jednostek świata.
  Szablon nie ustawia zakazu wysokiej osłony celu przyciągnięcia.
- `X2Condition_UnblockedNeighborTile` sprawdza miejsce obok wykonawcy.
  Wariant podstawowy używa wysokości podłogi wykonawcy. Wariant
  `RequireVisible` wymaga pola dopuszczonego przez filtr lądowania.
- `X2Effect_GetOverHere.IsTileValidForBind` wymaga linii z domyślnej
  pozycji, bez wychylania i bez wysokiej osłony między źródłem a polem.
  `FindAvailableNeighborTileWeighted` wymaga pustego pola na wysokości
  wykonawcy i preferuje kierunki osiowe. Dopiero gdy zbiór preferowany
  jest pusty i efekt nie wymaga widocznego pola, może dojść do lądowania
  bez spełnienia filtra. Planista nie wybiera pola za grę.
- `CreateBindAbility` ma własny zasięg, wymaganie widoczności taktycznej,
  zakaz wychylania i wysokiej osłony. W konfiguracji zasięg to 96 jednostek.
  Sam filtr lądowania nie wyklucza przekątnej dłuższej niż 96 jednostek.
  Faktyczną aktywację po trafieniu rozstrzyga gra.

## Próba zbiorcza

Na końcowej kompilacji Windows WOTC na Dowódcy odtworzyć odpowiednik
D3 oraz D42–47 z S9 Gas Station. Zachować pozycje przed i po decyzji,
zmianę widoczności i położenie przeciwnika w chwili jego późniejszej akcji.
Oddzielnie sprawdzić pudło, samo przemieszczenie, związanie i podtrzymanie.
Nie używać kodów podczas autoplay. Nie przypisywać wyników po D7 do D3.
