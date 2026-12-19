# Preview 1
Jedna instalacja obsługuje jeden UPS USB i jeden niezależny węzeł PVE.
Panel Gunicorn (konto pnc, HTTPS na prywatnym IPv4 i porcie z /etc/pnc/lan.env) przekazuje żądania JSON na stdin
jednego programu sudo. Program waliduje dane ponownie, blokuje równoległe
zapisy i zarządza wyłącznie własną konfiguracją oraz ustalonymi jednostkami.
NUT udostępnia protokół TCP, a pnc-guard odczytuje upsc niezależnie od HTTP.
Decyzja o wyłączeniu uruchamia standardowe zatrzymanie systemd z pve-guests.
Symulator używa lokalnych plików i nie ma ścieżki wykonania poleceń hosta.

## Granice uprawnień

- Serwer zapisuje w /var/lib/pnc-sessions wyłącznie znaczniki HMAC-SHA256 losowych tokenów 256-bitowych powiązane z bieżącym skrótem hasła. Systemd zapewnia katalog 0700. Wylogowanie usuwa znacznik. Panel zapisuje token zaszyfrowany AES-GCM i nieeksportowalny klucz Web Crypto w IndexedDB danego origin. Dostęp do profilu lub wykonanie skryptu w tym origin pozwala użyć sesji. Wywołania wymagają JSON i nagłówka X-Session. Widok statusu zwraca nazwy użytkowników bez haseł. Konto WWW należy traktować jako uprzywilejowane, bo pozwala zmieniać politykę zasilania.
- control.py w trybie rpc przyjmuje tylko zdefiniowane akcje. Nie używa powłoki do wykonywania poleceń. Zmiany pojedynczych plików są atomowe. Przed zapisem powstaje prywatny dziennik pending.json ze starą konfiguracją. pnc-recover odtwarza go przy starcie przed NUT. Dla przerwanej operacji w działającym systemie pnc-guard zleca naprawę pnc-repair, gdy blokada została zwolniona. Po awarii dysku lub nieudanym restarcie należy sprawdzić logi i stan usług.
- pnc-guard co około 2 s odpytuje lokalne upsc. Tylko OB bez OL i OFF uruchamia zegar monotoniczny. Próg czasu jest włącznie od zadanej sekundy, próg baterii włącznie poniżej lub na poziomie limitu. Brak pomiaru baterii nie spełnia warunku procentowego. Sprzeczne flagi, kalibracja lub bypass blokują decyzję. Przy aktywnej ochronie brak stanu przez 60 sekund od utraty komunikacji po OB uruchamia zamykanie. Początek OB i identyfikator uruchomienia jądra trafiają do pliku outage. OL kasuje zapis. Restart procesu w tym samym uruchomieniu systemu zachowuje odliczanie. Stan bieżący trafia do /run/pnc-guard. Przy aktywnej ochronie OB z LB, poziomem do 10% lub prognozą do 60 sekund ma pierwszeństwo przed zwykłą polityką.
- Przed decyzją ochrona ponownie odczytuje stan i ustawienia przy blokadzie zapisu. Gdy pve-guests jest nieaktywne, wyłączenie zostaje zablokowane. Przed zamknięciem aplikacja zgłasza FSD w upsd na loopback i przy zwykłym progu czeka do 15 sekund na spadek NUMLOGINS do zera. Standardowe systemctl poweroff uruchamia obsługę zatrzymania VM i LXC przez Proxmox. Po zleceniu operacji powrót zasilania jej nie odwoła. Nie ma polecenia odcięcia wyjścia UPS. Timeouty i ewentualne wymuszenie zatrzymania zależą od PVE.
