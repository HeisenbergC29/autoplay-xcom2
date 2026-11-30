# #187 — dokończenie jednej oceny rozstawienia przed kontaktem

Baza `2e1ca5956ba9fe74a78a931a2be022b1964bfe7d`, marker
`mission-report-v59` bez zmiany. [Zadanie #187](https://github.com/HeisenbergC29/autoplay-xcom2/issues/187) ·
[Próba #4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4) ·
[PR #191](https://github.com/HeisenbergC29/autoplay-xcom2/pull/191).

## Dowód i ograniczenie

Gas Station v59: pierwszy zwykły Caution i brak kwalifikowanego
rozstawienia; `aoe_alt_state=budget_unknown` i
`aoe_alt_stage=decision_budget` innego żołnierza. Pierwsze Poison Spit
objęło dwie osoby. Nie znamy legalności ani korzyści tej konkretnej trasy.
Surowy raport pozostaje u LEAD.

## Mechanizm

Nie zmieniamy udziałów zwykłego planowania #140/#168. Wybieramy
niewydaną, a nie z góry zarezerwowaną część budżetu. Dzięki temu
nie odbieramy żadnego sprawdzenia zwykłym ruchom. Przy braku reszty
nie ma dodatkowej oceny; nie zakładamy, że to wystarczy w Gas Station.

CanRetainBudgetPreparation dopuszcza wyłącznie first-blue w zwykłym
priorytetowym kontekście z kompletnym snapshotem, ścieżkę 2–64 pól
i Unknown decision_budget, kiedy udział lokalnych pól jest krótszy
od drogi, a wspólne pary i LOS nie są wyczerpane. AssessRoute na tym
wczesnym warunku nie wydaje żadnej pary, pola ani LOS. Nie próbujemy
wznawiać częściowo sprawdzonej geometrii, native_peek_unverified,
detector_pair_budget ani innych przyczyn.

ChooseMove przechowuje tylko pierwszy kwalifikowany natywny prefiks
lub, gdy go nie ma, jeden już zbudowany lokalny wariant. Prefiks
przeszedł dotychczasowe bramki legalności, wsparcia, zagrożeń,
ekspozycji końca, osłony, ukrycia i zakazu powrotu. Lokalny wariant
musi przejść te same dotychczasowe bramki swojej ścieżki, mieć
niezerowy konstruktywny przyrost nawet po karze Unknown i brak
ryzyka osłony/ukrycia; nie przywracamy odrzuconych próbek. Wyjściami
są stock array<TTile>, float i TTile, bez obcej struktury. Wyjścia
resetują się przy każdym wejściu. Ocena przygotowania odpowiada
istniejącej ocenie Clear (prefiks przed karą kontaktu, ta sama kara
pamięci i floor; lokalny wariant z powrotem tej samej kary Unknown).
Zwykły wynik pozostaje niezmieniony i nie przyznajemy ticketu.

MakeDecision zachowuje jednego świadka w kolejności skanu jednostek.
Próba dokończenia występuje najwyżej raz, dopiero po zwykłej konkurencji,
w MayPrepare, bez istniejącego kwalifikowanego Clear i bez pilnego
leczenia/celu/ratunku/ewakuacji/ucieczki z trucizny, walki lub aktywnego
patrolu. Nie wybieramy kolejnego świadka po niepowodzeniu pierwszego.
Korzystamy wyłącznie z pozostałych wspólnych pól, rutynowych par,
LOS i budżetu pełnej osłony/wybuchów. TryFinishBudgetPreparation
sprawdza aktualną historię i początek ścieżki, preflight par i pól,
następnie wykonuje AssessRoute z istniejącym snapshotem, a dla Clear
normalne BlueRouteExposureSafe i BlueRouteExplosiveSafe. Odczyt
zagrożeń filtruje istniejące referencje snapshotu zamiast enumerować
ponownie całą mapę. Nie ma nowego wyszukiwania drogi ani losowania.
Przy pełnej kwalifikacji istniejące CanUseMove i ComparePreparation
rozstrzygają rzeczywisty koszt AP/ruchu i zmianę liczby potencjalnych
wspólnych trafień. Istniejący limit przygotowań i rezerwa AP bez zmian.

## Testy i próba w grze

Testy uruchamiają rzeczywiste fragmenty normalnego wejścia, podziału
budżetu, planowania, AssessRoute, pełnych bramek blue, kontroli
końca, ComparePreparation i zapisu chosen z kontrolowanymi
odpowiedziami natywnymi. Przypadek bazowy: 27 pól wspólnych, pierwszy
Caution41 wydaje 8 pól, drugi dostaje udział 9 i pomija drogę 10-krokową
bez wydania pracy. Trzecia alokacja nie wydaje reszty. Po zwykłym
wyborze pozostaje 19 pól; pełny Clear zużywa 10 pól, 80 par i 10
sprawdzeń pełnej osłony, wynik istniejącego ComparePreparation to 46
dla zwykłej oceny33. Bez świadka zostaje Caution41. Osobny przypadek
lokalnego wariantu i weta bezpieczeństwa; przy Caution, nadal Unknown,
braku redukcji par, niepełnych limitach lub pilnym kontekście pozostaje
pierwotny wybór. Raport używa istniejących pól; w razie nieudanej próby
pierwotny ślad budżetu nadal opisuje faktyczne wcześniejsze pominięcie.

W Gas Station na Dowódcy sprawdzić pierwszy wybrany ruch i
`route_contact_assessment`, `aoe_preparation`, `aoe_alt_state/stage`
oraz końcowe liczniki pól/par/LOS; jeśli poprawa rozstawienia wygrywa,
oczekujemy `prepared` i zarezerwowanego AP, nie obietnicy wygranej
ani uniknięcia Poison Spit. Brak niewydanego budżetu oznacza brak
próby, a nie dowód braku bezpiecznej drogi. Pełny prywatny audyt,
Windows WOTC make i gra NOT RUN przez HELPER. Wyniki CI i HEAD w PR.
