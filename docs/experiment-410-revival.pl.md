# Rozpoznawanie Revival Protocol w raporcie (#410)

W v111 gra zwróciła `AA_Success` i jeden cel, ale wybrana przez mod
klasyfikacja to `handler=unhandled`. W starym formacie nie zapisano tożsamości
tego celu ani pierwszej przyczyny odrzucenia. Sam status dostępności nie
przesądza o wyniku oceny pacjenta.

## Porównanie ze źródłami WOTC

- `X2Ability_SpecialistAbilitySet.RevivalProtocol` definiuje defensywną akcję
  gracza, `DeadEye`, `SingleTargetWithSelf`, jeden AP i jeden ładunek.
  `X2Ability` ustawia uwzględnianie siebie na stylu `X2AbilityTarget_Single`.
  Nie jest to osobny typ celu. Domyślna metoda `X2TargetingMethod_TopDown`
  w `X2AbilityTemplate` nie wymaga ścieżki.
- `X2AbilityCost_ActionPoints` ma domyślne dozwolone rodzaje AP.
  `X2AbilityCost_Charges` ma koszt jednego ładunku. Nie mylić tego kosztu
  z początkowym zapasem ani z bieżącą dostępnością.
- `RemoveAdditionalEffectsForRevivalProtocolAndRestorativeMist` tworzy
  `X2Effect_RemoveEffectsByDamageType` z listą usuwanych stanów, w tym
  nieprzytomnością. `DamageTypesToRemove` opisuje typy usuwane przez efekt.
  Sprawdzane przez mod `DamageTypes` jest innym polem. Klasa bazowa
  `X2Effect_RemoveEffects` domyślnie ustawia `bCleanse`. Rozszerzenie ustawia
  `ApplyChanceFn` na `DamageTypesRelevant`. Sprawdzamy tożsamość delegata
  bez jego wywoływania. Po oczyszczeniu występuje `X2Effect_RestoreActionPoints`.
- `X2Condition_RevivalProtocol` przewiduje panikę, dezorientację, oszołomienie
  i nieprzytomność. Obecne `ScoreRevivalTarget` dopuszcza jedynie
  nieprzytomnych i osobno sprawdza legalność. Ocena celu pozostaje bez zmian.
- `X2Helpers_DLC_Day60` oraz `X2Helpers_DLC_Day90` dodają m.in. warunki
  wykonawcy i wyjątki zużycia AP. Nie znaleziono w ich procedurach
  `OnPostAbilityTemplatesCreated` obowiązkowego trzeciego efektu celu dla Revival.

Porównanie deklaracji nie ujawnia pewnego powodu odrzucenia z v111.
Właściciel konkretnej instancji, końcowa postać szablonu po inicjalizacji
gry oraz zgodność delegata wymagają zapisu z gry.

## Odczyt od mission-report-v112

`APX_MissionRecorder.RecordAvailability` zachowuje dotychczasową częstotliwość
zapisu i dopisuje pola do istniejącego `event=ability` dla sojusznika.
Szukaj `revival_ability_id` i `revival_template_gate`. Obejmujemy standardową
nazwę nawet przy braku szablonu oraz zdolności o innej nazwie z uporządkowaną
parą oczyszczenia i przywrócenia AP. Nazwa służy wyłącznie do wskazania
wpisów do obserwacji. Brak instancji zdolności nadal oznacza brak wpisu.

| Wartość | Interpretacja |
| --- | --- |
| `ability_owner` | Identyfikator właściciela oferty nie odpowiada jednostce. |
| `missing_template` | Rozpoznana nazwa bez dostępnego szablonu. |
| `mismatch` | Pierwsze niespełnione wymaganie w dotychczasowej kolejności. |
| `recognized` | Mechanizm spełnia warunki. Legalność, dobór celu i wycenę sprawdza się oddzielnie. |

`revival_field` i `revival_observed` określają pole i jego zaobserwowaną
wartość. Flagi zapisano jako 0 lub 1, brak wpisu jako `absent`.
`Removal.ApplyChanceFn=unexpected` oznacza niezgodną tożsamość obecnego
delegata. Nie dowodzi, że delegat wykonał jakąkolwiek operację.
Dla przykładu `revival_field=AbilityTriggers.Length|revival_observed=2`
oznacza dwa wyzwalacze przy wymaganym jednym. Przykład jest syntetyczny.

Wcześniejszy format v111 nie zawiera przyczyny. Rejestrator pomija identyczne
migawki dostępności. Sama zmiana wnętrza szablonu bez zmiany dostępności
nie wymusza wpisu. Każdy odczyt dotyczy chwili zarejestrowania oferty.

## Weryfikacja

1. W ramach wspólnej próby skompilować wskazane przez LEAD źródła w Windows
   WOTC i sprawdzić oznaczenie wersji. Uruchomić Legacy Operations z samym modem.
2. Przy specjaliście z Revival Protocol sprawdzić pierwszy wpis dostępności
   i późniejszą zmianę po pojawieniu się legalnego celu. Zapisać również próbę,
   w której nie było dostępnego pacjenta.
3. Porównać `unit`, `ability`, `code`, `input`, `targets` i `handler` z nowymi
   polami. Przy odrzuceniu zanotować pierwszy warunek i wartość. Sprawdzić,
   że niezwiązane akcje nie otrzymały tych pól i Stasis ma własne oznaczenia.
4. W analizie ZIP można użyć `tools/analyze-mission-log.py` z `--launch-only`
   i `--json`. Pola znajdują się w obiektach `records`. Próba bez odpowiedniej
   oferty nie potwierdza przyczyny odrzucenia.

Testy przenośne wykonują przetłumaczone fragmenty UnrealScript z atrapami
natywnych API i analizatorem raportów. Testy z SDK sprawdzają deklaracje.
Weryfikacja w kompilatorze WOTC i w grze pozostaje do wspólnej próby.
