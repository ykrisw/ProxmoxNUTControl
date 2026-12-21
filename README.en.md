# ProxmoxNUTControl 1.0.5

[Limits and recommendations](LIMITS.md) · Author Krzysztof Wojciechowski · [MIT License](LICENSE)

[Polski](README.pl.md) · [Test report](TEST-REPORT.md) · [Lab evidence](LAB-PVE9.md)

Test on an isolated standalone Proxmox VE 9 lab host before deployment. Keep a local console and independent power protection available. No container, VM or public repository is required. Do not use on a cluster or existing third-party NUT installation. There is no import or migration of unmanaged NUT.

## Graphical installation

Prepare SSH access from a trusted network and working APT repositories on a standalone Proxmox VE 9 node. Download one installer from [release 1.0.5](https://github.com/ykrisw/ProxmoxNUTControl/releases/tag/v1.0.5) to your workstation. No local Python or SSH client installation is required. Verify its SHA-256 against the release notes. GitHub can replace spaces with dots.

| Platform | Start |
|---|---|
| Windows x86-64 | Open **ProxmoxNUTControl 1.0.5.exe**. SmartScreen may flag an unknown publisher. |
| Apple Silicon macOS | Open **ProxmoxNUTControl 1.0.5.dmg** and launch the application inside. ARM64 only. |
| Linux Mint x86-64 | Allow execution in file properties and open **ProxmoxNUTControl 1.0.5.AppImage**. Automatic extraction requires an executable temporary directory. FUSE is unnecessary. |

The AppImage has no publisher signature. SHA-256 verifies download integrity.

No Authenticode or Apple notarization. Ad hoc signing does not establish publisher identity. Check source, hashes and organizational policy. Gatekeeper may require per-app approval in Privacy & Security. Keep system security enabled.

1. Enter the Proxmox IP, user (default root) and password. Advanced settings allow changing SSH port 22 or using a private key and its passphrase. Other accounts need existing passwordless sudo.
2. Select **Next**. Compare the SSH SHA-256 fingerprint with a trusted independent source before accepting. Changed keys are blocked. After verified rotation an administrator can remove the corresponding record from .pnc-hosts in the home directory. Names are SHA-256 of the lowercase hostname or [host]:port for nonstandard ports.
3. After approval the wizard reconnects, verifies the same key and checks compatibility and version. Credentials stay in memory for the session.
4. Enter the new panel password twice and select **Install**. Advanced settings include HTTPS port 8443 and a network derived from host interfaces. If ambiguous, enter a private CIDR covering your workstation.
5. **Open panel** and compare the TLS fingerprint before accepting a self-signed site exception. This fingerprint differs from SSH. Configure UPS sources and clients in the panel. Use Next to display the URL and fingerprint again.
6. Select **Update** from 1.0.4 during a maintenance window on mains. The installer takes a local backup and preserves settings. After failure check version and services. Work may continue if SSH drops. Wait, check status and resume with identical IP, port and CIDR. A previously saved admin password remains in effect.
7. **Uninstall** disables protection and performs a full purge after confirmation. Provide alternative protection and move backups off-host first. The graphical installer removes its own unchanged recovery files and reports retained material. Resolve conflicts before retrying. Package or system service failures can require host administrator assistance.

**Original test build 1.0.5** — select Update without uninstalling. The wizard recognizes both earlier panel templates. Modified recovery files in /root may block replacement. Preserve them off-host. The corrected build disables repeat updates. Overview is read-only. Manage clients in Devices. Open the UPS form with Add UPS or Edit and close it with Cancel.

Firewall settings stay unchanged. Permit SSH TCP only from the management workstation, HTTPS TCP from the allowed network and TCP 3493 only from NUT clients. PVE needs DNS and access to its APT repositories. Use a direct LAN connection without NAT.

[TrueNAS host backup and recovery](RECOVERY.md) · [Build instructions](BUILD.md)

## Administrator password

In **Settings**, enter your current password and the new password twice, then select **Change password**. Sign in again. This invalidates all earlier sessions. If locked out, run `./manage.sh password` as root in the installer directory in PVE Shell and enter the new password twice.

Enter the same nonempty password twice during installation. Even one character is accepted. Spaces are significant. There are no complexity rules. The existing maximum is 256 characters. Short passwords are easy to guess. Use a long unique password and restrict access to the administrator workstation. Run `./manage.sh password` as root from the installer directory to change it and invalidate existing sessions. Upgrading does not require a password change.

## Production deployment on standalone Proxmox VE 9

Use the upgrade procedure for an existing ProxmoxNUTControl deployment.

1. **Before deployment**, test your UPS, driver, firmware and clients in isolation. Exercise battery operation, mains recovery, communication loss, reboot and guest shutdown. Measure VM and LXC shutdown time under load. Allow a margin for clients and battery aging. Keep outage and FSD drills off production.
2. **During a maintenance window**, arrange independent console access, verified off-host backups and fallback protection. Ensure network switches and remote sources retain power during outages. Restrict access by firewall before starting services.
3. **Before enabling rules**, compare readings with the UPS, check host and client assignments and confirm OL. Run `systemctl is-active pve-guests nut-server pnc-guard pnc-web` and, when LAN routes are active, `systemctl is-active pnc-link`. Verify readings from each client. A green indicator only confirms communication.
4. **After deployment**, monitor service health, data freshness, battery condition and certificate expiration. Repeat checks after reboots and configuration changes. Keep fallback protection in place during recovery.

**Evidence limits.** Earlier versions were tested with a physical Eaton Ellipse PRO 1600 and a lab host shutting down with a VM and LXC at a simulated 34% charge. RC 1 testing on PVE 9.3.1 used simulated sources. Physical RS-232 links, SNMP cards, all driver and firmware combinations and actual external client shutdown remain unverified. All groups lose the central NUT server when the host stops. See the [test report](TEST-REPORT.md).

## Clean installation

After downloading both files from GitHub, restore the spaces in their names. In the download directory run

```bash
mv -n ProxmoxNUTControl.1.0.5.tar.gz "ProxmoxNUTControl 1.0.5.tar.gz"
mv -n ProxmoxNUTControl.1.0.5.tar.gz.sha256 "ProxmoxNUTControl 1.0.5.tar.gz.sha256"
```

Use a clean node with active pve-guests, working Debian and PVE package sources, a fixed private IPv4 address and no other UPS shutdown manager. Inspect package changes before installation. Obtain `ProxmoxNUTControl 1.0.5.tar.gz` and `ProxmoxNUTControl 1.0.5.tar.gz.sha256`. The checksum applies only to the attached installer. Verify it using `sha256sum -c "ProxmoxNUTControl 1.0.5.tar.gz.sha256"` alongside the checksum file. Stop on any mismatch. Extract to an empty root-controlled directory on the host. Run as root. Substitute the archive path, host IP, HTTPS port and administrator workstation CIDR.

```bash
tar -xzf "/root/ProxmoxNUTControl 1.0.5.tar.gz" --strip-components=1
./manage.sh check
apt-get -s install nut-server nut-client nut-snmp python3-flask gunicorn sudo openssl
./manage.sh install --clean-host 192.168.10.20 8443 192.168.10.50/32
systemctl status pnc-web pnc-guard
./manage.sh fingerprint
```

Stop on conflicts or unexpected package removals. The installer deploys to `/opt/pnc`, creates the restricted pnc service account and sudo rule, and masks nut-monitor to avoid competing shutdown policies. Enter a nonempty panel password of up to 256 characters twice. If setup was interrupted, inspect dpkg, rerun check and repeat the same installation command. Do not delete ownership markers or force installation over existing configuration.

## HTTPS and access

Limit the HTTPS port to trusted administrators on the firewall. Use RFC1918 IPv4 and preferably a /32. Ports 1024–65535 are supported except 3493 and 8006. Keep the service off the Internet. The panel also accepts the host itself for health checks.

Open `https://192.168.10.20:8443/` in Firefox. For the default self-signed certificate, view the certificate under Advanced. Verify the full SHA-256 fingerprint against the trusted console, the IP and expiry before accepting a site exception. Stop on a mismatch. No CA import is needed. Never copy the private key to a browser.

```bash
./manage.sh lan 192.168.10.20 9443 192.168.10.50/32
./manage.sh lan 192.168.10.20 9443 192.168.10.50/32 --tls /root/fullchain.pem /root/server.key
```

Use only the command you need. Port or CIDR changes retain the certificate. The second command installs your trusted PEM chain, leaf first with IP SAN, and matching unencrypted PEM key. The same --tls arguments work during installation. Renew by repeating the trusted certificate command. For a new self-signed certificate use --renew instead of --tls. Verify the fingerprint again after changes. Never bypass warnings for a trusted certificate.

### Automatic renewal and HTTPS recovery

The panel uses HTTPS only. A new default installation creates a self-signed server certificate valid for ten calendar years. No private CA is created. The existing valid certificate survives upgrades and reboots. A certificate from 1.0.1 keeps its original expiry until renewed.

**Diagnostics** shows expiry in UTC, remaining validity (days and HH:MM:SS), automatic renewal status and the last renewal of the current certificate. “No record” is normal before the first renewal. After a failure check the time of the attempt and the service journal. A successful replacement clears the application's warning. The systemd job result may persist until the next check. Keep the host clock synchronized. The persistent `pnc-tls.timer` checks daily at local midnight and catches up after downtime. If maintenance holds the lock, the check may be deferred until the next cycle. With 30 days or less remaining, including after expiry, the service replaces only the managed default identity. Certificates installed with --tls are renewed by the operator.

The service validates the new key pair, IP, dates and server purpose before replacement. It restarts only pnc-web and checks the HTTPS response and exact served certificate. Failure triggers restoration of previous files and a web restart. Restoring an expired certificate does not extend its validity.

After rotation verify the new fingerprint on the trusted console with `./manage.sh fingerprint` before accepting another site exception. Browser policies and future versions may restrict exceptions or certificate lifetimes. Use a trusted certificate if necessary.

**Emergency procedure.** Check `systemctl status pnc-tls.timer pnc-tls.service pnc-web` and `journalctl -u pnc-tls.service -n 50`. The oneshot may be inactive after success. The timer should be active. As root, `./manage.sh renew-tls` explicitly replaces even a custom identity with a new self-signed pair for the current IP. To keep a custom issuer, use the lan command with --tls. Verify the fingerprint afterwards.

**Backup and restore.** After configuring a UPS, use Create local backup in Diagnostics. In addition to the UPS configuration this creates `/etc/pnc/tls.backup` with the certificate, key and renewal metadata, mode 0600 for root only. The live key is root:pnc 0640. Encrypt off-host copies and refresh them after rotation. Backups made by 1.0.1 lack this file.

Restoring UPS settings in the panel leaves HTTPS intact. To recover HTTPS separately, put the saved tls.backup back under /etc/pnc as root with mode 0600 if needed. Run `./manage.sh restore-tls` with a valid lan.env and an unexpired pair matching the current IP. The command preserves the current port and allowlist, restores the certificate type and enables the timer. If the installation was lost, reinstall the units before restoring the pair. Removal also deletes the renewal timer, service, live pair and local TLS backup.

Sessions persist in the same normal browser profile at the same origin. Log out on shared systems. Clearing site data or ending private browsing removes access from that profile. `./manage.sh password` changes the administrator password and invalidates all previous sessions. Six failed attempts within a minute trigger login throttling.

### Recovery after a clean installation

1. Before removal select Diagnostics → Create local backup. Save `/var/lib/pnc/backup.json` and `/etc/pnc/tls.backup` in encrypted storage off the host. These contain passwords or a private key.
2. Reinstall with the same IP and set a panel password. With mains power available and the UPS devices connected, copy both files into `/root` and run these commands from the installer directory.

```bash
install -m 600 /root/backup.json /var/lib/pnc/backup.json
install -m 600 /root/tls.backup /etc/pnc/tls.backup
./manage.sh restore-tls
```

3. Verify the fingerprint. Sign in, open Diagnostics and restore settings. Check assignments, OL, thresholds and the timer. If the IP changed or the old certificate expired, skip the last two commands and use the new certificate.

## Configure and verify

1. In the wizard, assign a unique UPS name beginning with a letter. Select one source per UPS. Add further sources under **UPS**. Leave protection off until readings and group assignments are verified.
2. For USB, scan and compare serial numbers. Identical VID/PID pairs require distinct persistent serial numbers and compatible filtering drivers. For RS-232 select a supported driver and the correct cable. Use an unused port accessible to nut, preferably `/dev/serial/by-id/…` for adapters. Check read and write permissions and exclude console, getty and VM passthrough conflicts. The installer does not grant blanket serial access.
3. For SNMP v2c enter IPv4 and a read-only community. For v3 use authPriv, AES-128 and a supported SHA, SHA256, SHA384 or SHA512 protocol. Use a read-only username of 1–32 characters from `A-Za-z0-9_.-` and two passwords of 8–128 characters from `A-Za-z0-9_.!@$%+=:,-`. Blank passwords retain existing secrets only for the same unit, address and username. For remote NUT enter IPv4, TCP port (default 3493) and an anonymously readable UPS ID. For apcupsd use the remote NIS IPv4 and port (default 3551).
4. In **Settings**, change the NUT listener from loopback to the host LAN IPv4 only after firewall rules restrict TCP 3493 to intended clients. Use an isolated network. NUT reads may be anonymous, pnc-link does not support STARTTLS, and SNMP v2c and NIS are unencrypted. HTTPS protects the panel separately.
5. In **Devices**, register each fixed client IPv4, OS and assigned UPS. Multiple groups require distinct registered source addresses. Avoid shared NAT. QNAP uses qnapups, DSM uses ups. For QNAP add a secondary account only if required by firmware. DSM can use the built-in compatibility login upsmon with the known password secret when no custom upsmon or monuser exists. Restrict access by firewall. TrueNAS requires a secondary account. Client passwords allow 1–501 characters from `A-Za-z0-9_.-`. Prefer long unique credentials. A successful poll or tracked login within 30 seconds indicates contact only.
6. Verify each source with `upsc NAME@127.0.0.1` and from its assigned client using the correct alias. Confirm real readings, battery runtime and status. Saves restart NUT and briefly disconnect clients. Arrange independent shutdown rules for external clients.

## Protection

Only the assigned host UPS can initiate local PVE shutdown. Additional groups signal FSD for their own UPS. Choose elapsed outage time (HH:MM:SS), charge threshold, either condition or both. With protection enabled, confirmed OB plus LB, charge at or below 10% or runtime at or below 60 seconds overrides ordinary thresholds. Missing readings for 60 seconds after confirmed OB trigger an emergency decision after a second check. Loss without prior OB alone does not trigger shutdown. OL before the final decision cancels the countdown. A remote FSD is a shutdown request even with OL. Disabled rules do not initiate shutdown.

The guard runs independently of the panel. Its outage timer survives service restarts within the same boot. On reboot it needs a new OB observation. Allow time for guests and clients. Normal shutdown waits up to 15 seconds for NUT logouts after FSD. Emergency shutdown skips the wait. FSD cannot be recalled. PVE uses pve-guests and systemd. A detected /etc/killpower flag blocks the local poweroff request. Investigate its origin. PNC never commands UPS output cutoff. When PVE stops, all clients lose this server. External shutdown and continued protection cannot be assumed.

## Backup, upgrade and recovery

In Diagnostics, create a backup before changing configuration. Each backup replaces `/var/lib/pnc/backup.json`. Restore validates and reapplies the configuration. It does not restore the panel password, certificate or logs. Secure an off-host copy of /var/lib/pnc, /etc/nut and /etc/pnc including secrets and private keys. Keep the prior installer.

To upgrade from 1.0.4 to 1.0.5, extract the new archive in a separate directory. Check all UPS units are online on mains and resolve any remote FSD first. During a maintenance window run as root:

```bash
./manage.sh fingerprint
./manage.sh update
./manage.sh fingerprint
systemctl is-active pnc-web pnc-guard nut-server pnc-tls.timer
upsc -l 127.0.0.1
journalctl -u pnc-web -u pnc-guard -u pnc-link -u nut-server -n 100
```

Compare fingerprints, UPS IDs, assignments, readings and thresholds. Verify pnc-link when LAN routes are configured. Expect a brief interruption. The updater attempts rollback on deployment errors. Check service health and fresh readings before relying on protection. Do not run clean install to repair an existing deployment.

## Removal

Arrange replacement protection, move clients away, verify mains and connectivity for every UPS, and save required backups off-host. Choose **one** removal path from the matching installer directory as root.

- Application only, `./manage.sh uninstall --disable-protection`. Removes the panel, guard, credentials and application services. Retains NUT, the nut-monitor mask and private configuration data. Multi-UPS falls back to loopback. A single UPS can remain exposed on its configured LAN address without aliases. Clean installation will detect these remnants.
- Full removal, `./manage.sh uninstall --disable-protection --purge-nut`. Choose this directly if a clean reinstall is required. It deletes local configuration, backups, application events, sessions and managed certificates. It removes the managed mask, nut-server, nut-client and nut-snmp only when owned by the application. It checks package ownership, unexpected files and dpkg dependencies. It simulates autoremove using a copy of APT settings. It also removes unused dependencies recorded during installation starting with 1.0.2. It preserves untracked and shared packages, sudo, OpenSSL and PVE packages. Check whether manually deployed software relies on Gunicorn or Flask before removal. APT cannot detect such dependencies.

After full removal verify `./manage.sh check`, remove obsolete firewall rules and clear the old Firefox exception. Stop and inspect any ownership or dependency conflict before retrying.


### Full removal check

Exit code 0 indicates completion. Exit code 2 accompanied by a NUT resource warning means the application was removed but accounts or directories need review. Check ownership and other services before manual action. See [limits](LIMITS.md).

## USB and cleanup recovery

Connect the UPS before or after installation. The installer refreshes udev rules for VID/PID pairs in the NUT package and checks read/write access as nut. Use wizard detection, verify the model and driver, save and check readings. A local USB UPS works without network clients. Correct the reported issue and retry without refreshing the page. For access errors inspect local udev overrides and the reported device node. Never use chmod 777.

Keep the installer directory for removal. After stopping services and purging packages, full removal reapplies system and local udev rules only to verified USB instances, then checks accounts, groups and empty directories. Exit 2 indicates incomplete verification or retained resources. Review the reported file, PID or changed permissions and repeat `./manage.sh uninstall --disable-protection --purge-nut` once the conflict is resolved. Keep /var/lib/pnc and /run/pnc-usb intact. If APT stopped before package ownership was confirmed, check `dpkg --audit` and resume the original installation. After removal run `./manage.sh check`.

An upgrade cannot reconstruct unrecorded USB changes made by 1.0.3. A device already assigned to nut before upgrade can prevent group removal. Review the reported path and avoid forcing ownership changes.
