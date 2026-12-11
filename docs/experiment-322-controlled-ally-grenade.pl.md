# #322 — granat przejętego żołnierza

W pierwszej próbie Gas Station v71 snajper przejęty przez Mindspin zabił
grenadiera granatem. Grenadier miał 3 HP i wcześniej wykonał `HunkerDown`.
Raport nie dowodzi, że dostępna była bezpieczna droga poza zasięg rzutu.
[Analiza próby](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-7628060310)

Stock `ThrowGrenade` odczytuje zasięg kursora i promień wybuchu z przypisanego
przedmiotu. W stockowym Frag jest to 10 pól zasięgu rzutu, 3 m promienia
i 3 pkt bazowych obrażeń. `HunkerDown` podnosi obronę i unik. Zachowuje to
wartość w starciu ze strzelcami i nie zapewnia redukcji bazowego wybuchu.
Źródła SDK `X2Ability_Grenades.ThrowGrenade`,
`X2Item_DefaultGrenades.CreateFragGrenade`,
`X2Ability_DefaultAbilitySet.AddHunkerDownAbility` i ustawienia broni.

Odczyt dotyczy jednostek widocznych dla oddziału, u których bieżący efekt
i wcześniejsza przynależność potwierdzają odzyskiwalnego sojusznika po stronie
wroga. Zainstalowana, ofensywna akcja i jej przedmiot muszą odpowiadać
obsługiwanemu mechanizmowi rzutu z bezpośrednimi obrażeniami. Porównanie
używa zasięgu w metrach, promienia i obrażeń bazowych. Granat obszarowy
bez bezpośrednich obrażeń i granat z niestandardową geometrią są poza
zakresem. Gotowość wroga, zasięg po jego przyszłym ruchu, dodatkowe modyfikatory,
linie i rzeczywista lista trafień pozostają nieznane.

Ruch musi zmniejszyć szacowane zagrożenie przez odsunięcie żołnierza od
zasięgu nominalnego wybuchu lub rozdzielenie pary. Kandydat przechodzi
kontrolę natywnego kosztu AP, zagrożeń na całej ścieżce i zwiększenia
ryzyka od już zapowiedzianej detonacji. Wynik uwzględnia HP, utraconą opcję
ataku i koszt ruchu. Konkuruje z legalnym osłonięciem się i innymi rozkazami.
Raport wypisuje `controlled_grenade_comparison`, `certainty=nominal_geometry`
i `readiness=unknown` oraz oba wyniki porównania.

W próbie Windows Gas Station na Dowódcy, gdy Mindspin przejmie żołnierza
z granatem, porównać pole i rzeczywisty zasięg, koszt ruchu, wybraną akcję
oraz ewentualne trafienie. Sprawdzić również przypadek, w którym wszystkie
dostępne i bezpieczne pola nadal mają tę samą ekspozycję. Test automatyczny
odtwarza geometrię i bramki rozkazu na danych syntetycznych. Kompilację
WOTC i próbę gry rozliczamy według raportu wspólnej paczki.
