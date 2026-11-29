# #151 — rezerwa amunicji i rzeczywisty koszt Reload (v58)

Baza `3f581e235664857b9a62e0ab1275e76aa1bdd819` (v57).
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
Potwierdzony koszt 0 AP z dokładnej deklaracji kosztu jest
osobnym przypadkiem.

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
ewakuacji i poison escape. ScoreSelfAction dodatkowo wymaga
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
- płatny partial (ammo>0), który zużywa wszystkie pozostałe
  typed AP: odłóż do osobnego outputu ChooseAction (int flag
  zamiast niedozwolonego out bool). Zachowaj oryginalną
  punktację i realny AvailableAction/target. Najwyżej jedna
  najlepsza odłożona kandydatura jednostki, stabilny strict >.
- pozostałe i unknown: legacy score. Pusty ostatni AP nie jest
  odłożony. Gdy pozostają tylko specjalne typy AP, nie
  dowodzimy, że wszystkie są bezużyteczne; brak last-point veto.

MakeDecision nadal raz wywołuje ChooseAction i raz ChooseMove
dla jednostki. Po rzeczywistym mission proposal, jeżeli istnieje
deferred reload, IsUsefulReloadMove wymaga score>2 i rzeczywistego
CanUseMove (także twardy visited endpoint). Uwzględnij
nieemergency primary lub niezależny DeferredBudgetPrefix,
również zwykły ruch bez full-intel route ticket. Użyteczna
alternatywa tej jednostki pozostaje ważna nawet gdy inny
żołnierz ma wyższą globalną ocenę. Nie ma drugiego path search
ani sztucznego ruchu. Jeśli brak użytecznej legalnej drogi i
nie wybrano użytecznego ruchu tej jednostki innym planerem,
przywróć odłożony reload z legacy score do tej samej konkurencji
(TraceCandidateAction, strict >, CanUseAction i retry budget).
Nie wstrzymujemy reload na podstawie samego HasLegalMove albo
przypuszczenia, że ruch się znajdzie. Stare strict > przy
reinsert może preferować wcześniej ocenioną akcję w remisie.
Nie projektujemy kolejnego ruchu, reakcji, celów ani hitów.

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

test_reload_reserve_v58.py: 8 testów, realne ciała nowych funkcji
i ProjectAfterAction, normalna pętla native self-action
ChooseAction dla kontrolowanych self-action cache, istniejące
ScoreOverwatchDefense i ScoreEmptyReload, rzeczywiste fragmenty
ChooseMove (contact/tempo/route scoring), wspólny MakeDecision,
CanUseMove i CanUseAction. Native AP cost API, geometry/cache,
lane i precontact position gain są explicit doubles, nie replay
gry. Testy obejmują effective clip, 1/near-full/full/empty,
0 AP i unknown callback, niedostępne native action, foreign
source, unsupported cost, typed AP, brak legalnego drugiego
ruchu, hard visited, inny żołnierz, reinsert retry, zwykła
propozycja bez route ticket i zachowanie pilności/patrolu.

| Przypadek | Dotychczas | Nowy wybór |
| --- | ---: | --- |
| Ammo1/6, 2 standard, zwykły ruch80 | move80 > reload12 | reload81 |
| Ammo5/6, 1 AP, konieczny memory return8 | reload12 > move8 | move8 |
| Ammo5/6, 1 AP, brak/visited trasa | reload12 | reload12 |
| Ammo5/6, 1 AP, potwierdzony koszt0 | reload12 | reload81 |
| Ammo5/6, koszt unknown, trasa8 | reload12 | reload12 |
| Partial w kontakcie, native reaction lane | OW17 > reload3 | bez zmian |
| Pusty w kontakcie, native reaction lane | reload35 | bez zmian |

Actual fixture memory return: local gain8, soft penalty28,
realny ScoreOrdinaryRouteCandidate floor8, legalny koniec,
bez ponownego skanowania. Weryfikacja dwóch własnych jednostek
i przywrócenia tylko własnej alternatywy. Freeze diagnostyki
przed zmianą ammo; brak dodatkowego Emit.

SDK ZIP CRC 4171 wpisów PASS; sprawdzone powyższe natywne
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
