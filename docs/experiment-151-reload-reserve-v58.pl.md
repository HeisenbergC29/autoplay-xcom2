# #151 — rezerwa amunicji i rzeczywisty koszt Reload (v58)

Baza początkowa `3f581e235664857b9a62e0ab1275e76aa1bdd819` (v57).
Po review LEAD gałąź zsynchronizowana z `main` po #159:
`0b26e38f1be6715ea3f14f8deb29e4db3fffc3ef`.
[Przydział LEAD](https://github.com/HeisenbergC29/autoplay-xcom2/issues/151). Zanonimizowane
obserwacje v56: Cemetery T10–T11 pięć legalnych Reload, trzy
magazynki z jednym nabojem; ruch i Overwatch bez przeładowania.
T12 pięć Reload przy 1 AP i od 1 do 3 nabojów, następnie kontakt.
Police Station T3 pięć doładowań, także przy pięciu nabojach.
Brak danych o pojemności i efektywnym koszcie w tamtych raportach.
Nie czytano surowego raportu; nie stwierdzamy, że konkretne AP
zostały zmarnowane.

## Natywny koszt i zakres

Stock X2Ability_DefaultAbilitySet.AddReloadAbility deklaruje jeden
X2AbilityCost_ActionPoints, iNumPoints=1, source weapon WantsReload.
ReloadAbility_BuildGameState sprawdza FreeReloadCostFn kolejnych
upgrade; po true omija ApplyCost i uzupełnia faktyczny GetClipSize.
X2Item_DefaultUpgrades.FreeReloadCost na powodzeniu wykonuje
SetUnitFloatValue('FreeReload', ...), więc **nie wywołujemy callbacka**
w planowaniu, nawet dla stock autoloadera. GetReloadBonusAmount
uwzględnia empowerment; samo NumFreeReloads/nazwa upgrade nie
potwierdza bieżącego kosztu. Natywny free reload pozostaje legalny;
niepewny koszt utrzymuje dawną punktację (także autoloader z
wyczerpanym albo niewyczerpanym limitem). Nie ustalamy jego
bieżącej darmowości po nazwie ani nie odczytujemy tekstu UI.
Projekcja kosztu 0 AP z dokładnej deklaracji kosztu jest
osobnym przypadkiem. Kontrakt obejmuje **obsługiwany stockowy builder**
ReloadAbility_BuildGameState. Samo rozpoznanie nazwy Reload i kształtu
kosztu nie dowodzi zachowania dowolnego podmienionego przez inny mod
buildera. Brak BuildNewGameStateFn jest unknown; obecność delegatu nie
jest dowodem jego tożsamości. Nie uruchamiamy buildera, aby go badać.
Obowiązuje docelowe środowisko WOTC + oficjalne DLC + ten mod; inne
implementacje buildera nie są certyfikowane. Pola reload_ap_cost i retained
są projekcją warunkową dla tego kontraktu, nie dowodem natywnego wykonania.

XComGameState_Item.GetClipSize uwzględnia m_ItemTemplate,
AdjustClipSizeFn i LoadedAmmo. Nie używamy bazowego iClipSize.
IsOwnedReloadSource wymaga aktualnego własnego XCOM, positive
local controller, exact installed Reload owner, faktycznego source
ID i własnego nieusuniętego itemu z X2WeaponTemplate.
Brak source i legacy fallback primary slot nie potwierdzają kosztu.
ReloadCostHasNoUpgradeOverride sprawdza zgodność listy nazw i
załadowanych upgrade (maks.32), obecność callbacka => unknown,
brak/niezgodność wpisu => unknown. Nie uruchamia delegatu.
ReadReloadPointCost zwraca -1/0/dodatni koszt oraz retained total
i standard. Tylko 0 albo 1 exact AP cost, bez bMoveCost i
bAddWeaponTypicalCost, nieujemna deklaracja, <=16 AP/AllowedTypes,
brak powtórzonych typów. Używa dotychczasowego
APX_ActionEconomy.ProjectAfterAction: lokalna kopia typed AP,
natywne GetPointCost/ConsumeAllPoints, wymagane eligible points
także dla bFreeCost, specyficzne typy zużywane przed standard.
Nie przewidujemy wykonania drugiej akcji; następna decyzja
ponownie czyta grę. Nieznany/custom koszt nie jest traktowany
jak płatny, ani jak darmowy. Nie ma zmiany własnych lub wrogich AP,
amunicji, upgrade counter, cooldown ani RNG w planowaniu.

## Polityka i wspólny wybór

Scope bRoutineReloadPolicy: bez faktycznego/pamiętanego kontaktu,
aktywnego patrolu/staging, pilnego leczenia, deadline, krwawienia,
ewakuacji i poison escape. Po review #160 sprawdzamy przed pętlą
porównującą akcje **całą drużynę**, nie tylko żołnierza z Reload:
HasSquadPoisonEscapeNeed odczytuje bieżącą szkodliwą chmurę na żywych,
niekosmetycznych, zdolnych do działania jednostkach własnego gracza.
Limit 256 obejrzanych stanów; niepełne pokrycie (limit, brak historii lub
ID gracza) zachowuje politykę legacy. Nie sprawdza przyszłego ruchu
ani nie wykonuje dodatkowego path search. Jeżeli choć jedna jednostka
potrzebuje wyjścia, wyłączamy rutynową nową politykę Reload w całej
drużynie, także w przypadku, w którym bezpiecznej drogi jeszcze nie
potwierdzono. To konserwatywny koszt, nie dowód legalności escape.
ScorePoisonEscape i dotychczasowe porównania pozostałych akcji pozostają
bez zmian. ScoreSelfAction dodatkowo wymaga
VisibleEnemies.Length=0 i !bRecentContact. Native AA_Success,
bInputTriggered, !bFreeAim, real owner i self target zachowane.
Pusty w walce pozostaje 35 (kontakt lub pamięć), spokojny pusty
18; zwykły partial 12 spokojnie / 3 visible / 1 recent.
Full/overfull nadal -10000. Nieprawidłowa amunicja/clip nie
potwierdza kandydatury rutynowej.

W spokojnej fazie ScoreReloadReserve:
- potwierdzone 0 AP, niepełny: max(legacy,81) bez utraty AP;
- koszt dokładnie 1 AP, ammo <= max(1,clip/3), przed >=2
  standard AP i po >=1 standard: max(legacy,81).
  To celowo o 1 ponad pułap zwykłej trasy 80; nie gwarantuje
  dostępności następnego ruchu, zachowuje jeden standard AP.
  **Jawny koszt:** w rutynowym marszu płatny Reload przy 2 AP pozostawia
  1 AP bez biletu first-blue. Pełne wejście ChooseMove odrzuca taki ruch
  (`reserve_ap_gate`), nawet gdy StandardMove ma AA_Success. Nie tworzymy
  biletu. W kontrolowanym spokojnym przykładzie następną kandydaturą jest
  OW2. Wybieramy uzupełnienie magazynka kosztem postępu w tej turze.
  Pozostały punkt może posłużyć innym aktualnie legalnym akcjom.
- wszystkie pozostałe, również płatny częściowy Reload za ostatni AP
  oraz unknown: legacy score. Pusty ostatni AP zachowuje dawną ocenę.
  Gdy pozostają tylko specjalne typy AP, nie dowodzimy, że są bezużyteczne.

### Usunięcie nieudowodnionego odraczania (drugi etap review #151)

Po dodatkowej kontroli kryterium issue #151 usunięto osobny output
DeferredReload, IsUsefulReloadMove i późniejszą reinsertion. Nie znaleziono
przypadku rzeczywiście zakwalifikowanego zwykłego drugiego blue, który
przegrywałby z częściowym Reload12. Natywne wejście ChooseMove przy
1 AP bez autentycznego biletu odrzuca rutynowy ruch (reserve_ap_gate);
przy bilecie drugi blue wymaga pełnego aktualnego Clear, sprawdzenia
ekspozycji i braku zagrożeń wybuchowych/ujawnienia. Miękki fallback
z powrotem8 nie jest dopuszczalną drugą nogą.

Dolny pułap czystego prefiksu wynika z ScoreRouteAdvance = 25 +
clamp(różnica spójności,-6,8), minimum19. IsRoutineBlueExposureAllowed
dopuszcza najwyżej wzrost ekspozycji3; maksymalny koszt prefiksu
3*0,6 = 1,8. Clear nie ma kary kontaktowej; cover, stealth i
niepełne dowody nie kwalifikują drugiego blue. Stąd minimum17,2.
Zakwalifikowana zwykła lokalna trasa z dodatnią końcową wartością
względem aktualnego pola osiąga co najmniej20. Obie oceny już
przewyższają 12. W testach realny Clear prefix19 i lokalna25
wygrywają z Reload12 zarówno z nową polityką, jak i z wyłączoną
premią reload. Wyliczenie17,2 jest kontrolą granicy funkcji,
nie wynikiem z natywnej mapy. Nie uogólniamy tego na dowolny
planer, custom mod, specjalne AP ani wszystkie możliwe akcje.

MakeDecision nadal raz wywołuje ChooseAction i raz ChooseMove
dla jednostki; bez odłożonego Reload, dodatkowego CanUseMove
i zmiany kolejności remisów. Zwykła konkurencja, TraceCandidateAction,
TraceCandidateMove, strict >, CanUseAction i CanUseMove zachowane.
Odrzucony przez retry guard Reload nie jest wysłany; bez żadnego
innego planu fixture może zwrócić brak kandydatury, jak wcześniej,
zamiast sztucznie wybierać inną self-action z już zakończonego skanu.
Prawidłowy drugi blue nadal wygrywa, brak legalnej drogi pozostawia
legalne Reload12. Zachowanie innych kategorii ruchu/akcji nie zostało
zmienione. Nie przewidujemy przyszłej reakcji, celów ani hitów.

### Koszt dla kilku żołnierzy

Dwa kolejne wybory kontrolera na tym samym modelu drużyny A/B
(po 1 naboju z 6, 2 standard AP, clear route80 dla obu):
1. Legacy: move80 wygrywa z reload12. Nowa polityka: A reload81,
   B nadal ma trasę80.
2. Fixture uzupełnia A i stosuje rzeczywistą projekcję kosztu.
   A ma 1 AP i nie ma biletu, więc brak rutynowego ruchu.
   B reload81 wygrywa z własną trasą80.
3. Po uzupełnieniu B oboje mają 6 nabojów, po 1 AP, zero biletów
   i żaden nie kwalifikuje rutynowego ruchu. Następną kandydaturą
   w tym spokojnym fixture jest A OW2. To rzeczywisty koszt
   modelu wyboru, nie dowód zachowania w natywnej grze.

Premia81 zostaje jako świadoma, ograniczona decyzja o zapasie,
nie jako gwarancja ruchu po Reload. Jeżeli w próbie Cemetery
cały oddział straci turę marszu na niepotrzebne przeładowania,
porównać koszt z uzyskaną rezerwą i wynikiem misji, zanim
zmienimy politykę. Nie tworzymy ticketów ani nie osłabiamy bramek.

Overwatch/Hunker/formuła reakcji/tempo i zasadzka bez zmian.
Rzeczywista reakcja z istniejącą lane w kontakcie nadal
wygrywa z partial (17 vs 3 w fixture); pusty reload 35
pozostaje. Native ChooseReactionSupport i ChoosePreparation
zachowują dotychczasowe bramki i kolejność. Scope nie obejmuje
aktywnej zasadzki. Nie premiujemy niepotwierdzonego idle OW.
Zadanie #152 jest osobne.

DescribeReloadReserve dopisuje wyłącznie do istniejącego
PrepareChosenAction przed native submission:
reload_ammo, reload_clip, reload_ap_cost, reload_retained_total,
reload_retained_standard. -1 = unknown, nie zero.
Nie zwiększamy liczby zdarzeń ani nie wywołujemy callbacka
upgrade. Chosen.accepted pozostaje dowodem natywnej akceptacji;
po następnej historii weryfikujemy rzeczywiście zużyte AP.
Runtime mission-report-v58, bez publikacji.

## Testy

test_reload_reserve_v58.py: 12 testów po poprawkach. Realne ciała nowych
funkcji i ProjectAfterAction, normalna pętla native self-action
ChooseAction dla kontrolowanych self-action cache, istniejące
ScoreOverwatchDefense i ScoreEmptyReload. Testy wykonują pełne wejście
ChooseMove aż do native reachable-cache, w tym actual HasLegalMove,
FindGoal jako fixture jawnego celu, kontekst tempo, ChooseInteraction
jako fixture natywnej dostępności celu, SetGoal, HasFirstBlueTicket,
CanUseSecondBlue, CanUseRoutineRoute oraz gate reserve_ap_gate.
Dopiero po jego przejściu wykonują wcześniejsze fragmenty rzeczywistej
oceny contact/tempo/route, z kwalifikacją second-blue z wejścia, nie
ustawioną przez scenariusz. Bilet rejestruje rzeczywiste ciało RecordAccepted
na fixture zaakceptowanego pierwszego ruchu. MakeDecision: realne
fragmenty porównania self-action, poison escape i ruchu,
CanUseMove i CanUseAction. Native AP cost API, geometry/cache,
lane i precontact position gain są explicit doubles, nie replay gry.
W przypadku trucizny propozycja native escape jest wejściem fixture;
wykonujemy rzeczywisty ScorePoisonEscape i normalną konkurencję
kontrolera. Nie uruchamiamy natywnej gry ani całej pętli silnika.

| Przypadek | Wynik po poprawce |
| --- | --- |
| Ammo1/6, 2 standard, zwykły ruch80 | reload81 |
| Następny snapshot po paid Reload, 1 AP bez biletu | reserve_ap_gate, pełny magazynek, OW2 w fixture |
| Ammo5/6, 1 AP z rzeczywistym accepted first-blue, Clear | drugi blue80; niski Clear prefix19 i local25 też wygrywają bez deferral |
| Dwie jednostki Ammo1/6, 2 AP, trasy80 | Reload A81, Reload B81, potem obie bez rutynowego ruchu i 1 AP; OW2 |
| Ammo5/6, 1 AP bez biletu | reload12 |
| Ammo5/6, 1 AP z biletem, unknown / niedostateczny memory return / visited / brak drogi | reload12 |
| Ammo5/6, 1 AP, projekcja kosztu0 i Clear second-blue | reload81 |
| Ammo5/6, nieznany koszt, brak alternatywy | reload12 |
| Zdrowy żołnierz A, niski magaz.; B wymaga wyjścia, native escape77,5 | reload12, wygrywa escape77,5 w obu kolejnościach |
| Potrzeba wyjścia B, brak potwierdzonej alternatywy | legacy reload12 pozostaje legalny |
| Partial w kontakcie, native reaction lane | OW17 > reload3 |
| Pusty w kontakcie, native reaction lane | reload35 |

Poprzedni test z 1 AP i miękkim powrotem8 nie przechodził pełnego
wejścia ChooseMove; po review LEAD został zastąpiony powyższymi przypadkami.
Miękki powrót8 pozostaje testowany dla drugiego żołnierza z 2 AP, nie
dla drugiego blue. Natywna bramka dodatkowo odrzuca niewłaściwy
unit/goal/turn/tile, brak Clear ticket, brak StandardMove AA_Success,
wyłączony full intel oraz gotowe native objective. Nie ma zmiany
polityki trasy, patrolu, RNG, AP ani sztucznych ticketów.
Testy obejmują effective clip, 1/near-full/full/empty,
0 AP i unknown callback, niedostępne native action, foreign
source, unsupported cost, typed AP, native retry veto, missing builder,
brak jego wywołania, ograniczenie skanu rosteru i zachowanie pilności.
Freeze diagnostyki przed zmianą ammo; brak dodatkowego Emit.

SDK ZIP CRC 4171 wpisów PASS w poprzednim etapie; w tej rundzie
nie powtarzano testu archiwum (bez nowych API SDK); sprawdzone powyższe natywne
definicje, w tym X2AbilityCost_ActionPoints.GetPointCost,
ApplyCost, ConsumeAllPoints, X2WeaponUpgradeTemplate.FreeReloadCostFn,
X2Item_DefaultUpgrades.FreeReloadCost, GetClipSize i aktualne
GetMyWeaponUpgradeTemplateNames/GetMyWeaponUpgradeTemplates.
Nie publikujemy prywatnych źródeł. Pełny prywatny zestaw, SDK
reference audit, lokalny git diff --check i kompilacja Windows/
game NOT RUN przez HELPER. Publiczne wyniki i dokładny SHA
w [PR #160](https://github.com/HeisenbergC29/autoplay-xcom2/pull/160).

Po scaleniu i wskazaniu paczki przez LEAD: Windows WOTC make
0 błędów/ostrzeżeń, Cemetery, Police Station i zwykła misja po
walce. Obserwować reload_ammo/clip/ap_cost, AP przed/po,
native accepted, pierwsze/ostatnie AP, legalne drogi i
reakcję. Zweryfikować pełny, pusty, 1 nabój, niemal pełny oraz
autoloader; unknown nie interpretować jako paid. Zachować
pilne cele, poison escape, active patrol i dotychczasowe
combat empty reload. Rzeczywisty wpływ na wynik i latencję
pozostaje do zmierzenia. Raporty tylko do LEAD.
