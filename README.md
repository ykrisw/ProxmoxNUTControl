# ProxmoxNUTControl · Preview 1

Panel PL/EN dla jednego UPS USB na samodzielnym węźle Proxmox VE.
Wersja laboratoryjna po przeglądzie Preview 1. Nie instalować na produkcji. [Architektura](ARCHITECTURE.md) · [Raport testów](TEST-REPORT.md)

## Symulator bez roota

Python 3.11+, Bash, bez Dockera i bez urządzenia USB. W środowisku chmurowym
z przygotowanym katalogiem .venv zacznij od ustawienia hasła.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py password
./demo.sh
```

Otwórz na tej samej maszynie `http://127.0.0.1:8099` lub użyj tunelu SSH.
Hasło administratora ma 12–256 znaków. Brak domyślnego hasła. Po zmianie hasła w demo uruchom panel ponownie, aby unieważnić sesje. Pliki
symulacji trafiają do .demo. Uruchom tylko jedną kopię. Używaj adresu 127.0.0.1 lub localhost. Panel sprawdza Host i Origin. Ctrl+C kończy demo.

W kreatorze wykryj symulowany sterownik, wybierz QNAP, zostaw lokalny adres,
ustaw 10 sekund i tryb czasowy. Po zapisaniu zasymuluj zanik i powrót
przed upływem 10 sekund. Powtórz zanik na 15 sekund. W dzienniku powinien
pojawić się pojedynczy wpis SIM POWER OFF. Symulator nie otwiera portu NUT.

## Instalacja natywna wyłącznie na czystym węźle testowym

Docelowa platforma to samodzielny węzeł PVE 9 / Debian 13, systemd i NUT 2.8.1. Wymagany
jest działający pve-guests.service, skonfigurowane repozytoria APT i
dostęp do konsoli. Zweryfikuj źródła przed uruchomieniem jako root.
Instalator odmawia pracy przy obecności konfiguracji Corosync. Nie instaluj na węźle ze skonfigurowanym NUT.

```bash
./manage.sh check
./manage.sh install --clean-host
systemctl status pnc-web pnc-guard
```

Przed instalacją zapoznaj się z [procedurą prób](LAB-PVE9.md). Kontrola przerywa instalację przy wykryciu standardowych pakietów lub katalogów
NUT, procesu upsd, zajętego portu albo kolizji plików aplikacji. Nie ma migracji.
Instalator pobiera pakiety Debiana, zakłada konto pnc, ograniczoną regułę
sudo, instaluje aplikację w /opt/pnc i pyta o hasło. Maskuje nut-monitor,
aby upsmon nie realizował równoległej polityki wyłączania. Przy przerwanej
instalacji sprawdź stan pakietów i usług przed kolejną próbą.

Z komputera administratora uruchom `ssh -N -L 8099:127.0.0.1:8099 admin@HOST`
z właściwym kontem SSH i otwórz lokalny adres panelu. Nie wystawiaj HTTP
w LAN. Panel utrzymuje jedną sesję przez 30 minut. Siódma próba logowania
w ciągu minuty jest blokowana.

1. Podłącz jeden UPS. Użyj wykrywania USB. Jeden rozpoznany wynik wybiera sterownik automatycznie. Przy wielu wynikach sprawdź model i odłącz pozostałe urządzenia. Identyfikator musi zaczynać się literą. QNAP ustawia qnapups.
2. Pozostaw 127.0.0.1 lub wskaż konkretny adres IPv4 interfejsu serwera. Najpierw ogranicz TCP 3493 na zaporze PVE do zaufanych klientów. NUT pozwala na anonimowe odczyty, a protokół w tym profilu nie wymusza TLS. Konta secondary służą do monitorowania, nie mają uprawnień do poleceń UPS. Każdy klient powinien mieć własne konto.
3. Przy pierwszym zapisie pozostaw ochronę wyłączoną. Sprawdź stan usług, odczyty i logi. Zapis uruchamia enumerację, restart sterowników oraz upsd. Przy błędzie następuje próba przywrócenia poprzedniej konfiguracji. Nie restartuj usług podczas awarii zasilania.
4. Na komputerze klienckim sprawdź `upsc qnapups@HOST:3493`. W kliencie NUT dla Windows, macOS, Linux lub TrueNAS podaj ten sam identyfikator, host i port. Przykład dla upsmon 2.8 to `MONITOR qnapups@HOST 1 NAZWA HASŁO secondary`. Na QNAP wybierz sieciowy UPS i podaj IP. Wymagania dotyczące kont zależą od firmware. Klientów skonfiguruj do samodzielnej reakcji na OB/LB. Preview nie rozsyła FSD po przekroczeniu własnych progów.
5. Sprawdź zamykanie każdego gościa, ustawienia kolejności i limity czasu PVE oraz obsługę ACPI lub QEMU Guest Agent. Pozostaw rezerwę na wyłączenie gości i hosta. Dopiero wtedy wybierz próg czasowy (5–86400 s), poziom (1–100%), dowolny warunek lub oba. Przy aktywnej awarii zapis lub przywrócenie może skutkować natychmiastowym wyłączeniem.

## Utrata łączności i restart

Przy braku wiarygodnego odczytu ochrona **nie wyłącza hosta**. Czas od ostatniego
potwierdzonego początku OB biegnie dalej. Powrót OL anuluje odliczanie. Powrót OB
może wywołać natychmiastowe wyłączenie po drugim potwierdzeniu. Jeżeli podczas
przerwy zasilanie powróciło i ponownie zanikło, program nie może odróżnić tych
zdarzeń. Długotrwały brak łączności może doprowadzić do rozładowania baterii.
Restart ochrony zachowuje czas OB w tym samym uruchomieniu systemu. Po restarcie
hosta czas liczony jest od pierwszego nowego OB. Ochrona nie jest aktywna, dopóki
pve-guests nie działa. Testuj z odpowiednim zapasem energii.

## Utrzymanie

- Diagnostyka udostępnia restart NUT i jedną lokalną kopię ustawień (w tym haseł NUT) w /var/lib/pnc/backup.json. Kolejna kopia ją zastępuje. Przywracanie ponownie waliduje i stosuje ustawienia. Kopia nie zawiera hasła administratora ani dziennika. Pliki konfiguracyjne zawierają jawne sekrety, chroń również kopie dysku.
- Z katalogu sprawdzonej nowej wersji wykonaj jako root `./manage.sh update`. Zachowuje konfigurację i restartuje usługi aplikacji. Przy skonfigurowanym UPS wymaga potwierdzonego zasilania sieciowego. Przy błędzie wdrożenia podejmuje próbę przywrócenia poprzedniej wersji. Aktualizacje pakietów systemowych obsługuje APT.
- `./manage.sh password` zmienia hasło i restartuje panel. Logi usług sprawdzisz przez `journalctl -u pnc-web -u pnc-guard -u nut-server`.
- `./manage.sh uninstall --disable-protection` usuwa panel, ochronę, konto, regułę sudo i hasło administratora. Pozostawia NUT z dostępem sieciowym, maskę nut-monitor oraz dane /var/lib/pnc i /etc/nut. Zaplanuj zastępczą ochronę i wyłącz dostęp klientów, jeśli nie jest potrzebny. Ponowna czysta instalacja wykryje te pozostałości.

## Testy

```bash
.venv/bin/python -m unittest -v
bash test-nut.sh
```

Drugi test jest opcjonalny. Wymaga użytkownika bez roota, wolnego portu
13493, programów upsc, dummy-ups i upsd z pakietów Debiana. Używa prywatnego
katalogu tymczasowego. NUT_LIB pozwala wskazać katalog z dummy-ups i upsd.
