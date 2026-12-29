# Kompilacja WOTC v202 po PR #645

Pierwsza próba budowania [paczki v202](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8186738604) zakończyła się podczas analizy UnrealScript. Przekazany `mod-make.log` zawiera jeden błąd i zero ostrzeżeń. Komunikat `APX_ConeReplies.uc(51) 'Var' is not allowed here` pojawia się ponownie w podsumowaniu. Lokalizacja odpowiada wersji `9a8c6436b4cb0a450bf791f13cb3a3e1bcc0e4b5`. Sam dziennik nie zawiera SHA.

W [#649](https://github.com/HeisenbergC29/autoplay-xcom2/issues/649) przeniesiono dwie deklaracje `var privatewrite int` z wierszy 51–52 przed `Decline` i `DescribeRefusal`. Zachowano typy, dostęp, kolejność pól i treść metod. Taktyka i format `mission-report-v202` pozostały bez zmian.

## Sprawdzenie

1. Test `ClassFieldOrderTests` sprawdza niedozwoloną kolejność i odwrotny przypadek. W pierwotnej paczce kontrola wszystkich klas wskazuje oba wiersze w jednej klasie. Test wiersza poleceń wykonuje audyt na tymczasowym drzewie przykładowych klas i sprawdza kod wyjścia przed poprawką oraz po niej.
2. Lokalny `tools/check-sdk-references.py` sprawdza teraz również kolejność pól. Analiza tekstu źródłowego nie weryfikuje wszystkich reguł kompilatora.
3. Na Windows rozpakować poprawione źródła z [#4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4) i ponowić [budowanie WOTC](trial-v202.pl.md). Zachować nowy `.build/mod-make.log`. Po udanej kompilacji sprawdzić w grze po F8 wpis `revision=mission-report-v202` i przeprowadzić tę samą próbę zbiorczą. Pierwsza kompilacja przerwała się przed pełną kontrolą kodu.
