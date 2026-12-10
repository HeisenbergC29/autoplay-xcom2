# #292 — dokładna przyczyna odrzucenia pierwszego efektu Stasis

Baza `9cd38bfd795c2c8d8493c3f1ba0149c5eba2c49d`.
[Zadanie #292](https://github.com/HeisenbergC29/autoplay-xcom2/issues/292) ·
[Raport v67](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-7595874051).

## Dowód i granica rozpoznania

Na Trainyard w v67 odnotowano 48 blokad `bind_cleanup`, w tym
10 wpisów `AA_Success` z wejściem gracza. D52 miał dwa cele.
Dotychczasowy zapis nie wskazywał, które pole pierwszego efektu
nie spełniło kontraktu. Nie dowodzi to błędnego kosztu AP ani
tego, że kontrola byłaby najlepszą akcją na którymś z tych celów.

Dostarczone źródła WOTC (`X2Ability_PsiOperativeAbilitySet.Stasis`,
`X2Effect`, `X2Effect_RemoveEffects`, `X2Ability_Viper` i
`X2AbilityTemplate.AddTargetEffect`/`SetEffectName`) potwierdzają:

- Pierwszy efekt jest dokładną klasą `X2Effect_RemoveEffects`.
  Fabryka dodaje tylko `BindSustainedEffectName`, którego domyślna
  wartość w Viperze to `BindSustainedEffect` (nie `BindSustained`).
- Z klasy bazowej dziedziczy aplikację przy trafieniu, brak aplikacji
  przy pudle i brak obrażeń. Brak nadpisań szansy, delegata, progów
  contest i tablic warunków/typów obrażeń. `bCleanse=true`,
  `bCheckSource` bez nadpisania (domyślnie false).
- AddTargetEffect nazywa efekty trwałe, po czym dodaje je do listy;
  nie zmienia tych pól jednorazowego RemoveEffects.
- Następny efekt to trwała `X2Effect_Stasis`, jedna tura źródła,
  koszt zdolności to 1 AP. TLE nadaje stockową zdolność Stasis.

W udostępnionych źródłach nie ma potwierdzonego odstępstwa od tej
semantyki, które wyjaśniałoby `bind_cleanup` w uruchomionej grze.
Nie rozszerzamy rozpoznawania na podstawie samej nazwy ani
nieudowodnionej hipotezy o szablonie po kompilacji.

## Implementacja

`StasisApplicationMismatch` sprawdza poprzednie warunki zwykłego
efektu w tym samym porządku. `IsPlainStasisEffect` używa dokładnie
tej funkcji, także przy weryfikacji trwałej Stasis i przywracania
AP przez Revival. `StasisBindCleanupMismatch` sprawdza klasę,
zwykłą aplikację, `bCheckSource`, `bCleanse`, liczbę typów obrażeń,
liczbę usuwanych nazw oraz dokładną oczekiwaną nazwę. Pusty
wynik oznacza spełnienie warunków; niepusty zachowuje dotychczasowe
odrzucenie `bind_cleanup`.

`DescribeStasisAvailability` dodaje do istniejącego wiersza
`ability` przy tej bramce trzy pola: `stasis_cleanup_field`,
`stasis_cleanup_expected`, `stasis_cleanup_observed`. Przykład
syntetyczny (nie wynik Trainyard):

```
|stasis_ability_id=126|stasis_template_gate=bind_cleanup|stasis_cleanup_field=EffectNamesToRemove[0]|stasis_cleanup_expected=BindSustainedEffect|stasis_cleanup_observed=Unconscious
```

Wartości logiczne to 0/1, długości i progi to liczby, klasa/nazwa
jest odczytana z obiektu, delegat to obecność/brak (bez wywołania).
Formatter zastępuje `|` przez `/`, a CR/LF przez spację, jak
istniejący bezpieczny zapis reportera. Tylko pierwsza niespełniona
bramka ma szczegóły. Obca zdolność, brak pary efektów i wcześniejszy
warunek kosztu/warunków celu nie dostają błędnej diagnozy cleanup.
Bez nowych wierszy, bez zmiany formatu rekordu v1, bez zmiany
odcisku dostępności ani podsumowania analizatora. Surowe wiersze
`ability` pozostają źródłem trzech nowych pól. Rozpoznana zdolność
nadal musi przejść native AA i ocenę legalnego celu; decyzja o
wyborze oraz przyjęcie przez silnik są osobnymi dowodami.

## Testy i odbiór

Testy wykonują rzeczywiste ciała metod UC przez adapter składni,
z kontrolowanymi granicami natywnymi. Warianty 17 przypadków
odrzucenia obejmują brak/inną/podziedziczoną klasę, wszystkie pola
aplikacji, cleanup i złą nazwę. Sprawdzają kolejność bramek i
właściciela, zapis z separatorami i parser rekordu, dwa cele w
normalnym ChooseAction, zmieniony koszt i czas, konkurencyjny
strzał oraz brak AP. Dodatkowy test kontraktu prywatnego SDK
sprawdza domyślne pola i dokładną nazwę Viper; test Revival
chroni wspólny predykat przywracania AP. W fixture poprawiono
wcześniejszą sztuczną nazwę BindSustained na rzeczywistą nazwę.

Po odbiorze LEAD i natywnej kompilacji WOTC ponowić próbę
Trainyard na Dowódcy. Dla każdej nowej `bind_cleanup` zachować
trzy pola z surowego wiersza `ability` oraz kontekst zdolności,
kod AA i liczbę celów. Jeżeli `recognized`, sprawdzić
`stasis_evaluation` i końcowy `chosen`/`accepted` osobno. Sam
kwalifikowany cel nie oznacza, że Stasis powinna wygrać ranking.
Dopiero konkretna rozbieżność runtime uzasadnia osobną decyzję
LEAD o zmianie wspieranego kontraktu. Natywne make i gra NOT RUN.
