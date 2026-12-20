# ProxmoxNUTControl 1.0.5
Jedna instalacja obsługuje wiele źródeł i jeden niezależny węzeł PVE.
Panel Gunicorn (konto pnc, HTTPS na prywatnym IPv4 i porcie z /etc/pnc/lan.env) przekazuje żądania JSON na stdin
jednego programu sudo. Program waliduje dane ponownie, blokuje równoległe
zapisy i zarządza wyłącznie własną konfiguracją oraz ustalonymi jednostkami.
NUT udostępnia protokół TCP, a pnc-guard odczytuje upsc niezależnie od panelu HTTPS.
Decyzja o wyłączeniu uruchamia standardowe zatrzymanie systemd z pve-guests.
Symulator używa lokalnych plików i nie ma ścieżki wykonania poleceń hosta.

## Granice uprawnień

- Serwer zapisuje w /var/lib/pnc-sessions wyłącznie znaczniki HMAC-SHA256 losowych tokenów 256-bitowych powiązane z bieżącym skrótem hasła. Systemd zapewnia katalog 0700. Wylogowanie usuwa znacznik. Panel zapisuje token zaszyfrowany AES-GCM i nieeksportowalny klucz Web Crypto w IndexedDB danego origin. Dostęp do profilu lub wykonanie skryptu w tym origin pozwala użyć sesji. Wywołania wymagają JSON i nagłówka X-Session. Widok statusu zwraca nazwy użytkowników bez haseł. Konto WWW należy traktować jako uprzywilejowane, bo pozwala zmieniać politykę zasilania.
- control.py w trybie rpc przyjmuje tylko zdefiniowane akcje. Nie używa powłoki do wykonywania poleceń. Zmiany pojedynczych plików są atomowe. Przed zapisem powstaje prywatny dziennik pending.json ze starą konfiguracją. pnc-recover odtwarza go przy starcie przed NUT. Dla przerwanej operacji w działającym systemie pnc-guard zleca naprawę pnc-repair, gdy blokada została zwolniona. Po awarii dysku lub nieudanym restarcie należy sprawdzić logi i stan usług.
- pnc-guard co około 2 s odpytuje lokalne upsc. Tylko OB bez OL i OFF uruchamia zegar monotoniczny. Próg czasu jest włącznie od zadanej sekundy, próg baterii włącznie poniżej lub na poziomie limitu. Brak pomiaru baterii nie spełnia warunku procentowego. Sprzeczne flagi, kalibracja lub bypass blokują decyzję. Przy aktywnej ochronie brak stanu przez 60 sekund od utraty komunikacji po OB uruchamia zamykanie. Początek OB i identyfikator uruchomienia jądra trafiają do pliku outage. OL kasuje zapis. Restart procesu w tym samym uruchomieniu systemu zachowuje odliczanie. Stan bieżący trafia do /run/pnc-guard. Przy aktywnej ochronie OB z LB, poziomem do 10% lub prognozą do 60 sekund ma pierwszeństwo przed zwykłą polityką.
- Przed decyzją ochrona ponownie odczytuje stan i ustawienia przy blokadzie zapisu. Gdy pve-guests jest nieaktywne, wyłączenie zostaje zablokowane. Przed zamknięciem aplikacja zgłasza FSD w upsd na loopback i przy zwykłym progu czeka do 15 sekund na spadek NUMLOGINS do zera. Standardowe systemctl poweroff uruchamia obsługę zatrzymania VM i LXC przez Proxmox. Po zleceniu operacji powrót zasilania jej nie odwoła. Nie ma polecenia odcięcia wyjścia UPS. Timeouty i ewentualne wymuszenie zatrzymania zależą od PVE.

## LAN i aliasy

Przy jednym UPS bez klientów w rejestrze działa dotychczasowy nasłuch upsd. Po dodaniu urządzenia i włączeniu LAN pojedynczy upsd słucha pod 127.0.0.1:3493. Jeden wpis w ups.conf uruchamia jeden sterownik. Pnc-link działa na wybranym IPv4 LAN na porcie 3493 jako DynamicUser. Pobiera przez LoadCredential mapowania adresów, źródeł i nazw z /var/lib/pnc/routes. Zmiany konfiguracji i odtwarzanie ustawień regenerują ten plik. Weryfikacja zapisu odpytuje lokalne źródła przez upsc.

Każdemu połączeniu TCP odpowiada jedno połączenie z upsd. Usługa tłumaczy identyfikator w poleceniu i odpowiedzi NUT oraz prezentuje nazwy w LIST UPS. Nie buforuje odczytów na czas awarii. Nie udostępnia FSD, PRIMARY, SET ani INSTCMD. GET NUMLOGINS dotyczy wspólnego fizycznego UPS. Pnc-guard zgłasza FSD bezpośrednio przez loopback, niezależnie od panelu i usługi LAN. Awaria pnc-link uniemożliwia komunikację klientów sieciowych do ponownego uruchomienia. Przy odinstalowaniu bez purge przy jednym UPS przywracany jest bezpośredni nasłuch i usuwane jest generowane konto DSM.

Dla zarejestrowanych IP stosowane są różne lokalne adresy źródłowe 127.42.0.x. LIST CLIENT odpytywane co 5 sekund pozwala przypisać sesje do IP. Do LAN wracają adresy klientów z mapowania. Dla niezarejestrowanych klientów widoczny może być adres loopback. Pomyślne odczyty krótkotrwałe aktualizują znacznik także bez LOGIN. W /run/pnc-link/seen zapisywane są tylko adres, czas monotoniczny i metoda. Hasła przesyłane są do upsd w pamięci, bez zapisywania ruchu. Stan zaczyna się od nowa po restarcie usługi. Odczyt lokalny bazuje na upsc. Statusy urządzeń nie są wejściem do mechanizmu ochrony.

## Grupy

Główna sekcja konfiguracji opisuje UPS hosta. Lista extra przechowuje kolejne źródła i ich reguły. Pole ups klienta domyślnie wskazuje sekcję główną dla danych z Preview 2. Przy zmianie hosta przypisania pozostają przy źródłach. Każdy licznik awarii ma osobny stan. Pnc-guard obsługuje hosta niezależnie od puli pracowników dodatkowych UPS-ów. Te mogą zgłaszać tylko lokalny FSD swojej grupy.

Przy wielu źródłach upsd pozostaje na loopback. Pnc-link wybiera grupę po adresie źródłowym, odrzuca nieznane IP i filtruje LIST UPS oraz nazwy w poleceniach. Nazwy qnapups i ups mogą wskazywać różne źródła dla różnych klientów. Zdalny NUT korzysta z dummy-ups w trybie repeater. Ochrona odpytuje źródło bezpośrednio. Pnc-link sprawdza dostępność upstream przed odczytem zmiennych, ponieważ repeater może zachować ostatnią próbkę. Replikacja może opóźniać odczyt. FSD nie jest wysyłane do serwera nadrzędnego. Host, upsd i pnc-link pozostają wspólnymi punktami awarii.

## Połączenia

Wpisy USB i zdalnego NUT zachowują format Preview 3. Pole tty identyfikuje sterownik szeregowy z listy dozwolonych. Przy stosowaniu konfiguracji natywnej ścieżki są rozwiązywane do urządzeń znakowych ttyS, ttyUSB lub ttyACM i sprawdzane pod kątem kolizji. W ups.conf pozostaje podana trwała ścieżka.

W snmp-ups pole community oznacza v2c, a secName z authProtocol, authPassword i privPassword oznacza v3 authPriv z AES. Aplikacja odrzuca mieszanie wariantów. Nie zwraca sekretów w konfiguracji panelu. Sterownik apcupsd-ups pobiera dane przez NIS na wskazanym porcie. Wszystkie źródła korzystają z istniejącego nadzoru grup i przypisań.

Opisy kodów powstają w przeglądarce według [dokumentacji NUT](https://github.com/networkupstools/nut/blob/master/docs/new-drivers.txt) i [nazw zmiennych](https://github.com/networkupstools/nut/blob/master/docs/nut-names.txt). Historia uwzględnia zmiany zestawu flag także przy niezmienionym źródle zasilania. Decyzje ochrony nadal bazują na odczytach NUT.

## HTTPS

Timer pnc-tls.timer uruchamia lan.py daily jako zadanie jednorazowe z blokadą /run/pnc-manage.lock wspólną z instalatorem i kopią TLS. Dla par generowanych lokalnie lan.env zawiera znacznik pochodzenia i skrót certyfikatu. Po odnowieniu pole PNC_RENEWED zapisuje czas UTC w sekundach Unix w tej samej transakcji i kopii. Plik tls.error zawiera stały tekst, a jego czas modyfikacji wskazuje ostatni błąd. W starszych instalacjach bez skrótu sprawdzane są znacznik, nazwa wystawcy i podmiotu oraz liczba certyfikatów. Certyfikaty własne pozostają pod kontrolą administratora.

Przed zmianą plików zapisywany jest prywatny dziennik transakcji /etc/pnc/tls.pending. Wymiana każdego pliku używa os.replace oraz fsync. Po restarcie panelu test HTTPS wymaga właściwego IP, dokładnej zgodności certyfikatu i odpowiedzi aplikacji. Do czasu zatwierdzenia poprzednie pliki pozostają dostępne do cofnięcia operacji. ExecStartPre panelu odzyskuje przerwaną transakcję, jeśli blokady nie trzyma bieżąca operacja. Dane pary nie są przesyłane do przeglądarki w odpowiedzi API.

## 1.0.4

Reguła 61-pnc-usb uruchamia obserwację przed regułą 62 NUT oraz po przetworzeniu zdarzenia add/change. Uprawnienia nadaje udev. W /run/pnc-usb zapisywane są pierwotne i potwierdzone atrybuty. Klucz wiąże rozruch, ścieżkę i inode sysfs, VID/PID, skrót numeru seryjnego oraz urządzenie i inode w /dev. Po restarcie nowe węzły otrzymują osobną ewidencję. Odtwarzanie używa przypiętego deskryptora. Stan etapów deinstalacji i tożsamości kont pozostaje w /var/lib/pnc do weryfikacji.

Zmiana hasła korzysta z kontroli sesji, pochodzenia żądania i limitu prób. Panel przekazuje dane na stdin istniejącego RPC. Proces uprzywilejowany blokuje równoległe operacje administracyjne, weryfikuje hasło i atomowo zapisuje nowy skrót root:pnc 0640. Poprzednie identyfikatory sesji przestają pasować.

## 1.0.5

desktop/gui.py obsługuje formularz Tk i pytania o zaufanie w głównym wątku. Wątek roboczy desktop/client.py zestawia SSH przez Paramiko. Pierwszy klucz wymaga jawnego potwierdzenia. Kolejne połączenia sprawdzają lokalny odcisk przypisany do hosta i portu. Polecenie SSH zawiera wyłącznie stały kod desktop/remote.py. Dane i archiwum w JSON płyną przez stdin bez PTY. Parametry manage.sh są oddzielnymi argumentami. Hasło trafia potokiem do istniejącego mechanizmu zapisu. Zakończenie sesji nie jest równoznaczne z wycofaniem operacji.

Agent weryfikuje warunki przed zapisem, blokuje równoległe operacje GUI przez flock katalogu /root, weryfikuje SHA-256 i typy wpisów tar. Używa prywatnego katalogu tymczasowego. Po powodzeniu zachowuje trzy pliki lub katalogi odzyskiwania w /root. Ewidencja obejmuje tylko nowo utworzone ścieżki. GUI przy pełnym usuwaniu porównuje metadane i zawartość z pakietem. Tradycyjny manage.sh pozostawia nośniki instalacyjne administratorowi. Mechanizmy ochrony i panel działają samodzielnie po zamknięciu GUI.
