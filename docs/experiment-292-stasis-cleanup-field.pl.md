# #292 — rozpoznanie Stasis po modyfikacji Alien Hunters

Baza `9cd38bfd795c2c8d8493c3f1ba0149c5eba2c49d`.
[Zadanie #292](https://github.com/HeisenbergC29/autoplay-xcom2/issues/292) ·
[Raport v67](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-7595874051).

## Przyczyna potwierdzona w źródłach SDK

Trainyard v67: 48 odczytów `bind_cleanup`, w tym 10 AA_Success
z wejściem gracza. D52 miał dwa cele; odrzucenie nastąpiło przed
ich oceną. Pierwsza analiza samego XComGame i TLE nie wykazała
odstępstwa od bazowej definicji. Dalsza analiza DLC_2 ujawniła
rzeczywistą modyfikację natywnego szablonu.

- `XComGame/Classes/X2Ability_PsiOperativeAbilitySet.uc`, fabryka
  Stasis: pierwszy efekt dokładnej klasy X2Effect_RemoveEffects,
  jedna nazwa z X2Ability_Viper.default.BindSustainedEffectName
  (BindSustainedEffect), drugi efekt X2Effect_Stasis na jedną turę
  źródła, koszt 1 AP. TLE nadaje stockową zdolność Stasis.
- `DLC_2/Classes/X2DownloadableContentInfo_DLC_Day60.uc`,
  OnPostTemplatesCreated wywołuje OnPostAbilityTemplatesCreated.
- `DLC_2/Classes/X2Helpers_DLC_Day60.uc`, OnPostAbilityTemplatesCreated
  odwiedza warianty szablonów dla wszystkich trudności. W przypadku
  Stasis dodaje do pierwszego RemoveEffects dwie nazwy z natywnych
  klas Królów: IcarusDropGrabbeeEffect_Sustained (Archon) i
  KingBindSustainedEffect (Viper).
- `DLC_2/Classes/X2Ability_DLC_60ArchonKing.uc` i
  `X2Ability_DLC_Day60ViperKing.uc` potwierdzają dokładne wartości
  domyślne obu identyfikatorów. `X2Effect_RemoveEffects.ShouldRemoveEffect`
  rozpoznaje nazwę przez przynależność do tablicy, nie przez kolejność.

Zatem przy aktywnym stockowym hooku lista zawiera trzy nazwy,
a wcześniejsza bramka wymagała jednej. Ta konkretna różnica
odtwarza `bind_cleanup` bez ingerowania w stan gry. Raport v67
nie zawierał wartości konkretnego pola; zatem nie twierdzimy,
że wszystkie 48 wpisów zostało niezależnie odtworzonych w grze
lub że legalna Stasis zawsze powinna wygrać ranking.

## Implementacja

`StasisCleanupNamesMismatch` przyjmuje wyłącznie:
1. Jedną nazwę bazowej więzi Viper (z natywnego default).
2. Trzy różne, zweryfikowane nazwy: bazową, IcarusDropGrabbeeEffect_Sustained
   i KingBindSustainedEffect. Kolejność nie wpływa na semantykę
   natywnego RemoveEffects.

Nazwy dwóch efektów DLC są stałymi nazwami semantycznymi,
zweryfikowanymi testem prywatnego SDK. Nie dodajemy importu
klas DLC ani zależności pakietowej. Nie rozpoznajemy zdolności
po nazwie szablonu. Niepełny zestaw, dodatkowe nazwy,
powtórzenia i inny efekt pozostają odrzucone. Pozostałe warunki
aplikacji, dokładnej klasy, cleanse/source, typów obrażeń,
liczby efektów, kosztu, czasu, legalności celu i punktacji
pozostają bez zmian.

`StasisApplicationMismatch` jest wspólnym predykatem zwykłej
aplikacji, także dla trwałego efektu Stasis i AP przywracanych
przez Revival. `StasisBindCleanupMismatch` zachowuje kolejność
sprawdzania poprzednich pól i deleguje walidację nazw. Pusty
wynik oznacza spełnienie kontraktu; niepusty zachowuje
`bind_cleanup`. W tym przypadku `DescribeStasisAvailability`
dopisuje do istniejącego wiersza `ability` pierwsze pole,
oczekiwaną i obserwowaną wartość. Przykład syntetyczny:

```
|stasis_template_gate=bind_cleanup|stasis_cleanup_field=EffectNamesToRemove.Length|stasis_cleanup_expected=1_or_3|stasis_cleanup_observed=2
```

Dla niedozwolonej nazwy podajemy jej indeks, zestaw dozwolonych
nazw i odczytaną nazwę. Przy duplikacie oczekiwanie to unique_name.
Wartości logiczne to 0/1, delegaty są obecne/nieobecne (bez
wywołania). Formatter usuwa separatory rekordów i CR/LF z
wartości według istniejącego zapisu reportera. Brak zmian
schematu v1, odcisku dostępności i podsumowania analizatora.
Surowy wiersz ability zawiera trzy dodatkowe pola. Inne
wcześniejsze bramki nie dostają błędnej diagnozy cleanup.

## Testy i odbiór

Weryfikacja wykonuje rzeczywiste funkcje UC przez adapter
składni, z kontrolowanymi granicami natywnymi. Obejmuje 17
pierwotnych wariantów odrzucenia, dokładną kolejność i wartości,
podstawowy i pełny zestaw (wszystkie 6 permutacji), brakujące,
dodatkowe, obce i powtarzające się nazwy, bezpieczny zapis i
parser, niezmieniony wspólny predykat Revival. Prywatne testy
SDK potwierdzają dziedziczone defaulty, bazową fabrykę i TLE;
wykonują rzeczywisty fragment przypadku Stasis z hooka DLC_2
na bazowym fixture, odczytując domyślne nazwy z natywnych klas,
a następnie przekazują otrzymany szablon do rzeczywistego
planera. E2E z dwoma celami sprawdza poprawny wariant DLC,
złe nazwy, koszt 2 AP, czas 2 tur, zwycięstwo konkurencyjnego
strzału i natywną odmowę AP. Nie wykonuje natywnego silnika.

Po odbiorze LEAD i natywnej kompilacji WOTC na wspólnej paczce
ponowić Trainyard na Dowódcy. Sprawdzić, czy natywnie legalne
wiersze Stasis po hooku mają recognized i przechodzą do
stasis_evaluation. Osobno sprawdzić, czy akcja wygrała i czy
silnik ją przyjął (chosen/accepted). Jeśli wystąpi bind_cleanup,
zebrać nowe pola razem z kontekstem i liczbą celów. Jeśli
Stasis jest legalna, ale przegrywa ranking, nie mylić tego
z błędem rozpoznania. Natywne make i gra NOT RUN.
