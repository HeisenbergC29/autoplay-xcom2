# Cemetery — wybór rzutu Mimic Beacon (#299)

W v67 na Cemetery w decyzji D77 gra udostępniła Mimic Beacon. W tej
samej walce jeden z wysuniętych żołnierzy przyjął strzał i Poison Spit.
Te zdarzenia uzasadniają porównanie rzutu z innymi akcjami.
[Raport v67](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-7595874051)

## Zasady wyceny

- Planer czyta aktualną ofertę akcji, właściciela, koszt AP, koszt ładunku,
  zasięg broni oraz sprawdzony kształt efektu przywołania. Szablon przywołanej
  jednostki dostarcza HP. Efekt inicjalizujący musi mieć zegar początku
  tury gracza i dopuszczać zwykły strzał. W zainstalowanej konfiguracji
  przynęta ma 12 HP, działa przez jedną turę gracza, a nominalny zasięg
  rzutu to 10 pól. Szablon kosztuje 1 ładunek i co najmniej 1 AP. Natywna
  reguła określa, czy rzut zużyje pozostałe AP. Zmiana nazwy zdolności
  pozwala nadal rozpoznać zgodny szablon.
- Wycena obejmuje standardowe strzały widocznych wrogów z bieżącego pola.
  Potencjalny strzelec potrzebuje linii i zasięgu do przynęty.
  Korzyść wynika z obrażeń broni, pancerza i HP zagrożonego sojusznika,
  nominalnego celowania, obrony i kierunkowej osłony. Wróg z linią do
  przynęty może zużyć jej HP także wtedy, gdy żadnemu żołnierzowi
  obecnie nie grozi jego strzał. Suma obrażeń wraz z rozrzutem i krytykiem
  ogranicza wycenę względem HP przynęty. Koszt wzrasta przy ostatnim
  ładunku i zużyciu kolejnego AP. Wynik konkuruje ze zwykłymi akcjami.
- Maksymalnie 12 wrogów, 8 żołnierzy, 128 stanów jednostek i 12 prób
  trajektorii dla jednej rozpatrywanej oferty. Już obecna przyjazna
  przynęta wyklucza kolejną. Planer korzysta ze wspólnej ścieżki obsługi
  rzutów, włączonej domyślnie przez `UseExplosiveGrenades`. Sprawdza
  widoczność i zasięg, trajektorię, wolną podłogę przy faktycznym
  lądowaniu oraz zestaw celów. Przed wysłaniem rozkazu ponawia kontrole.
  Celem głównym rzutu na wolne pole jest pozycja. Lista trafionych
  dodatkowo jednostek może być pusta.
- Wycena opisuje okazje do odciągnięcia ostrzału. Zależą one od
  zachowania AI, kolejności strzałów i dostępności zdolności. Model nie
  odczytuje ukrytej gotowości ani amunicji przeciwnika. Walka wręcz,
  ruch wroga przed strzałem, ataki obszarowe i wybór celu przez AI
  pozostają poza tą wyceną. Na D77 v67 raport wymienia Mutona, Sectoid
  i Vipera oraz czterech wrogów walczących wręcz. Zapis nie potwierdza
  prawidłowej trajektorii ani linii do konkretnego pola przynęty.

Źródła kontraktu SDK obejmują `X2Ability_ItemGrantedAbilitySet.MimicBeacon`,
`X2TargetingMethod_MimicBeacon`, `X2Effect_SpawnMimicBeacon`,
`X2Ability_MimicBeacon`, `X2Effect_MimicBeacon` i gałąź
`MimicBeaconBehavior` z zainstalowanej konfiguracji AI.

## Próba Windows WOTC

Na Cemetery na Dowódcy porównać legalny rzut dający widocznym wrogom
linię do przynęty z pozostawieniem rannego żołnierza pod ostrzałem.
Zapisać wybrane pole, AP, stan przedmiotu, przyjęcie akcji przez grę
i kolejne cele przeciwników do zniknięcia przynęty. Sprawdzić również
przypadek bez linii do przynęty i bezpośrednio dostępny mocny strzał.
