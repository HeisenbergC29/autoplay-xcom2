# #323 — ryzyko ruchu rannego żołnierza i strzał z bieżącego pola

W D64 drugiej próby Gas Station v71 Central miał 2 HP i strzał do Vipera
z szansą 49%. Ruch oceniono na 62. Pełna osłona obniżyła wskaźnik ekspozycji
z 126,71 do 10,41, ale pomiar nadal pokazał linię Vipera. Dotychczasowy
odczyt zachowanych AP przypisał strzałowi po ruchu wartość strzału z miejsca.
Natywny strzał w D66 miał 35%. W D68 trafienie Vipera obniżyło HP z 2 do 1,
a odrębne `KnockoutSelf` wyłączyło Centrala z walki. Ten wynik nie ustala,
co stałoby się po pozostaniu na miejscu. [Raport v71](https://github.com/HeisenbergC29/autoplay-xcom2/issues/4#issuecomment-7628060310)

Porównanie dotyczy jednego zakwalifikowanego zwykłego ruchu bojowego, przy
zdrowiu poniżej połowy i bieżącej legalnej opcji ataku. Ocenia zachowanie
AP osobno od zdalnej wizji i warunków celu. Zmiana dystansu i osłony może
obniżyć oszacowany strzał. Obsługiwany efekt trafienia na pudle jest
wyceniany według znacznika obrażeń ulepszenia i bieżącego stanu celu.
Odczyt nie korzysta z nazw broni. Kontrole D16 i D24 zachowują informację
o 17% legalnym strzale i nominalnych obrażeniach na pudle. Powiązanie SDK
to `X2Ability.DefaultWeaponUpgradeMissDamage`, `X2Ability_WeaponCommon`
i warunek zgodności `BonusDamage.Tag` w `X2Effect_ApplyWeaponDamage`.

Premia za znaczne zmniejszenie zagrożenia pozostaje przy odwrocie bez
aktualnej obserwowanej linii. Gdy linia pozostaje, ocenę koryguje nominalna
górna granica pojedynczego trafienia ze znanej broni po odjęciu pancerza,
porównana z HP i tarczą. Przy braku pełnych danych premia jest częściowa.
Brak zdalnego podglądu obniża kredyt za strzał zachowany jedynie na
podstawie AP. Szacunek linii dotyczy bieżącej pozycji przeciwnika. Nie
zakłada jego kolejnego ruchu, gotowości broni ani faktycznego trafienia.
`wounded_move_comparison` zapisuje źródło oceny strzału, oba wyniki,
nominalne obrażenia i status niepewności przed wyborem rozkazu.

W próbie Windows Gas Station na Dowódcy porównać podobny wybór rannego
żołnierza, wynik oceny ruchu osłoniętego, który nadal zostawia linię,
oraz wariant odwrotu za przeszkodę. Jeśli wystąpi legalny strzał z małą
szansą, sprawdzić również obrażenia na pudle. Automatyczna regresja uruchamia
kod porównania na syntetycznej geometrii i parametrach odpowiadających
raportowi. Kompilację WOTC i rozgrywkę potwierdzi raport wspólnej paczki.
