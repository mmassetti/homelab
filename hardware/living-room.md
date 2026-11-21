# Living Room — Home Theater

> Confirmed by Matias 2026-11-21. Replaces the old, contradictory description in
> `old-docs/homelab-knowledge-base-ULTIMATE.md` §1.4–1.7.

## Signal chain

```
NVIDIA Shield Pro ──HDMI──▶ Samsung HW-Q605C (HDMI IN)
                            Samsung HW-Q605C (HDMI OUT / ARC) ──HDMI──▶ BenQ X3000i
```

- **Soundbar sits in the middle (passthrough)**: the Shield's audio goes straight to the
  soundbar over HDMI, so full Dolby Atmos (DD+ and TrueHD) arrives without going through the
  projector's ARC. The soundbar passes the video through to the projector.
- Projector and soundbar are linked over HDMI (not optical; the old doc said optical).

## Devices

| Device | Role | Notes |
|--------|------|-------|
| NVIDIA Shield Pro (2019) | Main player: Jellyfin, Symfonium (Navidrome, LAN `http://192.168.1.239:4533`), Netflix, YouTube, Flow, MagisTV | Ethernet. Remote has no skip-track button, use Google Assistant ("next song") |
| Samsung HW-Q605C | Audio, Dolby Atmos | HDMI IN from the Shield, HDMI OUT (ARC) to the projector |
| BenQ X3000i | 4K projector, used at night | 4K via XPR pixel-shift, 4LED light source. HDR10/HLG, **no Dolby Vision** |

## Settings worth knowing

- **Shield**: since the projector has no Dolby Vision, Dolby Vision mode should be off on the
  Shield (HDR10 instead). Otherwise DV content can show wrong colors.
- **Audio from projector apps** (if the BenQ's built-in Android TV is ever used) goes back to
  the soundbar over ARC: lossy Dolby Digital+ at best, never TrueHD.

## Not confirmed yet

- Xbox Series S and Chromecast/regular TV: the old doc had them in this room, current wiring unknown.
