# Odrzucona droga wyjścia ze strefy detonacji (#424)

W Trainyard v111 zapisano 25 porównań dla poszczególnych żołnierzy. W 13 wpisach wynik wynosił `no_path`. W siedmiu brakowało zachowanej drogi. W sześciu ponowne sprawdzenie zakończyło się ogólnym `retained_exit_other_path_hazard`. Wpisy obejmują powtarzane oceny. Na podstawie starego raportu nie da się ustalić odcinka ani przyczyny odmowy.

## Kontrola podczas wspólnej próby

W Legacy Operations, Blast from the Past, Trainyard włączyć zapis przed oznaczeniem Psi Bomb. Porównać `detonation_choice` osobno dla każdego zagrożonego żołnierza i numeru decyzji. Przy odrzuceniu drogi sprawdzić, czy wiadomo, który odcinek odpadł, oraz rozróżnić wynik zwykłego szukania i sprawdzenia zachowanej drogi. Po ruchu lub zmianie jednostki upewnić się, że nie wracają stare współrzędne. Jeżeli dany wariant nie wystąpi, zaznaczyć go jako niesprawdzony.

Zmiana dotyczy diagnostyki. Zmiana wyboru akcji należy do zadania 9/16. Kompilacja Windows WOTC i gra **NOT RUN**.
