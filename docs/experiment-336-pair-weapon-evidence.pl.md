# Odczyt broni pary przed kontaktem

[Zadanie #336](https://github.com/HeisenbergC29/autoplay-xcom2/issues/336) rozwija
[wyszukiwanie pary niezależnej od wykonawcy otwarcia](experiment-321-poison-pair-before-contact.pl.md).
W zapisie `chosen` dla ruchu misyjnego pole `short_partner_gate` podaje wspólny
wynik poszukiwania. Może on dotyczyć kilku par. Szczegóły sprawdzenia broni
trafiają do tego samego `route_contact_assessment`.

## Próba Windows WOTC

1. Na początku misji bez pilnego celu ustaw dwóch sojuszników w zasięgu
   wspólnej chmury. Zachowaj obu po dwa AP. Przygotuj strzelca z akcją za
   dwa AP i partnera z akcją za jeden AP. Otwierający może być trzecią osobą.
2. Przy propozycji ruchu otwierającego kontakt sprawdź kolejność badania
   par. Powiąż identyfikatory z własnymi żołnierzami i sprawdź, czy
   stacjonarny strzelec zachowuje AP po wybraniu ruchu partnera.
3. Porównaj sytuację z linią strzału na końcu ruchu i z przesłoniętą linią.
   Gdy propozycja odpada, odczytaj etap odrzucenia oraz dostępne dane
   o broni w zapisie wybranego ruchu. Ustal oddzielnie, czy gra udostępniła
   faktyczny strzał lub reakcję po ruchu.
4. Sprawdź wspólny budżet widoczności i wynik ponownej oceny trasy.
   Brak danych nie potwierdza ani bezpiecznej drogi, ani nieuchronności zatrucia.
