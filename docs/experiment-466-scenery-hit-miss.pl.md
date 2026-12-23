# Wybór pozycji przy wybuchowym obiekcie po trafieniu lub chybieniu

[#466](https://github.com/HeisenbergC29/autoplay-xcom2/issues/466) · 7A ·
`mission-report-v135` · baza v134 `d16ba34f83d6bec69dc74a7317e2f8c2dbeac95b`

W SDK WOTC `X2Ability.ApplyEffectsToWorld` (wiersze 512–562) sprawdza
`bApplyToWorldOnHit` i `bApplyToWorldOnMiss` dla każdego efektu. W
`X2Effect.uc` (28–31, 330–335) obie flagi są domyślnie włączone, choć
`bApplyOnMiss` dla jednostki jest wyłączone. Chybienie może więc uszkodzić
otoczenie. Samo ustawienie flagi nie gwarantuje wybuchu.

`APX_ExplosiveCoverKnowledge.DamagesScenery` pomija pusty wpis i efekt
z obiema flagami otoczenia wyłączonymi. Dla pozostałych zachowuje kontrolę
typu, kierunku i obrażeń z efektu lub przypisanej broni. Wystarczy jeden
pasujący efekt. Prognoza nie odczytuje przyszłego wyniku ataku.

## Porównanie wyboru trasy

W [teście](../tests/test_blast_bounds_v92.py) planista porównuje pola X=5
(zysk 18) i X=−4 (zysk 9). Widoczny obiekt na X=4 zagraża polom X=2…6
obrażeniami nominalnymi 5. Y i Z wynoszą 0. Z X=11 przeciwnik może przejść
na X=7 kosztem trasy 4 przy mobilności 6. Z dwóch założonych AP pozostaje
mu 1 AP na stożek o długości 3 pól, średnicy końca 5 pól i obrażeniach
otoczenia 15. To próba kodu UnrealScript w interpreterze z podstawionymi
wynikami natywnej trasy i widoczności.

| Flagi otoczenia | Warianty | Koszt X=5 w v134 → v135 | Wybrane X w v134 → v135 | Sprawdzenia trasy wroga w v135 |
|---|---:|---:|---:|---:|
| Obie wyłączone | 8 | 22 → 0 | −4 → 5 | 0 |
| Tylko trafienie | 8 | 22 → 22 | −4 → −4 | 1 |
| Tylko chybienie | 8 | 22 → 22 | −4 → −4 | 1 |
| Obie włączone | 8 | 22 → 22 | −4 → −4 | 1 |

Każdy wiersz obejmuje dwie klasy efektu i cztery kombinacje flag jednostki.
Koszt X=−4 zawsze wynosi 0. Bez obrażeń otoczenia wygrywa X=5. Aktywny
zapalnik nadal wyklucza lądowanie w obszarze wybuchu niezależnie od ataku.
Wybór innego pola podejścia wroga pozostaje poza zakresem 7A.

## Próba Windows WOTC po integracji

W Blast from the Past na Dowódcy porównać pole obok widocznego pojazdu
z podobnym polem poza zasięgiem wybuchu. Odnotować możliwość podejścia
i wykonania ataku stożkowego oraz wybraną pozycję. Przy chybieniu sprawdzić
osobno uszkodzenie obiektu i ubytek HP żołnierza w grze oraz w raporcie.
Symulacja nie ustala przyczyny wcześniejszych obrażeń w Gas Station.
