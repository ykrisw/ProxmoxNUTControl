# ProxmoxNUTControl 1.0.5

Web-based UPS management, NUT server configuration and power protection for standalone Proxmox VE 9 nodes. The application offers an English and Polish interface.

[Official release](https://github.com/ykrisw/ProxmoxNUTControl/releases/tag/v1.0.5) · [English user guide](README.en.md) · [Polish user guide](README.pl.md) · [MIT License](LICENSE)

## Features

- UPS setup for USB, RS-232, SNMP and compatible remote NUT or apcupsd systems.
- NUT server and client configuration, users and network access.
- Configurable power protection and orderly workload/host shutdown.
- Dashboard, status, logs, simulator, and local configuration backup and restore.
- Graphical installation, updates and removal for standalone nodes.

## Downloads and installation

Download the appropriate installer from the [official release](https://github.com/ykrisw/ProxmoxNUTControl/releases/tag/v1.0.5). Desktop packages are available for Windows x86-64, macOS Apple Silicon and Linux x86-64; a source tarball and SHA-256 file are also supplied. Read the [English installation guide](README.en.md) and verify the provided checksums before use.

Test on an isolated standalone Proxmox VE 9 lab node first. Keep a local console and independent power protection available. Do not install on a cluster or alongside an unmanaged third-party NUT installation. There is no unmanaged NUT migration/import functionality. Desktop installers are not publisher-signed or notarized; review the source and organizational policy and keep security protections enabled.

## Documentation and development

- [Limits and recommendations](LIMITS.md)
- [Architecture](ARCHITECTURE.md)
- [Build instructions](BUILD.md)
- [Test report](TEST-REPORT.md)
- [Lab evidence](LAB-PVE9.md)
- [Recovery](RECOVERY.md)

Report issues or request features using [GitHub Issues](https://github.com/ykrisw/ProxmoxNUTControl/issues). Do not include passwords, SSH keys, tokens or private network details.

## License

MIT License — Krzysztof Wojciechowski.
