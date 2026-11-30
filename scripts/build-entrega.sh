#!/usr/bin/env bash
# Une los .sql en orden y arma el .zip de entrega (SQL + PDF del informe).
# Antes de correrlo: poner el informe final en docs/entrega/Informe_Final.pdf
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/entrega"
mkdir -p "$OUT"
SQL="$OUT/Proyecto3_PetitMonde.sql"
: > "$SQL"
# El orden se toma de run_all.sql
grep -E '^\\i ' "$ROOT/database/run_all.sql" | sed 's/^\\i //' | while read -r f; do
  echo "-- ============ $f ============" >> "$SQL"
  cat "$ROOT/database/$f" >> "$SQL"
  printf "\n\n" >> "$SQL"
done
cp "$ROOT/docs/entrega/Informe_Final.pdf" "$OUT/" 2>/dev/null || echo "AVISO: falta docs/entrega/Informe_Final.pdf"
rm -f "$OUT/Proyecto3_PetitMonde.zip"
ARCHIVOS="Proyecto3_PetitMonde.sql"
if [ -f "$OUT/Informe_Final.pdf" ]; then ARCHIVOS="$ARCHIVOS Informe_Final.pdf"; fi
# En Windows (Git Bash) no viene zip, así que se usa el de Python
if command -v zip >/dev/null 2>&1; then
  ( cd "$OUT" && zip -q Proyecto3_PetitMonde.zip $ARCHIVOS )
else
  ( cd "$OUT" && python -m zipfile -c Proyecto3_PetitMonde.zip $ARCHIVOS )
fi
echo "Listo: $OUT/Proyecto3_PetitMonde.zip"
