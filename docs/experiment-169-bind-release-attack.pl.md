# #169 — legalny pojedynczy atak na aktualne źródło Bind

Baza `e3ef8f1372d022d5fc0d19a2bd7bac27523d757b` (v58).
[Zadanie #169](https://github.com/HeisenbergC29/autoplay-xcom2/issues/169) ·
[PR #175](https://github.com/HeisenbergC29/autoplay-xcom2/pull/175) ·
[Próba #4](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4).
Zakres niezależny od #166: wywołanie ScoreAttack w istniejącym skanie
i nowe metody obok jego implementacji. Bez edycji kontrolera,
Reload, Sweep, GetKnownSourceBenefits, odczytu deklaracji #155/#162.

## Podstawa natywna i dowód z gry

Zanonimizowane ustalenia LEAD: w Gas Station v58 po GetOverHere, Bind
i BindSustained zdrowie jednego żołnierza spadło z 5 do 1. Nie wykazano
dostępnego strzału ratunkowego przed następnym tickiem. Nie wynika z tego,
że sam ranking ataków spowodował porażkę.

Sprawdzone w dostarczonym WOTC SDK:
- X2Ability_Viper: instancja X2Effect_ViperBindSustained przejmuje
  FragileAmount z konfiguracji, dodaje dziecko na ofierze oraz osobny
  efekt Bound na źródle. CreateBoundStatusEffect w X2StatusEffects tworzy
  X2Effect_PersistentStatChange, z BoundName, mobilnością i callbackami.
- X2Effect_Sustained.RegisterForEvents rejestruje UnitTakeEffectDamage
  dla konkretnego źródła. XComGameState_Effect.OnSourceUnitTookEffectDamage
  używa LastEffectDamage i dodatniego FragileAmount. Natywny mechanizm
  akumuluje obrażenia w pełnej turze; ten eksperyment **nie** modeluje
  akumulacji. X2Effect_Sustained.OnEffectRemoved usuwa skutki o zadanych
  nazwach z tej samej pary source/target. XComGameState_Unit.TakeDamage
  zapisuje LastEffectDamage po uwzględnieniu tarczy.
- Fabryczny próg 1 pochodzi z ustalenia LEAD w #169; kod odczytuje
  aktualny egzemplarz, nie zakłada jedynki. Archiwa RAR konfiguracji
  nie zostały ponownie rozpakowane w tej sesji (brak programu RAR).
- StandardShot w X2Ability_WeaponCommon ma rzeczywisty efekt trafienia
  klasy X2Effect_Shredder i osobny stockowy miss-only
  X2Effect_ApplyWeaponDamage. X2Ability.NormalDamagePreview agreguje
  efekty, X2Effect_ApplyWeaponDamage.GetDamagePreview czyta warunki,
  immunitety, zakres i aktualne modyfikatory. X2AbilityArmorHitRolls
  i GetArmorMitigationForUnitFlag czytają aktualny pancerz.
  X2AbilityToHitCalc.FinalizeHitChance rozdziela success/crit/graze.
  Graze ma osobny mnożnik obrażeń, więc nie liczymy go do premii.

## Odczyt i ranking

- Opt-in wyłącznie w aktualnym natywnym ChooseAction po istniejących
  bramkach AA_Success, bInputTriggered, własności, widocznego wroga,
  bezpieczeństwa dodatkowych celów i ścieżki melee. Inni konsumenci
  ScoreAttack pozostają przy poprzednim wyniku. Nie zmieniono
  list zdolności dopuszczonych do ataku.
- ReadBindReleaseThreshold czyta aktualną listę AppliedEffects wroga
  (do 64), bez skanu jednostek w historii. Tylko jeden dokładny
  X2Effect_ViperBindSustained z dodatnim FragileAmount, niepustą nazwą
  efektu i zadeklarowaną nazwą zdolności sustained oraz listą czyszczenia
  do 32 wpisów zawierającą natywny BoundName. Nazwy jednostek i zdolności
  nie uczestniczą w rozpoznawaniu. Własny, żywy, obecny, niekosmetyczny,
  niecywilny sojusznik inny niż atakujący musi rzeczywiście mieć ten
  sam sustain i zgodny aktywny Bound na swojej liście (do 64).
  Child i sustain muszą mieć te same źródło, cel i ID zdolności
  aplikującej; jej aktualna referencja musi należeć do źródła.
  Child musi też istnieć na AppliedEffects źródła. Jeden Bound
  i jeden sustain: duplikat, inna klasa o tej samej nazwie, brak
  referencji, zmiana indeksu historii i sprzeczne powiązanie => 0.
  Dokładny X2Effect_PersistentStatChange z jedną deklaracją ograniczenia
  mobilności i obecnymi callbackami jest obsługiwaną stockową formą.
  Obecność callbacka nie dowodzi dowolnego kodu podmienionego przez mod.
- BindSingleHitEffect: dokładny native Single i StandardAim, bez
  multi-target, custom DamagePreviewFn i efektów granatu. Do 32
  deklaracji, dokładnie jeden wspierany hit damage (stock
  ApplyWeaponDamage lub Shredder), bez dodatkowej losowości ApplyChance,
  stat contest lub eksplozji. Dopuszczone dokładne klasy HoloTarget,
  Knockback i Persistent bez natychmiastowych obrażeń oraz miss-only
  stock damage, które nie dodają obrażeń do podglądu trafienia.
  Nie modelujemy dodatkowych skutków po trafieniu, burst ani DoT.
- Wykorzystujemy już pobrany natywny minimalny podgląd obrażeń i surowy
  pancerz, pierce i ewentualne ignorowanie pancerza **tego** hit damage.
  Nie dodajemy do niego shredu, critu, kumulacji ani korzyści zabicia.
  Aktualne rupture !=0 jest poza zakresem (agregowany native preview
  dodaje rupture w innej kolejności niż faktyczne obrażenia).
  Tarcza !=0 wyklucza premię również przy deklarowanym bypass.
  Konserwatywnie minDamage - max(0, armor-pierce) musi osiągać próg:
  nie korzystamy z native floor 1 HP przy dodatnich obrażeniach.
  Nieznana/ujemna wartość nie uzasadnia premii. To szacunek przy pełnym
  trafieniu w wspieranym stockowym kontrakcie, nie formalny dowód
  dowolnych modowanych dynamicznych damage modifierów.
- Premia = 40 * clamp(min(HitChance, success+crit),0,100)/100.
  Liczymy najwyżej jedną premię na atak, nie sumujemy wielu ofiar.
  40 jest ograniczoną wartością heurystyczną do weryfikacji w grze,
  nie punktami Legacy. Zwykła ocena zabicia i obrażeń pozostaje.
  Brak dowodu = zero premii, poprzedni ranking. Native minimum hit,
  medical, retry, CanUseAction i przerwanie autoplaya pozostają.
  Nie wywołujemy aktywacji, callbacków, usuwania efektu ani RNG,
  nie dodajemy AP i nie rezerwujemy następnego rozkazu dla uwolnionej
  jednostki. Po rozstrzygnięciu aktualny snapshot rozstrzyga od nowa.

## Testy i ograniczenia

Testy test_bind_release_attack.py wykonują rzeczywiste nowe metody,
ScoreAttack, fragment natywnego ChooseAction (atak i medyczny) oraz
CanUseAction. Historia, cache, natywne hit/damage/armor, niektóre
odczyty pobocznych metod, efekt callbacków i stan po uwolnieniu są
kontrolowanymi doubles. Nie jest to pełne wykonanie MakeDecision ani
misja WOTC. Próg 1, obrażenia 2, pancerz 1, 60% pełnego trafienia:
bonus 24, bez gwarancji uwolnienia; 2 jako próg odrzuca tę kandydaturę
premii. Test z dwoma legalnymi atakami/targetami pokazuje zwycięstwo
niższego bazowego ataku po premii, przy obu kolejnościach. Z tarczą,
za wysokim progiem, brakiem widoczności albo po usunięciu linku
wraca zwykły wybór. Natywnie niedostępna akcja nie jest oceniana,
a controller retry odrzuca wybrany już rozkaz. Stabilize400 zachowuje
wyższy priorytet w kontrolowanym przypadku. Testy obejmują zmianę
nazw zdolności, source/target/ability ID, klasę lookalike, duplikaty,
budżet, zmianę historii, brak callbacka, pierce, armor bypass,
grazes, custom/burst/area/nieznany efekt, aktywną tarczę, usunięcie
efektów, brak modyfikacji AP. Nie dodano zapytania o ukryte dane wroga.

SDK ZIP: CRC 4171/4171 bez błędu; wyżej wymienione definicje
sprawdzone bezpośrednio w archiwum. Pełny prywatny zestaw, odczyt RAR
konfiguracji, SDK reference audit, Windows WOTC make i gra NOT RUN
przez HELPER. Dokładne SHA i wynik CI w PR.

## Scenariusz akceptacji użytkownika (po integracji)

1. Kontrolowany stan stock WOTC, aktualne Bind na żywym sojuszniku,
   drugi żołnierz ma natywnie legalny pojedynczy strzał w widoczne
   źródło. Próg egzemplarza 1, zero tarczy, minimum po pancerzu
   co najmniej 1 i źródło ma zdrowie wystarczające do przeżycia
   rzeczywistego strzału. Dodatkowy legalny konkurent o porównywalnej
   ocenie. Sprawdzić wybór, rzeczywiste pełne trafienie, faktyczne
   obrażenia, przeżycie źródła i ustanie aktywnego Bind. Nie wymuszać
   trafienia ani zmieniać AP. Pudło nie jest dowodem błędu rankingu.
2. Przypadek bez kwalifikacji (np. aktywna tarcza albo brak strzału)
   zachowuje zwykłe porównanie. Legalna pilna pomoc nadal konkuruje.
   OFF zatrzymuje sesję zgodnie z dotychczasową ścieżką.
3. Gas Station Legacy 1/1 Commander: sprawdzić, czy przed kolejnym
   tickiem Bind faktycznie istniał legalny strzał innego żołnierza,
   czy wybrany strzał trafił oraz czy źródło przeżyło i efekt ustał.
   Nie utożsamiać braku bonusu z brakiem legalnej akcji ani wyniku
   tego testu z końcowym zwycięstwem i punktami misji.
