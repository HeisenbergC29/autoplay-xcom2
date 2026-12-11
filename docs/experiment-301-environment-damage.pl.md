# Obrażenia od wybuchu obiektu

[Zadanie #301](https://github.com/HeisenbergC29/autoplay-xcom2/issues/301) dotyczy rany obserwowanej na Terror Bar. Wskazanie radiowozu w zgłoszeniu pozostaje hipotezą. Nowa próba porówna stan żołnierza z klatką natywnego wybuchu.

## Próba Windows WOTC

1. W Terror Bar włącz zapis przed uszkodzeniem pojazdu. Odnotuj pozycję i stan pojazdu oraz HP żołnierza przed uszkodzeniem, po wybuchu i po ewentualnym wykrwawieniu.
2. Sprawdź, czy samo uszkodzenie pojazdu nie tworzy rany żołnierza. Porównaj późniejszy ubytek HP z jego `damage_key`, obiektem źródłowym i inicjatorem. Przy ukrytym inicjatorze oczekuj jawnej informacji o jego niedostępności.
3. Powtórz próbę z dwoma sąsiednimi źródłami wybuchu. Jeśli historia nie wiąże konkretnego obiektu z trafieniem, raport ma pokazać nierozstrzygnięte pochodzenie. Późniejsze zakończenie krwawienia pozostaje osobną klatką.

Windows i gra pozostają do sprawdzenia na wspólnej paczce.

## Dowód w historii

`XComGameState_EnvironmentDamage` przechowuje `DamageSource` (bezpośredni obiekt), `DamageCause` (inicjator) i opcjonalny `DamageTarget`. `XComGameState_Destructible.TakeDamage` zapisuje też zdarzenie dotyczące uszkodzenia samego obiektu i może używać typu `Explosion`. Kontekst `XComGameStateContext_AreaDamage` obejmuje odrębną klatkę z wynikami jednostek i zdarzeniami środowiska. Zaczynamy od nowego natywnego wyniku własnej jednostki w takiej klatce. Rozpoznajemy wyłącznie radialne zdarzenia opisane jako oddziałujące na jednostki. Szukamy bezpośredniej referencji do zdarzenia lub niszczalnego obiektu w tej klatce. Bez takiej referencji wymagamy dokładnego celu zdarzenia, jednego zgodnego trafienia oraz jednego zgodnego zdarzenia. Wtedy potwierdzamy też typ obrażeń. Nakładające się niepodpisane obszary pozostają nierozstrzygnięte. Samo położenie w promieniu wybuchu nie wiąże go z konkretnym ubytkiem.

Raport `environmental_damage` zapisuje jeden wpis na `damage_key`. Identyfikator i nazwa obiektu wymagają potwierdzonej widoczności dla gracza w klatce lub w bezpośrednio poprzedzającej, dostępnej klatce. Identyfikator inicjatora wymaga własnej jednostki lub widocznego przeciwnika w klatce rozliczenia. Gdy obserwacja pokazuje obiekt bez inicjatora, raport nadal nazywa bezpośrednie źródło rany. Niepełne lub niejednoznaczne powiązanie pozostaje jawne. Przegląd maksymalnie 64 zdarzeń w klatce dla danego wyniku chroni odczyt przed nieograniczonym rozrostem.

`X2StatusEffects.BleedingOutEffectRemoved` może ustawić HP na zero bez tworzenia `DamageResult`. Rejestrator potwierdza w osobnej klatce zmianę z żywego, wykrwawiającego się żołnierza do zera HP i odpowiadającą jej, wygasłą instancję `X2Effect_BleedingOut`. Raport `bleedout_deaths` zachowuje to jako odrębne zdarzenie. Brak danych sąsiedniej klatki pozostawia wcześniejszą niepewność. Rewizja nagrania to `mission-report-v69`, a schemat APXREC pozostaje `v=1`.

SDK deklaruje przygotowanie wybuchu niszczalnego aktora w `XComDestructibleActor_Action_RadialDamage.NativePreActivateResponse` jako natywne. Testujemy jawne ścieżki i brak referencji. Zawartość referencji w rzeczywistym wybuchu radiowozu w Terror Bar sprawdzimy w grze na tej rewizji.
