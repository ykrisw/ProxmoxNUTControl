# Preview 1
Jedna instalacja obsługuje jeden UPS USB i jeden niezależny węzeł PVE.
Panel Gunicorn (konto pnc, loopback przez SSH) przekazuje żądania JSON na stdin
jednego programu sudo. Program waliduje dane ponownie, blokuje równoległe
zapisy i zarządza wyłącznie własną konfiguracją oraz ustalonymi jednostkami.
NUT udostępnia protokół TCP, a pnc-guard odczytuje upsc niezależnie od HTTP.
Decyzja o wyłączeniu uruchamia standardowe zatrzymanie systemd z pve-guests.
Symulator używa lokalnych plików i nie ma ścieżki wykonania poleceń hosta.

## Granice uprawnień

- app.py obsługuje sesje w pamięci pojedynczego procesu. Token jest w pamięci strony, a wywołania wymagają JSON i nagłówka X-Session. Widok statusu zwraca nazwy użytkowników bez haseł. Konto WWW należy traktować jako uprzywilejowane, bo pozwala zmieniać politykę zasilania.
- control.py w trybie rpc przyjmuje tylko zdefiniowane akcje. Nie używa powłoki do wykonywania poleceń. Zmiany pojedynczych plików są atomowe. Zestaw plików nie jest transakcją odporną na utratę zasilania. Po przerwaniu zapisu należy porównać /etc/nut z /var/lib/pnc/config.json.
- pnc-guard co około 2 s odpytuje lokalne upsc. Tylko OB bez OL i OFF uruchamia zegar monotoniczny. Próg czasu jest włącznie od zadanej sekundy, próg baterii włącznie poniżej lub na poziomie limitu. Brak pomiaru baterii nie spełnia warunku procentowego. Utrata komunikacji zeruje odliczanie. Restart ochrony także je zeruje. Stan LB nie ma osobnej reguły awaryjnej.
- Przed decyzją ochrona ponownie odczytuje stan i ustawienia przy blokadzie zapisu. Gdy pve-guests jest nieaktywne, wyłączenie zostaje zablokowane. Standardowe systemctl poweroff uruchamia obsługę zatrzymania VM i LXC przez Proxmox. Po zleceniu operacji powrót zasilania jej nie odwoła. Nie ma polecenia odcięcia wyjścia UPS. Timeouty i ewentualne wymuszenie zatrzymania zależą od PVE.
