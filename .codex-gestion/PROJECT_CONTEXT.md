# Contexto de continuidad para Codex

<!-- CODEX_LOCAL_STATS:AUTO_START -->
## Resumen automatico para continuar

### Proyecto

- Carpeta/workspace: AQI
- Nombre detectado: Proyecto sin nombre detectado
- Descripcion detectada: Sin descripcion detectada
- Version del proyecto: sin version detectada
- Actualizado por Codex Gestion: 11/23/2026, 2:38:25 PM
- Motivo: Actualizacion manual
- Extension: Codex Gestion v1.0.4

### Cuenta y cuotas locales

- Cuenta activa al generar este contexto: dkm12305@gmail.com
- Estado de sesion: ok - Sesion validada por Codex CLI.
- 30 d quota: 74% disponible; se renueva Tue, Dec 22, 11:34 PM (in 29 d 8 h)
- Plan local observado: FREE (observed local data)
- Estrategia segun plan: Starter plan - Wait for reset or upgrade
- Ultimo dato local de Codex: 11/23/2026, 2:38:01 PM
- Sesiones locales activas detectadas: 0
- Contexto usado del chat actual: 37%

### Estado Git al generar contexto

- Rama/estado: ## dhvani-one-commit
- Ultimo commit: 964897f snapshot before cleanup
- Working tree: 19 cambios sin commit
  - MM .codex-gestion/PROJECT_CONTEXT.md
  - M  .gitignore
  - D  Modelfile
  - A  docs/cleanup_candidates.md
  - D  docs/context_block.md
  - M  ml/00_download_openaq.py
  - M  ml/00_export_influx.py
  - M  ml/01_add_aqi_pm25.py

### Cambios recientes del repo

  - 964897f snapshot before cleanup
  - e51b6c5 backup before ML day 1
  - 0ef3eab Milestone1

### Proximos pasos probables

- Detectados desde ROADMAP.md y el estado actual del repositorio:
  - No se encontro ROADMAP.md; revisar README/CHANGELOG y estado Git.

### Objetivo y decisiones inferidas

- Objetivo probable: mantener y evolucionar Proyecto sin nombre detectado (Sin descripcion detectada).
- Senales conversacionales desactivadas por configuracion.

### Lectura automatica por Codex

- Codex lee automaticamente AGENTS.md al iniciar una sesion, pero no se puede asumir que lea PROJECT_CONTEXT.md si nadie se lo abre, pega o referencia.
- Para continuidad automatica, crea un AGENTS.md pequeno en la raiz que pida leer .codex-gestion/PROJECT_CONTEXT.md antes de trabajar.
- Este archivo sigue siendo util como handoff manual: abrelo desde el panel o copia el prompt final en otro chat/cuenta.

### Continuidad conversacional local

- Extractos de sesiones locales desactivados por configuracion (`codexGestion.projectContext.includeSessionExcerpts`).

### Para el siguiente chat/cuenta

- Lee primero este bloque automatico: proyecto, Git, proximos pasos y continuidad conversacional local.
- Antes de cambiar archivos, ejecuta `git status --short --branch` y revisa si hay cambios sin commit.
- Si vienes de otra cuenta, no asumas que las cuotas o contexto de chat se suman; continua desde este documento y desde el repo.
- Si el dato de cuota aparece vencido o antiguo, abre Codex con la cuenta activa e inicia/continua un chat para refrescar estadisticas.

> Este bloque lo regenera Codex Gestion. No incluye credenciales, tokens, mensajes privados ni contenido completo de chats.
<!-- CODEX_LOCAL_STATS:AUTO_END -->

## Como usar este archivo

- Este documento lo mantiene Codex Gestion para continuar trabajo entre chats o cuentas.
- El bloque automatico recoge estado local, Git, cuotas, roadmap y extractos recientes de sesiones locales.
- No hace falta rellenarlo manualmente: el objetivo es que el siguiente chat tenga una lectura rapida del estado real del repo.
- Codex no lee este archivo por si solo salvo que se lo abras, lo pegues o lo referencies desde una instruccion automatica como AGENTS.md.

## Archivos importantes detectados para este proyecto

- `src/runtime.js`: panel, cuentas, contexto y flujo principal.
- `src/i18n.js`: textos traducidos de la interfaz.
- `package.json`: comandos, version, publisher y configuracion de VS Code.
- `README.md` / `CHANGELOG.md` / `LICENSE`: documentacion publica y Marketplace.
- `tests/`: pruebas automaticas y smoke test.

## Notas manuales opcionales

- Anota aqui solo lo que no aparezca en el resumen automatico.

## Prompt para continuar en otro chat o cuenta

Copia desde aqui cuando quieras continuar con otra cuenta o chat:

```text
Continua este proyecto usando .codex-gestion/PROJECT_CONTEXT.md como contexto principal. Lee el resumen automatico, revisa Git, proximos pasos y extractos de sesiones locales, y antes de editar ejecuta git status --short --branch. No asumas que las cuotas o el contexto del chat anterior se suman al cambiar de cuenta.
```
