---
name: honda-pcm
description: Honda 2003 CR-V PCM diag workflow (500kbps + DIAG filter + session start + security prep)
when-to-use: Deep PCM access, memory reads, fuel maps on K24A1.
user-invocable: true
---

1. /profile honda
2. /reconfig 500
3. /start-bg-log (or with id_filter=DIAG)
4. Use /honda-unlock (future: exec HondaDiagnosticSession + keys from host file)
5. /feed while running tests
6. Pull logs with unified K-line if used
