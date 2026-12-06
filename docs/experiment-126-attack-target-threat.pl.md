# Priorytet legalnego celu ataku

[Zadanie #126](https://github.com/HeisenbergC29/autoplay-xcom2/issues/126) jest pierwszym
konsumentem programu [#120](https://github.com/HeisenbergC29/autoplay-xcom2/issues/120)
w rankingu pojedynczego ataku. Baza `dbda9bac7851d75a6ac86ffd33943e2ae0986810`.

## Dane i ranking

`APX_CombatPlanner.ScoreAttack` najpierw korzysta z natywnego podglądu trafienia
i obrażeń, aktualnego pancerza, HP i tarczy. Dopiero gdy podgląd daje szansę
eliminacji, ocenia wartość tej eliminacji. Dla ataku z jednym celem i bez stylu
multitarget ogranicza osobno udział broni i udział zdolności. Ta sama mocna broń
może więc dać różny wynik zależnie od posiadanej kontroli, efektu obszarowego
lub wsparcia. Składowa broni używa średniej z `BaseDamage.Damage` i szansy
`PlusOne`, bieżącej ofensywy oraz płaskiego `Aim` wyposażonej broni głównej.
Brak wiarygodnych obrażeń daje neutralny udział broni. Nazwy i ID jednostki,
broni oraz zdolności nie są wagami.

Składowa zdolności czyta aktualne referencje zainstalowanych ofensywnych szablonów
z wejściem gracza. Klasy efektów i geometrie celowania dają najwyżej po jednej
premii za kontrolę, obszar i wsparcie. Składowa czasowa obsługuje dokładną klasę
`X2Effect_MindControl` z prostą, skończoną deklaracją tików. Czyta `iNumTurns`
albo dodatni `iNumTurnsForAI`, gdy bieżący kontroler używa trybu AI. Używa
najdłuższej rozpoznanej deklaracji wśród alternatyw. Pierwszy deklarowany tik
mieści się w premii kontroli, a każdy z trzech kolejnych daje 0,025 mnożnika
eliminacji. Dodatkowy tik obsługi pierwszej tury i warunkowe przedłużenie
z `GetStartingNumTurns` zależą od zastosowania zdolności. Wyliczenie potencjału
nie uruchamia tej funkcji. Efekty z innym zegarem, własnym callbackiem lub
łańcuchem tików nie otrzymują dodatkowej premii za czas.

SDK źródłowo potwierdza płaski bonus w `XComGameState_Item.GetItemAimModifier`,
zegar i wybór długości w `X2Effect_MindControl.GetStartingNumTurns` oraz deklaracje
`X2Effect_Persistent`. Ocena wykorzystuje potencjał instalacji, bez odczytu
gotowości, amunicji, ładunków czy zamiaru wroga. Pancerz, obrażenia i ochrona
sojuszników nadal wynikają z dotychczasowych kontroli. Wyższe zagrożenie wpływa
na użyteczność wyłącznie proporcjonalnie do szansy eliminacji. Ruch i ataki
wielocelowe używają dotychczasowego zakresu `target_threat`.

## Dalszy zakres programu #120

Wycena obu stron korzysta z tych samych opisów mechaniki. Własne akcje można
oceniać także według aktualnej natywnej dostępności, kosztu AP i zasobów. Dla
wrogich zdolności szablon opisuje możliwość, a bieżące zaobserwowane efekty są
osobnym dowodem. Kolejne zastosowania obejmują rozpoznanie własnych strzałów
po właściwościach w [#121](https://github.com/HeisenbergC29/autoplay-xcom2/issues/121)
oraz wykorzystanie sprzętu, efektów obronnych i wsparcia w ich decyzjach.

- Efekt okresowy wymaga potwierdzenia momentu pierwszego tiku, jego zegara,
  wielkości zmiany, możliwego wcześniejszego końca i zasad odświeżania. Trucizna
  w SDK zmienia mobilność i celność, a `ApplyOnTick` osobno deklaruje obrażenia.
  Sam `iNumTurns` nie jest liczbą pewnych trafień. Przy aktywnej truciźnie bieżąca
  ofensywa już zawiera karę. Prognoza nie może doliczyć jej drugi raz.
- Przy łańcuchu trzeba potwierdzić relację efektu i zdarzenia oraz warunki ich
  wystąpienia. Viper deklaruje osobne skutki Bind dla źródła i celu oraz usuwa
  je razem z efektem podtrzymującym. Ocena całego działania musi uwzględnić obie
  strony, możliwość zerwania i zwolnienie już związanego sojusznika.
- Obsługa modów obejmuje mechaniki o potwierdzonym kontrakcie i działa przy zmianie
  nazwy lub wartości w szablonie. Dowolny nowy kod obsługi zdarzeń wymaga audytu
  albo jawnego oznaczenia jako nierozpoznany. Własności odczytane w innych etapach
  można wykorzystać w rankingu dopiero po ustaleniu, w której decyzji mają znaczenie.

## Próba Windows WOTC

Po integracji skompilować wskazane SHA. W Gas Station ustawić żołnierza z dwoma
widocznymi, legalnymi celami i porównywalną szansą eliminacji. W raporcie zestawić
wybrany cel, wynik planera, podgląd trafienia i obrażeń z możliwościami obu wrogów.
Stanowiskową próbę różnicy długości powtórzyć w debugerze SDK na dwóch jednostkach
o tej samej broni, statystykach i szansie eliminacji. Wyposażyć je w szablony
o tym samym mechanizmie `X2Effect_MindControl`, lecz o różnej nominalnej długości.
Odwrócić kolejność celów, zmienić nazwę szablonu i następnie obniżyć szansę na
zabicie dłużej kontrolującego przeciwnika. Osobno potwierdzić priorytet pilnej
stabilizacji. Testy automatyczne odtwarzają ten przebieg logiki UC z kontrolowanymi
odpowiedziami SDK. Kompilację i próbę gry trzeba potwierdzić na wspólnej paczce.
