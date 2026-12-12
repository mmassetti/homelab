# Mini PC — Beelink SER8

## Specs

- **Model**: Beelink SER8 (8845HS variant)
- **Hostname**: `homelab`
- **CPU**: AMD Ryzen 7 8745HS — 8 cores / 16 threads, 3.8 GHz base / 5.1 GHz boost, 16MB L3, 45W TDP
- **GPU**: AMD Radeon 780M integrated (12 CU, RDNA 3) — used for Jellyfin hardware transcoding (VAAPI). **Not** used by Ollama: gfx1103 isn't in Ollama's supported ROCm list, so it silently falls back to CPU-only inference (confirmed via `ollama.service` logs, verified 2026-08-15)
- **RAM**: 32GB DDR5 5600MHz (2x16GB dual channel, upgradeable to 64GB)
- **Storage**: 931.5GB NVMe (LVM: `ubuntu--vg-ubuntu--lv`, ext4, mounted at `/`) — Crucial P3 Plus 1TB (`CT1000P3PSSD8`, QLC).
  SMART 2026-12-12: PASSED, 0 media errors, spare 100%, 32 °C, **29% used** after 12,733 h, 20.5 TB written, 16 unsafe
  shutdowns (pre-UPS). Was writing ~41 GB/day, more than half from `subgen` `/tmp` → moved to tmpfs the same day.
  Check wear with `sudo smartctl -a /dev/nvme0` (needs a real terminal; `!` can't prompt for the password)
- **Power**: mini PC and NAS are both on the UPS (confirmed 2026-12-12)
- **External Storage**: Seagate 4TB USB 3.0 — `/dev/sda2`, exFAT, mounted at `/DATA/Media` (99% full, legacy media storage)
- **Network**: 2x 2.5GbE (using `enp1s0`), WiFi 6E (unused), Bluetooth 5.2
- **IP**: 192.168.1.239 (static via DHCP — default route metric 100)
- **Tailscale IP**: 100.112.136.118
- **OS**: Ubuntu Server 24.04.2 LTS (Noble Numbat), kernel 6.8.0-155-generic (verified 2026-12-12)
- **Power**: ~30-50W typical, ~70W max, runs 24/7
- **Location**: Office, headless

## Key System Services

- Docker (all containers)
- CasaOS: disabled 2026-12-12 (6 units `systemctl disable --now`; revert with `enable --now`). Not uninstalled
- Samba (`smbd`): shares `DATA` (`/DATA`) and `Media` (`/DATA/Media`, Seagate), `valid users = matias`, no guest (`map to guest = never`), config in `/etc/samba/smb.homelab.conf` (2026-12-12; before that CasaOS shared them guest + read-write as root). Mac: Finder → `smb://192.168.1.239/Media`, "Usuario registrado"
- Tailscale (node agent)
- SSH (OpenBSD Secure Shell)
- cron

## Storage Layout

```
nvme0n1           931.5G
├── nvme0n1p1       1G   /boot/efi  (vfat)
├── nvme0n1p2       2G   /boot      (ext4)
└── nvme0n1p3     928.5G LVM
    └── ubuntu--vg-ubuntu--lv  928.5G  /  (ext4)

sda               3.6T   (Seagate 4TB USB)
├── sda1          200M   (vfat, unused)
└── sda2          3.6T   /DATA/Media (exfat, UUID=AC85-7883)

/mnt/nas-nfs/                    NFS mount (192.168.1.119:/volume1/Media)
└── opencloud-data/
    └── opencloud.img            ext4 image file

/mnt/opencloud/                  Loop mount of opencloud.img (ext4)
```

## Performance Notes

- Capable of 3-4 simultaneous 4K transcodes
- 25+ Docker containers running
- Ollama service installed but idle: CPU-only (no iGPU support for gfx1103), single stale model (`llama3:latest`, 13 months old, 4.4GB), zero API calls in 60 days of logs, no container/script integrates with it. Candidate for revival (Open WebUI + model refresh + try `HSA_OVERRIDE_GFX_VERSION=11.0.0` ROCm workaround) or removal — undecided as of 2026-08-15
