# ProxmoxNUTControl 1.0.5

## 1.0.5

Użytkownik potwierdził produkcyjne działanie 1.0.4. Poniższy plan 1.0.4 jest historyczny. Nowy zakres prób obejmuje transfer SSH z każdego systemu, odcisk hosta, czystą instalację z USB i bez USB, przerwanie łącza, wznowienie, aktualizację, kontrolę kopii na odizolowanym hoście oraz pełne usuwanie. Nie testowano 1.0.5 na produkcji.

The user reported production use of 1.0.4. New 1.0.5 desktop deployment and recovery still need end-to-end verification on an isolated PVE host.

## PVE 9.3.1 — obserwacje użytkownika z 1.0.3

Fizyczny Eaton Ellipse PRO 0463:ffff podłączony przed instalacją pozostał root:root 0664. Ponowne wczytanie reguł, zdarzenie add i settle umożliwiły dostęp. Po purge pozostała grupa nut na węźle USB mimo ponownego wywołania udev. Użytkownik ręcznie przywrócił grupę, usunął puste katalogi /run/nut/upssched i /run/nut oraz konto i sprawdził grupę. Zgłosił czysty host.

**1.0.4 wymaga jeszcze próby sprzętowej w izolowanym laboratorium.** Zapisz stat węzła przed instalacją, sprawdź wykrywanie i odczyty po instalacji z podłączonym UPS-em, po ponownym podłączeniu i restarcie. Przy pełnym usuwaniu sprawdź atrybuty właściwe dla bieżącej instancji, brak obu kont i grup, katalogów oraz reguły 61, następnie check i reinstalację. Nie wywołuj zaniku zasilania na produkcji.

The physical evidence above concerns 1.0.3. USB access and cleanup in 1.0.4 were simulated. Validate cold installation, hotplug, reboot, node permissions and purge on an isolated host before deployment.

## Historia / History

# Próba na osobnym węźle laboratoryjnym PVE 9

1. Zapewnij lokalną konsolę, zasilanie awaryjne i brak produkcyjnych gości. Użyj samodzielnego węzła bez Corosync, uprzedniego NUT i innych mechanizmów sterowania UPS. Zapisz wyniki `pveversion -v`, `systemctl --failed`, `systemctl status pve-guests`, `ss -lnt`. Sprawdź źródła APT. Przejrzyj plan `apt-get -s install nut-server nut-client nut-snmp python3-flask gunicorn sudo openssl`. Nie kontynuuj, jeśli wystąpią kolizje z pakietami Proxmox.
2. Jako root z zaufanego katalogu źródeł uruchom `./manage.sh check`, po ustawieniu zapory wykonaj np. `./manage.sh install --clean-host 192.168.10.20 8443 192.168.10.50/32` z adresami laboratorium. Instalator nie dopuszcza usuwania pakietów przez APT. Przy przerwaniu ustawiania hasła po utworzeniu pliku owned użyj `./manage.sh password`. Nie usuwaj ręcznie plików NUT w celu obejścia kontroli konfliktów.
3. Sprawdź `visudo -c`, `systemctl status pnc-guard pnc-web` i nasłuch tylko na wybranym IP i porcie HTTPS. Przed pierwszym zapisem brak odczytu UPS jest oczekiwany. Porównaj SHA-256 certyfikatu witryny z wynikiem `./manage.sh fingerprint` na konsoli PVE. Dla certyfikatu samopodpisanego zaakceptuj wyjątek wyłącznie po weryfikacji. Sprawdź ponowne otwarcie w tym samym profilu Firefox oraz odmowę spoza listy dostępu. Zapisz lokalną konfigurację z wyłączoną ochroną. Sprawdź `upsc -l 127.0.0.1`, `upsc qnapups@127.0.0.1` dla nazwy QNAP, `systemctl status nut-server` oraz `systemctl list-units 'nut-driver@*'`. Sprawdź, czy nut-monitor jest zamaskowany i nie działają równoległe procesy upsmon.
4. Przed włączeniem LAN ustaw reguły zapory. Wybierz adres przypisany do aktywnego interfejsu. Zweryfikuj odczyt z uprawnionego adresu i blokadę spoza listy. Sprawdź klienta QNAP, zanotuj model i firmware. Jeśli firmware wymaga stałych danych logowania niespełniających reguł haseł, traktuj go jako niezweryfikowany. Nie obniżaj zasad dostępu.
5. Zrób kopię w panelu, zmień ustawienia i przywróć kopię. Odłącz kabel danych USB, sprawdź brak pomiaru i powrót po podłączeniu. Przy zasilaniu sieciowym sprawdź restart nut-server, pnc-guard i restart hosta. Zweryfikuj kolejność rozruchu, porty, odczyty, usługi PVE i dziennik `journalctl -b -u pnc-guard -u pnc-repair -u pnc-recover -u nut-server`.
6. Na testowych VM i LXC skonfiguruj czyste zamykanie i zmierz czasy. Z odpowiednią rezerwą baterii ustaw długi limit. Zatrzymaj wyłącznie pnc-web, wywołaj krótki OB i przywróć OL przed progiem. Sprawdź stan w /run/pnc-guard/state i /var/lib/pnc/events. Po restarcie pnc-web powtórz próbę do progu tylko przy gotowości do wyłączenia całego węzła. Zweryfikuj w poprzednim rozruchu `journalctl -b -1 -u pve-guests -u pnc-guard` i logi gości. Potwierdź brak wymuszonych zatrzymań.
7. Na OL sprawdź aktualizację. Na końcu użyj `./manage.sh uninstall --disable-protection --purge-nut`. Sprawdź nasłuch, pakiety, maski, stan usług PVE i ponownie wykonaj czystą instalację. Zwykła deinstalacja zachowuje NUT z maską nut-monitor.

## Regresja po aktualizacji

W laboratorium użytkownika na PVE 9.3.1 działały instalacja i aktualizacja, odczyty Eaton Ellipse PRO 1600 (0463:ffff), komunikacja macOS oraz logowanie secondary TrueNAS SCALE. QuTS hero zachowywał ustawienia i odpytywał qnapups w tle bez stałego LOGIN. UPS nie udostępniał ups.test.result. Panel nie uzupełnia tego parametru. Automatyczne wyłączenie urządzeń pozostaje niezweryfikowane.

Po aktualizacji ponów skan i zapisz ustawienia przy OL. Porównaj ups.conf, dashboard i upsc. Sprawdź powrót do panelu po restarcie Firefox i komputera, wylogowanie oraz unieważnienie drugiej sesji po zmianie hasła.

## QuTS hero — weryfikacja na urządzeniu

Użytkownik potwierdził na działającym serwerze profil qnapups z kontem admin w roli secondary i hasłem długości 6 znaków. Nie znamy wartości hasła. Integrację tej wersji z konkretnym urządzeniem QuTS hero trzeba potwierdzić osobno. Do odczytu zmiennych upsd nie wymaga LOGIN. W testowanym profilu zarejestrowanie klienta przez LOGIN wymagało poprawnego użytkownika i hasła. Nie oznacza to, że każda wersja QuTS hero używa LOGIN.

1. Zapisz model NAS i dokładny numer kompilacji QuTS hero. Dodaj urządzenie QNAP w panelu, sprawdź `upsc qnapups@IP_HOSTA` i ogranicz firewall do NAS. Ustaw sieciowy UPS na NAS. Jeśli NAS wymaga profilu qnapups/admin, zdefiniuj konto admin w Ustawieniach z właściwym hasłem. W innym przypadku użyj oddzielnego konta secondary z długim hasłem. Jeżeli narzuca dane niezgodne z polityką, odnotuj brak potwierdzenia zamiast obniżać wymagania.
2. Uruchom z katalogu instalatora na PVE `python3 verify_qnap.py IP_NAS --host IP_HOSTA`. Narzędzie używa LIST CLIENT. Porównaj wynik przed podłączeniem, po podłączeniu i po ponownym uruchomieniu klienta. Sprawdź logowania w `journalctl -u nut-server`. Nie zapisuj haseł w raporcie. Obecność IP potwierdza rejestrację klienta, nie jego model ani końcową zgodność. Brak IP może oznaczać odczyt anonimowy.
3. Na sprzęcie bez produkcyjnych danych potwierdź wskazania OL, OB, powrót OL i reakcję NAS na brak serwera. Dopiero przy gotowości do zamknięcia wszystkich klientów sprawdź FSD i przejście NAS do stanu bezpiecznego. Upewnij się, że żaden klient nie odcina zasilania UPS. Zachowaj logi czasu zamykania NAS i PVE.

## Próba Preview 2

Na OL wykonaj backup i aktualizację z Preview 1. Sprawdź własną nazwę i certyfikat. Dodaj jednocześnie DSM i QNAP. Porównaj wynik `upsc -l IP_HOSTA`, `upsc NAZWA@IP_HOSTA`, `upsc ups@IP_HOSTA` i `upsc qnapups@IP_HOSTA`. Sprawdź pojedynczy sterownik USB oraz `systemctl status pnc-link`. Po restarcie węzła sprawdź nasłuch i wznowienie odczytów. Zatrzymaj odpytywanie klienta na ponad 30 sekund, sprawdź czerwony status i powrót zielonego po wznowieniu. Zweryfikuj osobno klienta LOGIN i odpytującego bez logowania. Próbę OB, utraty USB i FSD przeprowadź wyłącznie w izolowanym laboratorium z przygotowanym planem zamknięcia. Zapisz wersje klientów i wyniki każdego urządzenia.

## Wyniki użytkownika na Preview 2 z commitu 6b51934

Na PVE 9.3.1 potwierdzono start pnc-link, prawidłowe odczyty fizycznego Eaton Ellipse PRO 1600 i komunikację QuTS hero. QNAP okresowo pytał o ups.test.result, a odpowiedź ERR VAR-NOT-SUPPORTED powodowała błędny czerwony status. Po aktualizacji obserwuj kilka cykli przez ponad 30 sekund. Zatrzymaj ruch klienta, sprawdź rozłączenie po 30 sekundach i powrót zielonego statusu po kolejnym zapytaniu.

TrueNAS SCALE potwierdził uwierzytelnianie i zielony status. Na macOS Apple Silicon UPS Power Monitor odczytywał dane bez uwierzytelniania i odzyskał połączenie po rozłączeniu. Na Windows 11 LTSC 2024 WinNUT Client 2.1.7740.35837 odczytywał dane bez uwierzytelniania i miał zielony status po skorygowaniu reguł zapory LAB. Rzeczywiste wyłączanie awaryjne pozostaje nieprzetestowane.

## Wyniki przekazane przez użytkownika · Preview 2 a72aecaf

Na laboratoryjnym PVE 9.3.1 potwierdzono komunikację z Eaton Ellipse PRO 1600, QNAP QuTS hero, TrueNAS, macOS UPS Power Monitor i Windows WinNUT. Zniknęły cykliczne rozłączenia QNAP. Zegar działał poprawnie. OB uruchomiło licznik, a OL go wyzerowało.

Po **symulacji 34% baterii** nastąpiło **rzeczywiste zamknięcie laboratoryjnego PVE** z VM 902 i LXC 901. Oba zadania zwróciły TASK OK. Powiodły się pełna deinstalacja z `--purge-nut`, ponowna instalacja oraz wznowienie po błędnym haśle. Wyłączanie klientów zewnętrznych pozostaje niepotwierdzone.

## Do sprawdzenia fizycznego · Preview 3

1. Zaktualizuj Preview 2 po wykonaniu kopii. Sprawdź sesję, certyfikat, konta, progi i przypisania IP.
2. Dodaj identyczne UPS-y USB z różnymi numerami, SNMP i zdalny NUT. Po zmianie portów USB i restarcie porównaj numery i odczyty z tabliczkami oraz niezależnymi pomiarami.
3. Na odizolowanych klientach sprawdź LIST UPS, aliasy, zanik pojedynczy i równoczesny, powrót OL i utratę komunikacji. Zapisz FSD i reakcję każdego klienta.
4. Pod nadzorem lokalnym wyłącz host przed pozostałymi grupami i sprawdź reakcje na utratę serwera. Zweryfikuj powrót usług oraz purge i reinstalację z wcześniej obecnym i nieobecnym nut-snmp.

## Preview 3 · wyniki użytkownika na PVE 9.3.1

Użytkownik potwierdził aktualizację z Preview 2 i równoczesne działanie czterech **symulowanych** UPS-ów, w tym trzech zdalnych NUT i jednego SNMP. Zaobserwował niezależne OL i OB, awarię dwóch źródeł jednocześnie, izolację FSD, przypisanie qnapups według klienta, zmianę przypisania ze zdalnego NUT na SNMP oraz utratę i odzyskanie łączności jednego UPS-a.

Przy symulowanych 34% baterii UPS-a przypisanego do hosta nastąpiło **rzeczywiste automatyczne wyłączenie laboratoryjnego PVE**. Produkcyjny Proxmox i fizyczny Eaton pozostały nienaruszone. Próba nie potwierdza działania fizycznej karty SNMP ani wykonania wyłączenia przez klientów zewnętrznych.

## Preview 4 · do wykonania na sprzęcie

Po aktualizacji sprawdź zachowanie starego SNMP v2c i przypisań. Z ochroną wyłączoną porównaj odczyty z panelem UPS. Sprawdź właściwy przewód RS-232, prawa do portu, stabilność ścieżki po restarcie i ponownym podłączeniu, kartę SNMPv3 authPriv oraz serwer apcupsd. Zasymuluj utratę każdego źródła osobno. Sprawdź podpisy flag w PL/EN i oryginalną odpowiedź upsc. Dopiero po weryfikacji reguł i zapewnieniu konsoli wykonaj nadzorowane testy zamykania.

## Preview 4 · wyniki użytkownika na laboratoryjnym PVE 9.3.1

**Rzeczywisty host i aplikacja.** Użytkownik potwierdził aktualizację z Preview 3 z zachowaniem konfiguracji i certyfikatu HTTPS, opisy statusów i kombinacji PL/EN oraz wyświetlanie sześciu równocześnie monitorowanych UPS-ów w panelu.

**Symulowane zasilacze.** Na tym hoście potwierdzono równoczesne działanie zdalnego NUT, SNMP v2c, SNMP v3 SHA256 + AES i apcupsd (NIS), w tym odczyty parametrów apcupsd. Test `integration_multi.py` na PVE zakończył się PASS dla sześciu sterowników i ośmiu klientów. Obejmował symulowany port RS-232, izolację aliasów QNAP i DSM, izolację FSD i utratę łączności. Wynik nie potwierdza fizycznego interfejsu szeregowego ani kart SNMP.

## RC 1 · potwierdzone wyniki laboratoryjne na PVE 9.3.1

Użytkownik wykonał próby na laboratoryjnym hoście PVE z symulowanymi źródłami UPS.

| Próba | Potwierdzony wynik |
|---|---|
| Aktualizacja z Preview 4 | Zachowano wszystkie sześć UPS-ów. |
| Niedostępne dane zdalnego UPS-a | Każdy ze stanów `WAIT`, `STALE` i `NOCOMM` zwracał `ERR DATA-STALE`. |
| Izolacja grup | Pozostali klienci zachowali niezależny status `OL`. |
| Blokada aktualizacji | Przy `FSD OL` aktualizacja została zablokowana (kod wyjścia `1`). Po powrocie do `OL` aktualizacja zakończyła się pomyślnie (kod `0`). |
| Pełna deinstalacja | Po pełnym usunięciu aplikacji i zatrzymaniu symulatorów kontrola zwróciła `No conflict detected`. |
| Czysta reinstalacja | Instalacja i logowanie przez HTTPS powiodły się. Kreator działał w językach polskim i angielskim. |

### Procedura kontrolna dla RC 1 i 1.0.1

Na wydzielonym PVE zachowaj kopię, zapisz fingerprint, nazwy i przypisania Preview 4. Wykonaj update według README. Porównaj fingerprint i odczyty wszystkich sześciu źródeł po restarcie usług. Sprawdź lokalnie odczyty przez upsc, reakcję klientów na brak danych źródła i powrót OL przed progiem. Testy FSD prowadź tylko przy izolacji klientów laboratoryjnych. Nie twórz /etc/killpower w celu testowania. Do testu purge użyj węzła przeznaczonego do ponownej instalacji.

### Pierwsza kompilacja 1.0.5
Użytkownik potwierdził na macOS Apple Silicon połączenie SSH, kontrolę zgodności i aktualizację z 1.0.4 na rzeczywistym węźle. Usługi, konfiguracja i TLS zachowane. Wynik dotyczy wcześniejszego instalatora. Przejście między kompilacjami 1.0.5 wymaga osobnej oceny.

### 1.0.5 · druga kompilacja, wynik użytkownika
Potwierdzono rzeczywistą aktualizację 1.0.5 → 1.0.5 oraz graficzną deinstalację. Usunięto konta i grupy pnc/nut, usługi, dane, konfigurację i zbędne zależności. Porty 3493 i 8443 były wolne, dpkg i systemd bez błędów. Pozostał /run/pnc-manage.lock. Dla Eaton Ellipse PRO 1600 (0463:ffff) po usunięciu odnotowano 0666 root:root. Ponowne zastosowanie reguł udev dało 0664 root:root. Wynik dotyczy poprzedniej kompilacji. Automatyczna korekta na fizycznym UPS pozostaje do potwierdzenia.

### 1.0.5 FINAL · 8f248d0
Użytkownik potwierdził świeżą instalację przez kreator graficzny na rzeczywistym produkcyjnym Proxmox VE oraz zatwierdził wygląd panelu. Przywracanie uprawnień USB po pełnej deinstalacji tej kompilacji sprawdzono w symulacji.

The user confirmed a fresh graphical installation on a production Proxmox VE node and approved the panel layout. Restoring USB permissions after a full removal of this build was tested in simulation.
