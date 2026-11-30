# Zakończenie zwykłego ruchu przy obiekcie gotowym do wybuchu

W każdej decyzji drużyny pierwszy planista potrzebujący danych o wybuchu odczytuje widoczne dla gracza obiekty. Podstawą jest aktywny natywny lont albo stan gotowości do wybuchu oraz zasięg włączonego efektu zadającego obrażenia jednostkom. Planista zwykłego ruchu i planista ataku wręcz korzystają z tego samego wyniku. Kolejna decyzja sprawdza stan ponownie.

Zwykły ruch odrzuca pole końcowe w potwierdzonym obszarze XYZ. Gdy tak kończy się trasa główna, planista porównuje kolejne legalne możliwości. Jeżeli wszystkie ocenione końce są zagrożone, nie zgłasza zwykłego ruchu. Ogień i trucizna na trasie nadal podlegają dotychczasowej kontroli każdego kroku. Brak danych o wybuchu pozostawia dotychczasową ocenę ruchu. Budżet odczytu obejmuje do 256 stanów efektów, 256 stanów obiektów i 64 zdarzeń zniszczenia na decyzję drużyny. Te limity nie gwarantują wykrycia każdego zagrożenia.

## Próba w grze

1. Wczytaj zapis Gas Station przed ruchem żołnierza w pobliżu uszkodzonego samochodu. Wybierz sytuację bez presji czasu, ratunku ani potrzeby wyjścia z trucizny. Przydatne są dwa osiągalne pola o zbliżonym koszcie AP, jedno przy samochodzie, drugie poza obszarem wybuchu.
2. Włącz autoplay. Zapisz turę, żołnierza, pole końcowe oraz stan samochodu. Przy potwierdzonej gotowości samochodu oczekiwanym wyborem zwykłego ruchu jest pole poza obszarem. Sam wygląd płomieni nie rozstrzyga o stanie natywnego efektu.
3. Jeśli ruch przecina obszar przed detonacją i kończy się poza nim, zanotuj osobno pole przejścia i pole końcowe. Jeśli żołnierz podjął inną akcję, oznacz próbę jako nierozstrzygającą dla zwykłego ruchu.
4. Dla porównania użyj tego samego zapisu z wersją bazową. Gdy samochód wybuchnie albo lont wygaśnie, sprawdź następny wybór przy aktualnym stanie ognia, osłony i dostępnych pól. Do raportu dołącz oba przebiegi i identyfikatory kompilacji.

Powtarzalne testy porównują natywne pola na kontrolowanych danych wejściowych. Próba w Windows WOTC pozostaje do wykonania po integracji.
