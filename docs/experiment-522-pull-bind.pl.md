# #522 · Co potwierdza przyciągnięcie Vipera

## Gas Station, S9 w v141

W D45 znacznik Q3944 zapisał na początku trasy przyciągnięcie 64264,
`origin_bind=0` i wartość ochrony 2,4 przy 20 obrony. Log nie zawiera
powodu zera. W tej samej misji działania Vipera 63509 miały trzy różne
przebiegi.

| Decyzja | GetOverHere | Bind 64257 | BindSustained 64270 |
| --- | --- | --- | --- |
| Po D44 | H1317, 55%, trafienie w 63486 | H1320, śmierć grenadiera | Brak |
| Po D46 | H1423, 5%, pudło do 63468 | Brak po tym pudle | Brak |
| Po D47 | H1494, 55%, trafienie w 63468 | H1497, obrażenia specjalisty | H1557, następna tura |

Druga obserwacja dotyczy Vipera 63497. Utrata widoczności w D3
poprzedziła trafienie 95% w H187 po D7 oraz Bind 64172 w H190.
Wyniki opisują kolejne stany gry. Do oceny wcześniejszego zagrożenia
wolno użyć tylko danych dostępnych w danej decyzji.

## Co dało się odtworzyć

W v146 wystarczał jeden brakujący szablon w zestawie zdolności
przeciwnika, aby stracić informację o powiązaniu z Bind. W próbie
kontrolnej przy 20 obrony ochrona przed samym przyciągnięciem była
warta 2,4. Po przywróceniu dowodu związania wartość ochrony wzrosła
do 7,2, a łączna ocena Aid Protocol z 32,4 do 37,2. Są to punkty
planisty. W teście użyto osobnej rozpoznanej reakcji strzeleckiej.
Gdy kontakty pozostają niepełne, wcześniejsze zabezpieczenie nadal
może zablokować przestawienie ruchu i ochrony.

Zapis v141 nie pozwala ustalić, czy w Q3944 brakowało takiego szablonu,
czy zawiódł inny warunek. Nie przeliczamy wstecz wyniku misji.

## Podstawa w SDK WOTC

1. `XComGameState_Ability.GetMyTemplateName` zwraca nazwę zapisaną
   w stanie. Opis natywnego `XComGameState_Unit.FindAbility` porównuje
   ją z nazwą poszukiwanej zdolności. W v147 osobna nazwa bez dostępnego
   szablonu może wykluczyć konflikt, jeśli potwierdzono bieżący stan,
   ID, właściciela i brak usunięcia. Nazwa sama nie może potwierdzić
   związania. Odrzucamy nieznaną tożsamość, rozbieżność nazwy z szablonem,
   duplikat i brak szablonu poszukiwanej zdolności.
2. `X2Ability_Viper.CreateGetOverHereAbility` nadaje strzelcowi jeden
   `GOHBindActionPoint`. `X2Effect_ImmediateAbilityActivation` wskazuje
   umiejętność źródła i ogranicza ją do odbiorcy efektu. Wymagamy
   potwierdzonego zadziałania efektów na trafienie, bez dodatkowego
   losowania. Planista nie wywołuje funkcji efektów.
3. `CreateBindAbility` przyjmuje ten typ punktu. Wymaga jednego punktu
   i zużywa pozostałe. Sprawdzamy jawne pola kosztu, mechanizm DeadEye,
   pojedynczy cel, ograniczenie mobilności z `CreateBoundStatusEffect`
   oraz usuwanie statusu z celu przez `X2Effect_ViperBindSustained`.
   Obrażenia z późniejszego `CreateBindSustainedAbility` pozostają
   oddzielnym zdarzeniem. Nie doliczamy ich do wyceny przyciągnięcia.
4. Dopiero `XComGameState_Effect.OnFireImmediateAbility` po zmianie
   stanu sprawdza dostępne akcje, `AA_Success` i pierwotnego odbiorcę
   na liście legalnych celów. W grze mogą przeszkodzić m.in. brak
   wolnego sąsiedniego pola, odległość i widoczność. Planista nie
   sprawdza prywatnych zasobów ani listy akcji wroga. Możliwość
   wykonania akcji pozostaje niepotwierdzona.

## Jak czytać zapis v147

W `aid_timing` przedrostki `origin`, `end` i `other` dotyczą odpowiednio
początku trasy, jej przewidywanego końca i alternatywnego odbiorcy.
`pull_history` oraz `pull_cast` wiążą próbkę z decyzją. `pull_ready=unverified`
oddziela deklarację od faktycznej dostępności. Pola `enemy` i `pull`
wskazują źródło i przyciągnięcie, `link` rozpoznaną umiejętność
następczą, a `bind` umiejętność uwzględnioną w premii za kontrolę.
Pole `chain` pozwala rozróżnić m.in. następujące przypadki.

| Przykładowy powód | Znaczenie |
| --- | --- |
| `immediate_absent` lub `link_absent` | Brak deklaracji aktywacji lub odpowiedniej pozycji w sprawdzonym zestawie |
| `link_unverified`, `link_duplicate`, `link_unloaded` | Niepotwierdzona tożsamość, duplikat lub znana nazwa bez szablonu powiązanej zdolności |
| `immediate_source`, `immediate_target`, `immediate_hit` | Niewłaściwe źródło, inny zakres celu lub niepotwierdzone warunki trafienia |
| `bound_mobility`, `sustain_cleanup` | Niepotwierdzona redukcja mobilności lub usuwanie statusu |
| `grant_point`, `cost_point` | Niewłaściwa liczba lub typ przyznanych punktów albo niezgodny typ kosztu |
| `declared` | Potwierdzony warunkowy związek przyciągnięcia z kontrolą |

Pozostają dotychczasowe limity 16 kontaktów, 128 zdolności na jednostkę,
32 elementów badanej listy efektów i 32 rozpoznanych możliwości
przyciągnięcia na ocenę. Każdy szablon kontroli sprawdzamy raz w danym
odczycie. Położenia korzystają z tych samych danych. Dla każdej pozycji
wybieramy największą premię. Nie sumujemy wariantów. Brak próbki nie
potwierdza bezpieczeństwa po ruchu przeciwnika.

## Próba zbiorcza

Na końcowej kompilacji Windows WOTC odtworzyć odpowiednik D3 oraz
D42–47 na Dowódcy. Wyłączyć kody przed autoplayem. Zachować zapis
przed decyzją o ochronie oraz po trafieniu i pudle. Osobno sprawdzić
natychmiastowe związanie, późniejsze podtrzymanie i sytuację, w której
przyciągnięcie nie prowadzi do związania. Porównać `pull_control`
z właściwym znacznikiem `aid_timing` i sprawdzić zgodność właściciela,
historii, przyznanej premii i wartości `chain`. Gdy `bind=0`, zapisać
przyczynę i ID powiązania. Oddzielnie zestawić późniejsze wyniki
z ich rzeczywistymi źródłami obrażeń.
