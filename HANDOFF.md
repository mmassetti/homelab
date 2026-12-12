# Handoff — retomar el trabajo (con otra cuenta de Claude o en otra sesión)

> Escrito 2026-12-11 al cerrar una sesión larga; actualizado 2026-12-12 (novedades, delegado, home nueva). Para Matias y para el próximo Claude.
> Repo **público**: acá no van claves, PIN, chat IDs ni datos personales (están en `~/.config/secrets/` y en `.env` sin git).

## 1. Cambiar de cuenta de Claude (~5 min)

1. En la mini PC, abrí `claude` y corré `/login` (o desde otra sesión: `! claude /login`). Es por usuario de Linux:
   todo lo que llama a `claude -p` pasa a usar la cuenta nueva **sin tocar nada más**:
   - Centro de control: chat, voz, resumen, evals (`~/Code/centro-control`)
   - "Novedades del homelab" de los viernes (`scripts/homelab-news.sh`, cron)
   - Tarjeta "Tu plan de Claude" (lee `claude -p /usage`, no gasta cuota)
2. Lo que **no cambia** al cambiar de cuenta (vive en la máquina, no en la cuenta): `~/.claude/` (memoria, settings,
   skills), el MCP `homelab` registrado en la Mac (`~/.claude.json` de la Mac), GitHub (`gh`), Cloudflare, ElevenLabs,
   Telegram, Synology.
3. Verificar (≈2 min): recargar control.matiasmassetti.com → la tarjeta del plan muestra la cuenta nueva;
   preguntarle algo a Claudio; opcional `python3 ~/Code/centro-control/evals/run.py --only seg-` (≈100k tokens).
4. Arrancar la próxima sesión: `cd ~/homelab && claude` y decir *"Leé HANDOFF.md y TODO.md; sigamos con …"*.

## 2. Mapa: dónde está cada cosa

| Qué | Dónde | Repo (todos privados salvo homelab) |
|---|---|---|
| Docs del homelab, TODO, decisiones, scripts cron | `~/homelab` | `mmassetti/homelab` (**público**) |
| Compose principal (secretos en `.env`) | `/opt/docker` | `mmassetti/homelab-docker` |
| Centro de control + Claudio (harness) | `~/Code/centro-control` (README = detalle de todo) | `mmassetti/centro-control` |
| Auditoría de subdominios | `~/Code/subdomain-audit` | `mmassetti/subdomain-audit` |
| Inventario de almacenamiento | `~/Code/storage-inventory` | `mmassetti/storage-inventory` |
| Monitor de vuelos | `~/europe-flight-monitor` | `mmassetti/europe-flight-monitor` |
| App Android de Maestro ("Che Maestro" bloqueado) | `~/Code/maestro-android` (`./build.sh`) | `mmassetti/maestro-android` |
| Bot de comidas (frenado) | `~/Code/meal-plan-bot` | `mmassetti/meal-plan-bot` |

Regla: después de cada commit, **push**. Antes del primer push de algo nuevo, revisar que no lleve secretos.

## 3. En curso — no olvidar

1. **Expansión del NAS (SHR-1, ~41,8 TB)**, lanzada 2026-12-11, varios días (etapa 1 de 2 ≈ 4 días a ~1 %/h).
   `scripts/nas-expansion-watch.py` (cron `*/30`) avisa por Telegram: avance diario ~10 h, cambio de etapa, fallas y fin.
   **Cuando avise que terminó:** sacar su línea del crontab; corregir `hardware/nas.md` (bahía 2 es de **16 TB**, no 14:
   quedan 1×14 + 3×16); actualizar `CLAUDE.md` y `config.json → nas_plan` de centro-control; después retomar descargas
   pendientes (cine argentino, noir) y los follow-ups de almacenamiento.
2. **UPS → NAS por USB**: la UPS no está conectada por datos (DSM no la ve). Conectar el USB y pedirle a Claude que
   habilite el soporte de UPS por la API de DSM (`SYNO.Core.ExternalDevice.UPS`, apagado ordenado a los ~5 min).
3. **qBittorrent en las acciones**: falta guardar usuario/contraseña del WebUI en `~/.config/secrets/` para sumar
   "pausar/reanudar torrents" (hoy solo SABnzbd).
4. **App Android Maestro** (2026-12-12): v0.7 instalada en el S23 y andando. Vosk en el celular (2 niveles + Whisper
   confirma), mic continuo nombre→pregunta, habla en streaming con ElevenLabs Flash. La app reporta latido/historial/
   tiempos al server → tarjeta "📱 App Maestro" en control: mirar ahí antes de pedir capturas. Abierto: "habla arriba
   de su propia voz" (sin reproducir; candado + registro de audios en v0.6) y la home a veces no detecta.
5. **Control manos libres** (2026-12-12): en la PWA instalada, botón 🎙️ (prendido por defecto en modo app) →
   "Che Maestro, …" sin tocar nada, respuesta hablada en streaming (voz Flash), 6 s de seguimiento. Solo escucha con
   Control abierto y en pantalla → NO reemplaza a la app Android. Probado con mic simulado; falta prueba real en el S23
   (Matias la va a hacer y avisa).

6. **Novedades del viernes con el prompt nuevo** (2026-12-12): primera corrida real el **viernes 18/12 16:30 ART**.
   Ahora devuelve ítems con CTA, se guardan en `centro-control/data/control.db` (`news_items`) y el prompt lee lo que
   Matias guardó/hizo/descartó (`news.py feedback`). Revisar ese día: llegó el Telegram, la tarjeta muestra la tanda
   nueva con botones, `/tmp/homelab-news.log` sin errores. Prueba previa: `DRY_RUN=1 scripts/homelab-news.sh`.

## 4. El harness de Claudio — estado

Claudio = `claude -p` envuelto por `~/Code/centro-control/server.py`. Piezas (detalle y números en su README):

| Pieza | Dónde | Estado |
|---|---|---|
| Prompts por modo (chat / voz / resumen) + contexto en vivo | `server.py` (`SYSTEM_*`, `context_block()`) | ✅ |
| Herramientas: servidor MCP propio, escrito a mano (stdio JSON-RPC) | `mcp/homelab_mcp.py` (envuelve `bin/hl`) | ✅ sin Bash |
| Permisos: lectura por lista blanca + deny, `--max-turns 15`, timeout 300 s | `server.py` (`READ_DIRS`, `SETTINGS`) | ✅ probado con ataques |
| Presupuesto de contexto: 35k → 11–16k tokens base | `--tools`, cwd vacío `data/workdir` | ✅ |
| Acciones con confirmación (fase 3): Claude solo **propone** | `actions.py` + `propose_action`; log SQLite `data/control.db` | ✅ v1 |
| Evals: 15 casos, verdad en vivo, juez LLM, controles negativos | `evals/run.py`, `evals/controls-malas.jsonl` | ✅ 15/15 |
| Observabilidad: trazas OpenTelemetry en Arize Phoenix | `tracing.py`, `observability/` → http://192.168.1.239:6006 (LAN/Tailscale, con login) | ✅ |
| Guardrail de salida: tapa claves en respuestas/historial/trazas | `guard.py`, `evals/test_guard.py` | ✅ |
| Claude precalentado para preguntas de voz nuevas | `warm.py` | ✅ |
| Memoria entre conversaciones (remember/forget, vencimiento) | `memory.py`, `evals/test_memory.py` | ✅ |
| Métricas por respuesta (vueltas, tokens, caché, costo equiv.) | historial + `logs/usage.jsonl` | ✅ |
| **Delegado** (fase 3 ampliada): cambios en `~/homelab` con 2 confirmaciones (tarea → diff) | `delegate.py` + `delegate_task`; worktree aislado, sin Bash, web solo a dominios de la tarea; `evals/test_delegate.py --live` | ✅ v1, solo `~/homelab` (ampliar a `/opt/docker` = opción B, más adelante) |
| Novedades guardadas + CTAs + aprendizaje por feedback | `news.py`, `scripts/homelab-news*.{sh,md}` | ✅ |

**Próximos pasos propuestos** (en este orden):
1. ~~**Guardrail de salida**~~ ✅ hecho 2026-12-11 (`guard.py`, eval `guard-canario`).
2. ~~**Claude "precalentado" para la voz**~~ ✅ hecho 2026-12-11 (`warm.py`): ganancia real chica (~0,2–0,6 s; tras inactividad casi nada).
3. ~~**Memoria de Claudio**~~ ✅ hecho 2026-12-11 (`memory.py`, tarjeta 🧠 en control, no guarda si la respuesta leyó la web).
4. ~~**Evals automáticas semanales**~~ ✅ hecho 2026-12-11 (`evals/weekly.py`, cron domingos 06:00 ART, ~480k tokens; Telegram solo si empeora).
5. **Loop propio con la API de Anthropic** (~2–3 h): necesita una API key (se paga aparte de la suscripción).

Objetivo de fondo: **manejar el server hablando, sin tipear** (ver `TODO.md`).

## 5. Reglas que hay que respetar (aprendidas)

- **Claude nunca confirma acciones él mismo**: confirma Matias (botón o "sí"). El clasificador de permisos de Claude
  Code lo bloquea y está bien.
- **Delegaciones**: solo Matias las confirma y aplica, desde Control (no desde la pantalla). Los tests del delegado usan
  un repo y una base descartables y no escriben en "Qué pasó"; nunca correrlos contra `~/homelab`.
- **No bajar imágenes de Docker ni instalar paquetes nuevos sin OK explícito** de Matias.
- **Nada nuevo público** sin Cloudflare Access primero (Access → ingress del túnel → CNAME). Phoenix es solo LAN.
- Secretos solo en `~/.config/secrets/`, `/opt/docker/.env`, `centro-control/observability/.env`; nunca en repos ni
  en Telegram. Este repo es público.
- Infra cambiada ⇒ docs de `~/homelab` + `decisions/log.md` + commit + push (ver checklist en `CLAUDE.md`).
- Reiniciar el server del dashboard: `cd ~/Code/centro-control && pkill -f "server.py$"; (setsid ./run.sh &)`
  (corre con `.venv/bin/python`).
- Matias: castellano rioplatense, modo ADHD (acción primero, pasos numerados, tiempos, máx. 5 ítems) — está en
  `~/.claude/CLAUDE.md`.
