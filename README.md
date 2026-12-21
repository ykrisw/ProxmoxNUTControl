# ProxmoxNUTControl 1.0.5

[Ograniczenia i zalecenia](LIMITS.md) · Autor Krzysztof Wojciechowski · [Licencja MIT](LICENSE)

**Polski** · [English installation and operations guide](README.en.md)

Panel PL/EN dla UPS-ów USB, RS-232, SNMP, zdalnych NUT i apcupsd na samodzielnym węźle Proxmox VE.
Przed wdrożeniem przeprowadź próbę na odizolowanym węźle laboratoryjnym. [Architektura](ARCHITECTURE.md) · [Raport testów](TEST-REPORT.md)

## Instalacja graficzna

Na samodzielnym węźle Proxmox VE 9 przygotuj dostęp SSH z zaufanej sieci i działające repozytoria APT. Na komputer administratora pobierz jeden instalator z [wydania 1.0.5](https://github.com/ykrisw/ProxmoxNUTControl/releases/tag/v1.0.5). Na komputerze nie trzeba instalować Pythona ani klienta SSH. Porównaj SHA-256 pliku z sumą w opisie wydania. GitHub może zamienić spacje w nazwach na kropki.

| System | Uruchomienie |
|---|---|
| Windows x86-64 | Otwórz **ProxmoxNUTControl 1.0.5.exe**. SmartScreen może ostrzec o nieznanym wydawcy. |
| macOS Apple Silicon | Otwórz **ProxmoxNUTControl 1.0.5.dmg**, następnie aplikację z obrazu. Tylko ARM64. |
| Linux Mint x86-64 | We właściwościach **ProxmoxNUTControl 1.0.5.AppImage** zezwól na uruchamianie jako programu i otwórz plik. Automatyczne rozpakowanie podczas pracy zastępuje FUSE. Potrzebny wykonywalny katalog tymczasowy. |

AppImage nie ma podpisu wydawcy. Suma SHA-256 pozwala sprawdzić integralność pobranego pliku.

Brak podpisu Authenticode i notaryzacji Apple. Podpis techniczny ad hoc nie potwierdza tożsamości autora. Przy ostrzeżeniu zweryfikuj źródło, sumę i zasady organizacji. Gatekeeper może wymagać zezwolenia na tę aplikację w Prywatność i ochrona. Nie wyłączaj zabezpieczeń systemu.

1. Wpisz adres IP Proxmoxa, użytkownika (domyślnie root) i hasło. W ustawieniach zaawansowanych możesz zmienić port SSH (22) lub wybrać klucz i podać jego hasło. Inne konto wymaga wcześniej skonfigurowanego sudo bez hasła.
2. Wybierz **Dalej**. Przy pierwszym połączeniu porównaj pełny odcisk SHA-256 klucza SSH z niezależnym, zaufanym źródłem. Potwierdź wyłącznie zgodny odcisk. Zmiana klucza blokuje połączenie. Po zweryfikowanej wymianie klucza administrator może usunąć odpowiedni zapis z katalogu .pnc-hosts w profilu użytkownika. Plik jest nazwany skrótem SHA-256 nazwy hosta małymi literami, dla niestandardowego portu w postaci [host]:port.
3. Po akceptacji kreator łączy się ponownie, sprawdza ten sam klucz, zgodność i wersję. Hasło pozostaje w pamięci na czas sesji.
4. Przy nowej instalacji wpisz dwukrotnie hasło panelu i wybierz **Zainstaluj**. Zaawansowane ustawienia obejmują HTTPS (8443) i podsieć wyznaczoną z interfejsów hosta. Jeśli brak jednoznacznej propozycji, wpisz prywatną podsieć CIDR obejmującą komputer administratora.
5. Wybierz **Otwórz panel**. Przy certyfikacie samopodpisanym porównaj odcisk TLS z wynikiem instalacji przed akceptacją wyjątku dla tej witryny. To inny odcisk niż odcisk SSH. Po ponownym uruchomieniu instalatora użyj Dalej, aby odczytać URL i odcisk.
6. Z wersji 1.0.4 wybierz **Aktualizuj** w oknie serwisowym przy OL. Instalator zachowa ustawienia i utworzy lokalną kopię przed zmianami. Po błędzie sprawdź wersję i stan usług. Przy zerwaniu SSH operacja może trwać dalej. Poczekaj i sprawdź stan, następnie ponów przerwaną instalację z tym samym adresem, portem i CIDR. Jeśli hasło już zapisano, pozostaje dotychczasowe.
7. **Odinstaluj** po potwierdzeniu wyłącza ochronę i wykonuje pełne usuwanie. Najpierw zapewnij niezależną ochronę i przenieś kopie poza host. Instalator graficzny usuwa własne niezmienione pliki odzyskiwania, zachowuje cudze lub zmienione i raportuje wynik. Po konflikcie usuń przyczynę i ponów operację. W przypadku awarii APT lub usług może być potrzebna pomoc administratora hosta.

**Testowa 1.0.5** — wybierz Aktualizuj bez deinstalacji. Kreator rozpoznaje oba wcześniejsze szablony panelu. Zmienione pliki odzyskiwania w /root mogą zablokować zapis. Zabezpiecz je poza hostem. Po poprawce kolejna aktualizacja będzie nieaktywna. W Przeglądzie urządzenia mają wyłącznie informacyjne paski. Do zarządzania służą Urządzenia. Formularz UPS otworzysz przez Dodaj UPS lub Edytuj i zamkniesz przez Anuluj.

Zapora pozostaje bez zmian. Zezwól tylko stacji administratora na TCP portu SSH i dozwolonej podsieci na TCP portu panelu. Dla klientów NUT ogranicz TCP 3493 do ich adresów. Host wymaga DNS i dostępu do własnych repozytoriów APT. Używaj bezpośredniego połączenia LAN bez translacji adresów.

[Backup i odtworzenie hosta na TrueNAS](RECOVERY.md) · [Budowanie i testowanie instalatorów](BUILD.md)

## Hasło administratora

W **Ustawieniach** wpisz obecne hasło, dwa razy nowe i wybierz **Zmień hasło**. Zaloguj się ponownie. Zmiana unieważnia wszystkie wcześniejsze sesje. Jeśli nie pamiętasz hasła, jako root w Shell PVE uruchom z katalogu instalatora `./manage.sh password` i dwukrotnie wpisz nowe hasło.

Przy instalacji wpisz dwukrotnie to samo niepuste hasło. Możesz użyć nawet jednego znaku. Spacje mają znaczenie. Nie ma wymogów złożoności. Zachowano górny limit 256 znaków. Krótkie hasło łatwo odgadnąć, dlatego zalecamy długie, unikalne hasło i ograniczenie dostępu do stacji administratora. Zmiana jako root z katalogu instalatora przez `./manage.sh password` unieważnia dotychczasowe sesje. Aktualizacja nie wymaga zmiany hasła.

## Symulator bez roota

Python 3.11+, Bash, bez Dockera i bez urządzenia USB. W środowisku chmurowym
z przygotowanym katalogiem .venv zacznij od ustawienia hasła.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py password
./demo.sh
```

Otwórz na tej samej maszynie `https://127.0.0.1:8099` lub użyj tunelu SSH.
Hasło administratora ma 1–256 znaków. Brak domyślnego hasła. Zmiana hasła unieważnia wszystkie sesje. Pliki
symulacji trafiają do .demo. Uruchom tylko jedną kopię. Używaj IP 127.0.0.1 i porównaj odcisk z terminalem. W symulatorze certyfikat jest sprawdzany przy starcie. Panel sprawdza Host i Origin. Ctrl+C kończy demo.

W kreatorze wykryj symulowany sterownik, zostaw lokalny adres,
ustaw 10 sekund i tryb czasowy. Po zapisaniu zasymuluj zanik i powrót
przed upływem 10 sekund. Powtórz zanik na 15 sekund. W dzienniku powinien
pojawić się pojedynczy wpis SIM POWER OFF. Symulator nie otwiera portu NUT.

## Wdrożenie produkcyjne na samodzielnym Proxmox VE 9

**Zakres.** Wersja 1.0.5 jest przeznaczona dla samodzielnych węzłów. Klaster i migracja z obcej instalacji NUT nie są obsługiwane. W istniejącej instalacji ProxmoxNUTControl użyj procedury aktualizacji.

1. **Przed wdrożeniem** sprawdź w laboratorium konkretny UPS, sterownik, firmware i klientów. Przetestuj OB, powrót OL, utratę komunikacji, restart i zamknięcie gości. Zmierz czas zamykania VM i LXC pod obciążeniem. Dobierz próg z zapasem na klientów i zużycie baterii. Próby zaniku i FSD wykonuj poza produkcją.
2. **W oknie serwisowym** zapewnij konsolę niezależną od panelu, sprawdzone kopie poza hostem i zastępczą ochronę. Upewnij się, że przełączniki i zdalne źródła pozostaną zasilane. Ogranicz porty zaporą przed uruchomieniem usług.
3. **Przed włączeniem reguł** porównaj odczyty z UPS-em, sprawdź przypisanie hosta i klientów oraz potwierdź OL. Sprawdź `systemctl is-active pve-guests nut-server pnc-guard pnc-web`, a przy aktywnych trasach LAN również `systemctl is-active pnc-link`. Sprawdź odczyty z każdego klienta. Zielony status nie potwierdza gotowości do wyłączenia.
4. **Po wdrożeniu** monitoruj usługi, aktualność danych, stan baterii i termin ważności certyfikatu. Ponów kontrole po restarcie i każdej zmianie konfiguracji. Przy błędzie zachowaj niezależną ochronę i użyj procedury odzyskiwania opisanej poniżej.

**Granice weryfikacji.** Fizyczny Eaton Ellipse PRO 1600 i zamknięcie laboratoryjnego hosta z VM i LXC sprawdzano we wcześniejszych wersjach. Próg 34% był symulowany. Próby RC 1 na PVE 9.3.1 obejmowały symulatory. Fizyczne RS-232, karty SNMP, wszystkie kombinacje sterowników i firmware oraz wyłączanie klientów zewnętrznych pozostają niepotwierdzone. Po wyłączeniu hosta wszystkie grupy tracą centralny serwer NUT. Szczegóły zawiera [raport](TEST-REPORT.md).

## Czysta instalacja natywna

Docelowa platforma to samodzielny węzeł PVE 9 / Debian 13, systemd i NUT 2.8.1. Wymagany
jest działający pve-guests.service, skonfigurowane repozytoria APT i
dostęp do konsoli. Zweryfikuj źródła przed uruchomieniem jako root.
Po pobraniu obu plików z GitHuba przywróć spacje w nazwach. W katalogu pobierania wykonaj

```bash
mv -n ProxmoxNUTControl.1.0.5.tar.gz "ProxmoxNUTControl 1.0.5.tar.gz"
mv -n ProxmoxNUTControl.1.0.5.tar.gz.sha256 "ProxmoxNUTControl 1.0.5.tar.gz.sha256"
```

Pobierz przekazane pliki `ProxmoxNUTControl 1.0.5.tar.gz` i `ProxmoxNUTControl 1.0.5.tar.gz.sha256`. Suma dotyczy instalatora. W katalogu z oboma plikami wykonaj `sha256sum -c "ProxmoxNUTControl 1.0.5.tar.gz.sha256"`. Przy rozbieżności przerwij instalację.
Przenieś archiwum na węzeł i rozpakuj w pustym katalogu przez
`tar -xzf "/root/ProxmoxNUTControl 1.0.5.tar.gz" --strip-components=1`. Skrypt korzysta z lokalnych
plików i repozytoriów APT. Na PVE nie potrzeba Git, konta ani tokenu GitHub.
Przed instalacją ogranicz port panelu w zaporze do stacji administratora.
Poniższy przykład wymaga podmiany IP hosta, portu HTTPS i sieci administratora.
Instalator odmawia pracy przy obecności konfiguracji Corosync. Nie instaluj na węźle ze skonfigurowanym NUT.

```bash
./manage.sh check
apt-get -s install nut-server nut-client nut-snmp python3-flask gunicorn sudo openssl
./manage.sh install --clean-host 192.168.10.20 8443 192.168.10.50/32
systemctl status pnc-web pnc-guard
```

Przed instalacją zapoznaj się z [procedurą prób](LAB-PVE9.md). Kontrola przerywa instalację przy wykryciu standardowych pakietów lub katalogów
NUT, procesu upsd, zajętego portu albo kolizji plików aplikacji. Nie ma migracji.
Instalator pobiera pakiety Debiana, zakłada konto pnc, ograniczoną regułę
sudo, instaluje aplikację w /opt/pnc i pyta o hasło. Maskuje nut-monitor,
aby upsmon nie realizował równoległej polityki wyłączania. Przy przerwanej
instalacji uruchom ponownie `./manage.sh check`, a następnie to samo polecenie instalacji. Instalator rozpoznaje znacznik rozpoczętej instalacji, a w starszej wersji także przerwę przed ustawieniem hasła po wdrożeniu plików PNC. Nie przejmuje działającej konfiguracji NUT. Jeśli dpkg zgłasza błąd, najpierw sprawdź stan pakietów. Do działającej instalacji używaj `update`.

## Aktualizacja z 1.0.4 do 1.0.5

1. Zapewnij konsolę i okno serwisowe. W Diagnostyce wykonaj kopię. Zabezpiecz kopię poza hostem, w tym dane z `/var/lib/pnc`, `/etc/nut` i `/etc/pnc`. Zawierają hasła i klucz prywatny. Zachowaj poprzedni instalator.
2. Sprawdź OL dla każdego UPS-a i brak oczekującego wyłączenia. Zdalne FSD blokuje aktualizację nawet przy OL. Najpierw ustal przyczynę na serwerze nadrzędnym. Uruchom poniższe polecenia jako root z nowego, osobno rozpakowanego katalogu.

```bash
./manage.sh fingerprint
./manage.sh update
./manage.sh fingerprint
systemctl is-active pnc-guard pnc-web nut-server pnc-tls.timer
upsc -l 127.0.0.1
```

3. Porównaj odcisk HTTPS, nazwy, przypisania, progi i czas pracy każdego UPS-a. Przy skonfigurowanych trasach LAN sprawdź `systemctl is-active pnc-link` i odczyty z klientów. Aktualizacja restartuje usługi aplikacji. Zaplanuj przerwę w monitorowaniu.
4. Przy błędzie sprawdź stan usług i dzienniki. Skrypt próbuje przywrócić poprzednią wersję przy błędzie wdrożenia. Nie zakładaj, że ochrona powróciła, dopóki nie potwierdzisz działania pnc-guard i aktualnych odczytów. Nie uruchamiaj czystej instalacji na istniejącym systemie.

## Pierwsze wejście przez Firefox w LAN

Panel nasłuchuje tylko na wybranym adresie IPv4 RFC1918 i porcie 1024–65535 z wyłączeniem 3493 i 8006. Aplikacja dopuszcza ruch ze wskazanego zakresu prywatnego CIDR i samego hosta na potrzeby testu gotowości. Preferuj /32. Nie ufa nagłówkom X-Forwarded-For. Kontrola działa po zestawieniu TLS, więc nadal stosuj zaporę. Nie wystawiaj portu do Internetu.

Instalator domyślnie tworzy samopodpisany certyfikat serwera dla IP panelu, ważny 10 lat kalendarzowych. Zachowuje go w `/etc/pnc/server.crt` wraz z prywatnym kluczem `/etc/pnc/server.key`. Nie kopiuj klucza do przeglądarki. Nie trzeba importować CA.

1. Po instalacji odczytaj adres HTTPS, odcisk SHA-256 **certyfikatu serwera** i termin ważności na konsoli PVE. Aby wyświetlić je ponownie, użyj `./manage.sh fingerprint`.
2. Otwórz w zwykłym profilu Firefox podany adres, np. `https://192.168.10.20:8443/`. Przy ostrzeżeniu o samopodpisanym certyfikacie wybierz „Zaawansowane” i wyświetl certyfikat witryny. Porównaj cały odcisk SHA-256 z odciskiem z konsoli PVE. Sprawdź IP i termin ważności. Przy rozbieżności lub innym błędzie przerwij połączenie.
3. Tylko po zgodnej weryfikacji zaakceptuj wyjątek dla tej witryny. Firefox może zapamiętać go dla konkretnego profilu, adresu, portu i certyfikatu. Zmiana portu lub certyfikatu wymaga ponownej weryfikacji. Jeżeli polityka przeglądarki blokuje wyjątki, użyj zaufanego certyfikatu.
4. Zmiana portu lub listy dostępu przez `./manage.sh lan 192.168.10.20 9443 192.168.10.50/32` zachowuje certyfikat. Zmiana IP generuje nowy certyfikat domyślny. Aby jawnie odnowić certyfikat lub wrócić z własnego do samopodpisanego, dopisz `--renew`. Operacja LAN restartuje wyłącznie panel.

### Automatyczne odnawianie i odzyskiwanie HTTPS

W zakładce **Diagnostyka** sprawdzisz datę wygaśnięcia w UTC, pozostałe dni i godziny (d HH:MM:SS), stan automatycznego odnawiania oraz datę ostatniego odnowienia bieżącego certyfikatu. „Brak danych” jest normalne przed pierwszym odnowieniem. Po błędzie sprawdź czas próby i dziennik usługi. Udana wymiana usuwa ostrzeżenie zapisane przez aplikację. Wynik zadania systemd może się zmienić dopiero po kolejnej kontroli. Domyślnie nie musisz nic konfigurować. Prawidłowy czas systemowy jest wymagany.

- Timer `pnc-tls.timer` zleca kontrolę codziennie o północy według czasu hosta. Systemd nadrabia pominięty termin po uruchomieniu. Przy pozostałych 30 dniach lub mniej, również po wygaśnięciu, usługa generuje nową parę tylko dla certyfikatu zarządzanego przez aplikację. Zajęta blokada prac administracyjnych może przesunąć kontrolę do kolejnego cyklu.
- Przed wymianą aplikacja sprawdza parę, adres IP, okres ważności i zastosowanie serwerowe. Następnie restartuje wyłącznie `pnc-web` i sprawdza odpowiedź HTTPS oraz zgodność przedstawionego certyfikatu. Przy błędzie przywraca stare pliki i ponawia uruchomienie panelu. Przywrócenie wygasłego certyfikatu nie przedłuża jego ważności.
- Po wymianie zmienia się odcisk. Jeżeli Firefox ponownie pokaże ostrzeżenie, sprawdź nowy odcisk przez `./manage.sh fingerprint` na zaufanej konsoli przed zaakceptowaniem wyjątku. Polityki organizacji i przyszłe wersje przeglądarek mogą ograniczać wyjątki lub dopuszczalny okres ważności. W takiej sytuacji użyj zaufanego certyfikatu.
- Używaj `--tls` do wgrywania własnych certyfikatów. Aplikacja nie odnawia ich automatycznie. Zmiana daty ważności przy aktualizacji z 1.0.1 nie jest wymagana. Istniejący ważny certyfikat pozostaje na miejscu. Dziesięcioletni okres obowiązuje od utworzenia nowego domyślnego certyfikatu.

**W razie awarii** sprawdź `systemctl status pnc-tls.timer pnc-tls.service pnc-web` i `journalctl -u pnc-tls.service -n 50`. Usługa jednorazowa może być nieaktywna po pomyślnym wykonaniu. Timer powinien być aktywny. Polecenie `./manage.sh renew-tls` jako root tworzy nową parę samopodpisaną dla aktualnego IP. Jawnie zastępuje również własny certyfikat. Aby zachować własnego wystawcę, użyj `lan … --tls`. Po operacji zweryfikuj odcisk.

**Kopia i odzyskiwanie.** Po konfiguracji UPS wybierz w Diagnostyce „Utwórz kopię lokalną”. Obok kopii ustawień UPS powstaje osobny plik `/etc/pnc/tls.backup` z certyfikatem, kluczem i informacją o sposobie odnawiania. Jest czytelny wyłącznie dla roota (0600). Klucz roboczy ma uprawnienia 0640, root:pnc. Chroń kopie poza hostem szyfrowaniem. Wykonaj nową kopię po zmianie certyfikatu. Kopie z 1.0.1 nie zawierają tego pliku.

Przywrócenie ustawień UPS w panelu pozostawia aktualne HTTPS bez zmian. Aby osobno odzyskać HTTPS, przywróć w razie potrzeby `tls.backup` do `/etc/pnc` jako root z trybem 0600 i uruchom `./manage.sh restore-tls`. Polecenie wymaga poprawnego `lan.env` oraz ważnej pary dla bieżącego IP. Zachowuje bieżący port i listę dostępu, przywraca rodzaj certyfikatu oraz włącza timer. Po utracie instalacji odtwórz jednostki z instalatora, zanim przywrócisz parę. Przy deinstalacji usuwane są także timer, usługa, certyfikat, klucz i lokalna kopia TLS.

### Odtworzenie po czystej instalacji

1. Przed usunięciem wybierz Diagnostyka → Utwórz kopię lokalną. Przenieś `/var/lib/pnc/backup.json` i `/etc/pnc/tls.backup` do zaszyfrowanego magazynu poza hostem. Zawierają hasła lub klucz prywatny.
2. Zainstaluj program ponownie z tym samym IP. Ustaw hasło panelu. Przy działającym zasilaniu sieciowym i podłączonych UPS-ach skopiuj oba pliki do `/root` i wykonaj poniższe polecenia z katalogu instalatora.

```bash
install -m 600 /root/backup.json /var/lib/pnc/backup.json
install -m 600 /root/tls.backup /etc/pnc/tls.backup
./manage.sh restore-tls
```

3. Porównaj odcisk. Zaloguj się, otwórz Diagnostykę i przywróć ustawienia. Sprawdź przypisania, OL, progi i timer. Przy innym IP lub wygasłym certyfikacie pomiń dwa ostatnie polecenia i użyj nowego certyfikatu.

### Własny certyfikat

Do polecenia instalacji lub zmiany LAN można dopisać `--tls` i dwie bezwzględne ścieżki. Przykład aktualizacji certyfikatu na działającym węźle:

```bash
./manage.sh lan 192.168.10.20 8443 192.168.10.50/32 --tls /root/fullchain.pem /root/server.key
```

Wymagane są łańcuch PEM z certyfikatem serwera na początku, wpis IP w SAN dla adresu panelu i pasujący klucz PEM bez hasła. Pliki są kopiowane. Po odnowieniu powtórz polecenie. Zmiana IP nie zastąpi własnego certyfikatu samopodpisanym bez wyraźnego polecenia. Skrypt sprawdza parę, przeznaczenie, ważność i adres IP. Zaufanie do wystawcy sprawdza Firefox. Dla zaufanego certyfikatu nie akceptuj wyjątku w razie ostrzeżenia.

Aktualizacja zachowuje istniejący certyfikat, także wydany przez poprzedni lokalny CA. Pierwsza aktualizacja z wersji HTTP wymaga trzech parametrów LAN po `update`. Po niej zapisz konfigurację UPS na zasilaniu sieciowym, aby utworzyć konto powiadomień FSD. W zwykłym profilu Firefox na tym samym adresie i porcie sesja nie ma terminu ważności. Po zamknięciu przeglądarki lub restarcie komputera pozostajesz zalogowany. Używaj wyłącznie zaufanego profilu. „Wyloguj” unieważnia bieżącą sesję na serwerze, a `./manage.sh password` wszystkie sesje. Po usunięciu danych witryny lub zamknięciu okna prywatnego trzeba zalogować się ponownie. Po sześciu nieudanych próbach w ciągu minuty kolejne logowania są blokowane.

## Odczyty i konfiguracja czasu w panelu

- Przełącznik PL/EN zmienia również opis aktywnej reguły, historię, błędy i wynik skanowania bez kasowania edytowanych pól.
- Panel używa formatu HH:MM:SS. Przykładowo odczyt `battery.runtime` równy 1892 s to `00:31:32`. To prognoza UPS, niezależna od odliczania ochrony.
- W ostatnim kroku kreatora ustaw godziny, minuty i sekundy w zakresie 00:00:05–24:00:00. Minuty i sekundy mogą wynosić 0–59. Aplikacja zapisuje czas w sekundach, więc dotychczasowe ustawienia zachowują znaczenie.
- Przegląd pokazuje stan ochrony oraz zapisaną regułę. Przy regułach łączonych licznik wskazuje czas do progu czasowego. O wyłączeniu decydują również poziom baterii i warunki awaryjne. Przy samej regule procentowej panel nie przewiduje czasu osiągnięcia progu.
- Po wykryciu jednego UPS i zatwierdzeniu ustawień kreator zapisuje dostępne dane w ups.conf. Opis `desc`, producent i model pochodzą z wykrywania USB. `default.device.mfr` i `default.device.model` uzupełniają dane sterownika. Sterowniki z obsługą filtrów USB otrzymują `vendorid` i `productid`. Dla bcmxcp_usb i richcomm_usb identyfikatory trafiają do `default.ups.vendorid` i `default.ups.productid`. Przegląd wyświetla producenta i model z NUT lub z zapisu. Lista ostatnich zdarzeń zawiera przetłumaczone wpisy aplikacji. Dzienniki NUT i systemd pozostają w Diagnostyce w języku źródłowym. Wpisy rozpoznane jako poufne są maskowane. Identyfikatory i parametry NUT pozostają bez tłumaczenia.

## Konfiguracja NUT

1. Wybierz źródło. Dla lokalnego UPS USB użyj wykrywania. Jeden rozpoznany wynik wybiera sterownik automatycznie. Przy wielu wynikach sprawdź model i numer seryjny. Identyfikator musi zaczynać się literą. Profil QNAP automatycznie dodaje alias qnapups w LAN.
2. Pozostaw 127.0.0.1 lub wskaż konkretny adres IPv4 interfejsu serwera. Najpierw ogranicz TCP 3493 na zaporze PVE do zaufanych klientów. NUT pozwala na anonimowe odczyty, a protokół w tym profilu nie wymusza TLS. Konta secondary służą do monitorowania, nie mają uprawnień do poleceń UPS. Każdy klient powinien mieć własne konto.
3. Przy pierwszym zapisie pozostaw ochronę wyłączoną. Sprawdź stan usług, odczyty i logi. Zapis uruchamia enumerację, restart sterowników oraz upsd. Przy błędzie następuje próba przywrócenia poprzedniej konfiguracji. Nie restartuj usług podczas awarii zasilania.
4. Na komputerze klienckim sprawdź `upsc qnapups@HOST:3493`. W kliencie NUT dla Windows, macOS, Linux lub TrueNAS podaj ten sam identyfikator, host i port. Przykład dla upsmon 2.8 to `MONITOR qnapups@HOST 1 NAZWA HASŁO secondary`. Na QNAP wybierz sieciowy UPS i podaj IP. Wymagania dotyczące kont zależą od firmware. Klientów skonfiguruj do samodzielnej reakcji na OB/LB. Test LOGIN i ograniczenia QuTS hero opisuje [procedura laboratoryjna](LAB-PVE9.md).
5. Sprawdź zamykanie każdego gościa, ustawienia kolejności i limity czasu PVE oraz obsługę ACPI lub QEMU Guest Agent. Pozostaw rezerwę na wyłączenie gości i hosta. Dopiero wtedy wybierz próg czasowy (5–86400 s), poziom (1–100%), dowolny warunek lub oba. Przy aktywnej awarii zapis lub przywrócenie może skutkować natychmiastowym wyłączeniem.

## Połączenia i odczyty

Po aktualizacji z RC 1 nie trzeba ponownie zapisywać ustawień. Źródła SNMP zachowują skonfigurowaną wersję i uwierzytelnianie. Po restarcie NUT sprawdź odczyty każdego źródła i przypisania IP.

W kreatorze lub w zakładce **UPS** wybierz źródło osobno dla każdego zasilacza. Formularz pokazuje pola wybranego typu.

| Źródło | Konfiguracja |
|---|---|
| USB | Wykryj UPS i sprawdź model, sterownik i numer seryjny. |
| RS-232 | Dobierz sterownik według [listy zgodności NUT](https://networkupstools.org/stable-hcl.html) i właściwy kabel producenta. Podaj wolny port, np. `/dev/ttyS0`, `/dev/ttyUSB0`, `/dev/ttyACM0`. Dla adapterów preferuj trwały identyfikator `/dev/serial/by-id/…`. |
| SNMP v2c | IPv4 i community tylko do odczytu. Ruch nie jest szyfrowany. |
| SNMP v3 | IPv4, użytkownik tylko do odczytu, uwierzytelnianie SHA256, SHA384, SHA512 lub SHA i dwa hasła. Wymagane authPriv oraz AES-128. Dobierz algorytm obsługiwany przez agenta i lokalny snmp-ups. |
| Zdalny NUT | IPv4, port TCP (domyślnie 3493) oraz identyfikator dostępny do anonimowego odczytu. |
| apcupsd (NIS) | IPv4 serwera z aktywnym NIS i port TCP (domyślnie 3551). Dostęp bez uwierzytelniania i szyfrowania. Ogranicz go na zaporze do hosta PVE. Nie instaluj apcupsd obok NUT na tym samym porcie sprzętowym. |

**Port szeregowy.** Sprawdź, czy port nie jest konsolą systemową, nie obsługuje go getty, VM lub inna usługa i konto nut ma prawo odczytu i zapisu. Dla wskazanego urządzenia możesz użyć `sudo -u nut test -r /dev/ttyS0` oraz `sudo -u nut test -w /dev/ttyS0`. Instalator nie zmienia uprawnień wszystkich portów. Dopuszczono sterowniki apcsmart, blazer_ser, bcmxcp, mge-shut, mge-utalk, riello_ser, tripplite, tripplitesu, powerpanel i upscode2. Warianty wymagające dodatkowych opcji lub specjalnego okablowania wymagają sprawdzenia przed włączeniem ochrony.

**SNMPv3.** Nazwa użytkownika ma 1–32 znaki z zestawu `A–Z a–z 0–9 _.-`. Każde hasło ma 8–128 znaków z zestawu `A–Z a–z 0–9 _.!@$%+=:,-`. Przy edycji puste pole zachowuje poprzedni sekret tego samego UPS-a przy niezmienionym IP i użytkowniku. Po zmianie IP lub użytkownika wpisz oba hasła. Kopie konfiguracji i pliki sterowników zawierają dane dostępowe.

**Statusy.** Odczyt `OB LB DISCHRG` zobaczysz jako „OB (Praca na baterii) · LB (Niski poziom baterii) · DISCHRG (Rozładowywanie baterii)”. ALARM oznacza aktywny alarm, WAIT oczekiwanie na dane, a FSD sygnał wyłączenia. Nieznane kody pozostają widoczne. Zmiana języka dotyczy opisów w panelu. Surowe dzienniki i dane wysyłane do klientów zachowują oryginalną postać.

## Wiele UPS-ów

Zrób kopię ustawień. W oknie serwisowym przy zasilaniu sieciowym uruchom jako root `./manage.sh update` z nowego katalogu. Instalator wymaga dostępu do pakietu nut-snmp. Przy aktualizacji z Preview 2 dotychczasowy UPS zasila Proxmoxa. Urządzenia bez pola ups automatycznie należą do niego. Nie dodawaj ich ponownie. Sprawdź przypisania przed włączeniem ochrony.

- W zakładce **UPS** dodaj kolejne źródła z unikalnymi nazwami. W **Urządzeniach** wybierz UPS dla każdego IP. Zanim usuniesz UPS, przenieś klientów i w razie potrzeby hosta. Reguła pozostaje przy UPS. Po zmianie źródła Proxmoxa sprawdź jej progi.
- USB wymaga rozróżnialnych urządzeń. Przy identycznych VID/PID wymagane są unikalne trwałe numery seryjne. Porównaj je z urządzeniami. Sterowniki bcmxcp_usb i richcomm_usb stosuj jako jedyne źródło USB. Nie zgaduj kolejności po restarcie.
- Dla SNMP v2c podaj stały IPv4 i community tylko do odczytu (SNMPv2c, automatyczny MIB). Dla zdalnego NUT podaj IPv4, port i nazwę dostępną przez anonimowy odczyt. Używaj wydzielonej sieci. Chroń kopie ustawień zawierające sekrety.
- Przy wielu UPS-ach dostęp LAN wymaga rejestracji źródłowego IP. Każdy klient widzi swoją grupę i jej aliasy. Konta upsd pozostają wspólne. Nie łącz klientów różnych grup za jednym NAT.
- Tylko UPS hosta może zainicjować zamknięcie PVE. Reguły pozostałych grup zgłaszają FSD w lokalnym upsd dla konkretnej nazwy. Restart NUT przy zapisie przerywa połączenia i może skasować FSD. Zmieniaj ustawienia przy stabilnym zasilaniu.
- **Po wyłączeniu centralnego PVE wszystkie grupy tracą ten serwer NUT i jego ochronę.** Klienci mogą niezależnie wyłączyć się po utracie łączności. Ustal ich lokalne reakcje, zapewnij niezależne monitorowanie tam, gdzie wymagane, i przetestuj kolejność zamykania. Dostarczenie FSD przy awarii komunikacji nie jest gwarantowane.
- Po usunięciu aplikacji bez purge przy wielu UPS-ach pozostaje lokalny nasłuch bez publikowania grup w LAN. Opcja `--purge-nut` obejmuje nut-snmp tylko gdy pakiet został doinstalowany przez aplikację.

## Urządzenia

Aktualizację z Preview 1 wykonaj przy zasilaniu sieciowym poleceniem `./manage.sh update` z rozpakowanego katalogu. Profile zapisane jako TrueNAS SCALE lub TrueNAS CORE są odczytywane jako TrueNAS z zachowaniem kont i adresów. Istniejące ustawienia, nazwa UPS, konta, hasła i certyfikat pozostają. W przypadku Preview 1 adresów klientów nie da się wywnioskować z samych kont. Wprowadź je w zakładce **Urządzenia**. Nie importujemy obcej konfiguracji.

Kreator pojawia się przy pierwszym uruchomieniu bez zapisanej konfiguracji. Później w zakładce **UPS** zmienisz sterownik, skan USB i własną nazwę. **Ustawienia** zawierają adres nasłuchu i konta. **Ochrona Proxmox** dotyczy tylko lokalnego hosta. **Historia** pokazuje ostatnie zdarzenia aplikacji. **Diagnostyka** zawiera identyfikatory, usługi, parametry NUT, dziennik, restart i kopię ustawień.

1. Przed włączeniem LAN ogranicz na zaporze TCP 3493 do uprawnionych adresów. W Ustawieniach zamień 127.0.0.1 na IPv4 interfejsu LAN. Lista urządzeń nie zastępuje zapory. NUT pozwala na odczyt anonimowy. Usługa aliasów nie oferuje STARTTLS. Dane klientów mogą być przesyłane jawnym tekstem. Używaj odseparowanej zaufanej sieci. HTTPS panelu działa osobno.
2. Dodaj nazwę, stały adres IPv4 widoczny dla serwera i system klienta. Obsługiwane są 64 adresy i 32 ręcznie ustawione konta. Urządzenia za jednym adresem NAT są nierozróżnialne. Własny użytkownik z hasłem tworzy konto secondary. Nazwa istniejącego konta z pustym hasłem wiąże je z urządzeniem. Usunięcie urządzenia usuwa utworzone dla niego konto, a wcześniej istniejące pozostawia. Puste pola dla odczytu anonimowego pozostaw bez zmian.
3. Zapisy powodują restart NUT. Sprawdź ponowne połączenie klientów. Po rozwinięciu wiersza zobaczysz identyfikator, metodę i czas od komunikacji. Proxmox pojawia się automatycznie. Zielony status oznacza potwierdzenie połączenia NUT w ostatnich 00:00:30, w tym aktywną sesję LOGIN lub krótkie odpytanie. Czerwony oznacza brak potwierdzenia. Wolniejszy klient może okresowo być czerwony. Kolor nie steruje wyłączeniem i nie dowodzi gotowości klienta do zamknięcia.
4. Dla każdego klienta skonfiguruj jego własne reguły zamykania. NUT secondary może zareagować na FSD, a klient tylko odczytujący dane może pominąć powiadomienie. Nie polegaj wyłącznie na FSD.

### Profile

| System | Zachowanie 1.0.5 |
|---|---|
| QNAP QTS i QuTS hero | Dodanie urządzenia udostępnia `qnapups`. Odczyt bez LOGIN jest możliwy. Nie ma domyślnego hasła QNAP. Jeżeli konkretne oprogramowanie wymaga `admin`, użyj istniejącego konta albo dodaj je z właściwym hasłem w Ustawieniach. Odpowiedź `ERR VAR-NOT-SUPPORTED` na poprawne `GET VAR` dla znanego UPS potwierdza komunikację. Klient otrzymuje oryginalny błąd bez zastępczej wartości. |
| Synology DSM | Alias `ups`. Dla aktywnego profilu LAN, jeśli nie ma własnego konta upsmon ani monuser, powstaje wyłącznie secondary `upsmon` ze znanym hasłem zgodności `secret`. Usługa LAN dopuszcza ten login i wariant `monuser` wyłącznie z adresów DSM. Po usunięciu ostatniego DSM konto automatyczne znika. Ręcznie zdefiniowane konta mają pierwszeństwo i własne hasła. |
| TrueNAS | Własna nazwa UPS, tryb secondary, wymagane konto. |
| Linux i macOS | Dla klienta upsmon użyj `MONITOR NAZWA@IP 1 LOGIN HASŁO secondary`. Dla upsc wystarczy adres i nazwa. |
| Windows | Ustaw nazwę UPS i adres serwera w kliencie zgodnym z protokołem NUT, np. WinNUT. |
| Home Assistant | Integracja NUT do odczytu. Profil nie udostępnia poleceń i nie wymaga tworzenia konta do odczytów. |
| Inny system | Własna nazwa UPS i opcjonalne konto secondary. |

Hasła wszystkich klientów mają 1–501 znaków ASCII z zestawu A–Z, a–z, 0–9, kropka, myślnik i podkreślenie. Używaj unikalnych długich haseł, jeśli pozwala na to klient. Nie używaj hasła panelu ani NAS.

Podstawy profili obejmują [dokumentację upsmon](https://networkupstools.org/docs/man/upsmon.conf.html), [szablon TrueNAS](https://github.com/truenas/middleware/blob/master/src/middlewared/middlewared/etc_files/local/nut/upsmon.conf.mako), [Home Assistant](https://www.home-assistant.io/integrations/nut/) i [WinNUT](https://github.com/nutdotnet/WinNUT-Client#synology-nas). Opis WinNUT dotyczy NAS w roli serwera. Nie stanowi potwierdzenia wymagań każdej wersji klienta NAS. Profile DSM, QTS i różne wersje firmware wymagają sprawdzenia sprzętowego. Zakres prób opisują [raport](TEST-REPORT.md) i [procedura PVE](LAB-PVE9.md).

## Utrata łączności i restart

Dla zdalnego NUT pnc-link zwraca `ERR DATA-STALE` przy pustym stanie, WAIT, STALE, NOCOMM lub braku odpowiedzi serwera źródłowego. Przy aktywnej ochronie zdalne FSD jest żądaniem wyłączenia dla przypisanej grupy, także w połączeniu z OL. Po wysłaniu lokalnego FSD klienci mogą już rozpocząć zamykanie. Flaga `/etc/killpower` sprawdzana jest przed powiadomieniem klientów hosta i ponownie przed wywołaniem poweroff. Druga kontrola nie cofa wysłanego FSD.


Tryb wyłączony blokuje wszystkie automatyczne decyzje, także awaryjne. Przy włączonej ochronie obowiązują poniższe zasady.

| Sytuacja | Decyzja |
|---|---|
| Potwierdzone OB i flaga LB, poziom ≤10% lub czas pracy ≤60 s | Zamykanie awaryjne niezależnie od wybranego progu lub trybu AND |
| Brak stanu po OB przez 60 s | Zamykanie awaryjne, jeśli kolejny odczyt także nie daje stanu. Dotyczy również utraty USB |
| Brak danych bez wcześniejszego OB | Brak automatycznego wyłączenia |
| Powrót OL przed ostateczną decyzją | Anulowanie odliczania |
| Sprzeczne flagi, kalibracja, bypass | Brak decyzji na podstawie takiego odczytu |

Przy powrocie OB czas liczony jest od pierwszego OB, również przez okres braku danych. Powrót zasilania podczas przerwy w komunikacji może być niewidoczny. Ustaw zwykły próg odpowiednio wcześniej, z zapasem na VM, LXC i klientów sieciowych. Progi awaryjne są stałe i mogą nie wystarczyć na zamknięcie obciążonego węzła.

Po ponownej weryfikacji aplikacja próbuje ustawić FSD w lokalnym upsd. Używa osobnego losowego konta pnc_notify z uprawnieniem wyłącznie do FSD. Przy normalnej decyzji czeka do 15 s na wylogowanie klientów NUT, przy awaryjnej pomija oczekiwanie. FSD może zamknąć inne maszyny, a powrót OL nie odwoła tej operacji. Przy braku potwierdzenia FSD host nadal rozpoczyna zamykanie. Sprawdzaj dziennik. Klienci muszą mieć własną ochronę na wypadek utraty serwera. Samo wylogowanie nie potwierdza zakończenia zamykania klienta.

Aplikacja nie tworzy /etc/killpower, nie wysyła poleceń odcięcia wyjścia i blokuje własne wyłączenie przy wykryciu takiego pliku. Nie usuwaj flagi bez ustalenia przyczyny. Nie można zagwarantować zasilania po wyczerpaniu fizycznej baterii. Wyłącz automatyczne odcinanie wyjścia w pozostałych systemach korzystających z UPS.

Restart ochrony zachowuje czas OB w tym samym uruchomieniu systemu. Po restarcie
hosta czas liczony jest od pierwszego nowego OB. Ochrona nie jest aktywna, dopóki
pve-guests nie działa. Testuj z odpowiednim zapasem energii.

## Utrzymanie

- Diagnostyka udostępnia restart NUT i jedną lokalną kopię ustawień (w tym haseł NUT) w /var/lib/pnc/backup.json. Kolejna kopia ją zastępuje. Przywracanie ponownie waliduje i stosuje ustawienia. Kopia nie zawiera hasła administratora ani dziennika. Pliki konfiguracyjne zawierają jawne sekrety, chroń również kopie dysku.
- Z katalogu sprawdzonej nowej wersji wykonaj jako root `./manage.sh update`. Zachowuje konfigurację i restartuje usługi aplikacji. Przy skonfigurowanym UPS wymaga potwierdzonego zasilania sieciowego. Przy błędzie wdrożenia podejmuje próbę przywrócenia poprzedniej wersji. Aktualizacje pakietów systemowych obsługuje APT.
- `./manage.sh password` zmienia hasło i restartuje panel. Logi usług sprawdzisz przez `journalctl -u pnc-web -u pnc-guard -u nut-server`.
- `./manage.sh uninstall --disable-protection` usuwa panel, ochronę, konto, regułę sudo i hasło administratora. Po usunięciu usługi aliasów klienci muszą używać podstawowej nazwy UPS. Pozostawia NUT (przy wielu UPS-ach tylko na loopback, przy jednym z dotychczasowym adresem nasłuchu), maskę nut-monitor oraz dane /var/lib/pnc i /etc/nut. Zaplanuj zastępczą ochronę i wyłącz dostęp klientów, jeśli nie jest potrzebny. Ponowna czysta instalacja wykryje te pozostałości.

## Pełne usunięcie

Tylko dla czystej instalacji wykonanej przez ten instalator, z zapisem własności pakietów. Przywróć zasilanie sieciowe i łączność, wyłącz zależności klientów i zachowaj potrzebne kopie poza hostem. Operacja bezpowrotnie usuwa także konta, certyfikaty serwera, dziennik i lokalny backup.

```bash
./manage.sh uninstall --disable-protection --purge-nut
```

Wybierz tę opcję od razu zamiast zwykłej deinstalacji. Skrypt sprawdza własność, nieznane pliki i próbę dpkg, usuwa maskę nut-monitor i zarządzane usługi. Usuwa nut-server i nut-client oraz zarządzany nut-snmp oraz zbędne zależności zarejestrowane przy instalacji od 1.0.2. Skrypt symuluje autoremove na kopii ustawień APT. Zachowuje pakiety spoza rejestru, potrzebne innym pakietom, sudo, OpenSSL i pakiety PVE. APT nie wykrywa zależności ręcznie wdrożonych skryptów. Przed usunięciem sprawdź, czy inne lokalne aplikacje korzystają z Gunicorn lub Flask. Kończy kontrolą czystej instalacji. Usuń zapisany wyjątek witryny i ewentualne zaufanie do starego lokalnego CA. Brak zapisu własności w starszej instalacji blokuje automatyczne czyszczenie pakietów.

## Testy

```bash
.venv/bin/python -m unittest -v
bash test-nut.sh
python3 integration_multi.py
node test_status.js
```

Drugi test jest opcjonalny. Wymaga użytkownika bez roota, wolnego portu
13493, programów upsc, dummy-ups i upsd z pakietów Debiana. Używa prywatnego
katalogu tymczasowego. NUT_LIB pozwala wskazać katalog z dummy-ups i upsd.

Integracja wielu źródeł wymaga dodatkowo nut-snmp, snmpd, pseudoterminala i sterowników blazer_ser oraz apcupsd-ups. Uruchamiaj wyłącznie w izolowanym środowisku testowym bez roota. Node.js służy tylko do testu opisów PL/EN.


### Kontrola po pełnej deinstalacji

Kod 0 oznacza zakończenie kontroli. Kod 2 z ostrzeżeniem o pozostałościach NUT oznacza, że aplikację usunięto, lecz konto, grupa lub katalogi wymagają sprawdzenia. Nie usuwaj ich w ciemno. Sprawdź pochodzenie i użycie przez inne usługi. Szczegóły zawiera [tabela ograniczeń](LIMITS.md).

## USB i wznowienie czyszczenia

UPS może być podłączony przed instalacją lub później. Instalator odświeża reguły udev dla par VID/PID z pakietu NUT i sprawdza odczyt oraz zapis jako nut. Po podłączeniu wybierz wykrywanie w kreatorze, sprawdź model i sterownik, zapisz i porównaj odczyty. Lokalny UPS działa bez klientów sieciowych. Po błędzie popraw wskazane pole lub przyczynę i ponów zapis bez przeładowania strony. Przy błędzie uprawnień sprawdź lokalne reguły udev oraz wskazany węzeł urządzenia. Nie stosuj chmod 777.

Przy pełnym usuwaniu zachowaj katalog instalatora. Po zatrzymaniu usług i usunięciu pakietów program ponownie stosuje systemowe i lokalne reguły udev tylko do potwierdzonych instancji USB, następnie sprawdza konta, grupy i puste katalogi. Kod 2 oznacza niepełną weryfikację lub pozostałości. Sprawdź wskazany plik, PID lub zmienione uprawnienia. Po ustaniu konfliktu powtórz `./manage.sh uninstall --disable-protection --purge-nut`. Nie kasuj ewidencji w /var/lib/pnc ani /run/pnc-usb. Jeżeli APT przerwał instalację przed potwierdzeniem własności pakietów, sprawdź `dpkg --audit` i wznów pierwotną instalację. Po usunięciu wykonaj `./manage.sh check`.

Przy aktualizacji z 1.0.3 nie da się odtworzyć stanu sprzed zmian USB dokonanych bez ewidencji. Jeżeli już przed aktualizacją urządzenie należało do grupy nut, czyszczenie może zachować grupę i zgłosić ścieżkę. Nie wymuszaj zmiany właściciela.
