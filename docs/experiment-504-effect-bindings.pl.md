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
