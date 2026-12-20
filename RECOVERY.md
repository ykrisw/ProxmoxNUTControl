# ProxmoxNUTControl 1.0.5

## Kopia hosta i odzyskiwanie

Weryfikacja obejmuje zgodność ścieżek podanych przez użytkownika i testy na plikach tymczasowych. Skryptów hosta i kopii TrueNAS nie udostępniono. Nie uruchamiano ich ani nie zmieniano. Poniższe fragmenty są przeznaczone dla administratora utrzymującego istniejące skrypty.

### proxmox-host-backup.sh

Zmień wersję z 1.0.4 na 1.0.5. Zachowaj cztery ścieżki i obydwa pliki instalatora. Katalog instalacyjny można odtworzyć z archiwum. Użyj tablicy Bash, by zachować spacje. Przerwij kopię przy niezgodnej sumie.

```bash
pnc='ProxmoxNUTControl 1.0.5'
(cd /root && sha256sum -c -- "$pnc.tar.gz.sha256") || exit 1
pnc_paths=(/etc/pnc /etc/nut /opt/pnc /var/lib/pnc "/root/$pnc.tar.gz" "/root/$pnc.tar.gz.sha256")
# Pass "${pnc_paths[@]}" to the existing backup operation.
```

Zachowaj tryby, właścicieli i ACL. Wykonuj spójną kopię poza aktualizacją i zapisem konfiguracji. Chroń szyfrowaniem i dostępem administracyjnym. Kopia zawiera klucze TLS, hasła NUT i skrót hasła panelu. Nowe pliki w /var/lib/pnc są objęte istniejącym zakresem. before-1.0.5.tar.gz to lokalna kopia czterech drzew przed aktualizacją przez GUI, bez poprzedniej kopii tego samego typu. desktop-recovery.json zawiera tożsamość plików instalatora. Katalog /run, numery urządzeń, sesje i dane SSH komputera administratora nie są potrzebne do odtworzenia.

### proxmox-host-restore.sh

1. Wybierz zgodny komplet kopii i wersji archiwum. Sprawdź źródło i podpis lub zewnętrzną sumę zaufanej kopii. Wczytaj pliki z zachowaniem spacji, ponownie wykonaj powyższą kontrolę SHA-256. Użyj świeżego katalogu i `tar -xzf "/root/$pnc.tar.gz" -C /root` wyłącznie gdy docelowy katalog jeszcze nie istnieje. Zastąp w skrypcie stare nazwy, ścieżkę roboczą oraz ewentualny wzorzec wersji.
2. Przy nowym hoście odtwórz pakiety, konta, reguły udev, sudo i jednostki przez standardowy instalator dla tej wersji na czystym PVE. Zapewnij OL, zgodne adresy i niezależną ochronę. Nie kopiuj starych UID/GID, ewidencji własności, plików blokad, znaczników instalacji, migracji ani transakcji na nowy system. Nie nadpisuj nowego /opt/pnc starszym kodem.
3. Wykorzystaj procedurę odzyskiwania konfiguracji i TLS z README. Przed planowaną kopią utwórz aktualne backup.json i tls.backup w Diagnostyce. Jeśli dysponujesz tylko surowymi drzewami, wymagany jest przegląd administratora i dopasowanie właścicieli do nowego systemu. Nie wykonuj bezwarunkowego odtworzenia całego /var/lib/pnc. W razie błędu aktualizacji sprawdź rezultat automatycznego rollbacku i zachowaj kopię przed dalszymi próbami.
4. Zweryfikuj TLS, sterowniki, klientów, stan OL, progi i timer. Sprawdź w odizolowanym środowisku przed automatyzacją. Kopia na tym samym dysku znika podczas pełnej deinstalacji.

## English

The supplied path list remains compatible. Neither actual script nor the TrueNAS archive was available. Use the quoted Bash array above in proxmox-host-backup.sh and change the version, paths and extraction directory in proxmox-host-restore.sh. Create current application and TLS backups in Diagnostics. Preserve permissions and ACLs, encrypt backups and verify the source and checksum. The extracted directory can be recreated from the verified archive. The GUI pre-update snapshot and recovery ownership ledger are under /var/lib/pnc. Do not copy volatile USB state, sessions or workstation credentials.

On a new clean host use the matching installer to recreate packages, users and services. Restore settings and TLS as documented in README.en.md. Keep newly generated ownership records, IDs and transaction state. Do not blindly overlay the four trees on a different machine. Raw file restores require administrator review. Confirm mains, identity, HTTPS, timers, thresholds and clients on an isolated system. Full removal deletes local snapshots.
