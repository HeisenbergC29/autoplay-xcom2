# #578 · Waga ataku z efektem stożkowym

W Gas Station S9 Faceless 63506 i 63507 mogli odpowiedzieć na D15. Zapis broni głównej ma średnią −1, waga ataku to 1,00 i waga celu 1,10. W SDK WOTC X2Ability_Faceless.CreateScythingClawsAbility (71–143) to zdolność postaci. Ten sam obiekt X2Effect_ApplyWeaponDamage trafia na listę główną i obszarową. [Ustalenia #514](experiment-514-cone-replies.pl.md) opisują związanie przedmiotu i ryzyko w pozycji. [Model #572](experiment-572-elimination-threat.pl.md) rozdziela wagę eliminacji i narażenie.

## Model i granice v170

Wspólna funkcja InstalledStrike w APX_ConeReplies kontroluje właściciela, identyfikator, styl, klasę trafienia, typ kosztu i wejście gracza. Przy braku broni głównej i rozpoznanej zdolności obszarowej APX_EnemyKnowledge szuka jednego potwierdzonego stożka jednostki walczącej wyłącznie wręcz. Dwa różne źródła, związany przedmiot lub amunicja, usunięty obiekt, niespójny stan albo nierozpoznane obrażenia wyłączają tę ścieżkę. APX_MeleeReplies.ConeDamage wymaga m.in. tych samych fizycznych obrażeń na obu listach. Przy odczycie nie następuje żadna aktywacja zdolności.

W modelu S9 zwykła średnia efektu to 3,50. Z celnością 75 i składnikiem obszarowym daje wagę 1,4417 zamiast 1,10 wyłącznie dla szansy wyeliminowania pojedynczego celu. Nie prognozuje przy tym trafienia wroga ani zniszczenia podłogi. Pomiary waga broni i waga narażenia pozostają bez zmian. W JSON `equipment_evidence.enemy_profiles[].cone_effect` rozdziela zwykły zakres, średnią, bonus przy krytyku i obrażenia otoczenia. Wartość −1 w polu średniej broni nadal oznacza brak podstawy do obliczeń z broni.

## Kontrole

Testy w tests/test_cone_threat_source.py obejmują istniejące metody stożka i legalnego wyboru strzału, zmianę parametru przy tej samej nazwie, utratę widoczności oraz ZIP do obu formatów raportu. Sprawdzono 2121 rozkładów, wszystkie szanse +1 od 0 do 100 dla podstaw od 1 do 6 i rozrzutu mniejszego od podstawy. Raport 9 sesji i 676 decyzji jest identyczny jak w #577.

**Windows WOTC i gra · NOT RUN** do [próby zbiorczej](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-8074535794). Sprawdzić tożsamość zainstalowanych pazurów, brak związanej broni, oddzielne wartości 3–4, 2 i 15 dla standardowej konfiguracji oraz zerowy dodatek do strzału bez szansy eliminacji.
