# Natywne wyniki obrażeń w historii (#300)

Gas Station w v67 zawiera kilka spadków HP między obserwacjami żołnierzy.
Gracz potwierdził działanie chmury Poison Spit. Raport potrzebuje odczytu
pojedynczych natywnych wpisów także wtedy, gdy klatka zadania obrażeń nie
jest wykonaniem zdolności.
[Uzupełnienie raportu](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-7599549231)

## Kontrakt rejestratora

- Odczyt działa w zwykłym przejściu zatwierdzonych klatek po rozpoczęciu
  obserwacji. Bierze jednostki zmienione w danej klatce, należące do gracza
  przed zmianą lub po niej. Na końcu ich listy `DamageResults` rozpoznaje
  wpisy z dokładnie tym samym natywnym kontekstem. Zapisane wcześniej
  wpisy, również po wznowieniu obserwacji, są pomijane. Reset listy
  pozwala ponownie użyć indeksu wpisu, a klucz nadal odróżnia klatkę.
- Wpis `damage_result` ma `damage_key=klatka:cel:indeks`. Pole
  `damage_group=klatka:cel` łączy go z dotychczasowym `result`
  albo `result_target`. Jedna grupa może zawierać wiele wpisów.
  Rekord zawiera natywne obrażenia po osłonie i pancerzu, punkty
  pochłonięte przez tarczę, mitygację, utratę pancerza i informację
  o odporności. Natywne obrażenia mogą przekroczyć rzeczywisty ubytek HP,
  na przykład przy dobiciu lub Stasis po trafieniu. Rzeczywiste stany
  HP i tarczy z obu stron klatki są zapisywane jako zmiana netto
  tylko przy jednym pełnym wyniku i dostępnej poprzedniej klatce.
- Dane sprawcy, zdolności, przedmiotu i odwołania do efektu wymagają
  własnego lub widocznego sprawcy w klatce wyniku. Przy ukrytym źródle
  pozostaje ogólny typ obrażeń, jeśli jest znany, np. trucizna, ogień
  lub wybuch. Nietypowa nazwa typu, która mogłaby ujawnić sprawcę, też
  podlega ukryciu. Klasa kontekstu odróżnia upadek, wykonanie zdolności
  i pozostałe sytuacje bez ujawniania ukrytej zdolności.
- Budżet to 256 odwiedzonych jednostek w jednej klatce, 64 wpisy jednego
  celu, 128 wpisów klatki i 16 typów w rekordzie. Przekroczony lokalny
  limit zostawia `damage_history_gap` lub flagę typów. Globalny
  `limit` nadal oznacza niepełną historię działań. Skojarzenie
  mechanizmów i uzupełnianie podsumowania obrażeń należy do #298.

Kontrakt SDK opiera się na `XComGameState_Unit.TakeDamage`,
natychmiastowych wynikach odporności w `X2Effect_ApplyWeaponDamage`,
powiązaniu obrażeń od upadku w `XComGameStateContext_Falling` oraz
scalaniu kilku trafień w tej samej klatce przez `X2Effect_VoidConduit`.

## Próba Windows WOTC

Po wspólnej kompilacji porównać w Gas Station nałożenie zatrucia, każde
potwierdzone późniejsze trafienie i pozycje HP w kolejnych turach. Zapisać
oddzielnie obrażenia pochłonięte przez tarczę i każde nieustalone źródło.
W Trainyard porównać klatkę, pole i natywny wynik detonacji, nawet gdy zapis
zdolności pochodzi z innej klatki. Przy ponownym odczycie klatki sprawdzić,
że klucz pojawia się raz, a przy braku obserwacji zachować stan nieustalony.
