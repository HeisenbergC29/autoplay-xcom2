# Porównanie funkcji efektów w WOTC · #504

W Trainyard v125 pięć ofert RevivalProtocol z jednym celem i `AA_Success`
odpadło na `Removal.ApplyChanceFn`. W Gas Station v141 dwa porównania
zakończyły się `custom_tick` z `tick_fn=mismatch` i kwotą 2 HP.
We wszystkich tych momentach autoplay działał przy wyłączonych kodach.
Szczegóły obserwacji i granice danych są w [#504](https://github.com/HeisenbergC29/autoplay-xcom2/issues/504).

## Co można sprawdzić w SDK

- `X2Ability_SpecialistAbilitySet.uc` 728–739 i 2096–2116 tworzy instancję
  `X2Effect_RemoveEffectsByDamageType` i ustawia listy usuwanych stanów.
  Jej `defaultproperties` przypisuje `ApplyChanceFn=DamageTypesRelevant`
  (wiersz 50). Metoda czyta listy odbiorcy. Wywołuje ją silnik podczas
  aplikacji efektu (`X2Effect.uc` 159–161).
- `X2Ability_Faceless.uc` 59–64 ustawia na instancji `HealAmount` oraz
  początek tury. W `X2Effect_Regeneration.uc` 86–87
  `EffectTickedFn=RegenerationTicked` pochodzi z ustawień domyślnych.
  Funkcja korzysta z pól odbiorcy i modyfikuje stan gry.
  Wywołuje ją `X2Effect_Persistent.uc` 218–220.
- Dotychczasowe bramki budują wzorzec z metody **konkretnej instancji**.
  Interfejs `XComEngine.uc` 126 udostępnia `GetClassDefaultObject`.
  Po rzutowaniu można niezależnie porównać delegat z metodą **obiektu
  domyślnego klasy** (CDO) i z wartością zapisaną w polu tego obiektu.
  SDK używa takiego odczytu obiektu m.in. w `XComTileEffectVolume.uc` 54.

Stare raporty dowodzą jedynie rozbieżności względem instancji. W dostępnych
deklaracjach skryptowych brak potwierdzenia, jak silnik wiąże odbiorcę
w trakcie tworzenia i uruchamiania delegata. Zgodność z polem CDO może
dotyczyć zmienionego pola. Nawet zgodność z metodą CDO nie gwarantuje
użycia właściwych list stanów ani liczby HP przy wykonaniu. Porównania
służą wyłącznie do diagnozy. Obie bramki zachowują dotychczasową decyzję.

## Odczyt od mission-report-v142

W istniejącym `event=ability` własnej oferty odczytaj `revival_fn` obok
`revival_template_gate`, `revival_field` i `revival_observed`. Jest to
osobna obserwacja pierwszego efektu usuwającego stany. Wcześniejszy błąd
struktury lub kosztu zachowuje swoją przyczynę. Bez zgodnego właściciela
lub szablonu porównanie jest pomijane. Zmiana obserwacji wchodzi do
dotychczasowego porównania wierszy. Identyczna oferta pozostaje cicha.

W `event=marker`, `kind=regeneration_choice`, przy `gate=custom_tick`
odczytaj dotychczasowe `tick_fn` z `details`. Dla poprawnego tyknięcia
nie powstaje dodatkowe zdarzenie. Odczyt do samego planowania zbiorowego
lub kosztu ruchu nie potrzebuje CDO. Marker jest ograniczony do istniejącej
obserwacji strzelca w bieżącym stanie historii.

| Końcówka pola | Wzorzec dla porównania z rzeczywistym delegatem |
| --- | --- |
| `_fn` | Metoda instancji danego efektu. |
| `_cdo` | Ta sama nazwana metoda pobrana z obiektu domyślnego dokładnej klasy. |
| `_default` | Delegat z pola obiektu domyślnego, także gdy jest zmieniony. |

`match` oznacza zgodność, `mismatch` rozbieżność. `missing` w `_fn`
oznacza brak delegata na instancji, w pozostałych polach pusty wzorzec.
`unknown` oznacza brak podstaw do porównania, np. nieudany odczyt CDO.
Brak klucza oznacza brak pomiaru. Pola `_cdo` i `_default` występują
tylko po `_fn=mismatch` w tych dwóch ścieżkach. Dla przykładu
`revival_fn=mismatch|revival_cdo=mismatch|revival_default=match`
potwierdza jedynie zgodność z polem. Nie uprawnia do rozpoznania standardowej
metody. Przy `match` w obu polach CDO znamy zgodność z oboma wzorcami,
ale nadal trzeba sprawdzić, z jakich wartości korzysta gra.

Stare raporty zachowują swoje dane. W JSON analizatora szukaj oryginalnych
wpisów w `records` i stanów ofert w `equipment_evidence.offers`. Dwie
obserwacje różniące się delegatem nie zlewają się w jeden stan. Wersje
v141 i v142 obsługują też wyniki sprawdzania punktów rzutu granatem.

## Weryfikacja

1. Lokalnie uruchomić `python -m unittest discover -s tests -p 'test_effect_bindings_v142.py' -v`.
   Wspólna tabela zestawia niezależne tożsamości metody i pola, także puste
   oraz brak obiektu. Testy korzystają z przetłumaczonych fragmentów UC,
   atrap API gry, zapisu APXREC oraz rzeczywistego analizatora ZIP.
   Oddzielny test z `APX_SDK_SOURCE_ROOT` sprawdza deklaracje SDK.
2. W Windows WOTC skompilować wskazane przez LEAD źródła. W próbie z samym
   modem na Dowódcy sprawdzić rewizję w `start`. Dla v142 oczekiwany jest
   `mission-report-v142`. Zanotować liczbę błędów i ostrzeżeń kompilatora.
3. Trainyard lub inna misja ze specjalistą, GREMLIN-em i RevivalProtocol.
   Zarejestrować ofertę bez pacjenta i po stabilizacji nieprzytomnego,
   gdy gra oferuje cel i dostępne są AP oraz ładunek. Porównać kod, liczbę
   celów, tożsamość pacjenta, obsługę i pola delegata. Przy pierwszym
   odrzuceniu `Removal.ApplyChanceFn` nadal oczekujemy braku oceny pacjenta.
   Sama zgodność z CDO nie może spowodować wydania rozkazu.
4. Gas Station z widocznym Faceless i możliwym zwykłym strzałem za ostatni
   AP. Przy `custom_tick` porównać wszystkie trzy pola, liczbę dodatkowych
   efektów, `tick_heal` i HP celu po rozpoczęciu jego tury. Oczekujemy
   `base=adjusted` dla odrzuconej regeneracji. Sprawdzić również przypadek
   bez rany przed strzałem i z raną co najmniej 2 HP.
5. Oddzielić brak okazji, wcześniejsze odrzucenie i brak wybranego markera.
   Wyłączyć kody przed autoplayem. Po zmianie misji lub wczytaniu gry
   nie przenosić odczytów z poprzedniej historii. Zachować ZIP z próby.
   Kompilacja i obserwacja w grze są osobnymi etapami potwierdzenia.
