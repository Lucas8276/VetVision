#!/usr/bin/env bash
# Sube al servidor SOLO los modelos ONNX que usa la aplicacion (y sus archivos .onnx.data, que deben
# quedar junto a cada .onnx). Uso:   bash deploy/subir_modelos.sh <ip-del-servidor> [clave.pem]
set -euo pipefail
IP="${1:?uso: subir_modelos.sh <ip-del-servidor> [clave.pem]}"
CLAVE="${2:-}"
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
SSH_OPC=(-o StrictHostKeyChecking=accept-new)
[ -n "$CLAVE" ] && SSH_OPC+=(-i "$CLAVE")

ARCHIVOS=()
for base in etapa0_region etapa1_sano_no_sano etapa2_hallazgos vetvision_unico; do
  for ext in onnx onnx.data; do
    f="$RAIZ/models/$base.$ext"
    [ -f "$f" ] && ARCHIVOS+=("$f")
  done
done
[ ${#ARCHIVOS[@]} -gt 0 ] || { echo "No encontre ningun modelo en $RAIZ/models"; exit 1; }
printf 'Se subiran %d archivos:\n' "${#ARCHIVOS[@]}"; printf '  %s\n' "${ARCHIVOS[@]##*/}"

ssh "${SSH_OPC[@]}" "ubuntu@$IP" 'sudo mkdir -p /opt/vetvision/models && sudo chown ubuntu:ubuntu /opt/vetvision/models'
scp "${SSH_OPC[@]}" "${ARCHIVOS[@]}" "ubuntu@$IP:/opt/vetvision/models/"
echo "Listo. Reinicia la app:  ssh ubuntu@$IP 'cd ~/VetVision/deploy && docker compose restart app'"
