# ProxmoxNUTControl 1.0.5

Baza v1.0.4, af33262167b958de75930d67f9410a07908e735e. Zakres obejmuje instalatory stacji administratora, wejście hasła z potoku w manage.sh i oznaczenie wersji panelu. Mechanizmy ochrony, komunikacja NUT, USB, HTTPS i sesje zachowują implementację 1.0.4.

| Próba | Wynik | Środowisko i zakres |
|---|---|---|
| Python serwera | 155/155 | 154 wcześniejsze oraz nowy test rzeczywistego zapisu hasła z potoku. APT, konta, udev i usługi PVE symulowane |
| desktop/tests | 28/28 | Kreator PL/EN, odnowienie połączenia, kontrola podsieci i odzyskiwanie. Lokalne SSH Paramiko, klucz szyfrowany, hasło, odmowa, błędne dane, zmiana odcisku przed autoryzacją, niedostępny port, przerwanie, transmisja, walidacja i integralność. Operacje PVE symulowane. Archiwa, metadane i kopia w katalogach tymczasowych |
| Instalacja i odzyskiwanie | PASS w symulacji | Skrypt z tagu v1.0.4, błąd restartu, rollback, aktualizacja, porównanie konfiguracji i TLS, pełne usunięcie, kontrola oraz reinstalacja |
| Ochrona i USB | PASS w symulacji | Preflight odrzuca niedozwolone operacje, testy OB/OL, FSD, zaniku komunikacji, urządzeń obecnych i nieobecnych, praw USB i kont należą do powyższych zestawów |
| test-nut.sh, integration_multi.py | PASS | Rzeczywiste procesy NUT, symulowane źródła, 21 klientów w jednym teście, sześć sterowników i ośmiu klientów w drugim, izolacja aliasów i FSD |
| Nagłówek | 84/84 | Firefox, 7 zakładek, PL/EN, oba motywy, 390, 1280 i 2048 px, ten sam styl podpisu i wersji (8,91 px) |
| HTTPS | PASS | Lokalny Gunicorn, Firefox i Chromium, wyjątek dla witryny, diagnostyka i zmiana hasła PL/EN. Pięć dodatkowych prób Firefox z certyfikatem testowym obejmuje kreator, ponowienie, sesje, motywy, urządzenia i statusy |
| Kontrole | PASS | ShellCheck, node --check, test_status.js, udevadm verify, git diff --check |
| GUI | Próby uruchomienia | Windows Server 2022 x64, macOS 15 ARM64, Ubuntu 22.04 x64. Testy okna i osadzonego pakietu. AppImage uruchomiony także z systemem plików Linux Mint Cinnamon 22.3 w chroot bez FUSE z Xvfb. Wynik konkretnej kompilacji w GitHub Actions |

Brak wdrożenia 1.0.5 na rzeczywistym PVE, fizycznej próby USB, rzeczywistej awarii zasilania, wyłączania klientów, odtwarzania na TrueNAS oraz testu interaktywnego na komputerach użytkownika. Nie sprawdzono SmartScreen, Gatekeeper, dwukliku w Nemo ani polityk lokalnej zapory. Brak certyfikatów Authenticode, Developer ID i notaryzacji. Weryfikacja ścieżek kopii zgodnie z RECOVERY.md. Nie udostępniono skryptów hosta. Wymagana próba end-to-end na izolowanym PVE 9 przed wdrożeniem produkcyjnym.

English summary. 155 server and 19 installer tests passed. Loopback SSH, browser engines and NUT processes were real. PVE operations and UPS hardware were simulated. Native launches do not establish full installation success on a real PVE node. No production systems were used.

---

# ProxmoxNUTControl 1.0.4

Baza v1.0.3 (21e6ec9d56115d5a36efda6739b6cb0fd1c8321c). Gałąź release-1.0.4. Przygotowano do zatwierdzenia. Wyniki poniżej dotyczą środowiska izolowanego poza PVE.

| Próba | Wynik | Co sprawdzono |
|---|---|---|
| Python unittest | 154/154 OK | 137 poprzednich przypadków, 15 w test_104.py i 2 dodatkowe scenariusze instalatora. Łącznie 16 testów test_manage. Pozostałe wiersze opisują zakres lub osobne próby, bez doliczania do 154. |
| USB | OK, symulacja | Kilka urządzeń, obce VID/PID, zdarzenia przed i po instalacji, zmiana numeru, boot ID, zmiana tożsamości, obca zmiana praw, otwarty deskryptor, brak dostępu, niepotwierdzony zapis i ponowienie po zmianie grupy. Symulowane sysfs, właściciele i polecenia systemowe |
| Reguły | OK | udevadm verify dla 61-pnc-usb.rules. Odczyt rzeczywistej reguły 62 z pakietu Debiana 13, 124 różne pary, 0463:ffff i tryb 0664. Bez zdarzeń na fizycznym USB |
| Konta i katalogi | OK, symulacja | Kontrola tożsamości nut i pnc, grup, współdzielenia, procesów, własności plików, pustych katalogów i zachowania ewidencji. Brak operacji na kontach hosta |
| Cykl instalacji | OK, symulacja | Instalacja, przerwanie przy APT, haśle i gotowości, wznowienie lub wycofanie, przerwanie dpkg, konflikt przy sprzątaniu, ponowienie purge i reinstalacja. Skrypty w katalogach tymczasowych, atrapy PVE, APT, systemd i udev |
| Przejście z tagu v1.0.3 | OK, symulacja | Osobna próba ze starym instalatorem, wymuszona awaria restartu, rollback, update, porównanie danych konfiguracyjnych i TLS bajt po bajcie, purge, check, reinstalacja |
| Panel i hasło | OK | Weryfikacja obecnego hasła, powtórzenie, granice, sesje, kontrola żądania, limit prób, uprawnienia pliku z symulacją zmiany właściciela. Brak testu sudo na PVE |
| Firefox i Chromium | 2/2 OK | Rzeczywiste przeglądarki headless, lokalny Gunicorn HTTPS i ostrzeżenie certyfikatu, logowanie, PL/EN, błędne obecne hasło, zmiana i ponowne logowanie. Środowisko testowe z ograniczoną izolacją przeglądarek |
| Firefox | 5/5 OK | Kreator i ponowienie zapisu bez utraty pól, trwałość sesji, motywy, języki, widoki 390, 1280 i 2048 px, ten sam styl podpisu i wersji (8,91 px), zegar, urządzenia i typy połączeń. Dane symulowane |
| test-nut.sh | PASS | Procesy NUT 2.8.1 i symulowane źródła. 21 klientów, secondary, QNAP, odmowa INSTCMD, aliasy, FSD, utrata i powrót |
| integration_multi.py | PASS | 6 sterowników, 8 klientów, symulowane RS-232, NIS, SNMPv2c/v3, izolacja QNAP/DSM, dwa FSD i utrata źródła |
| HTTPS i ochrona | OK w regresji | OpenSSL, certyfikat 10-letni, odnowienie, wygaśnięcie, własna para, przywracanie. OB/OL/LB, progi, liczniki, odwołanie, brak danych, FSD. Sterowanie usługami i zamknięcie symulowane |
| Analiza statyczna | OK | ShellCheck, node --check, test_status.js PL/EN, git diff --check |

## Przegląd i ograniczenia

- W 1.0.3 brakowało ponownego zastosowania reguły i danych do odtworzenia praw po usunięciu pakietów. W 1.0.4 obserwator zapisuje atrybuty przed i po zdarzeniu. Instalator odświeża wyłącznie dopasowane węzły. W teście wykryto i poprawiono fałszywe uznanie własnego deskryptora za zajęte urządzenie.
- Odtworzenie dotyczy tylko udokumentowanych zmian. Brak historii sprzed aktualizacji, lokalne nadpisania reguł, niedostępne systemy plików, przekroczenie czasu skanu lub współdzielenie mogą zablokować czyszczenie. Ponów po wyjaśnieniu przyczyny. Przy niepotwierdzonym częściowym APT najpierw wznów instalację. Nie sprawdzono twardego zaniku zasilania w dowolnej instrukcji skryptu.
- Przejrzano instalację i zależności, jednostki i maski, uprawnienia RPC, zapis hasła, TLS, kopie, katalogi tymczasowe, ścieżki błędów i odzyskiwania. Nie rozszerzono reguły sudo. Brak zmian w zaporze, sieci, logice ochrony i routingu FSD. Dostęp z LAN zależy od reguł administratora. Lokalny odczyt nie wymaga HA ani NAS.
- Nie wykonano bieżącej próby na PVE, z fizycznym UPS-em, prawdziwym restartem hosta, zaporą PVE, sprzętowymi klientami ani wyłączeniem urządzeń. Istotna pozostała próba to cykl USB i deinstalacji na izolowanym PVE opisany w LAB-PVE9.md. Wcześniejsze wyniki fizyczne dotyczą wyłącznie wymienionych tam wersji.
- Przed publikacją repozytorium prywatne zawierało zdalnie main i v1.0.3. Po zatwierdzeniu i weryfikacji pobranych plików do usunięcia będą wydanie i oba załączniki 1.0.3, tag v1.0.3 oraz pomocnicza gałąź po włączeniu do main. W chwili kontroli GitHub Actions zwróciło 0 uruchomień, 0 artefaktów i 0 pamięci podręcznych.

**English summary.** 154 Python tests passed. Both NUT integrations, browser checks, rule validation and the simulated upgrade, rollback, removal and reinstall passed. Real browser and NUT processes used simulated UPS sources. USB ownership, accounts, host services and package operations were simulated. Validate USB and purge on isolated PVE hardware. No production access or release publication.

---

# ProxmoxNUTControl 1.0.3

Baza programu to tag v1.0.2, commit 8a8bea23d76ca36972dc72355b7c19c1835c9d13. Gałąź robocza wychodzi z main 77ee144 z późniejszą korektą dokumentacji. [Ograniczenia i zalecenia PL/EN](LIMITS.md).

## Wyniki automatyczne

| Próba | Wynik | Zakres |
|---|---|---|
| Python unittest | 137/137 OK | 136 wcześniejszych i jeden nowy test instalacji, zmiany i logowania. Wliczono 14 testów instalatora, 13 czyszczenia zasobów NUT i 16 TLS |
| Hasło administratora | OK | Rzeczywisty kod zapisu i API w katalogu tymczasowym. Przerwanie instalacji przy pustym haśle, wznowienie z jednym znakiem, zmiana, spacja, Unicode, interpunkcja, 256 znaków. Odrzucenie pustego, niezgodnego potwierdzenia i 257 znaków bez uszkodzenia hasła. Stare hasło i sesja przestają działać |
| TLS | OK | OpenSSL, 10 lat, próg 30 dni, wygaśnięcie, własny certyfikat, odzyskanie i rollback. Sterowanie systemd zastąpione atrapą |
| Firefox 153.5.1 i Chromium 156.0.8078.79 | 2/2 OK | Gunicorn HTTPS na prywatnym IP, ostrzeżenie i wyjątek dla witryny, hasło jednoznakowe ustawione przez app.py password, Diagnostyka PL/EN |
| Firefox | 5/5 OK | Kreator, trwałe sesje, ponowne uruchamianie, motywy, PL/EN, 390, 1280 i 2048 px, ten sam styl podpisu i wersji (8,91 px), 22 wiersze, zegar, przypisania, RS-232, SNMPv3 i NIS |
| integration_multi.py | PASS | 6 sterowników, 8 klientów, QNAP/DSM, 2 FSD i awaria źródła |
| test-nut.sh | PASS | 21 równoczesnych klientów, secondary, krótkie odpytywanie, VAR-NOT-SUPPORTED, odmowa INSTCMD, utrata i powrót łączności |
| Ochrona | OK w symulacji | OB, OL, LB, progi, odwołanie, liczniki, utrata danych, FSD, blokowanie i ponowny pomiar |
| Cykl instalacji | OK w symulacji | Skrypt z tagu v1.0.2 w przeniesionym katalogu, wymuszony błąd restartu i rollback, ponowna aktualizacja do 1.0.3, porównanie aplikacji, wpisu konfiguracji i pary TLS, pełna deinstalacja, check i ponowna instalacja |
| Pozostałości | OK w symulacji | Konfiguracja, klucze, kopie, jednostki, timer, pakiety, ewidencja kont i katalogów, zachowanie współdzielonych zasobów i ostrzeżenie z kodem 2 |
| Statyczne | OK | ShellCheck, node --check, test_status.js PL/EN, git diff --check |

## Granice weryfikacji

Rzeczywiste były procesy NUT 2.8.1, OpenSSL, Gunicorn i przeglądarki headless. Sprzęt UPS, klienci sieciowi w testach NUT oraz stan timera w teście przeglądarek były symulowane. Zewnętrzne skrypty przeglądarek początkowo wymagały tytułu 1.0.2. Po zmianie oczekiwanego tytułu na 1.0.3 wykonano ponownie całą serię. Środowisko testów wymagało ograniczenia izolacji procesów przeglądarek.

Testy instalatora zastępują PVE, APT, zarządzanie kontami, część poleceń diagnostycznych i operacje systemd atrapami. Nie wykonano fizycznej instalacji, restartu ani wyłączenia hosta, HA, VM, LXC lub klientów zewnętrznych. Dotychczasowe wyniki sprzętowe zachowano poniżej z numerami wersji. Słabe hasło pozostaje ryzykiem mimo ochrony przed powtarzanymi próbami.

## English summary

All 137 Python tests passed, including the password lifecycle test. Both NUT integrations, five Firefox scenarios and two HTTPS browser checks passed. The installer upgrade from v1.0.2, rollback, purge and reinstall ran in a relocated harness with simulated host operations. Real browser, TLS and NUT software tests used simulated devices. No physical PVE or production operations were performed. Short passwords are easy to guess.

---

# ProxmoxNUTControl 1.0.2 · raport testów

Krzysztof Wojciechowski · [MIT](LICENSE) · wydanie `v1.0.2`. Bazą jest `v1.0.1` (`48719027a3a854e57edfeb329b4db2ee4557e05e`). Prace wykonano w odizolowanym środowisku Linux. Nie korzystano z produkcyjnego Proxmoxa.

## Wyniki regresji

| Próba | Wynik | Szczegóły |
|---|---|---|
| Python unittest | 136/136 OK | 108 z 1.0.1 i 28 dodatkowych przypadków. Ostatni przebieg 19,072 s |
| TLS i instalator | OK | Wśród 136 testów jest 16 z test_tls.py, 13 z test_manage.py i 13 z test_nut_cleanup.py. PVE, APT i sterowanie usługami zastąpiono atrapami |
| Firefox 153.5.1 | 5/5 scenariuszy regresji OK | HTTPS, kreator, trwałe logowanie, przeładowanie Gunicorn, wylogowanie, PL/EN, motywy, zegar, 390, 1280 i 2048 px, ten sam styl podpisu i wersji (8,91 px), 22 wiersze, przypisania UPS, formularze RS-232, SNMPv3 i NIS |
| Firefox 153.5.1 i Chromium 156.0.8078.79 | 2/2 OK | Nowy certyfikat samopodpisany na prywatnym IP, ostrzeżenie przeglądarki, wyjątek dla witryny, logowanie i Diagnostyka PL/EN. Bez importowania CA i bez globalnego pomijania błędów TLS |
| Symulator | OK | Gunicorn z certyfikatem dla 127.0.0.1 przyjął HTTPS i odrzucił HTTP. W tymczasowej kopii użyto wolnego portu 18099, bo 8099 był zajęty |
| NUT 2.8.1 · integration_multi.py | PASS | 6 sterowników, 8 klientów, aliasy QNAP i DSM, odizolowane FSD w dwóch grupach i utrata zdalnego serwera |
| NUT 2.8.1 · test-nut.sh | PASS | 21 równoczesnych klientów, konta secondary, krótkie odpytywanie, QNAP VAR-NOT-SUPPORTED, odmowa INSTCMD, utrata i odzyskanie komunikacji |
| Ochrona i obsługa urządzeń | OK w symulacji | OB, OL, LB, progi, liczniki, utrata odczytów, restart, odwołanie decyzji, FSD, blokady i rollback. Bez wyłączania hosta |
| Kontrole statyczne | OK | Node, test_status.js, ShellCheck, git diff --check. systemd-analyze calendar daily oraz verify w trybie użytkownika dla panelu, usługi i timera z lokalną ścieżką do Gunicorn |

## Dodatkowa kontrola przed publikacją

- W katalogu tymczasowym wykonano instalator z tagu v1.0.1, aktualizację do 1.0.2, pełną deinstalację i ponowne check. Zachowano zawartość plików HTTPS i przykładowej konfiguracji, zainstalowano timer, po usunięciu sprawdzono brak katalogów aplikacji i konfiguracji. Polecenia systemowe i preflight były symulowane. Oddzielna próba z rzeczywistą parą OpenSSL wygenerowaną przez lan.py z v1.0.1 potwierdziła rozpoznanie i brak rotacji ważnej pary.
- Sprawdzono zachowanie czasu ostatniego odnowienia po zmianie portu, błędzie, rollbacku oraz odzyskaniu kopii. Firefox i Chromium wyświetliły obie nowe pozycje diagnostyczne po polsku i angielsku.
- Pełna deinstalacja usuwa zarządzane pakiety NUT. Dla nowych instalacji porównuje plan instalacji z wynikiem dpkg-query i ogranicza dodatkowe usuwanie do zarejestrowanych pakietów zbędnych według APT. Test skryptu z atrapami potwierdził pominięcie aktualizowanego pakietu, współdzielonej biblioteki i obcego pakietu. Sprawdzono usunięcie tymczasowych plików TLS i blokady oraz ponowną instalację.
- Rzeczywiste apt-mark i apt-get w trybie symulacji ze sztuczną bazą ośmiu pakietów wskazały nieużywaną bibliotekę i zachowały bibliotekę wymaganą przez inny pakiet. Nie usuwano pakietów systemu. Nie wykonuje się globalnego autoremove. APT nie wykrywa programów spoza bazy pakietów. Przy aktualizacji z 1.0.1 wcześniejsze zależności bez ewidencji pozostają.
- Ponownie wykonano testy Pythona, integracje NUT, scenariusze przeglądarek, ShellCheck i testy statusów. Próby z parą z tagu 1.0.1 i sprawdzenie jednostek pochodzą z poprzedniego etapu prac nad 1.0.2.

### Kontrola pozostałości NUT

Ostatnia poprawka dodała 14 przypadków do wcześniejszych 122. Ponownie uruchomiono pełny zestaw Python i ShellCheck dla manage.sh. Wyniki przeglądarek i integracji NUT powyżej pochodzą z poprzedniego etapu 1.0.2.

- Sprawdzono rejestr przed instalacją pakietów i po niej, identyfikatory kont, zmianę katalogu, restart, dowiązanie, niepusty katalog, procesy, otwarte deskryptory, współdzielenie grupy, niepełny skan, brak ewidencji i końcową weryfikację. Rzeczywisty find uruchomiono w katalogu tymczasowym. Przetestowano też rozpoznawanie odwołania w nieaktywnej jednostce systemd.
- Konta, usuwanie użytkownika i grupy oraz procesy NUT były symulowane. Nie wykonywano pełnej deinstalacji na rzeczywistym PVE. Testy nie potwierdzają wykrywania wszystkich niestandardowych aplikacji ani zasobów niedostępnych z przestrzeni montowań hosta.
- Gdy pozostają zasoby, w tym przy braku dowodu własności, pełna deinstalacja zgłasza ostrzeżenie i kod 2 zamiast potwierdzenia czystego stanu. Obejmuje to starsze instalacje bez ewidencji. Sprawdzenie odwołań do UID i GID może wydłużyć deinstalację na dużych wolumenach. Błąd lub przekroczenie limitu skanowania blokuje usuwanie tych zasobów.

## Próby odnowienia i odzyskiwania

- OpenSSL wygenerował parę EC P-256 z SAN dla IP i CA:FALSE. Zweryfikowano 10 lat kalendarzowych, w tym regułę dla 29 lutego. Certyfikat w próbie przeglądarek miał okres od 20 grudnia 2026 do 20 grudnia 2036 według zegara środowiska testowego.
- Symulacja czasu przy 30 dniach i jednej sekundzie do wygaśnięcia pozostawiła pliki bez zmian. Dokładnie przy 30 dniach nastąpiła wymiana. Kolejne sprawdzenie nie wywołało ponownej wymiany. Próba obejmowała stary format lan.env bez skrótu certyfikatu.
- Przetestowano symulowane wygaśnięcie i certyfikat o zerowym okresie ważności wystawiony przez OpenSSL. Nową parę sprawdzono przez rzeczywiste połączenie z lokalnym serwerem TLS. W przechwyconych poleceniach restart dotyczył wyłącznie pnc-web.service.
- Niedopasowany klucz uniemożliwił podmianę. Symulowane błędy zapisu, restartu i kontroli HTTPS wywołały powrót do wcześniejszych plików. Po przerwaniu operacji pomiędzy zapisami sprawdzono odzyskanie z tls.pending i powtórne wywołanie bez zmian.
- Własna para i certyfikat o zmienionym skrócie nie podlegały automatycznej rotacji. Przywrócenie z tls.backup odtworzyło brakujący klucz i tryb własny bez cofnięcia portu i listy dostępu. Sprawdzono uprawnienia 0600 kopii i 0640 klucza roboczego. W testach bez roota zastąpiono grupę pnc grupą testową.
- Sprawdzono stany diagnostyczne przy aktywnym i nieaktywnym timerze, zbliżającym się terminie, błędzie zadania oraz certyfikacie niezarządzanym. Kontrola bezpieczeństwa objęła ograniczenie danych API do daty i stanu odnowienia oraz prywatne pliki i brak przesyłania treści klucza w argumentach poleceń.

## Ograniczenia i minimalna weryfikacja

Testy przeglądarek wykonano zewnętrznymi skryptami headless na danych demonstracyjnych i Gunicorn. Harmonogram systemd w Diagnostyce był symulowany. Środowisko wymagało ograniczenia izolacji procesów testowych przeglądarek. Wyniki nie gwarantują zachowania innych wersji ani profili z zarządzanymi zasadami. Procesy NUT działały z symulowanymi źródłami opisanymi w poprzednim raporcie.

Środowisko nie uruchamia systemd jako menedżera hosta. Weryfikacja systemowa jednostek była niedostępna z powodu ograniczeń /run/systemd. Analiza w trybie użytkownika nie dowodzi działania timera na PVE. Nie wykonywano rzeczywistej instalacji 1.0.2 na PVE. Wcześniejsze wyniki sprzętowe w [historii laboratoryjnej](LAB-PVE9.md) odnoszą się do wskazanych tam wersji.

Przy pierwszym planowym wdrożeniu sprawdź tylko aktywność pnc-tls.timer i kolejny termin przez `systemctl list-timers pnc-tls.timer`, porównaj odcisk z zaufaną konsolą i potwierdź datę oraz stan odnowienia w Diagnostyce. Nie ma potrzeby wymuszania wygaśnięcia ani ponownego przeprowadzania prób zaniku zasilania dla tej zmiany.

## English summary

All 136 Python tests passed, including 13 installer, 13 NUT cleanup and 16 TLS tests. Both NUT integrations, five Firefox scenarios and the Firefox and Chromium certificate tests passed earlier in 1.0.2. Cleanup tests simulated accounts and processes and used temporary directories. Retained NUT resources produce a warning and exit code 2. No physical PVE purge was tested. The renewal boundary, expired leaf, failed writes, failed restart, failed HTTPS probe, interrupted replacement, backup restore and custom certificate exclusion were covered. Host service management was simulated. At the first planned deployment verify the timer's next run, compare the console fingerprint and check Diagnostics. No production host was accessed.

---

# ProxmoxNUTControl 1.0.1 · FINAL

**v1.0.1** · Krzysztof Wojciechowski · [MIT](LICENSE)

Baza `ec431b6e9567b965ea78299f883f553329be59c4`. Wersja zatwierdzona do wydania. W aplikacji zmieniono wyłącznie tytuł karty, podpis autora i jego układ w nagłówku. Oznaczenia wcześniejszych wersji w historii testów określają pochodzenie wyników.

## Regresja 1.0.1

| Obszar | Wynik | Co sprawdzono |
|---|---|---|
| Python | 108/108 OK, 16,013 s | Walidacja konfiguracji, HTTPS, uprawnienia, sesje, profile klientów, kopie, rollback, ochrona i instalator |
| Firefox 153.5.1 · nagłówek | 16/16 OK | PL i EN, jasny i ciemny motyw, szerokości 320, 360, 390, 1280 i 2048 px, ten sam styl podpisu i wersji (8,91 px). Dokładny tekst Krzysztof Wojciechowski, wyliczone 8,1 px, różnica linii bazowych 0 px. Sprawdzono wariant standardowy i demonstracyjny |
| Firefox · funkcje | 5/5 OK | Pierwsza konfiguracja, odczyty i czas HH:MM:SS, 22 wiersze urządzeń, wielojęzyczność, zmiana motywu, CRUD i przypisania, pola RS-232, SNMPv3 i NIS, sesja po ponownym otwarciu oraz przeładowaniu Gunicorn, wylogowanie |
| NUT 2.8.1 · integration_multi.py | PASS | Sześć procesów sterowników, osiem symulowanych klientów, aliasy QNAP/DSM, dwa niezależne FSD, utrata zdalnego upsd |
| NUT 2.8.1 · test-nut.sh | PASS | 21 równoczesnych klientów, secondary, różne długości haseł, krótkie odpytywanie QNAP, odmowa INSTCMD, utrata i powrót komunikacji |
| Testy statyczne i JS | PASS | ShellCheck, node --check static/app.js, node test_status.js, git diff --check |
| Cykl instalacyjny | PASS w symulacji | Konflikty, wznowienie, update, rollback, usunięcie, purge i ponowna instalacja z atrapami APT, systemd i PVE |
| Ochrona | PASS w symulacji | OB, OL, progi krytyczne, nieaktualne dane, utrata komunikacji, wznowienie po restarcie, blokady, ponowna kontrola killpower oraz brak zamykania obcych grup |

Testy Python, JS i NUT wykonano z rozpakowanego archiwum kodu w środowisku Linux. Firefox działał przez HTTPS z testowym zaufaniem, zewnętrznymi skryptami i ograniczoną izolacją procesów treści. Procesy NUT korzystały z symulatora lokalnego, drugiego upsd, agenta Net-SNMP z testowymi OID, pseudoterminala i symulatora apcupsd. W teście instalatora nie uruchamiano usług na produkcyjnym hoście.

## Kontrola bezpieczeństwa

Porównanie z bazą potwierdziło identyczność kodu Python, JavaScript, skryptów powłoki, zależności i jednostek systemd. Sprawdzono statyczny podpis w szablonie, brak nowych źródeł skryptów i brak zmian w regułach dostępu. Regresja obejmuje HTTPS, parę klucza i certyfikatu, CIDR, Origin, sesje, maskowanie sekretów, autoryzację NUT, izolację grup i bezpieczne warunki zamykania. Standardowy port NUT i NIS wymagają zaufanej sieci. Kopie zawierają sekrety. Wynik nie zastępuje niezależnego audytu.

## Zakres potwierdzenia

[Historia PVE](LAB-PVE9.md) oddziela rzeczywisty sprzęt i wyłączenia laboratoryjnego hosta od źródeł symulowanych. Wyniki RC 1 na PVE 9.3.1 przedstawiono poniżej. Dla 1.0.1 nie wykonywano fizycznego wyłączenia PVE, prób sprzętowych ani instalacji na PVE. Wykonanie wyłączenia przez zewnętrznych klientów pozostaje niepotwierdzone.

## English summary

All 108 Python tests, both NUT integrations, the JS status checks, five Firefox workflows and 16 header combinations passed. Firefox measured 8.1 CSS pixels and zero baseline offset. The installer and shutdown tests used simulated host services. The NUT processes were real with simulated hardware. On PVE 9.3.1, the RC 1 upgrade retained all six UPS units. WAIT, STALE and NOCOMM returned ERR DATA-STALE while other clients remained OL. FSD OL blocked the update (exit 1), and OL allowed it (exit 0). After full removal and simulator shutdown the check returned No conflict detected. Clean reinstall, HTTPS login and the PL/EN wizard passed. No physical PVE shutdown or hardware certification is claimed for 1.0.1.

---

# RC 1 · przegląd i regresja

Gałąź rc-1 bazuje na Preview 4 `d047531ef7ad251a8cdb79815f05a2f52c3a386e`. Testy wykonano w izolowanym środowisku Linux. Wyniki późniejszych prób użytkownika na PVE podano osobno.

## Przegląd kodu i bezpieczeństwa

Przejrzano sprawdzanie TLS, adresu hosta, CIDR, Origin i sesji, uprawnienia pomocnika sudo, walidację źródeł, ukrywanie haseł, filtrowanie komend i aliasów w pnc-link, blokady zapisu, odzyskiwanie konfiguracji, uprawnienia usług i usuwanie pakietów. W ochronie prześledzono odczyt, trwałość zegara OB, ponowne potwierdzenie decyzji, przypisanie FSD, pve-guests i żądanie poweroff.

| Ustalenie | Poprawka i weryfikacja |
|---|---|
| Zdalny NUT mógł odpowiedzieć pustym statusem lub informacją o niedostępności, a repeater nadal przechowywał poprzedni odczyt | pnc-link zwraca ERR DATA-STALE dla pustego stanu, WAIT, STALE i NOCOMM. Test sprawdza brak przekazania zapytania do lokalnego repeatera. NOCOMM wyklucza też traktowanie towarzyszącego OB lub OL jako potwierdzonego źródła |
| Zdalne FSD OL mogło zostać uznane za bezpieczne zasilanie do prac serwisowych | Kontrola przed update i deinstalacją oraz zapis przy aktywnej ochronie odrzucają ten stan. Test rozróżnia żądanie zdalne od lokalnej flagi wymagającej restartu upsd |
| /etc/killpower mogło pojawić się podczas oczekiwania na klientów | Druga kontrola przed wyłączeniem. W teście z atrapami wykrycie flagi po oczekiwaniu blokuje polecenie poweroff. Nie odwołuje wcześniejszego FSD |

Zachowano progi, czasy i reguły ochrony, stałe sesje, formaty konfiguracji oraz układ panelu. W szablonie zmienił się wyłącznie numer wersji w tytule strony.

## Wykonane testy RC 1

Kod testów automatycznych i integracji uruchomiono z rozpakowanego archiwum Git. Polecenia odtworzenia znajdują się w [README](README.md#testy).

| Próba | Wynik | Zakres i granice |
|---|---|---|
| Python unittest | 108/108 OK, 16,257 s | 105 dotychczasowych przypadków oraz trzy nowe testy. Dodatkowo rozszerzono sprawdzanie sprzecznych flag |
| Python, panel i TLS | OK | Filtry LAN, sesje, autoryzacja, certyfikaty i klucze, zapis, redakcja danych, rollback, profile i sekrety |
| Ochrona w symulacji | OK | Jedna i kilka awarii, poziom krytyczny, utrata komunikacji, OL przy końcowej kontroli, restart, liczniki, blokady i ponowienie decyzji. Wywołania wyłączenia zastąpione atrapami |
| Instalator w symulacji | OK | Konflikty, przerwanie i wznowienie, aktualizacja i rollback, zwykłe usunięcie, purge i ponowna instalacja, własność nut-snmp. Atrapy systemd, APT, dpkg i PVE |
| integration_multi.py | PASS | NUT 2.8.1. Sześć równoczesnych sterowników, osiem symulowanych klientów, odczyty, izolacja aliasów i dwóch FSD, utrata zdalnego upsd |
| test-nut.sh | PASS | 21 klientów, secondary, różne długości haseł, krótkie odpytywanie, LOGIN, QNAP VAR-NOT-SUPPORTED, odmowa INSTCMD, utrata i powrót połączenia, OL i FSD |
| Firefox 153.5.1 headless, HTTPS | 5/5 OK | Pierwsza konfiguracja, zmiana i usuwanie UPS-ów, przenoszenie klientów i hosta, pola RS-232/v3/NIS, hasła, opisy PL/EN, diagnostyka, 22 wiersze, szerokości 390 i 1280, motyw, zegar przy zatrzymanym API, trwałość sesji przy ponownym otwarciu przeglądarki i przeładowaniu Gunicorn, wylogowanie |
| JavaScript i kontrola statyczna | OK | node test_status.js, node --check static/app.js, ShellCheck dla skryptów i git diff --check |

W integracji działały procesy upsd i sterowniki z pakietów Debiana. Sprzęt zastąpiły dummy-ups, drugi upsd z repeaterem, Net-SNMP z testowymi OID dla v2c i v3 SHA256/AES, pseudoterminal Megatec/Q1 i symulator NIS. Wystąpiły ostrzeżenia dotyczące niepełnych OID, grup gniazd i rozłączania procesów przy kończeniu testu. Asercje odczytów i izolacji przeszły. Firefox używał zewnętrznych skryptów, danych demonstracyjnych, testowego zaufania TLS i ograniczonej izolacji procesów treści.

## Wyniki fizyczne i otwarte próby

[Historia laboratorium PVE 9.3.1](LAB-PVE9.md) opisuje wcześniejsze wersje. W Preview 2 użytkownik potwierdził fizyczny Eaton i komunikację z klientami. W Preview 2 i 3 rzeczywisty host wyłączył się przy symulowanych 34% baterii. W Preview 4 na rzeczywistym PVE potwierdzono aktualizację z Preview 3 i testy symulowanych źródeł.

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

W tych próbach RC 1 nie potwierdzono zamykania gości PVE. Nie potwierdzono działania fizycznego RS-232, kart SNMP, wszystkich sterowników ani zamknięcia klientów zewnętrznych. Po utracie centralnego serwera nie ma gwarancji dostarczenia FSD lub dalszej ochrony. NUT i NIS wymagają izolowanej sieci. Trwałe sesje wymagają ochrony profilu przeglądarki. Przegląd nie stanowi niezależnego audytu bezpieczeństwa.

---

# Preview 4 · raport regresji

Baza `bad4a133cb94270b4ea1e6907c537fc63da5d4cd` z gałęzi preview-3. Kod testów Python, JS i obu integracji NUT uruchomiono z rozpakowanego archiwum Git w izolowanym środowisku Linux.

| Próba | Wynik | Zakres |
|---|---|---|
| Python unittest | 105/105 OK w 16,040 s | Dotychczasowe 99 testów i 6 nowych w test_connections.py. Walidacja źródeł, kolizje portów, aktualizacja istniejących wpisów, zmiany hosta, kopia i odtwarzanie, ukrywanie i zachowanie haseł, historia flag |
| node test_status.js | OK | 14 flag z sekcji Status data NUT oraz ALARM i WAIT w PL/EN. Sprawdzono kolejność OB LB DISCHRG FSD, odstępy, kod spoza słownika, historię hosta i grup |
| integration_multi.py | OK | Sześć jednoczesnych sterowników NUT 2.8.1, osiem klientów QNAP/DSM symulowanych na loopback, dwa FSD oraz utrata zdalnego upsd |
| test-nut.sh | OK | Rzeczywisty protokół NUT, 21 równoczesnych klientów, secondary, anonimowe odczyty, odmowa INSTCMD, aliasy, QNAP VAR-NOT-SUPPORTED, utrata i powrót komunikacji, OL i FSD |
| Ochrona | OK w symulacji | Awarie indywidualne i równoczesne, powrót zasilania, brak odczytów, liczniki po restarcie, wcześniejsze wyłączenie hosta i izolacja grup. Bez wyłączania rzeczywistego hosta |
| Instalacja i obsługa | OK w symulacji | Instalacja, wznowienie, update, rollback, deinstalacja i purge. Atrapy PVE, systemd i APT |
| Firefox 153.5.1 przez HTTPS | 5/5 scenariuszy OK | Kreator, pierwszy zapis i odświeżenie. Lista 22 urządzeń, zegar bez odpowiedzi API, motyw, PL/EN, szerokości 390 i 1280. Trwała sesja po ponownym otwarciu i przeładowaniu Gunicorn oraz wylogowanie. Zmiany UPS, hosta i klienta. Nowe typy połączeń, pola warunkowe, ukrycie i zachowanie haseł v3, OB DISCHRG na dashboardzie, liście i w diagnostyce |
| Kontrole statyczne | OK | node --check static/app.js, ShellCheck dla skryptów, git diff --check |

## Integracja NUT

Działały rzeczywiste procesy sterowników i upsd. Wszystkie dane źródłowe były testowe.

| Sterownik | Źródło |
|---|---|
| dummy-ups | Lokalny symulator OL zamiast fizycznego USB |
| snmp-ups v2c | Net-SNMP snmpd ze zbiorem testowych OID RFC 1628 |
| snmp-ups v3 | Ten sam agent przez authPriv, SHA256 i AES, z losowymi hasłami |
| dummy-ups repeater | Drugi lokalny upsd z symulowanym OB |
| blazer_ser | Pseudoterminal i symulowane odpowiedzi Megatec/Q1 |
| apcupsd-ups | Lokalny symulator odpowiedzi status serwera NIS |

Sprawdzono OL dla portu szeregowego i NIS. Dla pozostałych czterech źródeł sprawdzono dodatkowo poziomy baterii przez qnapups i ups oraz izolację sygnałów. FSD dla Bravo i Alpha nie objęło Charlie ani Delta. Po zatrzymaniu nadrzędnego upsd tylko klienci Charlie otrzymali DATA-STALE. Ostrzeżenia dotyczące niezaimplementowanych OID, praw grupy gniazd procesu bez roota i rozłączeń podczas kończenia próby nie przerwały odczytów kontrolnych.

## Zakres potwierdzenia

Polecenia do powtórzenia testów automatycznych zawiera [README](README.md#testy). Firefox działał w trybie headless na danych demonstracyjnych, z testowym zaufaniem TLS i ograniczoną izolacją procesu treści w środowisku testowym. Scenariusze Firefox wykonano zewnętrznym skryptem laboratoryjnym. Nie testowano fizycznego USB, kabla RS-232, karty SNMP, rzeczywistego serwera apcupsd, wszystkich wariantów sterowników i algorytmów ani prawdziwej aktualizacji PVE do Preview 4. Wyłączenie klientów zewnętrznych pozostaje niepotwierdzone.

[Wyniki użytkownika z PVE 9.3.1](LAB-PVE9.md) dotyczą Preview 3. Użytkownik potwierdził m.in. cztery symulowane źródła, izolację FSD i rzeczywiste zamknięcie laboratoryjnego hosta przy symulowanym poziomie 34%.

---

# Preview 3 · Multi-UPS

Baza Preview 2 `a72aecaf20f7fedb07a35bbb779a591c46bad724`. Testy w odizolowanym środowisku Linux. Kod testów Python i obie integracje NUT uruchomiono ponownie z rozpakowanego archiwum Git.

| Zakres | Wynik | Przebieg |
|---|---|---|
| Python unittest | 99/99 OK, 16,437 s | Regresje panelu, konfiguracji, sesji, ochrony i instalatora, w tym 16 testów test_multi.py |
| Ochrona symulowana | OK | Niezależne OB i OL, progi jednoczesne, utrata odczytu, restart, stan liczników, wcześniejsze zamknięcie hosta bez FSD innych grup. Wywołania zamykania zastąpione atrapami |
| Dane i walidacja | OK | Konfiguracja Preview 2 bez przypisań, zmiana nazwy, wybór hosta, blokada usunięcia, rollback, rozróżnianie USB, wiele wpisów bez stałego limitu UPS. Bez pomiaru wydajności na sprzęcie |
| Cykl instalacji | OK w symulacji | Instalacja, wznowienie, update, deinstalacja i purge, ponowna instalacja, własność nut-snmp. Atrapy APT, systemd i PVE |
| NUT 2.8.1 Multi-UPS | OK | Trzy sterowniki, sześciu klientów na różnych adresach loopback. Rzeczywiste procesy upsd, dummy-ups, snmp-ups i snmpd ze sztucznymi danymi |
| NUT 2.8.1 regresja | OK | 21 równoległych klientów, secondary z różną długością hasła, odmowa INSTCMD, LOGIN, aliasy, utrata i powrót łączności, OL i FSD, QNAP VAR-NOT-SUPPORTED i odrzucane komendy |
| Firefox 153.5.1 headless przez HTTPS | OK | Dane demonstracyjne, PL/EN, szerokości 390 i 1280, motyw, kreator, 22 wiersze, zegar przy wstrzymanym API, trzy UPS-y, edycja, zmiana grupy i hosta, blokada usunięcia i usuwanie, trwała sesja po ponownym otwarciu i przeładowaniu Gunicorn, wylogowanie |
| Kontrole statyczne | OK | node --check static/app.js, ShellCheck dla skryptów, git diff --check |

## Próba integracyjna trzech źródeł

Alpha symulował lokalny UPS (OL, 91%). Bravo korzystał z agenta SNMP z testowymi OID RFC 1628 (OL, 76%). Charlie powtarzał odczyty z drugiego upsd (OB, 42%). Dla każdej grupy użyto tych samych aliasów qnapups i ups. Sprawdzono widoczność nazw i odmowę dostępu do obcej grupy. FSD dla Bravo, następnie Alpha, nie dodało FSD do Charlie. Zatrzymanie nadrzędnego upsd spowodowało DATA-STALE dla Charlie bez utraty pozostałych źródeł.

Do powtórzenia w wydzielonym środowisku z zależnościami projektu, pakietami nut-server, nut-client, nut-snmp i snmpd uruchom bez roota:

```sh
python3 -m unittest -v
bash test-nut.sh
python3 integration_multi.py
```

## Granice potwierdzenia

Wyniki użytkownika z fizycznego laboratorium dotyczą [Preview 2](LAB-PVE9.md). Zamknięcie PVE, VM 902 i LXC 901 było rzeczywiste przy symulowanej baterii 34%. Preview 3 wymaga prób na PVE 9, zwłaszcza z identycznymi UPS-ami USB po restarcie, rzeczywistym agentem SNMP i fizycznymi klientami. Test Firefoksa korzystał z testowego zaufania TLS i ograniczonej izolacji procesów przeglądarki w środowisku testowym. Testy protokołu nie potwierdzają wykonania zamknięcia przez klientów. Po zatrzymaniu hosta centralny monitoring ustaje. Reakcja na utratę serwera zależy od klienta.

---

# Preview 2 względem 6b51934

- Z rozpakowanego archiwum roboczego przeszły 82/82 testy unittest. Sprawdzono stałą granicę 30 sekund, walidację profilu TrueNAS, odczyt dawnych nazw SCALE i CORE oraz odtworzenie kopii z zachowaniem urządzeń i kont. Testy instalacyjne używały atrap usług.
- Rzeczywisty upsd i upsc 2.8.1 z dummy-ups na loopback. Cztery zapytania GET VAR qnapups ups.test.result przy symulowanych odstępach 25 sekund zwróciły ERR VAR-NOT-SUPPORTED i każde odświeżyło czas komunikacji. Sprawdzono też alias. Nieznany UPS, niedozwolone FSD oraz odrzucone logowanie nie odświeżyły znacznika. Przeszły testy 21 klientów, LOGIN, uprawnień, odłączenia i powrotu sterownika oraz FSD dla wszystkich nazw.
- Firefox 153.5.1 z testowym HTTPS i symulatorem. Zablokowano odpowiedzi /api/status i potwierdzono kolejne sekundy HH:MM:SS w PL i EN. Przeszły także lista 22 urządzeń, zakładki, formularze, motyw, pierwsze uruchomienie, jednoznakowe hasło TrueNAS, wznowienie sesji po ponownym otwarciu przeglądarki i wymianie procesu Gunicorn oraz wylogowanie. ShellCheck, node --check i git diff --check przeszły.
- Wyniki użytkownika dla wcześniejszego commitu zapisano w LAB-PVE9.md. Nowej poprawki nie testowano na fizycznym QNAP ani na PVE. Nie wykonywano rzeczywistego wyłączenia urządzeń.

# Preview 2 względem b27c334

## Wyniki z archiwum

- Python unittest 81/81 bez pominięć. Walidacja urządzeń i kont, wszystkie profile, kolizje, przywracanie, gotowość aliasów, wsteczna zgodność konfiguracji, testy HTTPS, sesje i dotychczasowe polityki zasilania. Syntetyczne znaczniki 30 urządzeń potwierdziły status przy 29,999 s, rozłączenie przy 30 s i powrót pojedynczego klienta.
- Test instalatora w izolowanym katalogu, z atrapami PVE, APT i usług. Wznowienie, aktualizacja ze starszym układem plików, rollback oraz obie ścieżki deinstalacji przeszły. ShellCheck, node --check i git diff --check przeszły.
- Rzeczywisty NUT 2.8.1 na loopback, jeden symulowany sterownik dummy-ups oraz upsd, upsc i klienci TCP. Potwierdzono nazwę bazową qnapups oraz aliasy ups i custom, pełne odczyty LIST VAR i GET VAR, OB 42%, odłączenie sterownika, OL 55% po ponownym połączeniu i FSD dla wszystkich trzech nazw. Próby nie sterowały sprzętem. Test startu czeka na faktyczne pojawienie się pomiaru, ponieważ przy równoległym obciążeniu sam start procesu nie gwarantował gotowych danych.
- 21 równoczesnych krótkich odczytów z różnych adresów loopback, oddzielny odczyt bez LOGIN, secondary przez alias, wspólny NUMLOGINS oraz mapowanie LIST CLIENT przeszły. Sprawdzono blokady operacji sterujących i dostępu LAN do pnc_notify, poprawne i błędne hasła klientów oraz długości od 1 do 501. FSD zlecało konto lokalne w izolowanym teście.

## Firefox i granice potwierdzenia

- Firefox 153.5.1 headless, Gunicorn, HTTPS z weryfikacją TLS w osobnym profilu, przy wyłączonej izolacji procesu treści przeglądarki w środowisku testowym. Symulowane odczyty i lista. Przeszły pierwsza konfiguracja, siedem zakładek, widok 22 wierszy przy 390 px i ponowne otwarcie przy 1280 px, PL/EN, motyw, edycja, dodanie i usunięcie urządzenia, profile QNAP i DSM, TrueNAS SCALE z jednoznakowym hasłem, skan, bezpośrednia zmiana czasu, historia, diagnostyka, odtworzenie sesji i wylogowanie.
- Nie uruchamiano jednostek na rzeczywistym PVE. Systemowa walidacja systemd-analyze wymagała niedostępnego zapisu w /run/systemd. Proces obsługi NUT sprawdzono bezpośrednio w Pythonie. Przed użyciem wymagane są próby startu jednostki pnc-link po restarcie PVE i weryfikacja połączeń z fizycznej sieci LAN.
- Brak nowych prób sprzętowych lub testu rzeczywistego zamykania. Nie uzyskano dostępu do stron producentów QNAP i Synology (HTTP 403). Materiały klientów i wyniki wcześniejszego laboratorium nie potwierdzają konkretnego firmware w roli klienta Preview 2. Szczegóły profili i ograniczeń w README.md oraz LAB-PVE9.md.

Poniżej zachowano wyniki historyczne.

# Preview 1 względem f9ed225

- Rozpakowane archiwum robocze przeszło 71/71 testów unittest bez pominięć. Sprawdzono granice haseł, konfiguracje USB i ich walidację, odczyt brakujących etykiet z testowego sysfs, rollback, HTTPS, polityki ochrony oraz sesje po upływie czasu, wylogowaniu i zmianie hasła.
- Izolowana kopia instalatora z atrapami usług i pakietów przeszła próby przerwania na etapie APT, ustawiania hasła i kontroli gotowości. Sprawdzono starszy układ plików bez hasła, odmowę przejęcia obcej konfiguracji, aktualizację, deinstalację i ponowną instalację.
- NUT 2.8.1 na loopback z dummy-ups, upsd, upsc i klientem TCP. Przeszły LIST UPS z opisem, LOGIN secondary z hasłami 1, 6, 24 i 501 znaków oraz odczyt. Błędne hasła i próby PRIMARY, FSD, SET zostały odrzucone. Serwer odmówił admin wykonania INSTCMD. Osobny test FSD używał wyłącznie symulacji.
- Firefox ESR 153.5.1, Gunicorn 23 i HTTPS z weryfikacją TLS, profil testowy, headless z wyłączoną izolacją procesu treści. Przeszły PL/EN, szerokość 390 px, dane producenta i modelu, HH:MM:SS, reguły, skan, historia, błędy, rollback i QNAP z dodatkowym jednoznakowym hasłem innego konta. Po zamknięciu Firefox i wymianie procesu roboczego Gunicorn sesja powróciła. Po wylogowaniu i ponownym otwarciu profilu sesji już nie było.
- Przeszły ShellCheck, node --check oraz git diff --check. Nie restartowano komputera i nie wykonywano operacji na PVE ani fizycznym UPS. Wcześniejsze wyniki użytkownika opisuje LAB-PVE9.md. Rzeczywiste wyłączenia nadal wymagają testów laboratoryjnych.

# QNAP Compatibility względem 792639e

- Python unittest 65/65. Sprawdzono zakres wyjątku, konfigurację bez nowego pola, zapis, ukrycie hasła, wyłączenie trybu i odtworzenie kopii.
- NUT 2.8.1 na loopback, rzeczywisty upsd z symulowanym UPS. Dla qnapups i konta admin z losowym sześcioznakowym hasłem LOGIN i GET VAR przeszły, nieprawidłowe hasło oraz PRIMARY, FSD i SET VAR zwróciły ERR ACCESS-DENIED. Dodatkowy testowy sterownik zgłosił polecenie test.battery.start przez gniazdo NUT. Po potwierdzeniu obecności w LIST CMD serwer odmówił admin wykonania INSTCMD z kodem ERR ACCESS-DENIED.
- Firefox ESR 153.5.1 przez HTTPS w symulatorze PL/EN. Sprawdzono wymagane hasło, odrzucenie krótkiego hasła innego użytkownika, ponowny zapis bez ujawniania hasła i usunięcie konta zgodności.
- Nie łączono się z produkcyjnym serwerem ani z fizycznym NAS. Wynik potwierdza profil NUT, nie zachowanie wszystkich wersji QuTS hero.

# Panel PL/EN względem 7b60f44

- Regresja Python 61/61 bez pominięć, w tym 6 dodatkowych testów danych panelu. Oddzielny test NUT 2.8.1 z dummy-ups, upsd, upsc i klientem TCP oraz kontrola składni JavaScript przeszły.
- Firefox ESR 153.5.1, Gunicorn 23, HTTPS na prywatnym IP, osobny profil z zaufanym wystawcą testowym. W trybie headless konieczne było wyłączenie izolacji procesu treści Firefoksa. Weryfikacja TLS pozostała aktywna.
- Scenariusz w obu językach przy szerokości 390 px przeszedł. Objął logowanie i błędy, przełączanie języka bez utraty wpisów, nazwę qnapups, przeliczenie 1892 s na 00:31:32, próg 35%, rozdzielenie historii i logów, dane Eaton Ellipse PRO 1600 i usbhid-ups, pusty skan i awarię skanera.
- Sprawdzono pięć trybów ochrony, brak sygnału ochrony, odliczanie po utracie komunikacji, odrzucenie 00:00:04, zapis i ponowne wczytanie 01:02:03, komunikat o wycofaniu zapisu i wylogowanie. Scenariusz używał testowych odczytów i zasymulowanych awarii.
- Testy użytkownika na zagnieżdżonym PVE 9.3.1 z Eatonem przez USB Passthrough dotyczą wcześniejszej wersji. Na tej podstawie dobrano dane regresyjne. W tej sesji nie powtarzano prób sprzętowych.

# Poprawka HTTPS względem 07981b5

- Python unittest 55/55, integracja NUT 2.8.1 i ShellCheck przeszły. Nowe testy sprawdzają odcisk serwera, zachowanie i odnowienie certyfikatu, własną parę PEM, błędny klucz, niezgodny IP i odmowę po podmianie certyfikatu w teście gotowości.
- Firefox ESR 153.5.1 i Gunicorn 23 na prywatnym IPv4 w izolowanym środowisku. Czysty profil bez importu CA pokazał ostrzeżenie. Po zaakceptowaniu wyjątku SHA-256 zapisany dla IP i portu odpowiadał odciskowi instalatora. Po restarcie serwera i Firefoksa ekran logowania otworzył się bez kolejnego ostrzeżenia.
- Drugi profil z zaufanym testowym wystawcą otworzył panel z własnym certyfikatem bez wyjątku. W obu próbach weryfikacja TLS była aktywna. Użyto symulatora i Firefoksa headless z ograniczeniem izolacji procesów treści opisanym poniżej. Nie wykonano instalacji na PVE.

# Preview 1 — pakiet laboratoryjny HTTPS

Punkt odniesienia to a6a7759. Testy w izolowanym Debianie 13, bez instalowania na hoście PVE.

| Próba | Wynik |
|---|---|
| Python unittest | 51/51, bez pominięć. Obejmuje ochronę, walidację LAN, odmowę HTTP, obcy port i IP, ignorowanie X-Forwarded-For, procedury usuwania |
| Firefox ESR 153.5.1 | HTTPS na prywatnym IPv4 port 18443, Gunicorn 23.0.0 z Debiana oraz 27.0.1, konto i UPS w symulatorze. Sprawdzono zaufanie do CA przez NSS, bez omijania błędów TLS, logowanie, język, kreator, nazwę qnapups i OB/OL. Test na tej samej maszynie. Brak próby z fizycznego drugiego komputera i z zaporą PVE |
| Ograniczenia przeglądarki | W środowisku headless wymagane było wyłączenie izolacji procesu treści Firefoksa. Przy ponownym użyciu profilu z zachowanym językiem test oczekiwał napisu EN po przełączeniu na PL. Na czystym profilu z zaufanym CA przeszedł |
| NUT 2.8.1 | dummy-ups → upsd → upsc i klient TCP. LOGIN bez uwierzytelnienia i błędne hasło odrzucone. Poprawny secondary widoczny przez LIST CLIENT. Odmowa PRIMARY i FSD dla secondary. Utrata sterownika i ponowne połączenie. Oddzielne konto z prawem FSD ustawiło flagę. Podłączony klient odczytał FSD, a limit oczekiwania wygasł bez wymuszania jego odłączenia. W teście limit skrócono do 1 s |
| Polityka | OB z LB, ≤10%, ≤60 s, tryb wyłączony, utrata odczytu po OB przez 59 i 60 s, restart procesu, powrót OL przy ostatniej kontroli, blokada killpower i niedostępny upsd. Czas graniczny symulowany. Brak fizycznego odcięcia i poleceń do hosta |
| Instalator | Instalacja → zmiana LAN → pełna deinstalacja → ponowna instalacja. Blokady przy braku własności, błędzie symulacji zależności i dodatkowym pliku. Skrypt relokowany do katalogu tymczasowego, polecenia systemowe i obsługa pakietów zastąpione atrapami |
| Statyczne | ShellCheck, node --check, visudo i systemd-analyze --user verify z tymczasowymi ścieżkami pakietów |

**QuTS hero pozostaje niezweryfikowany.** Brak urządzenia QNAP, próba odczytu dokumentacji producenta zwróciła HTTP 403. Testy protokołu nie ustalają nazwy konta ani wymagań konkretnej wersji firmware. Pozostają próby na osobnym PVE 9 z USB, VM, LXC i NAS opisane w [LAB-PVE9.md](LAB-PVE9.md).

## Historia — a6a7759

Punkt odniesienia to zachowany commit 2b311ef. Poniższe próby przeprowadzono w izolowanym środowisku Debian 13, bez połączenia z hostem PVE.

| Próba | Wynik |
|---|---|
| unittest | 40/40, 0 pominiętych. 12 pierwotnych, 24 dodatkowe dla panelu i mechanizmu ochrony, 4 dla zarządzania instalacją |
| Kontrola dostępu | Odrzucenie obcego Host i Origin, żądań bez sesji lub po wygaśnięciu, limitów logowania i rozmiaru, kontrola nagłówków |
| NUT 2.8.1 | Rzeczywiste dummy-ups, upsd, upsc i gniazdo TCP. LIST UPS zawiera qnapups. Niepoprawne hasło odrzucone. LOGIN secondary działa, PRIMARY odrzucone. Po zatrzymaniu sterownika brak ważnego odczytu, po wznowieniu przejście z OB 42% do OL 55% |
| Ochrona | Restart procesu, nowy identyfikator startu hosta, brak komunikacji, powrót OL, ponowienie po błędzie, blokada zapisu, przerwane zastosowanie i odtworzenie. Restart hosta i wyłączenie PVE symulowane |
| Instalacja | Skrypt w katalogu tymczasowym z zastąpionymi ścieżkami i atrapami poleceń systemowych. Konflikty portu, katalogu, klastra, aktualizacja, wymuszony rollback i usunięcie aplikacji przeszły |
| Kontrola statyczna | ShellCheck, node --check, visudo -cf -, Gunicorn 23 --check-config, systemd-analyze --user verify czterech jednostek aplikacji wraz z jednostkami NUT i dodatkami. Użyto ścieżek do tymczasowo rozpakowanych pakietów |
| Interfejs | Ponowiono scenariusz mobilny w Firefox ESR 153.5.1 i Chromium 156. Asercje przeszły z ograniczeniami izolacji opisanymi poniżej |

Nie wykonano instalacji pakietów na PVE, fizycznego restartu, prób USB na sprzęcie ani prób z urządzeniami NAS. [Plan prób na PVE 9](LAB-PVE9.md).

## Wyniki pierwotnego commitu 2b311ef

Środowisko izolowane Debian 13, Python 3.12.14. Bez połączenia z produkcyjnym
Proxmoxem. Nie wykonano rzeczywistego polecenia wyłączenia.

| Sprawdzenie | Wynik | Zakres |
|---|---|---|
| Instalacja dwukrotna i pip check | OK | Flask 3.1.3, Gunicorn 27.0.1, brak konfliktów |
| unittest | 12/12 OK | 5 polityk i wartości graniczne, brak danych, OL, parser USB, walidacja, LAN, dwie ścieżki poleceń PVE z atrapami, API, kopia i odtworzenie, rollback, niezależna ochrona |
| Osobny proces ochrony | OK | Bez WWW, OB → OL kasuje odliczanie, kolejne OB prowadzi do jednego SIM POWER OFF |
| test-nut.sh | OK | Rzeczywiste dummy-ups, upsd, upsc 2.8.1 z pakietów Debiana, 127.0.0.1:13493, qnapups, OB, 42% |
| HTTP po restarcie | OK | Strona główna 200, status bez tokena 401 |
| Firefox ESR 153.5.1 i Chromium 156 | Scenariusz przeszedł w obu | Puppeteer, 390 × 844, logowanie, zmiana języka i motywu, kreator USB, QNAP, zapis, OB, OL, brak poziomego przepełnienia na pulpicie, wylogowanie |
| Kontrola statyczna | OK z ograniczeniem | bash -n dla trzech skryptów, node --check, systemd-analyze --user verify z podmienioną ścieżką do rozpakowanego Gunicorna |
| Próba manage.sh check poza PVE | Oczekiwana odmowa | Brak roota i PVE, bez instalacji |

Playwright CDN zwrócił 403. Użyto Firefoksa z repozytorium Debiana.
Domyślna izolacja Firefoksa napotkała ograniczenia /proc/self/uid_map.
W lokalnym teście headless wyłączono sandbox treści Firefoksa i sandbox
Chromium. Firefox zgłaszał także kończenie procesów potomnych sygnałem 11.
Asercje przeszły, stabilności przeglądarki w zwykłym środowisku nie potwierdzono.
Systemowy tryb weryfikacji jednostek był zablokowany przez /run tylko do odczytu.

## Do sprawdzenia na osobnym stanowisku przed wdrożeniem

1. Instalacja, konflikt z istniejącym NUT, sudo, rozruch po restarcie, aktualizacja i usuwanie na czystym PVE 9. Sprawdzić dostępność portów i uprawnienia plików.
2. Fizyczny USB, uprawnienia udev, wybór sterownika, odłączenie i ponowne podłączenie kabla. Próba zapisu z błędnym sterownikiem i rzeczywisty rollback.
3. Firewall i klienci Windows, macOS, Linux, TrueNAS i QNAP z ich właściwymi kontami. Test protokołu obejmował klienta Linuksa na loopback, bez logowania secondary.
4. Kontrolowana próba na nieprodukcyjnych VM i LXC. Zmierzyć czas zamykania, zachowanie przy niedostępnym agencie gościa i powrocie OL, potwierdzić bezpieczne zatrzymanie w dzienniku PVE.
5. Sprawdzić działanie po zatrzymaniu pnc-web i przy utracie danych. Ocenić ryzyko braku ochrony przy długotrwałej awarii komunikacji z UPS.

Wyniki dotyczą Preview 1. Nie potwierdzają gotowości produkcyjnej.
